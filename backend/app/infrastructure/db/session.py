"""Database engine, session management, and readiness probe."""

import time
from collections.abc import Generator
from dataclasses import dataclass

import structlog
from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import Settings

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class DependencyStatus:
    """Safe health-check status for an infrastructure dependency."""

    status: str
    latency_ms: float | None = None
    detail: str | None = None


class DatabaseManager:
    """Manages SQLAlchemy engine lifecycle and session factories."""

    def __init__(self, settings: Settings) -> None:
        engine_kwargs: dict[str, object] = {
            "pool_pre_ping": True,
            "echo": settings.db_echo,
        }
        if settings.database_url.startswith("sqlite"):
            engine_kwargs["connect_args"] = {"check_same_thread": False}
        else:
            engine_kwargs["pool_size"] = settings.db_pool_size
            engine_kwargs["max_overflow"] = settings.db_max_overflow
            if settings.database_url.startswith("postgresql"):
                engine_kwargs["connect_args"] = {
                    "connect_timeout": max(1, int(settings.health_check_timeout_seconds))
                }

        self.engine: Engine = create_engine(settings.database_url, **engine_kwargs)
        self._session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def session(self) -> Session:
        """Create a new database session."""
        return self._session_factory()

    def check_health(self) -> DependencyStatus:
        """Verify PostgreSQL connectivity using a lightweight query."""
        start = time.perf_counter()
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return DependencyStatus(status="ok", latency_ms=latency_ms)
        except SQLAlchemyError as exc:
            logger.warning("health.database_unavailable", error_type=type(exc).__name__)
            return DependencyStatus(status="unavailable", detail="Database connection failed")

    def dispose(self) -> None:
        """Dispose connection pool resources cleanly on shutdown."""
        self.engine.dispose()


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the application-scoped DatabaseManager."""
    manager: DatabaseManager = request.app.state.db_manager
    return manager


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a request-scoped SQLAlchemy session with safe rollback/close."""
    manager = get_db_manager(request)
    session = manager.session()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
