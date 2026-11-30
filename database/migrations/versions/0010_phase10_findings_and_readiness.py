"""Phase 10 finding lifecycle extensions, finding_history, and readiness_assessments.

Revision ID: 0010_phase10_findings_readiness
Revises: 0009_phase9_simulations
Create Date: 2026-11-30 15:40:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_phase10_findings_readiness"
down_revision: str | Sequence[str] | None = "0009_phase9_simulations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE10_TENANT_TABLES = ("finding_history", "readiness_assessments")


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Extend simulation_findings and create finding_history & readiness_assessments."""
    with op.batch_alter_table("simulation_findings") as batch_op:
        batch_op.add_column(sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(sa.Column("campaign_version_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(sa.Column("fingerprint", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column(
                "novelty_label",
                sa.String(length=32),
                nullable=False,
                server_default="NEW_FOR_TENANT",
            )
        )
        batch_op.add_column(sa.Column("resolution_note", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("ai_explanation", _json_type(), nullable=True))
        batch_op.add_column(sa.Column("financial_exposure", _json_type(), nullable=True))
        batch_op.create_foreign_key(
            "fk_simulation_findings_sim_run",
            "simulation_runs",
            ["simulation_run_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_simulation_findings_camp_ver",
            "campaign_versions",
            ["campaign_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_simulation_findings_simulation_run_id", ["simulation_run_id"]
        )
        batch_op.create_index(
            "ix_simulation_findings_campaign_version_id", ["campaign_version_id"]
        )
        batch_op.create_index("ix_simulation_findings_fingerprint", ["fingerprint"])

    op.create_table(
        "finding_history",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("finding_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("audit_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("details", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["audit_run_id"], ["dt_audit_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["finding_id"], ["simulation_findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_history")),
    )
    op.create_index(op.f("ix_finding_history_tenant_id"), "finding_history", ["tenant_id"])
    op.create_index(op.f("ix_finding_history_finding_id"), "finding_history", ["finding_id"])
    op.create_index(op.f("ix_finding_history_created_at"), "finding_history", ["created_at"])

    op.create_table(
        "readiness_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("campaign_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("policy_version", sa.String(length=64), nullable=False),
        sa.Column("blocking_finding_ids", _json_type(), nullable=False),
        sa.Column("inconclusive_reasons", _json_type(), nullable=False),
        sa.Column("coverage_summary", _json_type(), nullable=False),
        sa.Column("data_quality_summary", _json_type(), nullable=False),
        sa.Column("financial_exposure_summary", _json_type(), nullable=False),
        sa.Column("assessed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_version_id"], ["campaign_versions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["simulation_run_id"], ["simulation_runs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_readiness_assessments")),
    )
    op.create_index(
        op.f("ix_readiness_assessments_tenant_id"), "readiness_assessments", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_readiness_assessments_simulation_run_id"),
        "readiness_assessments",
        ["simulation_run_id"],
    )
    op.create_index(
        op.f("ix_readiness_assessments_decision"), "readiness_assessments", ["decision"]
    )
    op.create_index(
        op.f("ix_readiness_assessments_assessed_at"), "readiness_assessments", ["assessed_at"]
    )

    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE10_TENANT_TABLES:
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
    """Revert Phase 10 readiness, history, and finding column changes."""
    if op.get_bind().dialect.name == "postgresql":
        for table_name in reversed(PHASE10_TENANT_TABLES):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
    for table_name in reversed(PHASE10_TENANT_TABLES):
        op.drop_table(table_name)
    with op.batch_alter_table("simulation_findings") as batch_op:
        batch_op.drop_index("ix_simulation_findings_fingerprint")
        batch_op.drop_index("ix_simulation_findings_campaign_version_id")
        batch_op.drop_index("ix_simulation_findings_simulation_run_id")
        batch_op.drop_constraint("fk_simulation_findings_camp_ver", type_="foreignkey")
        batch_op.drop_constraint("fk_simulation_findings_sim_run", type_="foreignkey")
        batch_op.drop_column("financial_exposure")
        batch_op.drop_column("ai_explanation")
        batch_op.drop_column("resolved_at")
        batch_op.drop_column("resolution_note")
        batch_op.drop_column("novelty_label")
        batch_op.drop_column("fingerprint")
        batch_op.drop_column("campaign_version_id")
        batch_op.drop_column("simulation_run_id")
