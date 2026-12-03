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


def _long_pdf_bytes(num_pages: int = 45) -> bytes:
    doc = fitz.open()
    para = (
        "Gradient descent updates neural network weights opposite the loss gradient while batch normalization stabilizes activations. "
        "Backpropagation applies the chain rule efficiently across deep residual architectures and attention layers. "
    ) * 14
    rect = fitz.Rect(45, 45, 550, 770)
    for p in range(1, num_pages + 1):
        page = doc.new_page()
        page.insert_textbox(rect, f"Chapter {p}: Deep Learning Module {p}\n\n{para}\n\nEnd of Page {p} Marker.")
    raw = doc.tobytes()
    doc.close()
    return raw


def _long_docx_bytes() -> bytes:
    doc = DocxDocument()
    para_text = (
        "Cellular respiration oxidizes glucose through glycolysis, pyruvate oxidation, the citric acid cycle, and oxidative phosphorylation. "
        "ATP synthase couples the electrochemical proton gradient across the inner mitochondrial membrane to synthesize ATP. "
    ) * 8
    # Intentionally omit Heading styles and include tables to verify logical splitting + reading order
    for i in range(40):
        doc.add_paragraph(f"Paragraph {i + 1}: {para_text}")
    tbl = doc.add_table(rows=3, cols=2)
    tbl.cell(0, 0).text = "Stage"
    tbl.cell(0, 1).text = "Location"
    tbl.cell(1, 0).text = "Glycolysis"
    tbl.cell(1, 1).text = "Cytoplasm"
    tbl.cell(2, 0).text = "Krebs Cycle"
    tbl.cell(2, 1).text = "Mitochondrial Matrix"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_long_pdf_upload_coalesced_chunks_and_background_job(client, auth_headers):
    pdf_bytes = _long_pdf_bytes(45)
    up_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={"file": ("textbook_45_pages.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201
    doc_data = up_res.json()
    assert doc_data["page_or_section_count"] == 45
    assert "Page 45" in doc_data["extracted_text"]
    assert len(doc_data["chunks_json"]) > 10

    with patch("app.services.study_pack_generator.get_ai_provider", return_value=FakeAIProvider()), patch(
        "app.api.study_packs.get_ai_provider", return_value=FakeAIProvider()
    ):
        job_res = client.post(
            "/api/study-packs/jobs",
            headers=auth_headers,
            json={
                "document_id": doc_data["id"],
                "title": "45-Page Textbook Pack",
                "mcq_count": 1,
                "short_answer_count": 1,
                "long_answer_count": 1,
                "flashcard_count": 2,
                "use_demo_mode": False,
            },
        )
        assert job_res.status_code == 202
        job_id = job_res.json()["id"]

        poll = client.get(f"/api/study-packs/jobs/{job_id}", headers=auth_headers)
        assert poll.status_code == 200
        job_state = poll.json()
        assert job_state["status"] == "completed"
        assert job_state["progress_pct"] == 100
        assert job_state["study_pack_id"] is not None

    pack_res = client.get(f"/api/study-packs/{job_state['study_pack_id']}", headers=auth_headers)
    assert pack_res.status_code == 200
    pack = pack_res.json()
    # Coalescing processes all 45 pages in 6 macro-chunks without truncating trailing pages
    assert len(pack["detailed_notes"]) == 6
    assert "45-Page Textbook Pack" == pack["title"]


def test_long_docx_with_tables_and_upload_error_handling(client, auth_headers):
    docx_bytes = _long_docx_bytes()
    up_res = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "long_biology_notes.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_res.status_code == 201
    doc_data = up_res.json()
    assert doc_data["page_or_section_count"] >= 4
    assert "Krebs Cycle | Mitochondrial Matrix" in doc_data["extracted_text"]
    assert len(doc_data["chunks_json"]) >= 2

    # Demo job over long DOCX succeeds and samples across sections
    job_res = client.post(
        "/api/study-packs/jobs",
        headers=auth_headers,
        json={
            "document_id": doc_data["id"],
            "title": "Long DOCX Biology Pack",
            "mcq_count": 3,
            "short_answer_count": 2,
            "long_answer_count": 2,
            "flashcard_count": 4,
            "use_demo_mode": True,
        },
    )
    assert job_res.status_code == 202
    job_id = job_res.json()["id"]
    poll = client.get(f"/api/study-packs/jobs/{job_id}", headers=auth_headers)
    assert poll.status_code == 200
    assert poll.json()["status"] == "completed"
    assert poll.json()["study_pack_id"] is not None

    # Corrupt DOCX gives helpful 400 error
    bad_docx = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "corrupt.docx",
                b"not a valid zip archive",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert bad_docx.status_code == 400
    assert "valid .docx" in bad_docx.json()["detail"].lower()

    # Oversized upload returns 413
    with patch("app.api.documents.settings.MAX_UPLOAD_MB", 1):
        big_res = client.post(
            "/api/documents/upload",
            headers=auth_headers,
            files={"file": ("huge.txt", b"A" * (1024 * 1024 + 50), "text/plain")},
        )
    assert big_res.status_code == 413
