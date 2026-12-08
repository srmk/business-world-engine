"""Add structured risk calculation breakdown fields and simulation risk assumptions.

Revision ID: 0009_financial_risk_and_verdict
Revises: 0008_mandatory_safety_checks
Create Date: 2026-12-08 10:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_financial_risk_and_verdict"
down_revision: str | Sequence[str] | None = "0008_mandatory_safety_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend risk_assessments and simulations for configurable risk breakdowns."""
    with op.batch_alter_table("simulations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "risk_assumptions",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )

    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "affected_transaction_count",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_affected_quantity",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "per_transaction_impact_inr",
                sa.Numeric(12, 2),
                nullable=False,
                server_default=sa.text("0.00"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_campaign_volume",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "overlap_deduction_inr",
                sa.Numeric(14, 2),
                nullable=False,
                server_default=sa.text("0.00"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "calculation_breakdown",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "assumptions_config",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )


def downgrade() -> None:
    """Remove extended risk_assessments and simulations columns."""
    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.drop_column("assumptions_config")
        batch_op.drop_column("calculation_breakdown")
        batch_op.drop_column("overlap_deduction_inr")
        batch_op.drop_column("estimated_campaign_volume")
        batch_op.drop_column("per_transaction_impact_inr")
        batch_op.drop_column("estimated_affected_quantity")
        batch_op.drop_column("affected_transaction_count")

    with op.batch_alter_table("simulations") as batch_op:
        batch_op.drop_column("risk_assumptions")
