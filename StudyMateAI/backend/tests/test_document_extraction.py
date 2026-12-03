from io import BytesIO
import fitz
from docx import Document as DocxDocument
from pptx import Presentation
import pytest

from app.services.document_extractor import DocumentExtractionError, extract_document


def _make_pdf_bytes(pages_text):
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    return doc.tobytes()


def _make_docx_bytes(heading, paragraphs):
    doc = DocxDocument()
    doc.add_heading(heading, level=1)
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pptx_bytes(slides):
    prs = Presentation()
    for title_text, body_text in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title_text
        slide.placeholders[1].text = body_text
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_extract_pdf_preserves_pages_and_chunks():
    pdf_bytes = _make_pdf_bytes([
        "Page one discusses supervised learning algorithms and linear regression cost functions.",
        "Page two explains gradient descent, learning rate alpha, and regularization penalties.",
    ])
    res = extract_document("lecture1.pdf", pdf_bytes)
    assert res.file_type == "pdf"
    assert res.page_or_section_count == 2
    assert "[Page 1]" in res.extracted_text
    assert "[Page 2]" in res.extracted_text
    assert len(res.chunks) >= 1


def test_extract_scanned_pdf_raises_meaningful_error():
    scanned_bytes = _make_pdf_bytes(["", ""])
    with pytest.raises(DocumentExtractionError) as exc_info:
        extract_document("scanned.pdf", scanned_bytes)
    assert "scanned" in str(exc_info.value).lower()


def test_extract_docx_and_pptx_and_txt():
    docx_bytes = _make_docx_bytes(
        "Cellular Respiration",
        ["Glycolysis splits glucose into two pyruvate molecules in the cytoplasm."],
    )
    docx_res = extract_document("bio.docx", docx_bytes)
    assert docx_res.file_type == "docx"
    assert "Glycolysis" in docx_res.extracted_text

    pptx_bytes = _make_pptx_bytes([
        ("Slide One", "ATP is the primary energy currency of living cells."),
        ("Slide Two", "Oxidative phosphorylation uses oxygen as the final electron acceptor."),
    ])
    pptx_res = extract_document("slides.pptx", pptx_bytes)
    assert pptx_res.file_type == "pptx"
    assert pptx_res.page_or_section_count == 2
    assert "[Slide 1]" in pptx_res.extracted_text

    txt_bytes = b"Newton's laws describe classical mechanics and inertia in inertial frames."
    txt_res = extract_document("physics.txt", txt_bytes)
    assert txt_res.file_type == "txt"
    assert "classical mechanics" in txt_res.extracted_text


def test_rejects_invalid_extension_and_empty_file():
    with pytest.raises(DocumentExtractionError):
        extract_document("malware.exe", b"binary data")
    with pytest.raises(DocumentExtractionError):
        extract_document("empty.txt", b"")
