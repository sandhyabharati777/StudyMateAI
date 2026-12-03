import re
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.database import get_db
from app.models.db_models import StudyPack, User
from app.services.export_service import (
    export_flashcards_csv,
    export_mcqs_csv,
    export_study_pack_docx,
    export_study_pack_pdf,
)

router = APIRouter(prefix="/api/exports", tags=["Exports"])


def _safe_filename(title: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", title.strip()).strip("_")
    return slug[:60] or "StudyPack"


def _get_user_pack(pack_id: int, user: User, db: Session) -> StudyPack:
    pack = (
        db.query(StudyPack)
        .filter(StudyPack.id == pack_id, StudyPack.user_id == user.id)
        .first()
    )
    if not pack:
        raise HTTPException(status_code=404, detail="Study pack not found.")
    return pack


@router.get("/{pack_id}/pdf")
def download_pdf(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = _get_user_pack(pack_id, current_user, db)
    content = export_study_pack_pdf(pack)
    fname = f"{_safe_filename(pack.title)}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{pack_id}/docx")
def download_docx(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = _get_user_pack(pack_id, current_user, db)
    content = export_study_pack_docx(pack)
    fname = f"{_safe_filename(pack.title)}.docx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{pack_id}/flashcards.csv")
def download_flashcards_csv(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = _get_user_pack(pack_id, current_user, db)
    content = export_flashcards_csv(pack)
    fname = f"{_safe_filename(pack.title)}_flashcards.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{pack_id}/mcqs.csv")
def download_mcqs_csv(
    pack_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pack = _get_user_pack(pack_id, current_user, db)
    content = export_mcqs_csv(pack)
    fname = f"{_safe_filename(pack.title)}_mcqs.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
