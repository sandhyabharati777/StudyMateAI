from io import BytesIO
from unittest.mock import patch
import fitz
from docx import Document as DocxDocument
from pptx import Presentation

from tests.test_study_pack_generation import FakeAIProvider


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    if text:
        page.insert_text((72, 72), text)
    return doc.tobytes()


def _docx_bytes(text: str) -> bytes:
    doc = DocxDocument()
    doc.add_heading("Lecture Topic", level=1)
    doc.add_paragraph(text)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _pptx_bytes(text: str) -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Slide Title"
    slide.placeholders[1].text = text
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_http_upload_all_formats_and_scanned_pdf_rejection(client, auth_headers):
    # PDF upload
    pdf_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.pdf", _pdf_bytes("Neural networks learn layered representations via backpropagation."), "application/pdf")},
    )
    assert pdf_res.status_code == 201
    assert pdf_res.json()["file_type"] == "pdf"

    # PPTX upload
    pptx_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "slides.pptx",
                _pptx_bytes("Transformers use self-attention to weigh token relationships."),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert pptx_res.status_code == 201
    assert pptx_res.json()["file_type"] == "pptx"

    # DOCX upload
    docx_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "handout.docx",
                _docx_bytes("Regularization prevents overfitting by penalizing large weight magnitudes."),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_res.status_code == 201
    assert docx_res.json()["file_type"] == "docx"

    # TXT upload
    txt_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={"file": ("summary.txt", b"Gradient descent updates model weights iteratively opposite the gradient.", "text/plain")},
    )
    assert txt_res.status_code == 201
    assert txt_res.json()["file_type"] == "txt"

    # Scanned/blank PDF rejection
    scanned_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={"file": ("scanned.pdf", _pdf_bytes(""), "application/pdf")},
    )
    assert scanned_res.status_code == 400
    assert "scanned" in scanned_res.json()["detail"].lower()


def test_multichunk_study_pack_and_analytics_endpoint(client, auth_headers):
    # Create a large TXT document spanning > 2500 tokens so chunking creates >= 2 chunks
    long_block = (
        "Supervised learning optimizes parameterized functions on labeled datasets using gradient descent. "
        "Cross-validation splits data into folds to estimate generalization accuracy reliably. "
    ) * 140
    txt_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={"file": ("large_lecture.txt", long_block.encode("utf-8"), "text/plain")},
    )
    assert txt_res.status_code == 201
    doc_data = txt_res.json()
    assert len(doc_data["chunks_json"]) >= 2

    with patch("app.services.study_pack_generator.get_ai_provider", return_value=FakeAIProvider()):
        gen_res = client.post(
            "/api/study-packs/generate",
            headers=auth_headers,
            json={
                "document_id": doc_data["id"],
                "title": "Large Multi-Chunk Lecture",
                "mcq_count": 1,
                "short_answer_count": 1,
                "long_answer_count": 1,
                "flashcard_count": 2,
                "use_demo_mode": False,
            },
        )
    assert gen_res.status_code == 201
    assert len(gen_res.json()["detailed_notes"]) >= 2

    analytics_res = client.get("/api/study-packs/analytics", headers=auth_headers)
    assert analytics_res.status_code == 200
    assert len(analytics_res.json()["pack_content_breakdown"]) == 1
