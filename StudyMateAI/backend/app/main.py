from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import documents, exports, learning, prompt_lab, study_packs, system
from app.auth import routes as auth_routes
from app.config import settings
from app.database import SessionLocal, init_db
from app.services.prompts.templates import seed_prompt_templates

_studymate_logger = logging.getLogger("studymate")
if not _studymate_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    _studymate_logger.addHandler(_handler)
_studymate_logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_prompt_templates(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="StudyMate AI – Lecture Notes to Smart Study Pack Generator",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.ALLOWED_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(system.router)
app.include_router(auth_routes.router)
app.include_router(documents.router)
app.include_router(study_packs.router)
app.include_router(learning.router)
app.include_router(prompt_lab.router)
app.include_router(exports.router)


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/system/health",
    }
