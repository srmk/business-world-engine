"""Shared pytest fixtures for Business World Engine backend foundation tests."""

from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide deterministic SQLite in-memory test settings without touching external APIs."""
    return Settings(
        app_env="test",
        debug=False,
        log_level="INFO",
        log_json=True,
        database_url="sqlite+aiosqlite:///:memory:",
        gemini_api_key=None,
        gemini_mode="deterministic_fallback",
        cors_origins=["http://localhost:5173"],
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Create FastAPI test application instance."""
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    """Provide FastAPI TestClient with async lifespan initialized."""
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
