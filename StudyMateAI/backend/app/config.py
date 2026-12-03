from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "StudyMate AI"
    APP_VERSION: str = "1.0.0"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FALLBACK_MODELS: str = "gemini-flash-lite-latest,gemini-3-flash-preview"

    SECRET_KEY: str = "studymate-local-dev-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    ALGORITHM: str = "HS256"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'studymate.db').as_posix()}"
    MAX_UPLOAD_MB: int = 20
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    ALLOWED_ORIGIN_REGEX: str = r"https://.*\.vercel\.app"
    AI_REQUEST_TIMEOUT_SECONDS: int = 60
    AI_MAX_RETRIES: int = 3
    AI_BACKOFF_BASE_SECONDS: float = 1.5
    AI_BACKOFF_MAX_SECONDS: float = 16.0
    AI_MAX_CONCURRENT_REQUESTS: int = 2

    UPLOAD_DIR: Path = BACKEND_DIR / "uploads"
    SAMPLE_DATA_DIR: Path = BACKEND_DIR / "sample_data"

    @property
    def fallback_models(self) -> List[str]:
        primary = (self.GEMINI_MODEL or "").strip()
        seen = {primary} if primary else set()
        models: List[str] = []
        for m in (self.GEMINI_FALLBACK_MODELS or "").split(","):
            clean = m.strip()
            if clean and clean not in seen:
                seen.add(clean)
                models.append(clean)
        return models

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def has_api_key(self) -> bool:
        key = (self.GEMINI_API_KEY or "").strip()
        return bool(key) and key.lower() not in {"your_api_key_here", "placeholder"}


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
