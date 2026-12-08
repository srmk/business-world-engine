"""Add orchestration lifecycle fields on simulations and simulation_reports table.

Revision ID: 0007_orchestration_verdict_and_reports
Revises: 0006_agent_runtime_tables
Create Date: 2026-12-08 09:40:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_orchestration_verdict_and_reports"
down_revision: str | Sequence[str] | None = "0006_agent_runtime_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend simulations for central orchestration and add simulation_reports."""
    with op.batch_alter_table("simulations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "current_stage",
                sa.String(length=64),
                nullable=False,
                server_default=sa.text("'CREATED'"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "progress_pct",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "reset_sandbox_state",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(sa.Column("verdict", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column(
                "baseline_snapshot",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column("analyzing_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.create_table(
        "simulation_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_mode", sa.String(length=16), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("verdict", sa.String(length=32), nullable=False),
        sa.Column("verdict_label", sa.String(length=32), nullable=False),
        sa.Column("verdict_reasons", sa.JSON(), nullable=False),
        sa.Column(
            "policy_version",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'bwe-readiness-v1.0'"),
        ),
        sa.Column("total_shoppers", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completed_shoppers", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_events", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_orders", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_returns", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_refunds", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("channels_covered", sa.JSON(), nullable=False),
        sa.Column("invariant_results", sa.JSON(), nullable=False),
        sa.Column("findings_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "critical_findings_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("high_findings_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "total_estimated_exposure_inr",
            sa.Numeric(14, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "is_exposure_estimate", sa.Boolean(), nullable=False, server_default=sa.text("1")
        ),
        sa.Column("executive_summary", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("report_payload", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "total_estimated_exposure_inr >= 0", name="ck_sim_reports_exposure_non_neg"
        ),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_simulation_reports"),
        sa.UniqueConstraint("simulation_id", name="uq_simulation_reports_sim_id"),
    )
    op.create_index("ix_simulation_reports_retailer_id", "simulation_reports", ["retailer_id"])
    op.create_index("ix_simulation_reports_simulation_id", "simulation_reports", ["simulation_id"])
    op.create_index("ix_simulation_reports_campaign_id", "simulation_reports", ["campaign_id"])


def downgrade() -> None:
    """Drop simulation_reports and orchestration columns from simulations."""
    op.drop_index("ix_simulation_reports_campaign_id", table_name="simulation_reports")
    op.drop_index("ix_simulation_reports_simulation_id", table_name="simulation_reports")
    op.drop_index("ix_simulation_reports_retailer_id", table_name="simulation_reports")
    op.drop_table("simulation_reports")

    with op.batch_alter_table("simulations") as batch_op:
        batch_op.drop_column("analyzing_at")
        batch_op.drop_column("baseline_snapshot")
        batch_op.drop_column("verdict")
        batch_op.drop_column("reset_sandbox_state")
        batch_op.drop_column("progress_pct")
        batch_op.drop_column("current_stage")
