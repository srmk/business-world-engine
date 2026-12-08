"""Persist retailer-scoped shopper cohort configuration.

Revision ID: 0013_shopper_cohort_configuration
Revises: 0012_inventory_movements
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_shopper_cohort_configuration"
down_revision: str | Sequence[str] | None = "0012_inventory_movements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shopper_cohort_configurations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_shopper_cohort_configurations"),
        sa.UniqueConstraint("retailer_id", name="uq_shopper_cohort_configurations_retailer"),
    )
    op.create_index(
        "ix_shopper_cohort_configurations_retailer_id",
        "shopper_cohort_configurations",
        ["retailer_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_shopper_cohort_configurations_retailer_id",
        table_name="shopper_cohort_configurations",
    )
    op.drop_table("shopper_cohort_configurations")
