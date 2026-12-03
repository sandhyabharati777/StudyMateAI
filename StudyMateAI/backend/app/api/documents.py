from pathlib import Path
from typing import List
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth.security import get_current_user
from app.config import settings
from app.database import get_db
from app.models.db_models import UploadedDocument, User
from app.models.schemas import DocumentOut, DocumentSummaryOut, SampleDocumentInfo
from app.services.document_extractor import (
    ALLOWED_EXTENSIONS,
    DocumentExtractionError,
    extract_document,
    extract_document_from_path,
)

router = APIRouter(prefix="/api/documents", tags=["Documents"])

SAMPLE_CATALOG = [
    {
        "key": "ml_fundamentals",
        "title": "CS 401: Machine Learning & Supervised Learning",
        "filename": "machine_learning_fundamentals.txt",
        "subject": "Computer Science / AI",
    },
    {
        "key": "cellular_genetics",
        "title": "BIO 204: Cellular Respiration, Enzymes & Genetics",
        "filename": "cellular_respiration_and_genetics.txt",
        "subject": "Biology & Biochemistry",
    },
]


@router.get("/samples", response_model=List[SampleDocumentInfo])
def list_sample_documents():
    items: List[SampleDocumentInfo] = []
    for entry in SAMPLE_CATALOG:
        path = settings.SAMPLE_DATA_DIR / entry["filename"]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        items.append(
            SampleDocumentInfo(
                key=entry["key"],
                title=entry["title"],
                filename=entry["filename"],
                subject=entry["subject"],
                word_count=len(text.split()),
                preview=text[:240].strip() + "...",
            )
        )
    return items


@router.post("/samples/{sample_key}", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def load_sample_document(
    sample_key: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entry = next((s for s in SAMPLE_CATALOG if s["key"] == sample_key), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Sample document not found.")

    path = settings.SAMPLE_DATA_DIR / entry["filename"]
    if not path.exists():
        raise HTTPException(status_code=404, detail="Sample data file missing on server.")

    raw_bytes = path.read_bytes()
    extracted = extract_document(entry["filename"], raw_bytes, settings.max_upload_bytes)

    stored_name = f"{uuid.uuid4().hex}_{entry['filename']}"
    doc = UploadedDocument(
        user_id=current_user.id,
        original_filename=entry["filename"],
        stored_filename=stored_name,
        file_type=extracted.file_type,
        file_size_bytes=len(raw_bytes),
        page_or_section_count=extracted.page_or_section_count,
        char_count=extracted.char_count,
        word_count=extracted.word_count,
        extracted_text=extracted.extracted_text,
        chunks_json=extracted.chunks,
        is_sample=True,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    safe_original = Path(file.filename).name
    ext = Path(safe_original).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed formats: PDF, PPTX, DOCX, TXT.",
        )

    stored_name = f"{uuid.uuid4().hex}{ext}"
    stored_path = settings.UPLOAD_DIR / stored_name
    total_bytes = 0
    chunk_size = 1024 * 1024  # 1 MB streaming chunks

    try:
        with stored_path.open("wb") as out_f:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds the {settings.MAX_UPLOAD_MB} MB upload limit.",
                    )
                out_f.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty (0 bytes).")

        extracted = await run_in_threadpool(
            extract_document_from_path,
            safe_original,
            stored_path,
            settings.max_upload_bytes,
        )
    except HTTPException:
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise
    except DocumentExtractionError as exc:
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception:
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise

    doc = UploadedDocument(
        user_id=current_user.id,
        original_filename=safe_original,
        stored_filename=stored_name,
        file_type=extracted.file_type,
        file_size_bytes=total_bytes,
        page_or_section_count=extracted.page_or_section_count,
        char_count=extracted.char_count,
        word_count=extracted.word_count,
        extracted_text=extracted.extracted_text,
        chunks_json=extracted.chunks,
        is_sample=False,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.get("", response_model=List[DocumentSummaryOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == current_user.id)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    return [DocumentSummaryOut.model_validate(r) for r in rows]


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.id == document_id, UploadedDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentOut.model_validate(doc)


@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.id == document_id, UploadedDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    stored_path = settings.UPLOAD_DIR / doc.stored_filename
    if stored_path.exists() and stored_path.is_file():
        stored_path.unlink()

    db.delete(doc)
    db.commit()
    return {"message": "Document deleted."}
