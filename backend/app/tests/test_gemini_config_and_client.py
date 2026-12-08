"""Tests for secure Gemini configuration and deterministic fallback client."""

import pytest
from pydantic import BaseModel, SecretStr

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.core.config import Settings
from backend.app.core.exceptions import AIServiceError


class SampleAgentPlan(BaseModel):
    """Minimal schema used to verify strict Pydantic parsing."""

    persona: str
    action: str


def test_gemini_config_masks_secret_in_repr_and_public_status() -> None:
    raw_key = "AIzaSyMockSecretKeyValue9876543210"
    settings = Settings(
        app_env="test",
        gemini_api_key=SecretStr(raw_key),
        gemini_model="gemini-2.5-flash",
        gemini_mode="auto",
    )
    cfg = GeminiConfig.from_settings(settings)

    assert cfg.is_configured is True
    assert cfg.resolve_active_mode() == "live"
    assert raw_key not in repr(cfg)
    assert raw_key not in cfg.public_status().model_dump_json()


def test_gemini_live_mode_without_key_raises_ai_service_error() -> None:
    settings = Settings(app_env="test", gemini_api_key=None, gemini_mode="live")
    cfg = GeminiConfig.from_settings(settings)

    with pytest.raises(AIServiceError) as exc_info:
        cfg.resolve_active_mode()
    assert exc_info.value.code == "GEMINI_NOT_CONFIGURED"
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_gemini_client_uses_deterministic_fallback_when_unconfigured() -> None:
    cfg = GeminiConfig.from_settings(
        Settings(app_env="test", gemini_api_key=None, gemini_mode="auto")
    )
    client = GeminiClient(cfg)

    parsed, meta = await client.generate_structured(
        system_prompt="Return a shopper action.",
        user_prompt="Inspect SKU-1",
        response_schema=SampleAgentPlan,
        fallback_payload={"persona": "coupon_stacker", "action": "apply_coupon"},
    )

    assert parsed.persona == "coupon_stacker"
    assert parsed.action == "apply_coupon"
    assert meta.provider == "deterministic_fallback"
