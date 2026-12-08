"""Database initialization and Alembic migration helpers."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from backend.app.core.config import Settings
from backend.app.database.session import DatabaseManager, _ensure_sqlite_parent_dir
from backend.app.models import Base


def run_alembic_upgrade(settings: Settings, revision: str = "head") -> None:
    """Run Alembic migrations synchronously against the configured database."""
    _ensure_sqlite_parent_dir(settings.sync_database_url)
    alembic_ini = Path("alembic.ini")
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", settings.sync_database_url)
    command.upgrade(cfg, revision)


async def init_database(db_manager: DatabaseManager) -> None:
    """Create all registered ORM schema tables idempotently."""
    async with db_manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
