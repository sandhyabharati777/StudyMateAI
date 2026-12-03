from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.database import get_db
from app.models.db_models import PromptEvaluation, PromptTemplate, User
from app.models.schemas import (
    PromptCompareRequest,
    PromptEvaluationOut,
    PromptTemplateOut,
)
from app.services.ai_provider import AIProviderError
from app.services.evaluation import compare_prompt_templates

router = APIRouter(prefix="/api/prompt-lab", tags=["Prompt Lab"])


@router.get("/templates", response_model=List[PromptTemplateOut])
def list_prompt_templates(
    task_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(PromptTemplate)
    if task_type:
        query = query.filter(PromptTemplate.task_type == task_type)
    rows = query.order_by(PromptTemplate.task_type.asc(), PromptTemplate.version.asc()).all()
    return [PromptTemplateOut.model_validate(r) for r in rows]


@router.post("/compare", response_model=PromptEvaluationOut)
def run_prompt_comparison(
    payload: PromptCompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl_a = db.query(PromptTemplate).filter(PromptTemplate.id == payload.template_a_id).first()
    tpl_b = db.query(PromptTemplate).filter(PromptTemplate.id == payload.template_b_id).first()
    if not tpl_a or not tpl_b:
        raise HTTPException(status_code=404, detail="Selected prompt template not found.")

    if tpl_a.task_type != tpl_b.task_type:
        raise HTTPException(
            status_code=400,
            detail="Both templates must belong to the same task_type for a fair side-by-side comparison.",
        )

    try:
        evaluation = compare_prompt_templates(
            db=db,
            user_id=current_user.id,
            template_a=tpl_a,
            template_b=tpl_b,
            sample_title=payload.sample_title,
            sample_content=payload.sample_content,
            difficulty=payload.difficulty,
            language=payload.language,
            save_record=payload.save_record,
            notes=payload.notes,
        )
    except AIProviderError as exc:
        http_code = 400 if exc.code in {"missing_api_key", "invalid_api_key", "model_not_found"} else 502
        raise HTTPException(status_code=http_code, detail=exc.message) from exc
    return PromptEvaluationOut.model_validate(evaluation)


@router.get("/evaluations", response_model=List[PromptEvaluationOut])
def list_evaluations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(PromptEvaluation)
        .filter(PromptEvaluation.user_id == current_user.id)
        .order_by(PromptEvaluation.created_at.desc())
        .limit(30)
        .all()
    )
    return [PromptEvaluationOut.model_validate(r) for r in rows]


@router.delete("/evaluations/{eval_id}")
def delete_evaluation(
    eval_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(PromptEvaluation)
        .filter(PromptEvaluation.id == eval_id, PromptEvaluation.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Evaluation record not found.")
    db.delete(row)
    db.commit()
    return {"message": "Evaluation record deleted."}
