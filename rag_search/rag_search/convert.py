from __future__ import annotations

import io
from pathlib import Path

import pymupdf
import pytesseract
from docx import Document
from PIL import Image
from pptx import Presentation

from rag_search.config import TESSERACT_LANG
from rag_search.legacy_office import LEGACY_OFFICE_SUFFIXES, legacy_office_to_markdown

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".pptx"} | LEGACY_OFFICE_SUFFIXES


def tesseract_available() -> bool:
    try:
        pytesseract.get_tesseract_version()
        return True
    except pytesseract.TesseractNotFoundError:
        return False


def convert_to_markdown(path: Path | str) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    content = path.read_bytes()
    if suffix == ".pdf":
        return pdf_to_markdown(content)
    if suffix == ".docx":
        return docx_to_markdown(content)
    if suffix == ".pptx":
        return pptx_to_markdown(content)
    if suffix in LEGACY_OFFICE_SUFFIXES:
        return legacy_office_to_markdown(content, path.name)
    raise ValueError(f"Unsupported file type: {suffix}")


def pdf_to_markdown(pdf_content: bytes, *, dpi: int = 200) -> str:
    """Render each PDF page and OCR with Tesseract (no native text)."""
    doc = pymupdf.open(stream=pdf_content, filetype="pdf")
    parts: list[str] = []
    try:
        for page_index in range(doc.page_count):
            page = doc.load_page(page_index)
            pix = page.get_pixmap(dpi=dpi)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            text = pytesseract.image_to_string(image, lang=TESSERACT_LANG).strip()
            parts.append(f"## Page {page_index + 1}\n\n{text}")
    finally:
        doc.close()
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