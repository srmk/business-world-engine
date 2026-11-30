"""Production hardening tests: headers, prod OpenAPI, rate limits, streaming limits, rollback."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from integrations.file_import.safety import MAX_UPLOAD_BYTES


@pytest.fixture
def prod_like_client(tmp_path: Path) -> Generator[tuple[Any, TestClient], None, None]:
    db_file = tmp_path / "hardening.db"
    db_url = f"sqlite+pysqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        app_env="production",
        debug=False,
        log_level="INFO",
        log_json=True,
        database_url=db_url,
        redis_url="redis://localhost:6379/15",
        object_storage_dir=str(tmp_path / "storage"),
        cors_origins=["https://app.retail-sim.example"],
        jwt_secret_key="prod-grade-jwt-secret-key-at-least-32-chars-998877",
        rate_limit_enabled=True,
        rate_limit_auth_requests=4,
        rate_limit_auth_window_seconds=60,
    )
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield app, client


def test_security_headers_and_disabled_docs_in_production(
    prod_like_client: tuple[Any, TestClient],
) -> None:
    _, client = prod_like_client

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "max-age=31536000" in health.headers["strict-transport-security"]

    # Swagger/OpenAPI endpoints must not be exposed in production
    assert client.get("/api/v1/docs").status_code == 404
    assert client.get("/api/v1/openapi.json").status_code == 404


def test_auth_rate_limiting_returns_429_and_cache_no_store(
    prod_like_client: tuple[Any, TestClient],
) -> None:
    _, client = prod_like_client

    for i in range(4):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": f"user{i}@example.com", "password": "InvalidPassword123!"},
        )
        assert resp.status_code == 401
        assert resp.headers.get("cache-control") == "no-store"

    throttled = client.post(
        "/api/v1/auth/login",
        json={"email": "user5@example.com", "password": "InvalidPassword123!"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["retry-after"]) >= 1
    assert throttled.json()["error"]["code"] == "RATE_LIMITED"


def test_streaming_upload_rejects_oversized_payload(
    prod_like_client: tuple[Any, TestClient],
) -> None:
    _, client = prod_like_client
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "upload-sec@retail.example",
            "full_name": "Upload Owner",
            "password": "StrongPassword123!",
            "tenant_name": "Upload Security Co",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    conn = client.post(
        "/api/v1/integrations",
        headers=headers,
        json={
            "name": "Oversized CSV",
            "source_type": "csv_file",
            "canonical_domain": "products",
        },
    )
    assert conn.status_code == 201
    conn_id = conn.json()["id"]

    oversized_bytes = b"a" * (MAX_UPLOAD_BYTES + 1024)
    upload = client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={"file": ("too_big.csv", oversized_bytes, "text/csv")},
    )
    assert upload.status_code == 422
    assert upload.json()["error"]["code"] == "VALIDATION_ERROR"


def test_alembic_downgrade_and_reupgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "rollback_check.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0010_phase10_findings_readiness")
    command.upgrade(alembic_cfg, "head")
