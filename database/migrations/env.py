"""Alembic migration environment configured for Business World Engine."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from backend.app.core.config import get_settings
from backend.app.infrastructure.db.base import Base
from backend.app.modules.businesses import models as businesses_models  # noqa: F401
from backend.app.modules.campaigns import models as campaigns_models  # noqa: F401
from backend.app.modules.canonical_data import models as canonical_models  # noqa: F401
from backend.app.modules.channels import models as channels_models  # noqa: F401
from backend.app.modules.configurations import models as configurations_models  # noqa: F401
from backend.app.modules.identity import models as identity_models  # noqa: F401
from backend.app.modules.integrations import models as integrations_models  # noqa: F401
from backend.app.modules.locations import models as locations_models  # noqa: F401
from backend.app.modules.personas import models as personas_models  # noqa: F401
from backend.app.modules.readiness import models as readiness_models  # noqa: F401
from backend.app.modules.reports import models as reports_models  # noqa: F401
from backend.app.modules.scenarios import models as scenarios_models  # noqa: F401
from backend.app.modules.simulations import models as simulations_models  # noqa: F401
from backend.app.modules.tenants import models as tenants_models  # noqa: F401
from simulation.digital_twin import models as digital_twin_models  # noqa: F401
from simulation.invariants import models as invariants_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_database_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _resolve_database_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
