"""Add invariant_check_results table and price anomaly injection flags on simulations.

Revision ID: 0008_mandatory_safety_checks
Revises: 0007_orchestration_verdict_and_reports
Create Date: 2026-12-08 09:50:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_mandatory_safety_checks"
down_revision: str | Sequence[str] | None = "0007_orchestration_verdict_and_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create invariant_check_results table and add anomaly injection fields on simulations."""
    with op.batch_alter_table("simulations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "inject_price_anomaly",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column("injected_anomaly_price", sa.Numeric(12, 2), nullable=True)
        )

    op.create_table(
        "invariant_check_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("invariant_id", sa.Uuid(), nullable=False),
        sa.Column("check_code", sa.String(length=64), nullable=False),
        sa.Column("invariant_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("affected_transaction", sa.JSON(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("expected_behavior", sa.Text(), nullable=False),
        sa.Column("actual_behavior", sa.Text(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["invariant_id"], ["business_invariants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_invariant_check_results"),
        sa.UniqueConstraint("simulation_id", "check_code", name="uq_inv_check_sim_code"),
    )
    op.create_index("ix_inv_check_retailer_id", "invariant_check_results", ["retailer_id"])
    op.create_index("ix_inv_check_simulation_id", "invariant_check_results", ["simulation_id"])
    op.create_index("ix_inv_check_invariant_id", "invariant_check_results", ["invariant_id"])
    op.create_index(
        "ix_inv_check_sim_status", "invariant_check_results", ["simulation_id", "status"]
    )


def downgrade() -> None:
    """Drop invariant_check_results and anomaly injection columns."""
    op.drop_index("ix_inv_check_sim_status", table_name="invariant_check_results")
    op.drop_index("ix_inv_check_invariant_id", table_name="invariant_check_results")
    op.drop_index("ix_inv_check_simulation_id", table_name="invariant_check_results")
    op.drop_index("ix_inv_check_retailer_id", table_name="invariant_check_results")
    op.drop_table("invariant_check_results")

    with op.batch_alter_table("simulations") as batch_op:
        batch_op.drop_column("injected_anomaly_price")
        batch_op.drop_column("inject_price_anomaly")
