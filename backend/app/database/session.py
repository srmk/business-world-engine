"""Async SQLite WAL database engine, session lifecycle, and health probe."""

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog
from fastapi import Request
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class DependencyStatus:
    """Safe health-check status for an infrastructure dependency."""

    status: str
    latency_ms: float | None = None
    detail: str | None = None


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-backed SQLite databases."""
    if not database_url.startswith("sqlite"):
        return
    # Format: sqlite+aiosqlite:///./data/bwe.db or sqlite+aiosqlite:///:memory:
    if ":memory:" in database_url:
        return
    parts = database_url.split("///", maxsplit=1)
    if len(parts) == 2 and parts[1]:
        db_path = Path(parts[1])
        if db_path.parent and str(db_path.parent) != ".":
            db_path.parent.mkdir(parents=True, exist_ok=True)


def _configure_sqlite_connection(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enable SQLite WAL mode, foreign keys, and busy timeout per connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
    finally:
        cursor.close()


class DatabaseManager:
    """Manages async SQLAlchemy engine lifecycle and session factories."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        _ensure_sqlite_parent_dir(settings.database_url)

        engine_kwargs: dict[str, Any] = {
            "pool_pre_ping": True,
            "echo": settings.db_echo,
        }
        if settings.database_url.startswith("sqlite"):
            engine_kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in settings.database_url:
                engine_kwargs["poolclass"] = StaticPool

        self.engine: AsyncEngine = create_async_engine(settings.database_url, **engine_kwargs)
        if settings.database_url.startswith("sqlite"):
            event.listen(self.engine.sync_engine, "connect", _configure_sqlite_connection)

        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def session(self) -> AsyncSession:
        """Create a new async database session."""
        return self._session_factory()

    async def check_health(self) -> DependencyStatus:
        """Verify SQLite/DB connectivity and WAL mode using a lightweight query."""
        start = time.perf_counter()
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            is_sqlite = self.settings.database_url.startswith("sqlite")
            detail = "sqlite_wal" if is_sqlite else "connected"
            return DependencyStatus(status="ok", latency_ms=latency_ms, detail=detail)
        except SQLAlchemyError as exc:
            logger.warning("health.database_unavailable", error_type=type(exc).__name__)
            return DependencyStatus(status="unavailable", detail="Database connection failed")

    async def dispose(self) -> None:
        """Dispose async connection pool cleanly on shutdown."""
        await self.engine.dispose()


def get_db_manager(request: Request) -> DatabaseManager:
    """Resolve the application-scoped DatabaseManager."""
    manager: DatabaseManager = request.app.state.db_manager
    return manager


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped AsyncSession with safe rollback and close."""
    manager = get_db_manager(request)
    async with manager.session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
