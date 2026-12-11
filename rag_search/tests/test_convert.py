from __future__ import annotations

import io

import pymupdf
from docx import Document
from pptx import Presentation
from pptx.util import Inches, Pt

from rag_search.convert import convert_to_markdown, docx_to_markdown, pdf_to_markdown, pptx_to_markdown


class MockOcrClient:
    def __init__(self, text: str = "Texte OCR simulé") -> None:
        self.text = text
        self.calls = 0

    def ocr_page_image(self, image_jpeg: bytes, *, model=None, max_tokens: int = 4096) -> str:
        self.calls += 1
        assert image_jpeg.startswith(b"\xff\xd8")
        return self.text


def test_docx_to_markdown_in_memory():
    doc = Document()
    doc.add_paragraph("Première ligne du contrat.")
    doc.add_paragraph("Deuxième ligne.")
    buffer = io.BytesIO()
    doc.save(buffer)
    md = docx_to_markdown(buffer.getvalue())
    assert "Première ligne" in md
    assert "Deuxième ligne" in md


def test_pptx_to_markdown_in_memory():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    textbox = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    textbox.text_frame.text = "Mot clé stratégique"
    buffer = io.BytesIO()
    prs.save(buffer)
    md = pptx_to_markdown(buffer.getvalue())
    assert "Slide 1" in md
    assert "Mot clé stratégique" in md


def test_convert_docx_roundtrip(tmp_path):
    doc = Document()
    doc.add_paragraph("Hello docx")
    path = tmp_path / "note.docx"
    doc.save(path)
    md = convert_to_markdown(path)
    assert "Hello docx" in md


def test_pdf_ocr_mock_two_pages():
    doc = pymupdf.open()
    for _ in range(2):
        page = doc.new_page()
        page.insert_text((72, 72), "OCR test", fontsize=14)
    pdf_bytes = doc.tobytes()
    doc.close()

    ocr = MockOcrClient(text="ligne page")
    md = pdf_to_markdown(pdf_bytes, ocr_client=ocr, ocr_workers=2)
    assert ocr.calls == 2
    assert "## Page 1" in md
    assert "## Page 2" in md
    assert "ligne page" in md