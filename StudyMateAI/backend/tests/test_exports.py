def test_export_pdf_docx_and_csv(client, auth_headers):
    doc_res = client.post("/api/documents/samples/cellular_genetics", headers=auth_headers)
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    pack_res = client.post(
        "/api/study-packs/generate",
        headers=auth_headers,
        json={
            "document_id": doc_id,
            "title": "Biology Exam Pack",
            "mcq_count": 3,
            "short_answer_count": 2,
            "long_answer_count": 1,
            "flashcard_count": 4,
            "use_demo_mode": True,
        },
    )
    assert pack_res.status_code == 201
    pack_id = pack_res.json()["id"]

    pdf = client.get(f"/api/exports/{pack_id}/pdf", headers=auth_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:4] == b"%PDF"

    docx = client.get(f"/api/exports/{pack_id}/docx", headers=auth_headers)
    assert docx.status_code == 200
    assert "wordprocessingml" in docx.headers["content-type"]
    assert docx.content[:2] == b"PK"

    fc_csv = client.get(f"/api/exports/{pack_id}/flashcards.csv", headers=auth_headers)
    assert fc_csv.status_code == 200
    assert "Front,Back" in fc_csv.text

    mcq_csv = client.get(f"/api/exports/{pack_id}/mcqs.csv", headers=auth_headers)
    assert mcq_csv.status_code == 200
    assert "Correct Answer" in mcq_csv.text
