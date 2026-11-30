"""Tests for settings validation and structured log secret redaction."""

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.logging import REDACTED, redact_sensitive_processor


def test_production_settings_reject_wildcard_cors_and_debug() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", debug=True, cors_origins=["https://app.example.com"])

    with pytest.raises(ValidationError):
        Settings(app_env="production", debug=False, cors_origins=["*"])


def test_log_redaction_scrubs_secrets_and_url_credentials() -> None:
    event = {
        "event": "test.log",
        "password": "my-secret-password",
        "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "nested": {
            "api_key": "sk-ant-123456",
            "safe_field": "visible",
        },
        "database_url": "postgresql+psycopg://bwe_app:supersecret@db:5432/bwe_dev",
        "header_line": "Authorization: Bearer abcdef123456",
    }

    cleaned = redact_sensitive_processor(None, "info", event)

    assert cleaned["password"] == REDACTED
    assert cleaned["authorization"] == REDACTED
    assert cleaned["nested"]["api_key"] == REDACTED
    assert cleaned["nested"]["safe_field"] == "visible"
    assert "supersecret" not in cleaned["database_url"]
    assert REDACTED in cleaned["database_url"]
    assert "abcdef123456" not in cleaned["header_line"]
