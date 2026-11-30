"""Shared pytest fixtures for backend foundation tests."""

from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide deterministic test settings without touching external services."""
    return Settings(
        app_env="test",
        debug=False,
        log_level="INFO",
        log_json=True,
        database_url="sqlite+pysqlite:///:memory:",
        redis_url="redis://localhost:6379/15",
        cors_origins=["http://localhost:5173"],
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Create FastAPI test application instance."""
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    """Provide FastAPI TestClient with lifespan initialized."""
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
