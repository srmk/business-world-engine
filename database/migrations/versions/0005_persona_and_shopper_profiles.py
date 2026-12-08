"""Add goal, preference, profile, and objective columns to shopper_personas and shoppers.

Revision ID: 0005_persona_and_shopper_profiles
Revises: 0004_campaign_structured_config
Create Date: 2026-12-08 09:22:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_persona_and_shopper_profiles"
down_revision: str | Sequence[str] | None = "0004_campaign_structured_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend shopper_personas and shoppers tables with structured profile fields."""
    with op.batch_alter_table("shopper_personas") as batch_op:
        batch_op.add_column(
            sa.Column("shopping_goal", sa.Text(), nullable=False, server_default=sa.text("''"))
        )
        batch_op.add_column(
            sa.Column(
                "shopping_preferences",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "decision_characteristics",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "potential_business_risks",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            )
        )

    with op.batch_alter_table("shoppers") as batch_op:
        batch_op.add_column(
            sa.Column(
                "customer_id",
                sa.String(length=64),
                nullable=False,
                server_default=sa.text("''"),
            )
        )
        batch_op.add_column(
            sa.Column("profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'"))
        )
        batch_op.add_column(
            sa.Column(
                "shopping_objective",
                sa.Text(),
                nullable=False,
                server_default=sa.text("''"),
            )
        )


def downgrade() -> None:
    """Drop structured profile columns from shoppers and shopper_personas."""
    with op.batch_alter_table("shoppers") as batch_op:
        batch_op.drop_column("shopping_objective")
        batch_op.drop_column("profile")
        batch_op.drop_column("customer_id")

    with op.batch_alter_table("shopper_personas") as batch_op:
        batch_op.drop_column("potential_business_risks")
        batch_op.drop_column("decision_characteristics")
        batch_op.drop_column("shopping_preferences")
        batch_op.drop_column("shopping_goal")
