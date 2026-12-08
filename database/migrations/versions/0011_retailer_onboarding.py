"""Persist authenticated retailer onboarding state.

Revision ID: 0011_retailer_onboarding
Revises: 0010_auth_users_and_sessions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_retailer_onboarding"
down_revision: str | Sequence[str] | None = "0010_auth_users_and_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "retailer_onboarding",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_retailer_onboarding"),
        sa.UniqueConstraint("user_id", name="uq_retailer_onboarding_user"),
    )
    op.create_index(
        "ix_retailer_onboarding_user_id",
        "retailer_onboarding",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_retailer_onboarding_retailer_id",
        "retailer_onboarding",
        ["retailer_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_retailer_onboarding_retailer_id", table_name="retailer_onboarding")
    op.drop_index("ix_retailer_onboarding_user_id", table_name="retailer_onboarding")
    op.drop_table("retailer_onboarding")
