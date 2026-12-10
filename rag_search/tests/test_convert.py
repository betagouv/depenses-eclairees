from __future__ import annotations

import io

import pymupdf
import pytest
from docx import Document
from pptx import Presentation
from pptx.util import Inches, Pt

from rag_search.convert import convert_to_markdown, docx_to_markdown, pptx_to_markdown, tesseract_available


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


@pytest.mark.skipif(not tesseract_available(), reason="tesseract not installed")
def test_pdf_ocr_one_page(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "OCR test phrase", fontsize=14)
    pdf_path = tmp_path / "one.pdf"
    doc.save(pdf_path)
    doc.close()
    md = convert_to_markdown(pdf_path)
    assert "## Page 1" in md
    assert "OCR" in md.upper() or "phrase" in md.lower()