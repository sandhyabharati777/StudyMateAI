from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import List, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, sessionmaker

from app.auth.security import get_current_user
from app.database import get_db
from app.models.db_models import (
    Flashcard,
    GenerationJob,
    PracticeAttempt,
    Question,
    StudyPack,
    UploadedDocument,
    User,
)
from app.models.schemas import (
    FlashcardOut,
    GenerationJobOut,
    QuestionOut,
    StudyPackDetailOut,
    StudyPackGenerateRequest,
    StudyPackListItem,
    StudyPackRenameRequest,
)
from app.services.ai_provider import AIProviderError, get_ai_provider
from app.services.study_pack_generator import create_study_pack

router = APIRouter(prefix="/api/study-packs", tags=["Study Packs"])


def _serialize_pack_detail(pack: StudyPack) -> StudyPackDetailOut:
    mcqs = [QuestionOut.model_validate(q) for q in pack.questions if q.question_type == "mcq"]
    shorts = [QuestionOut.model_validate(q) for q in pack.questions if q.question_type == "short_answer"]
    longs = [QuestionOut.model_validate(q) for q in pack.questions if q.question_type == "long_answer"]
    cards = [FlashcardOut.model_validate(c) for c in pack.flashcards]

    return StudyPackDetailOut(
        id=pack.id,
        document_id=pack.document_id,
        document_name=pack.document.original_filename if pack.document else None,
        title=pack.title,
        language=pack.language,
        difficulty=pack.difficulty,
        summary_length=pack.summary_length,
        generation_mode=pack.generation_mode,
        model_used=pack.model_used,
        source_grounded_warning=pack.source_grounded_warning,
        executive_summary=pack.summary.executive_summary if pack.summary else "",
        detailed_notes=pack.summary.detailed_notes_json if pack.summary else [],
        key_points=pack.key_points_json or [],
        key_terms=pack.key_terms_json or [],
        exam_questions=pack.exam_questions_json or [],
        revision_sheet=pack.revision_sheet_json or {},
        token_usage=pack.token_usage_json or {},
        mcqs=mcqs,
        short_answers=shorts,
        long_answers=longs,
        flashcards=cards,
        created_at=pack.created_at,
        updated_at=pack.updated_at,
    )


@router.post("/generate", response_model=StudyPackDetailOut, status_code=status.HTTP_201_CREATED)
def generate_study_pack(
    payload: StudyPackGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.id == payload.document_id, UploadedDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Uploaded document not found.")

    try:
        pack = create_study_pack(db=db, user_id=current_user.id, doc=doc, req=payload)
    except AIProviderError as exc:
        http_code = 400 if exc.code in {"missing_api_key", "invalid_api_key", "model_not_found"} else 502
        raise HTTPException(status_code=http_code, detail=exc.message) from exc

    return _serialize_pack_detail(pack)


def _run_generation_job(
    job_id: str,
    user_id: int,
    document_id: int,
    payload: StudyPackGenerateRequest,
    bind,
) -> None:
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=bind, future=True)
    db = LocalSession()
    try:
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if not job:
            return
        job.status = "running"
        job.progress_pct = 5
        job.stage_message = "Starting study pack generation..."
        db.commit()

        doc = (
            db.query(UploadedDocument)
            .filter(UploadedDocument.id == document_id, UploadedDocument.user_id == user_id)
            .first()
        )
        if not doc:
            job.status = "failed"
            job.error_message = "Uploaded document no longer exists."
            db.commit()
            return

        def on_progress(pct: int, msg: str) -> None:
            j = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
            if j:
                j.progress_pct = max(j.progress_pct, min(99, pct))
                j.stage_message = msg[:250]
                db.commit()

        pack = create_study_pack(
            db=db,
            user_id=user_id,
            doc=doc,
            req=payload,
            progress_cb=on_progress,
        )
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if job:
            job.status = "completed"
            job.progress_pct = 100
            job.stage_message = "Study pack generated successfully."
            job.study_pack_id = pack.id
            db.commit()
    except AIProviderError as exc:
        db.rollback()
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = exc.message
            job.stage_message = "Generation failed."
            db.commit()
    except Exception as exc:
        db.rollback()
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = f"Unexpected generation error: {str(exc)[:300]}"
            job.stage_message = "Generation failed."
            db.commit()
    finally:
        db.close()


@router.post("/jobs", response_model=GenerationJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_generation_job(
    payload: StudyPackGenerateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.id == payload.document_id, UploadedDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Uploaded document not found.")

    provider = get_ai_provider()
    if not payload.use_demo_mode and not provider.is_configured():
        raise HTTPException(
            status_code=400,
            detail=(
                "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY to StudyMateAI/.env, "
                "or enable Demo Mode in the generator to test the workflow locally."
            ),
        )

    job_id = uuid.uuid4().hex
    job = GenerationJob(
        id=job_id,
        user_id=current_user.id,
        document_id=doc.id,
        status="pending",
        progress_pct=2,
        stage_message=f"Queued ({len(doc.chunks_json or [])} chunk(s))...",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        _run_generation_job,
        job_id,
        current_user.id,
        doc.id,
        payload,
        db.get_bind(),
    )
    return GenerationJobOut.model_validate(job)


@router.get("/jobs/{job_id}", response_model=GenerationJobOut)
def get_generation_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = (
        db.query(GenerationJob)
        .filter(GenerationJob.id == job_id, GenerationJob.user_id == current_user.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Generation job not found.")
    return GenerationJobOut.model_validate(job)


@router.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    packs = (
        db.query(StudyPack)
        .filter(StudyPack.user_id == current_user.id)
        .order_by(StudyPack.updated_at.desc())
        .all()
    )
    doc_count = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == current_user.id)
        .count()
    )
    attempts = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.user_id == current_user.id)
        .order_by(PracticeAttempt.created_at.desc())
        .all()
    )
    flashcards = (
        db.query(Flashcard)
        .join(StudyPack, Flashcard.study_pack_id == StudyPack.id)
        .filter(StudyPack.user_id == current_user.id)
        .all()
    )

    known_cards = sum(1 for c in flashcards if c.status == "known")
    need_rev_cards = sum(1 for c in flashcards if c.status == "need_revision")
    avg_mcq_score = (
        round(sum(a.score_percentage for a in attempts) / len(attempts), 1) if attempts else 0.0
    )

    today = datetime.now(timezone.utc).date()
    day_buckets = {
        (today - timedelta(days=offset)).isoformat(): {
            "date": (today - timedelta(days=offset)).strftime("%b %d"),
            "packs": 0,
            "quizzes": 0,
        }
        for offset in range(6, -1, -1)
    }
    for p in packs:
        d_key = p.created_at.date().isoformat()
        if d_key in day_buckets:
            day_buckets[d_key]["packs"] += 1
    for a in attempts:
        d_key = a.created_at.date().isoformat()
        if d_key in day_buckets:
            day_buckets[d_key]["quizzes"] += 1

    recent_packs = [
        {
            "id": p.id,
            "title": p.title,
            "difficulty": p.difficulty,
            "generation_mode": p.generation_mode,
            "mcq_count": sum(1 for q in p.questions if q.question_type == "mcq"),
            "flashcard_count": len(p.flashcards),
            "created_at": p.created_at,
        }
        for p in packs[:5]
    ]

    recent_activity = []
    for a in attempts[:5]:
        pack_title = a.study_pack.title if a.study_pack else "Study Pack"
        recent_activity.append(
            {
                "type": "mcq_quiz",
                "title": f"MCQ Practice: {pack_title}",
                "detail": f"Scored {a.correct_count}/{a.total_questions} ({a.score_percentage:.0f}%)",
                "timestamp": a.created_at,
                "study_pack_id": a.study_pack_id,
            }
        )
    reviewed_cards = sorted(
        [c for c in flashcards if c.last_reviewed_at is not None],
        key=lambda x: x.last_reviewed_at,
        reverse=True,
    )[:5]
    for c in reviewed_cards:
        recent_activity.append(
            {
                "type": "flashcard",
                "title": f"Flashcard marked '{c.status.replace('_', ' ')}'",
                "detail": c.front[:75],
                "timestamp": c.last_reviewed_at,
                "study_pack_id": c.study_pack_id,
            }
        )
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "total_study_packs": len(packs),
        "total_documents": doc_count,
        "total_flashcards": len(flashcards),
        "known_flashcards": known_cards,
        "need_revision_flashcards": need_rev_cards,
        "total_quiz_attempts": len(attempts),
        "average_mcq_score": avg_mcq_score,
        "recent_packs": recent_packs,
        "recent_revision_activity": recent_activity[:6],
        "activity_overview": list(day_buckets.values()),
    }


@router.get("/analytics")
def get_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    packs = (
        db.query(StudyPack)
        .filter(StudyPack.user_id == current_user.id)
        .order_by(StudyPack.created_at.asc())
        .all()
    )
    attempts = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.user_id == current_user.id)
        .order_by(PracticeAttempt.created_at.asc())
        .all()
    )
    flashcards = (
        db.query(Flashcard)
        .join(StudyPack, Flashcard.study_pack_id == StudyPack.id)
        .filter(StudyPack.user_id == current_user.id)
        .all()
    )

    diff_counts = defaultdict(int)
    for p in packs:
        diff_counts[p.difficulty] += 1

    fc_counts = {"new": 0, "known": 0, "need_revision": 0}
    for c in flashcards:
        fc_counts[c.status] = fc_counts.get(c.status, 0) + 1

    score_history = [
        {
            "attempt": f"#{idx}",
            "pack": (a.study_pack.title[:18] if a.study_pack else "Pack"),
            "score": round(a.score_percentage, 1),
            "date": a.created_at.strftime("%b %d"),
        }
        for idx, a in enumerate(attempts, 1)
    ]

    pack_breakdown = [
        {
            "title": p.title[:22],
            "mcqs": sum(1 for q in p.questions if q.question_type == "mcq"),
            "short_long": sum(1 for q in p.questions if q.question_type != "mcq"),
            "flashcards": len(p.flashcards),
        }
        for p in packs[-8:]
    ]

    return {
        "difficulty_distribution": [{"name": k, "value": v} for k, v in diff_counts.items()],
        "flashcard_mastery": [
            {"name": "Known", "value": fc_counts["known"]},
            {"name": "Need Revision", "value": fc_counts["need_revision"]},
            {"name": "Not Reviewed", "value": fc_counts["new"]},
        ],
        "score_history": score_history,
        "pack_content_breakdown": pack_breakdown,
    }


@router.get("", response_model=List[StudyPackListItem])
def list_study_packs(
    search: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(StudyPack).filter(StudyPack.user_id == current_user.id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(StudyPack.title.ilike(term))
    packs = query.order_by(StudyPack.updated_at.desc()).all()

    return [
        StudyPackListItem(
            id=p.id,
            document_id=p.document_id,
            title=p.title,
            language=p.language,
            difficulty=p.difficulty,
            summary_length=p.summary_length,
            generation_mode=p.generation_mode,
            model_used=p.model_used,
            mcq_count=sum(1 for q in p.questions if q.question_type == "mcq"),
            flashcard_count=len(p.flashcards),
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        for p in packs
    ]


@router.get("/{pack_id}", response_model=StudyPackDetailOut)
def get_study_pack(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = (
        db.query(StudyPack)
        .filter(StudyPack.id == pack_id, StudyPack.user_id == current_user.id)
        .first()
    )
    if not pack:
        raise HTTPException(status_code=404, detail="Study pack not found.")
    return _serialize_pack_detail(pack)


@router.patch("/{pack_id}", response_model=StudyPackDetailOut)
def rename_study_pack(
    pack_id: int,
    payload: StudyPackRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = (
        db.query(StudyPack)
        .filter(StudyPack.id == pack_id, StudyPack.user_id == current_user.id)
        .first()
    )
    if not pack:
        raise HTTPException(status_code=404, detail="Study pack not found.")
    pack.title = payload.title.strip()
    db.commit()
    db.refresh(pack)
    return _serialize_pack_detail(pack)


@router.delete("/{pack_id}")
def delete_study_pack(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = (
        db.query(StudyPack)
        .filter(StudyPack.id == pack_id, StudyPack.user_id == current_user.id)
        .first()
    )
    if not pack:
        raise HTTPException(status_code=404, detail="Study pack not found.")
    db.delete(pack)
    db.commit()
    return {"message": "Study pack deleted successfully."}
