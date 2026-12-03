from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import json
import logging
import random
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel, ValidationError
from app.config import settings

logger = logging.getLogger("studymate.ai_provider")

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


def _sanitize_error_message(msg: str) -> str:
    """Redact any accidental API key query parameters from exception strings before logging or returning."""
    cleaned = re.sub(r"(key|api_key)=([^&\s'\"\\]+)", r"\1=[REDACTED]", msg or "", flags=re.IGNORECASE)
    return cleaned.strip()


def _compute_backoff_delay(attempt: int, base_seconds: float, max_seconds: float) -> float:
    """Bounded exponential backoff with equal jitter to prevent thundering-herd retries."""
    exp = min(max_seconds, base_seconds * (2 ** max(0, attempt - 1)))
    return round(exp * 0.5 + random.uniform(0.0, exp * 0.5), 2)


def _classify_transient_error(msg: str) -> Tuple[str, bool]:
    """
    Classify provider exception message into (error_code, is_retryable_or_fallback_eligible).
    Returns is_retryable=False for non-recoverable auth/model-not-found errors.
    """
    upper = (msg or "").upper()
    lower = (msg or "").lower()

    if "API_KEY_INVALID" in upper or "401" in upper or "403" in upper or "PERMISSION_DENIED" in upper:
        return "invalid_api_key", False
    if "404" in upper or "NOT_FOUND" in upper:
        return "model_not_found", False
    if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
        return "rate_limit", True
    if "503" in upper or "UNAVAILABLE" in upper or "HIGH DEMAND" in upper:
        return "service_unavailable", True
    if any(tok in upper for tok in ("500", "502", "504", "INTERNAL", "BAD_GATEWAY", "DEADLINE_EXCEEDED")):
        return "server_error", True
    if any(tok in lower for tok in ("timeout", "timed out", "connection reset", "connection aborted", "remote end closed")):
        return "timeout", True
    return "api_failure", True


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse JSON safely from LLM text, stripping optional markdown fences."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Model returned an empty response.")

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(cleaned[start : end + 1])
        else:
            raise

    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object from AI model.")
    return parsed


def _parse_json_for_schema(raw_text: str, response_schema: Optional[Type[T]]) -> Dict[str, Any]:
    """Parse JSON object, wrapping a bare JSON array when the target schema has a single list field."""
    try:
        return extract_json_object(raw_text)
    except ValueError:
        if response_schema is not None and len(response_schema.model_fields) == 1:
            cleaned = (raw_text or "").strip()
            fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, flags=re.IGNORECASE)
            if fence_match:
                cleaned = fence_match.group(1).strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                field_name = next(iter(response_schema.model_fields.keys()))
                return {field_name: parsed}
        raise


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
    """Google Gemini implementation with bounded jittered backoff, pacing, and verified fallback models."""

    _pacing_lock = threading.Lock()
    _last_request_ts = 0.0

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        fallback_models: Optional[List[str]] = None,
        timeout_seconds: Optional[int] = None,
        max_retries: Optional[int] = None,
        backoff_base_seconds: Optional[float] = None,
        backoff_max_seconds: Optional[float] = None,
        min_request_interval_seconds: float = 0.35,
    ):
        self.api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self.model_name = (model_name or settings.GEMINI_MODEL).strip()
        if fallback_models is not None:
            self.fallback_models = [m.strip() for m in fallback_models if m.strip() and m.strip() != self.model_name]
        else:
            self.fallback_models = [m for m in settings.fallback_models if m != self.model_name]
        self.timeout_seconds = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        self.max_retries = max_retries if max_retries is not None else settings.AI_MAX_RETRIES
        self.backoff_base_seconds = backoff_base_seconds or settings.AI_BACKOFF_BASE_SECONDS
        self.backoff_max_seconds = backoff_max_seconds or settings.AI_BACKOFF_MAX_SECONDS
        self.min_request_interval_seconds = max(0.0, min_request_interval_seconds)

    @property
    def provider_name(self) -> str:
        return "google-gemini"

    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key.lower() not in {"your_api_key_here", "placeholder"}

    def _pace_request(self) -> None:
        if self.min_request_interval_seconds <= 0:
            return
        with self._pacing_lock:
            now = time.monotonic()
            elapsed = now - GeminiAIProvider._last_request_ts
            if elapsed < self.min_request_interval_seconds:
                time.sleep(self.min_request_interval_seconds - elapsed)
            GeminiAIProvider._last_request_ts = time.monotonic()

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
            raise AIProviderError(
                f"Failed to initialize Gemini client: {_sanitize_error_message(str(exc))}",
                code="client_init_error",
            ) from exc

    def _probe_single_model(self, client, model_id: str) -> Tuple[bool, Optional[str]]:
        from google.genai import types

        try:
            self._pace_request()
            client.models.generate_content(
                model=model_id,
                contents='Return JSON: {"ok": true}',
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            return True, None
        except Exception as exc:
            return False, _sanitize_error_message(str(exc))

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
            client = self._get_client()
        except AIProviderError as exc:
            return {
                "configured": True,
                "available": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": exc.message,
            }

        ok, err_msg = self._probe_single_model(client, self.model_name)
        if ok:
            return {
                "configured": True,
                "available": True,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": f"Gemini model '{self.model_name}' verified and ready for generation.",
            }

        code, retryable = _classify_transient_error(err_msg or "")
        if code == "invalid_api_key":
            return {
                "configured": True,
                "available": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": f"Gemini API key was rejected (401/403). Verify GEMINI_API_KEY in .env. ({(err_msg or '')[:160]})",
            }
        if code == "model_not_found":
            return {
                "configured": True,
                "available": False,
                "provider": self.provider_name,
                "model": self.model_name,
                "message": (
                    f"Model '{self.model_name}' is unavailable or deprecated (404 NOT_FOUND). "
                    f"Set GEMINI_MODEL=gemini-3.5-flash-lite in .env. ({(err_msg or '')[:160]})"
                ),
            }

        # Check fallback models when primary is temporarily overloaded (503/429/5xx)
        if retryable:
            for fb in self.fallback_models:
                fb_ok, _ = self._probe_single_model(client, fb)
                if fb_ok:
                    return {
                        "configured": True,
                        "available": True,
                        "provider": self.provider_name,
                        "model": self.model_name,
                        "message": (
                            f"Primary model '{self.model_name}' reported temporary load ({code}), "
                            f"but fallback model '{fb}' is verified and ready."
                        ),
                    }

        return {
            "configured": True,
            "available": False,
            "provider": self.provider_name,
            "model": self.model_name,
            "message": f"Model '{self.model_name}' check failed ({code}): {(err_msg or '')[:180]}",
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
        candidate_models = [self.model_name] + list(self.fallback_models)
        start_total = time.perf_counter()
        total_attempts_made = 0
        last_code = "api_failure"
        last_error_msg = "Unknown Gemini error."

        for model_idx, active_model in enumerate(candidate_models):
            prompt_to_send = user_prompt
            per_model_attempts = self.max_retries + 1

            for attempt in range(1, per_model_attempts + 1):
                total_attempts_made += 1
                try:
                    self._pace_request()
                    config = types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                        response_mime_type="application/json",
                    )
                    response = client.models.generate_content(
                        model=active_model,
                        contents=prompt_to_send,
                        config=config,
                    )
                    raw_text = response.text or ""
                    parsed = _parse_json_for_schema(raw_text, response_schema)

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
                    if model_idx > 0:
                        logger.info(
                            "Gemini request succeeded using fallback model=%s (attempts=%d, latency_ms=%.1f)",
                            active_model,
                            total_attempts_made,
                            latency_ms,
                        )
                    return AIResponse(
                        data=parsed,
                        raw_text=raw_text,
                        model_used=active_model,
                        latency_ms=latency_ms,
                        token_usage=usage,
                        attempts=total_attempts_made,
                    )
                except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                    err_clean = _sanitize_error_message(str(exc))
                    last_code = "invalid_json_response"
                    last_error_msg = err_clean
                    logger.warning(
                        "JSON/schema validation failed on model=%s attempt=%d/%d: %s",
                        active_model,
                        attempt,
                        per_model_attempts,
                        err_clean[:200],
                    )
                    if attempt < per_model_attempts:
                        prompt_to_send = (
                            f"{user_prompt}\n\n"
                            f"[RETRY NOTICE] Your previous output failed JSON/schema validation ({err_clean[:220]}). "
                            f"Return ONLY a single valid JSON object matching the exact requested keys and types."
                        )
                        continue
                    raise AIProviderError(
                        f"AI returned invalid structured JSON after {total_attempts_made} attempts: {err_clean}",
                        code="invalid_json_response",
                    ) from exc
                except Exception as exc:
                    err_clean = _sanitize_error_message(str(exc))
                    code, retryable = _classify_transient_error(err_clean)
                    last_code = code
                    last_error_msg = err_clean

                    if code == "invalid_api_key":
                        logger.error("Gemini authentication failed (401/403) on model=%s", active_model)
                        raise AIProviderError(
                            "Invalid Gemini API key. Check GEMINI_API_KEY in StudyMateAI/.env.",
                            code="invalid_api_key",
                        ) from exc

                    if code == "model_not_found":
                        logger.error("Gemini model not found (404) on model=%s: %s", active_model, err_clean[:180])
                        if model_idx == 0:
                            raise AIProviderError(
                                f"Configured Gemini model '{active_model}' is unavailable (404 NOT_FOUND). "
                                f"Update GEMINI_MODEL to 'gemini-3.5-flash-lite' in StudyMateAI/.env. Details: {err_clean[:240]}",
                                code="model_not_found",
                            ) from exc
                        # Fallback model returned 404 -> skip to next fallback
                        break

                    logger.warning(
                        "Transient Gemini error (%s) on model=%s attempt=%d/%d: %s",
                        code,
                        active_model,
                        attempt,
                        per_model_attempts,
                        err_clean[:200],
                    )
                    if retryable and attempt < per_model_attempts:
                        delay = _compute_backoff_delay(
                            attempt,
                            self.backoff_base_seconds,
                            self.backoff_max_seconds,
                        )
                        logger.info("Backing off %.2fs before retry on model=%s", delay, active_model)
                        time.sleep(delay)
                        continue
                    break

            if model_idx + 1 < len(candidate_models):
                logger.warning(
                    "Model=%s exhausted retries (%s); failing over to fallback model=%s",
                    active_model,
                    last_code,
                    candidate_models[model_idx + 1],
                )

        if last_code == "invalid_json_response":
            raise AIProviderError(
                f"AI returned invalid structured JSON after {total_attempts_made} attempts: {last_error_msg}",
                code="invalid_json_response",
            )
        if last_code == "service_unavailable":
            raise AIProviderError(
                f"Gemini models ({', '.join(candidate_models)}) are temporarily experiencing high demand (503 UNAVAILABLE). "
                f"Please try again shortly.",
                code="service_unavailable",
            )
        if last_code == "rate_limit":
            raise AIProviderError(
                f"Gemini API rate limit or quota exceeded across models ({', '.join(candidate_models)}). Please wait briefly before retrying.",
                code="rate_limit",
            )
        if last_code == "timeout":
            raise AIProviderError(
                f"Gemini API request timed out after {self.timeout_seconds}s across models ({', '.join(candidate_models)}).",
                code="timeout",
            )
        raise AIProviderError(
            f"Gemini API call failed ({last_code}): {last_error_msg[:260]}",
            code=last_code,
        )


def get_ai_provider() -> AIProvider:
    return GeminiAIProvider()
