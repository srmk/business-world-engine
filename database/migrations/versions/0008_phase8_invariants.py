"""Phase 8 deterministic invariant audit runs, invariant results, and findings tables.

Revision ID: 0008_phase8_invariants
Revises: 0007_phase7_digital_twin
Create Date: 2026-11-30 15:20:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_phase8_invariants"
down_revision: str | Sequence[str] | None = "0007_phase7_digital_twin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE8_TENANT_TABLES = (
    "dt_audit_runs",
    "invariant_results",
    "simulation_findings",
)


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create invariant audit and finding tables with tenant RLS."""
    op.create_table(
        "dt_audit_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_version_label", sa.String(length=64), nullable=False),
        sa.Column("overall_status", sa.String(length=32), nullable=False),
        sa.Column("total_invariants", sa.Integer(), nullable=False),
        sa.Column("passed_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("unverified_count", sa.Integer(), nullable=False),
        sa.Column("not_applicable_count", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("audited_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_audit_runs")),
    )
    op.create_index(op.f("ix_dt_audit_runs_tenant_id"), "dt_audit_runs", ["tenant_id"])
    op.create_index(op.f("ix_dt_audit_runs_twin_id"), "dt_audit_runs", ["twin_id"])
    op.create_index(op.f("ix_dt_audit_runs_audited_at"), "dt_audit_runs", ["audited_at"])

    op.create_table(
        "invariant_results",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("audit_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invariant_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("expected", sa.Text(), nullable=False),
        sa.Column("actual", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.String(length=64), nullable=False),
        sa.Column("entity_references", _json_type(), nullable=False),
        sa.Column("evidence_references", _json_type(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audit_run_id"], ["dt_audit_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invariant_results")),
    )
    op.create_index(
        op.f("ix_invariant_results_tenant_id"), "invariant_results", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_invariant_results_audit_run_id"), "invariant_results", ["audit_run_id"]
    )
    op.create_index(op.f("ix_invariant_results_twin_id"), "invariant_results", ["twin_id"])
    op.create_index(
        op.f("ix_invariant_results_invariant_id"), "invariant_results", ["invariant_id"]
    )

    op.create_table(
        "simulation_findings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("audit_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invariant_result_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invariant_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("finding_status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("expected_result", sa.Text(), nullable=False),
        sa.Column("actual_result", sa.Text(), nullable=False),
        sa.Column("affected_entities", _json_type(), nullable=False),
        sa.Column("evidence_trace_ids", _json_type(), nullable=False),
        sa.Column("reproduction_details", _json_type(), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audit_run_id"], ["dt_audit_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invariant_result_id"], ["invariant_results.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation_findings")),
    )
    op.create_index(
        op.f("ix_simulation_findings_tenant_id"), "simulation_findings", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_simulation_findings_audit_run_id"), "simulation_findings", ["audit_run_id"]
    )
    op.create_index(
        op.f("ix_simulation_findings_invariant_result_id"),
        "simulation_findings",
        ["invariant_result_id"],
    )
    op.create_index(
        op.f("ix_simulation_findings_twin_id"), "simulation_findings", ["twin_id"]
    )
    op.create_index(
        op.f("ix_simulation_findings_invariant_id"), "simulation_findings", ["invariant_id"]
    )
    op.create_index(
        op.f("ix_simulation_findings_created_at"), "simulation_findings", ["created_at"]
    )

    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE8_TENANT_TABLES:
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
    """Drop Phase 8 invariant audit and finding tables."""
    if op.get_bind().dialect.name == "postgresql":
        for table_name in reversed(PHASE8_TENANT_TABLES):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
    for table_name in reversed(PHASE8_TENANT_TABLES):
        op.drop_table(table_name)
