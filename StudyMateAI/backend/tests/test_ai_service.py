from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest

from app.models.schemas import KeyTermItem
from pydantic import BaseModel
from typing import List
from app.services.ai_provider import AIProviderError, GeminiAIProvider


class _KeyTermsSchema(BaseModel):
    key_terms: List[KeyTermItem]


def test_missing_api_key_reports_unconfigured():
    provider = GeminiAIProvider(api_key="", model_name="gemini-3.5-flash-lite")
    assert not provider.is_configured()
    status = provider.check_model_availability()
    assert status["configured"] is False
    assert status["available"] is False


def test_gemini_provider_with_mocked_response_and_retry():
    provider = GeminiAIProvider(api_key="fake-test-key", model_name="gemini-3.5-flash-lite", max_retries=1)

    bad_resp = SimpleNamespace(text="NOT VALID JSON", usage_metadata=None)
    good_resp = SimpleNamespace(
        text='```json\n{"key_terms": [{"term": "ATP", "definition": "Cellular energy currency", "context": "Ch 1"}]}\n```',
        usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=45, total_token_count=165),
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [bad_resp, good_resp]

    with patch.object(provider, "_get_client", return_value=mock_client):
        res = provider.generate_structured_json(
            system_instruction="Sys",
            user_prompt="User",
            response_schema=_KeyTermsSchema,
        )

    assert res.attempts == 2
    assert res.data["key_terms"][0]["term"] == "ATP"
    assert res.token_usage["total_tokens"] == 165


def test_gemini_provider_raises_after_exhausting_retries():
    provider = GeminiAIProvider(api_key="fake-test-key", model_name="gemini-3.5-flash-lite", max_retries=1)
    bad_resp = SimpleNamespace(text="{broken json", usage_metadata=None)
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [bad_resp, bad_resp]

    with patch.object(provider, "_get_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc:
            provider.generate_structured_json(
                system_instruction="Sys",
                user_prompt="User",
                response_schema=_KeyTermsSchema,
            )
    assert exc.value.code == "invalid_json_response"


def test_gemini_provider_fails_fast_on_404_model_not_found():
    provider = GeminiAIProvider(api_key="fake-test-key", model_name="gemini-2.5-flash", max_retries=2)
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("404 NOT_FOUND: model no longer available")

    with patch.object(provider, "_get_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc:
            provider.generate_structured_json(
                system_instruction="Sys",
                user_prompt="User",
                response_schema=_KeyTermsSchema,
            )
    assert exc.value.code == "model_not_found"
    assert mock_client.models.generate_content.call_count == 1
    assert "gemini-3.5-flash-lite" in exc.value.message

    with patch.object(provider, "_get_client", return_value=mock_client):
        status = provider.check_model_availability()
    assert status["available"] is False
    assert "404 NOT_FOUND" in status["message"]


def test_gemini_provider_503_backoff_and_verified_fallback_model():
    provider = GeminiAIProvider(
        api_key="secret-xyz-123",
        model_name="gemini-3.5-flash-lite",
        fallback_models=["gemini-flash-lite-latest", "gemini-3-flash-preview"],
        max_retries=1,
        backoff_base_seconds=0.1,
        backoff_max_seconds=0.4,
        min_request_interval_seconds=0.0,
    )
    good_resp = SimpleNamespace(
        text='{"key_terms": [{"term": "ATP", "definition": "Cellular energy currency", "context": "Ch 1"}]}',
        usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=30, total_token_count=120),
    )

    mock_client = MagicMock()
    # Primary fails twice with 503 (initial + 1 retry), then fallback succeeds!
    mock_client.models.generate_content.side_effect = [
        Exception("503 UNAVAILABLE: high demand"),
        Exception("503 UNAVAILABLE: high demand"),
        good_resp,
    ]

    with patch.object(provider, "_get_client", return_value=mock_client), patch(
        "app.services.ai_provider.time.sleep"
    ) as mock_sleep:
        res = provider.generate_structured_json(
            system_instruction="Sys",
            user_prompt="User",
            response_schema=_KeyTermsSchema,
        )

    assert res.model_used == "gemini-flash-lite-latest"
    assert res.attempts == 3
    assert mock_sleep.call_count == 1
    # Verify backoff delay stayed bounded within [0.05, 0.4]
    sleep_val = mock_sleep.call_args[0][0]
    assert 0.05 <= sleep_val <= 0.4


def test_gemini_provider_redacts_key_and_handles_429_5xx_exhaustion():
    provider = GeminiAIProvider(
        api_key="secret-xyz-123",
        model_name="gemini-3.5-flash-lite",
        fallback_models=["gemini-flash-lite-latest"],
        max_retries=1,
        backoff_base_seconds=0.1,
        backoff_max_seconds=0.5,
        min_request_interval_seconds=0.0,
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        Exception("429 RESOURCE_EXHAUSTED https://api.test?key=secret-xyz-123"),
        Exception("500 INTERNAL server error"),
        Exception("503 UNAVAILABLE https://api.test?key=secret-xyz-123"),
        Exception("503 UNAVAILABLE"),
    ]

    with patch.object(provider, "_get_client", return_value=mock_client), patch(
        "app.services.ai_provider.time.sleep"
    ):
        with pytest.raises(AIProviderError) as exc:
            provider.generate_structured_json(
                system_instruction="Sys",
                user_prompt="User",
                response_schema=_KeyTermsSchema,
            )

    assert exc.value.code == "service_unavailable"
    assert "secret-xyz-123" not in exc.value.message
