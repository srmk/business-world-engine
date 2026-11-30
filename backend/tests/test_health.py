"""Tests for API v1 health, readiness, correlation IDs, CORS, and error envelopes."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.exceptions import NotFoundError
from backend.app.infrastructure.db.session import DependencyStatus, get_db_manager
from backend.app.infrastructure.redis.client import get_redis_manager


class StubHealthyManager:
    """Healthy dependency stub."""

    def check_health(self) -> DependencyStatus:
        return DependencyStatus(status="ok", latency_ms=1.2)


class StubUnavailableManager:
    """Unavailable dependency stub."""

    def check_health(self) -> DependencyStatus:
        return DependencyStatus(status="unavailable", detail="Connection refused")


def test_liveness_health_returns_ok_and_correlation_id(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Correlation-ID": "req-phase1-123"})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "req-phase1-123"
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert "timestamp" in body


def test_readiness_returns_200_when_dependencies_are_healthy(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_db_manager] = lambda: StubHealthyManager()
    app.dependency_overrides[get_redis_manager] = lambda: StubHealthyManager()

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert "X-Correlation-ID" in response.headers
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "ok"


def test_readiness_returns_503_when_dependency_is_unavailable(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_db_manager] = lambda: StubHealthyManager()
    app.dependency_overrides[get_redis_manager] = lambda: StubUnavailableManager()

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "unavailable"


def test_404_returns_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["correlation_id"] == response.headers["X-Correlation-ID"]


def test_app_error_and_unhandled_exception_envelopes(app: FastAPI, client: TestClient) -> None:
    @app.get("/api/v1/_test-app-error")
    def raise_app_error() -> None:
        raise NotFoundError(message="Simulated item missing")

    @app.get("/api/v1/_test-crash")
    def raise_crash() -> None:
        raise RuntimeError("secret_password=topsecret")

    err_res = client.get("/api/v1/_test-app-error")
    assert err_res.status_code == 404
    assert err_res.json()["error"]["code"] == "NOT_FOUND"
    assert err_res.json()["error"]["message"] == "Simulated item missing"

    crash_res = client.get("/api/v1/_test-crash")
    assert crash_res.status_code == 500
    assert crash_res.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "topsecret" not in crash_res.text


def test_cors_allows_configured_origin_and_blocks_unknown(client: TestClient) -> None:
    allowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in blocked.headers


def test_alembic_baseline_migration_runs_cleanly(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
