from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.db_models import User, UploadedDocument, StudyPack


def test_sqlite_persistence_across_sessions(tmp_path):
    db_path = tmp_path / "persist.db"
    url = f"sqlite:///{db_path.as_posix()}"

    engine1 = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine1)
    Session1 = sessionmaker(bind=engine1)
    s1 = Session1()
    u = User(name="Persist User", email="persist@edu.org", password_hash="hash")
    s1.add(u)
    s1.commit()
    s1.refresh(u)

    doc = UploadedDocument(
        user_id=u.id,
        original_filename="notes.txt",
        stored_filename="uuid_notes.txt",
        file_type="txt",
        file_size_bytes=100,
        page_or_section_count=1,
        char_count=50,
        word_count=10,
        extracted_text="Sample persisted notes.",
        chunks_json=[{"index": 1, "label": "Section 1", "text": "Sample persisted notes.", "token_estimate": 6}],
    )
    s1.add(doc)
    s1.commit()
    s1.refresh(doc)

    pack = StudyPack(user_id=u.id, document_id=doc.id, title="Persisted Pack")
    s1.add(pack)
    s1.commit()
    s1.close()
    engine1.dispose()

    # Re-open fresh engine & session
    engine2 = create_engine(url, connect_args={"check_same_thread": False})
    Session2 = sessionmaker(bind=engine2)
    s2 = Session2()
    loaded = s2.query(StudyPack).filter(StudyPack.title == "Persisted Pack").first()
    assert loaded is not None
    assert loaded.user.email == "persist@edu.org"
    assert loaded.document.original_filename == "notes.txt"
    s2.close()
    engine2.dispose()


def test_prompt_lab_learning_and_study_pack_crud(client, auth_headers):
    # Load sample, generate demo pack
    doc = client.post("/api/documents/samples/ml_fundamentals", headers=auth_headers).json()
    pack = client.post(
        "/api/study-packs/generate",
        headers=auth_headers,
        json={"document_id": doc["id"], "title": "Original Title", "mcq_count": 2, "flashcard_count": 2, "use_demo_mode": True},
    ).json()

    # Rename
    renamed = client.patch(
        f"/api/study-packs/{pack['id']}",
        headers=auth_headers,
        json={"title": "Renamed ML Pack"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed ML Pack"

    # Practice MCQ attempt
    mcq = pack["mcqs"][0]
    attempt = client.post(
        "/api/learning/mcq-attempts",
        headers=auth_headers,
        json={"study_pack_id": pack["id"], "answers": [{"question_id": mcq["id"], "selected_option": mcq["correct_answer"]}]},
    )
    assert attempt.status_code == 200
    assert attempt.json()["score_percentage"] == 100.0

    # Flashcard status update
    fc = pack["flashcards"][0]
    fc_upd = client.patch(
        f"/api/learning/flashcards/{fc['id']}",
        headers=auth_headers,
        json={"status": "known"},
    )
    assert fc_upd.status_code == 200
    assert fc_upd.json()["status"] == "known"

    # Prompt Lab comparison
    templates = client.get("/api/prompt-lab/templates?task_type=mcq_generation", headers=auth_headers).json()
    assert len(templates) == 2
    comp = client.post(
        "/api/prompt-lab/compare",
        headers=auth_headers,
        json={
            "task_type": "mcq_generation",
            "template_a_id": templates[0]["id"],
            "template_b_id": templates[1]["id"],
            "sample_title": "ML Intro",
            "sample_content": "Supervised learning uses labeled data (X, y) to predict outputs via regression or classification.",
            "save_record": True,
        },
    )
    assert comp.status_code == 200
    assert comp.json()["metrics_a_json"]["valid_json"] is True

    # Dashboard reflects real data
    dash = client.get("/api/study-packs/dashboard", headers=auth_headers).json()
    assert dash["total_study_packs"] == 1
    assert dash["known_flashcards"] == 1
    assert dash["total_quiz_attempts"] == 1

    # Delete pack
    del_res = client.delete(f"/api/study-packs/{pack['id']}", headers=auth_headers)
    assert del_res.status_code == 200
