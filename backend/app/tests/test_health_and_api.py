"""Tests for API v1 health, readiness, system status, envelopes, and OpenAPI docs."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.app.core.config import Settings
from backend.app.core.exceptions import NotFoundError
from backend.app.database.session import DependencyStatus, get_db_manager
from backend.app.main import create_app


class StubHealthyDBManager:
    """Healthy async database stub."""

    async def check_health(self) -> DependencyStatus:
        return DependencyStatus(status="ok", latency_ms=0.8, detail="sqlite_wal")


class StubUnavailableDBManager:
    """Unavailable async database stub."""

    async def check_health(self) -> DependencyStatus:
        return DependencyStatus(status="unavailable", detail="Database connection failed")


def test_liveness_health_returns_consistent_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Correlation-ID": "req-bwe-001"})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "req-bwe-001"
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["environment"] == "test"
    assert body["meta"]["correlation_id"] == "req-bwe-001"


def test_readiness_returns_200_with_sqlite_and_fallback_gemini(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_db_manager] = lambda: StubHealthyDBManager()

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ready"
    assert body["data"]["checks"]["database"]["status"] == "ok"
    assert body["data"]["checks"]["gemini"]["status"] == "degraded"
    assert body["data"]["gemini"]["configured"] is False
    assert body["data"]["gemini"]["active_mode"] == "deterministic_fallback"


def test_readiness_returns_503_when_database_unavailable(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_db_manager] = lambda: StubUnavailableDBManager()

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "not_ready"
    assert body["data"]["checks"]["database"]["status"] == "unavailable"


def test_system_status_never_exposes_gemini_api_key() -> None:
    secret_value = "AIzaSyFakeSecretDoNotExpose1234567890"
    cfg = Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        gemini_api_key=SecretStr(secret_value),
        gemini_mode="auto",
    )
    app_instance = create_app(cfg)
    with TestClient(app_instance) as test_client:
        response = test_client.get("/api/v1/system/status")

    assert response.status_code == 200
    assert secret_value not in response.text
    body = response.json()
    assert body["success"] is True
    assert body["data"]["gemini"]["configured"] is True
    assert body["data"]["gemini"]["active_mode"] == "live"
    assert len(body["data"]["domains"]) >= 14


def test_error_envelopes_and_exception_handling(app: FastAPI, client: TestClient) -> None:
    missing_res = client.get("/api/v1/does-not-exist")
    assert missing_res.status_code == 404
    missing_body = missing_res.json()
    assert missing_body["success"] is False
    assert missing_body["error"]["code"] == "NOT_FOUND"
    assert missing_body["error"]["correlation_id"] == missing_res.headers["X-Correlation-ID"]

    @app.get("/api/v1/_test-app-error")
    def raise_app_error() -> None:
        raise NotFoundError(message="Simulated item missing")

    @app.get("/api/v1/_test-crash")
    def raise_crash() -> None:
        raise RuntimeError("gemini_api_key=AIzaSyTopSecret123456789012345")

    err_res = client.get("/api/v1/_test-app-error")
    assert err_res.status_code == 404
    assert err_res.json()["success"] is False
    assert err_res.json()["error"]["code"] == "NOT_FOUND"

    crash_res = client.get("/api/v1/_test-crash")
    assert crash_res.status_code == 500
    assert crash_res.json()["success"] is False
    assert crash_res.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "AIzaSyTopSecret" not in crash_res.text


def test_openapi_docs_and_cors_headers(client: TestClient) -> None:
    openapi_res = client.get("/api/v1/openapi.json")
    assert openapi_res.status_code == 200
    assert openapi_res.json()["info"]["title"] == "Business World Engine"

    docs_res = client.get("/api/v1/docs")
    assert docs_res.status_code == 200

    allowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
