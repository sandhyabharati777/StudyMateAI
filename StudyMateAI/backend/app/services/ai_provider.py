from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import json
import re
import time
from typing import Any, Dict, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError
from app.config import settings

T = TypeVar("T", bound=BaseModel)


class AIProviderError(Exception):
    """Raised on configuration, network, quota, timeout, or invalid response errors."""

    def __init__(self, message: str, code: str = "ai_error"):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class AIResponse:
    data: Dict[str, Any]
    raw_text: str
    model_used: str
    latency_ms: float
    token_usage: Dict[str, int] = field(default_factory=dict)
    attempts: int = 1


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse JSON safely from LLM text, stripping optional markdown fences."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Model returned an empty response.")

    # Remove ```json ... ``` fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Try locating outermost JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(cleaned[start : end + 1])
        else:
            raise

    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object from AI model.")
    return parsed


class AIProvider(ABC):
    """Abstract base class for LLM providers so additional providers can be added cleanly."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        ...

    @abstractmethod
    def check_model_availability(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    def generate_structured_json(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        response_schema: Optional[Type[T]] = None,
        temperature: float = 0.25,
    ) -> AIResponse:
        ...


class GeminiAIProvider(AIProvider):
    """Google Gemini implementation using the official google-genai SDK."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
        max_retries: Optional[int] = None,
    ):
        self.api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self.model_name = (model_name or settings.GEMINI_MODEL).strip()
        self.timeout_seconds = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        self.max_retries = max_retries if max_retries is not None else settings.AI_MAX_RETRIES

    @property
    def provider_name(self) -> str:
        return "google-gemini"

    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key.lower() not in {"your_api_key_here", "placeholder"}

    def _get_client(self):
        if not self.is_configured():
            raise AIProviderError(
                "GEMINI_API_KEY is not configured. Add it to StudyMateAI/.env to enable live AI generation.",
                code="missing_api_key",
            )
        try:
            from google import genai
            from google.genai import types

            return genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=self.timeout_seconds * 1000),
            )
        except Exception as exc:
            raise AIProviderError(f"Failed to initialize Gemini client: {exc}", code="client_init_error") from exc

    def check_model_availability(self) -> Dict[str, Any]:
        if not self.is_configured():
            return {
                "configured": False,
                "available": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": "GEMINI_API_KEY is not set. Running in Demo-capable mode.",
            }
        try:
            from google.genai import types

            client = self._get_client()
            client.models.generate_content(
                model=self.model_name,
                contents='Return JSON: {"ok": true}',
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            return {
                "configured": True,
                "available": True,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": f"Gemini model '{self.model_name}' verified and ready for generation.",
            }
        except Exception as exc:
            msg = str(exc)
            code_hint = "Invalid API key or model unavailable"
            if "API_KEY_INVALID" in msg or "401" in msg or "403" in msg:
                code_hint = "Gemini API key was rejected (401/403). Verify GEMINI_API_KEY in .env."
            elif "404" in msg or "NOT_FOUND" in msg:
                code_hint = (
                    f"Model '{self.model_name}' is unavailable or deprecated (404 NOT_FOUND). "
                    "Set GEMINI_MODEL=gemini-3.5-flash-lite in .env."
                )
            elif "503" in msg or "UNAVAILABLE" in msg:
                code_hint = f"Model '{self.model_name}' is temporarily experiencing high demand (503). Retry shortly."
            return {
                "configured": True,
                "available": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": f"{code_hint} ({msg[:180]})",
            }

    def generate_structured_json(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        response_schema: Optional[Type[T]] = None,
        temperature: float = 0.25,
    ) -> AIResponse:
        from google.genai import types

        client = self._get_client()
        last_error: Optional[Exception] = None
        prompt_to_send = user_prompt

        start_total = time.perf_counter()
        total_attempts = self.max_retries + 1

        for attempt in range(1, total_attempts + 1):
            try:
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    response_mime_type="application/json",
                )
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt_to_send,
                    config=config,
                )
                raw_text = response.text or ""
                parsed = extract_json_object(raw_text)

                if response_schema is not None:
                    validated = response_schema.model_validate(parsed)
                    parsed = validated.model_dump()

                usage = {}
                usage_meta = getattr(response, "usage_metadata", None)
                if usage_meta is not None:
                    usage = {
                        "prompt_tokens": int(getattr(usage_meta, "prompt_token_count", 0) or 0),
                        "completion_tokens": int(getattr(usage_meta, "candidates_token_count", 0) or 0),
                        "total_tokens": int(getattr(usage_meta, "total_token_count", 0) or 0),
                    }

                latency_ms = round((time.perf_counter() - start_total) * 1000, 2)
                return AIResponse(
                    data=parsed,
                    raw_text=raw_text,
                    model_used=self.model_name,
                    latency_ms=latency_ms,
                    token_usage=usage,
                    attempts=attempt,
                )
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = exc
                if attempt < total_attempts:
                    prompt_to_send = (
                        f"{user_prompt}\n\n"
                        f"[RETRY NOTICE] Your previous output failed JSON/schema validation ({str(exc)[:220]}). "
                        f"Return ONLY a single valid JSON object matching the exact requested keys and types."
                    )
                    continue
                raise AIProviderError(
                    f"AI returned invalid structured JSON after {total_attempts} attempts: {exc}",
                    code="invalid_json_response",
                ) from exc
            except Exception as exc:
                last_error = exc
                msg = str(exc)
                if "API_KEY_INVALID" in msg or "401" in msg or "403" in msg:
                    raise AIProviderError(
                        "Invalid Gemini API key. Check GEMINI_API_KEY in StudyMateAI/.env.",
                        code="invalid_api_key",
                    ) from exc
                if "404" in msg or "NOT_FOUND" in msg:
                    raise AIProviderError(
                        f"Configured Gemini model '{self.model_name}' is unavailable (404 NOT_FOUND). "
                        f"Update GEMINI_MODEL to 'gemini-3.5-flash-lite' in StudyMateAI/.env. Details: {msg[:240]}",
                        code="model_not_found",
                    ) from exc
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if attempt < total_attempts:
                        time.sleep(1.5 * attempt)
                        continue
                    raise AIProviderError(
                        "Gemini API rate limit or quota exceeded. Please wait briefly before retrying.",
                        code="rate_limit",
                    ) from exc
                if "503" in msg or "UNAVAILABLE" in msg:
                    if attempt < total_attempts:
                        time.sleep(1.5 * attempt)
                        continue
                    raise AIProviderError(
                        f"Gemini model '{self.model_name}' is temporarily overloaded (503 UNAVAILABLE). Please retry shortly.",
                        code="service_unavailable",
                    ) from exc
                if "timeout" in msg.lower() or "timed out" in msg.lower():
                    if attempt < total_attempts:
                        continue
                    raise AIProviderError(
                        f"Gemini API request timed out after {self.timeout_seconds}s.",
                        code="timeout",
                    ) from exc
                if attempt < total_attempts:
                    time.sleep(0.8 * attempt)
                    continue
                raise AIProviderError(f"Gemini API call failed: {msg}", code="api_failure") from exc

        raise AIProviderError(f"AI generation failed: {last_error}", code="api_failure")


def get_ai_provider() -> AIProvider:
    return GeminiAIProvider()
