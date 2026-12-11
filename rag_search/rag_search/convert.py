from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pymupdf
from docx import Document
from PIL import Image
from pptx import Presentation

from rag_search.config import (
    DEFAULT_OCR_MODEL,
    DEFAULT_OCR_WORKERS,
    OCR_MAX_LONG_EDGE,
    OCR_PAGE_DPI,
)
from rag_search.legacy_office import LEGACY_OFFICE_SUFFIXES, legacy_office_to_markdown
from rag_search.llm_client import AlbertChatClient

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".pptx"} | LEGACY_OFFICE_SUFFIXES


def convert_to_markdown(
    path: Path | str,
    *,
    ocr_client: AlbertChatClient | None = None,
    ocr_workers: int = DEFAULT_OCR_WORKERS,
    ocr_model: str = DEFAULT_OCR_MODEL,
) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    content = path.read_bytes()
    if suffix == ".pdf":
        return pdf_to_markdown(
            content,
            ocr_client=ocr_client,
            ocr_workers=ocr_workers,
            ocr_model=ocr_model,
        )
    if suffix == ".docx":
        return docx_to_markdown(content)
    if suffix == ".pptx":
        return pptx_to_markdown(content)
    if suffix in LEGACY_OFFICE_SUFFIXES:
        return legacy_office_to_markdown(content, path.name)
    raise ValueError(f"Unsupported file type: {suffix}")


def page_to_jpeg_bytes(page: pymupdf.Page, *, dpi: int = OCR_PAGE_DPI) -> bytes:
    pix = page.get_pixmap(dpi=dpi)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    width, height = image.size
    long_edge = max(width, height)
    if long_edge > OCR_MAX_LONG_EDGE:
        scale = OCR_MAX_LONG_EDGE / long_edge
        image = image.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))),
            Image.Resampling.LANCZOS,
        )
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


def pdf_to_markdown(
    pdf_content: bytes,
    *,
    ocr_client: AlbertChatClient | None = None,
    ocr_workers: int = DEFAULT_OCR_WORKERS,
    ocr_model: str = DEFAULT_OCR_MODEL,
    dpi: int = OCR_PAGE_DPI,
) -> str:
    """Render each PDF page to JPEG and OCR via Albert openweight-ocr (parallel)."""
    client = ocr_client or AlbertChatClient()
    doc = pymupdf.open(stream=pdf_content, filetype="pdf")
    try:
        page_images: list[bytes] = []
        for page_index in range(doc.page_count):
            page_images.append(page_to_jpeg_bytes(doc.load_page(page_index), dpi=dpi))
    finally:
        doc.close()

    if not page_images:
        return ""

    workers = max(1, min(ocr_workers, len(page_images)))
    texts: list[str | None] = [None] * len(page_images)

    def ocr_one(index: int, jpeg: bytes) -> tuple[int, str]:
        text = client.ocr_page_image(jpeg, model=ocr_model)
        return index, text

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(ocr_one, index, jpeg) for index, jpeg in enumerate(page_images)]
        for future in as_completed(futures):
            index, text = future.result()
            texts[index] = text

    parts = [f"## Page {i + 1}\n\n{(texts[i] or '').strip()}" for i in range(len(texts))]
    return "\n\n".join(parts).strip()


def docx_to_markdown(docx_content: bytes) -> str:
    document = Document(io.BytesIO(docx_content))
    blocks: list[str] = []
    for paragraph in document.paragraphs:
        line = paragraph.text.strip()
        if line:
            blocks.append(line)
    for table in document.tables:
        rows_text: list[str] = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows_text.append(" | ".join(cells))
        if rows_text:
            blocks.append("\n".join(rows_text))
    return "\n\n".join(blocks).strip()


def _pptx_shape_text(shape) -> str:
    if not shape.has_text_frame:
        return ""
    lines = []
    for paragraph in shape.text_frame.paragraphs:
        t = paragraph.text.strip()
        if t:
            lines.append(t)
    return "\n".join(lines)


def pptx_to_markdown(pptx_content: bytes) -> str:
    prs = Presentation(io.BytesIO(pptx_content))
    slides_md: list[str] = []
    for slide_index, slide in enumerate(prs.slides, start=1):
        chunks: list[str] = []
        for shape in slide.shapes:
            text = _pptx_shape_text(shape)
            if text:
                chunks.append(text)
        body = "\n\n".join(chunks).strip()
        slides_md.append(f"## Slide {slide_index}\n\n{body}")
    return "\n\n".join(slides_md).strip()