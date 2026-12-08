"""Tests for SQLite WAL database initialization, migrations, and AsyncEventBus."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from backend.app.core.config import Settings
from backend.app.database.init_db import init_database
from backend.app.database.session import DatabaseManager
from backend.app.events.bus import AsyncEventBus, StreamEvent


@pytest.mark.asyncio
async def test_sqlite_wal_database_manager_health_and_init(tmp_path: Path) -> None:
    db_file = tmp_path / "subdir" / "test_bwe.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    manager = DatabaseManager(settings)
    try:
        await init_database(manager)
        health = await manager.check_health()
        assert health.status == "ok"
        assert health.detail == "sqlite_wal"
        assert db_file.exists()
    finally:
        await manager.dispose()


def test_alembic_migrations_upgrade_and_downgrade_on_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_sqlite.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_async_event_bus_pub_sub_and_unsubscribe() -> None:
    bus = AsyncEventBus(max_queue_size=2)
    q = bus.subscribe("run-123")
    assert bus.subscriber_count("run-123") == 1

    delivered = await bus.publish(
        StreamEvent(topic="run-123", event_type="agent.step", payload={"step": 1})
    )
    assert delivered == 1
    ev = q.get_nowait()
    assert ev.event_type == "agent.step"
    assert ev.payload["step"] == 1

    bus.unsubscribe("run-123", q)
    assert bus.subscriber_count("run-123") == 0
