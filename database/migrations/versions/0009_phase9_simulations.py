"""Phase 9 simulation configurations, runs, actor instances, events, and checkpoints.

Revision ID: 0009_phase9_simulations
Revises: 0008_phase8_invariants
Create Date: 2026-11-30 15:30:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_phase9_simulations"
down_revision: str | Sequence[str] | None = "0008_phase8_invariants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE9_TENANT_TABLES = (
    "simulation_configurations",
    "simulation_runs",
    "simulation_actor_instances",
    "simulation_events",
    "simulation_checkpoints",
)


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create Phase 9 simulation orchestration and monitoring tables."""
    op.create_table(
        "simulation_configurations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("campaign_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("channel_codes", _json_type(), nullable=False),
        sa.Column("location_codes", _json_type(), nullable=False),
        sa.Column("persona_ids", _json_type(), nullable=False),
        sa.Column("scenario_ids", _json_type(), nullable=False),
        sa.Column("journey_count", sa.Integer(), nullable=False),
        sa.Column("concurrency_level", sa.Integer(), nullable=False),
        sa.Column("max_total_steps", sa.Integer(), nullable=False),
        sa.Column("max_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_version_id"], ["campaign_versions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_configurations")),
    )
    op.create_index(
        op.f("ix_simulation_configurations_tenant_id"),
        "simulation_configurations",
        ["tenant_id"],
    )

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_configuration_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("campaign_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("audit_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("concurrency_level", sa.Integer(), nullable=False),
        sa.Column("total_journeys", sa.Integer(), nullable=False),
        sa.Column("active_journeys", sa.Integer(), nullable=False),
        sa.Column("completed_journeys", sa.Integer(), nullable=False),
        sa.Column("failed_journeys", sa.Integer(), nullable=False),
        sa.Column("transaction_count", sa.Integer(), nullable=False),
        sa.Column("succeeded_transactions", sa.Integer(), nullable=False),
        sa.Column("rejected_transactions", sa.Integer(), nullable=False),
        sa.Column("invariant_passed_count", sa.Integer(), nullable=False),
        sa.Column("invariant_failed_count", sa.Integer(), nullable=False),
        sa.Column("invariant_unverified_count", sa.Integer(), nullable=False),
        sa.Column("findings_by_severity", _json_type(), nullable=False),
        sa.Column("worker_id", sa.String(length=120), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audit_run_id"], ["dt_audit_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_version_id"], ["campaign_versions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["simulation_configuration_id"],
            ["simulation_configurations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_runs")),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_simulation_runs_tenant_idempotency"
        ),
    )
    op.create_index(op.f("ix_simulation_runs_tenant_id"), "simulation_runs", ["tenant_id"])
    op.create_index(
        op.f("ix_simulation_runs_simulation_configuration_id"),
        "simulation_runs",
        ["simulation_configuration_id"],
    )
    op.create_index(op.f("ix_simulation_runs_status"), "simulation_runs", ["status"])
    op.create_index(op.f("ix_simulation_runs_twin_id"), "simulation_runs", ["twin_id"])

    op.create_table(
        "simulation_actor_instances",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scenario_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("persona_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("journey_index", sa.Integer(), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("steps_completed", sa.Integer(), nullable=False),
        sa.Column("total_steps", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["persona_id"], ["customer_personas.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["scenario_id"], ["scenario_definitions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_actor_instances")),
    )
    op.create_index(
        op.f("ix_simulation_actor_instances_tenant_id"),
        "simulation_actor_instances",
        ["tenant_id"],
    )
    op.create_index(
        op.f("ix_simulation_actor_instances_simulation_run_id"),
        "simulation_actor_instances",
        ["simulation_run_id"],
    )
    op.create_index(
        op.f("ix_simulation_actor_instances_status"),
        "simulation_actor_instances",
        ["status"],
    )

    op.create_table(
        "simulation_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("payload", _json_type(), nullable=False),
        sa.Column("correlation_id", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_events")),
    )
    op.create_index(op.f("ix_simulation_events_tenant_id"), "simulation_events", ["tenant_id"])
    op.create_index(
        op.f("ix_simulation_events_simulation_run_id"),
        "simulation_events",
        ["simulation_run_id"],
    )
    op.create_index(
        op.f("ix_simulation_events_event_type"), "simulation_events", ["event_type"]
    )
    op.create_index(
        op.f("ix_simulation_events_created_at"), "simulation_events", ["created_at"]
    )

    op.create_table(
        "simulation_checkpoints",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("completed_journey_index", sa.Integer(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("checkpoint_payload", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_checkpoints")),
    )
    op.create_index(
        op.f("ix_simulation_checkpoints_tenant_id"), "simulation_checkpoints", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_simulation_checkpoints_simulation_run_id"),
        "simulation_checkpoints",
        ["simulation_run_id"],
    )

    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE9_TENANT_TABLES:
            op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_{table_name}
                ON {table_name}
                USING (
                    tenant_id = NULLIF(
                        current_setting('app.current_tenant_id', true), ''
                    )::uuid
                )
                WITH CHECK (
                    tenant_id = NULLIF(
                        current_setting('app.current_tenant_id', true), ''
                    )::uuid
                );
                """
            )


def downgrade() -> None:
    """Drop Phase 9 simulation orchestration tables."""
    if op.get_bind().dialect.name == "postgresql":
        for table_name in reversed(PHASE9_TENANT_TABLES):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
    for table_name in reversed(PHASE9_TENANT_TABLES):
        op.drop_table(table_name)
