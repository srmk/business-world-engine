"""Add structured_config and parser_provider columns to campaigns table.

Revision ID: 0004_campaign_structured_config
Revises: 0003_carts_and_cart_items
Create Date: 2026-12-08 09:14:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_campaign_structured_config"
down_revision: str | Sequence[str] | None = "0003_carts_and_cart_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add structured_config JSON and parser_provider string columns on campaigns."""
    with op.batch_alter_table("campaigns") as batch_op:
        batch_op.add_column(
            sa.Column(
                "structured_config",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "parser_provider",
                sa.String(length=64),
                nullable=False,
                server_default=sa.text("'manual'"),
            )
        )


def downgrade() -> None:
    """Drop structured_config and parser_provider columns from campaigns."""
    with op.batch_alter_table("campaigns") as batch_op:
        batch_op.drop_column("parser_provider")
        batch_op.drop_column("structured_config")
