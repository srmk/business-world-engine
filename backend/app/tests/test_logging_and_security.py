"""Tests for secret redaction, security posture, rate limiting, and JWT/Argon2."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.logging import REDACTED, redact_sensitive_processor
from backend.app.core.middleware import CorrelationIdMiddleware
from backend.app.core.rate_limit import RateLimitMiddleware
from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_production_settings_reject_wildcard_cors_and_debug() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", debug=True, cors_origins=["https://app.example.com"])

    with pytest.raises(ValidationError):
        Settings(app_env="production", debug=False, cors_origins=["*"])


def test_log_redaction_scrubs_gemini_keys_tokens_and_url_credentials() -> None:
    event = {
        "event": "test.log",
        "password": "my-secret-password",
        "gemini_api_key": "AIzaSySecretKey123456789012345678",
        "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "nested": {"api_key": "secret-nested", "safe_field": "visible"},
        "inline_gemini": "Using key AIzaSyInlineGeminiKey1234567890123",
        "db_url": "postgresql+psycopg://app:supersecret@db:5432/bwe",
    }

    cleaned = redact_sensitive_processor(None, "info", event)

    assert cleaned["password"] == REDACTED
    assert cleaned["gemini_api_key"] == REDACTED
    assert cleaned["authorization"] == REDACTED
    assert cleaned["nested"]["api_key"] == REDACTED
    assert cleaned["nested"]["safe_field"] == "visible"
    assert "AIzaSyInlineGeminiKey" not in cleaned["inline_gemini"]
    assert "supersecret" not in cleaned["db_url"]


def test_password_hash_and_jwt_roundtrip() -> None:
    import uuid

    settings = Settings(app_env="test")
    hashed = hash_password("StrongTestPass2026!")
    assert verify_password("StrongTestPass2026!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False

    uid, sid, tid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    token, _ = create_access_token(settings, uid, sid, tid)
    claims = decode_access_token(settings, token)
    assert claims.user_id == uid
    assert claims.session_id == sid
    assert claims.tenant_id == tid


def test_rate_limiter_ignores_untrusted_forwarded_for() -> None:
    settings = Settings(
        app_env="test",
        rate_limit_enabled=True,
        rate_limit_write_requests=2,
        rate_limit_write_window_seconds=60,
        trusted_proxies=[],
    )
    app = FastAPI()

    @app.post("/api/v1/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(CorrelationIdMiddleware)

    with TestClient(app) as client:
        r1 = client.post("/api/v1/ping", headers={"X-Forwarded-For": "1.1.1.1"})
        r2 = client.post("/api/v1/ping", headers={"X-Forwarded-For": "2.2.2.2"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        blocked = client.post("/api/v1/ping", headers={"X-Forwarded-For": "3.3.3.3"})
        assert blocked.status_code == 429
        assert blocked.json()["success"] is False
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"
