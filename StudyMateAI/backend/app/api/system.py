from fastapi import APIRouter
from app.config import settings
from app.services.ai_provider import get_ai_provider

router = APIRouter(prefix="/api/system", tags=["System"])


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "gemini_configured": settings.has_api_key,
        "model": settings.GEMINI_MODEL,
        "demo_mode_available": True,
    }


@router.get("/ai-status")
def ai_status(verify_live: bool = False):
    provider = get_ai_provider()
    if not verify_live:
        return {
            "configured": provider.is_configured(),
            "available": provider.is_configured(),
            "provider": provider.provider_name,
            "model": settings.GEMINI_MODEL,
            "message": (
                f"Gemini API key configured for '{settings.GEMINI_MODEL}'. Click 'Verify Connection' to test live reachability."
                if provider.is_configured()
                else "GEMINI_API_KEY is missing in StudyMateAI/.env. Demo Mode is available for UI and workflow testing."
            ),
        }
    return provider.check_model_availability()
