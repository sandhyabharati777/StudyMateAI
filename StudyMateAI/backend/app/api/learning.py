from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.database import get_db
from app.models.db_models import Flashcard, PracticeAttempt, Question, StudyPack, User
from app.models.schemas import (
    FlashcardOut,
    FlashcardStatusUpdate,
    PracticeAttemptCreate,
    PracticeAttemptOut,
)

router = APIRouter(prefix="/api/learning", tags=["Interactive Learning"])


@router.post("/mcq-attempts", response_model=PracticeAttemptOut)
def submit_mcq_attempt(
    payload: PracticeAttemptCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = (
        db.query(StudyPack)
        .filter(StudyPack.id == payload.study_pack_id, StudyPack.user_id == current_user.id)
        .first()
    )
    if not pack:
        raise HTTPException(status_code=404, detail="Study pack not found.")

    mcq_map = {
        q.id: q
        for q in db.query(Question)
        .filter(Question.study_pack_id == pack.id, Question.question_type == "mcq")
        .all()
    }
    if not mcq_map:
        raise HTTPException(status_code=400, detail="This study pack has no MCQs.")

    evaluated_answers = []
    correct_count = 0
    for ans in payload.answers:
        q = mcq_map.get(ans.question_id)
        if not q:
            continue
        is_correct = ans.selected_option.strip() == q.correct_answer.strip()
        if is_correct:
            correct_count += 1
        evaluated_answers.append(
            {
                "question_id": q.id,
                "question_text": q.question_text,
                "selected_option": ans.selected_option,
                "correct_answer": q.correct_answer,
                "is_correct": is_correct,
                "explanation": q.explanation,
            }
        )

    total = len(evaluated_answers) if evaluated_answers else len(mcq_map)
    score_pct = round((correct_count / total) * 100.0, 1) if total > 0 else 0.0

    attempt = PracticeAttempt(
        user_id=current_user.id,
        study_pack_id=pack.id,
        total_questions=total,
        correct_count=correct_count,
        score_percentage=score_pct,
        answers_json=evaluated_answers,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return PracticeAttemptOut(
        id=attempt.id,
        study_pack_id=attempt.study_pack_id,
        study_pack_title=pack.title,
        total_questions=attempt.total_questions,
        correct_count=attempt.correct_count,
        score_percentage=attempt.score_percentage,
        answers_json=attempt.answers_json,
        created_at=attempt.created_at,
    )


@router.get("/mcq-attempts", response_model=List[PracticeAttemptOut])
def list_mcq_attempts(
    study_pack_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(PracticeAttempt).filter(PracticeAttempt.user_id == current_user.id)
    if study_pack_id is not None:
        query = query.filter(PracticeAttempt.study_pack_id == study_pack_id)
    rows = query.order_by(PracticeAttempt.created_at.desc()).limit(30).all()
    return [
        PracticeAttemptOut(
            id=r.id,
            study_pack_id=r.study_pack_id,
            study_pack_title=r.study_pack.title if r.study_pack else None,
            total_questions=r.total_questions,
            correct_count=r.correct_count,
            score_percentage=r.score_percentage,
            answers_json=r.answers_json,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/flashcards", response_model=List[FlashcardOut])
def list_flashcards(
    study_pack_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Flashcard)
        .join(StudyPack, Flashcard.study_pack_id == StudyPack.id)
        .filter(StudyPack.user_id == current_user.id)
    )
    if study_pack_id is not None:
        query = query.filter(Flashcard.study_pack_id == study_pack_id)
    if status_filter and status_filter != "all":
        query = query.filter(Flashcard.status == status_filter)
    cards = query.order_by(Flashcard.study_pack_id.desc(), Flashcard.order_index.asc()).all()
    return [FlashcardOut.model_validate(c) for c in cards]


@router.patch("/flashcards/{flashcard_id}", response_model=FlashcardOut)
def update_flashcard_status(
    flashcard_id: int,
    payload: FlashcardStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = (
        db.query(Flashcard)
        .join(StudyPack, Flashcard.study_pack_id == StudyPack.id)
        .filter(Flashcard.id == flashcard_id, StudyPack.user_id == current_user.id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")

    card.status = payload.status
    card.review_count += 1
    card.last_reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(card)
    return FlashcardOut.model_validate(card)
