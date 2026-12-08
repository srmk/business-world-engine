"""Add carts and cart_items tables for Cart Service persistence.

Revision ID: 0003_carts_and_cart_items
Revises: 0002_urbanstyle_core_schema
Create Date: 2026-12-08 09:05:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_carts_and_cart_items"
down_revision: str | Sequence[str] | None = "0002_urbanstyle_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create carts and cart_items tables."""
    op.create_table(
        "carts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("shopper_id", sa.Uuid(), nullable=False),
        sa.Column("store_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("applied_promotion_codes", sa.JSON(), nullable=False),
        sa.Column("applied_coupon_codes", sa.JSON(), nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("subtotal_amount >= 0", name="ck_carts_subtotal_non_neg"),
        sa.CheckConstraint("discount_amount >= 0", name="ck_carts_discount_non_neg"),
        sa.CheckConstraint("total_amount >= 0", name="ck_carts_total_non_neg"),
        sa.ForeignKeyConstraint(
            ["retailer_id"],
            ["retailers.id"],
            name="fk_carts_retailer_id_retailers",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["shopper_id"], ["shoppers.id"], name="fk_carts_shopper_id_shoppers", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["simulation_id"],
            ["simulations.id"],
            name="fk_carts_simulation_id_simulations",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["store_id"], ["stores.id"], name="fk_carts_store_id_stores", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_carts"),
    )
    op.create_index("ix_carts_retailer_id", "carts", ["retailer_id"], unique=False)
    op.create_index("ix_carts_shopper_id", "carts", ["shopper_id"], unique=False)
    op.create_index(
        "ix_carts_shopper_status",
        "carts",
        ["retailer_id", "shopper_id", "status"],
        unique=False,
    )
    op.create_index("ix_carts_simulation_id", "carts", ["simulation_id"], unique=False)
    op.create_index("ix_carts_store_id", "carts", ["store_id"], unique=False)

    op.create_table(
        "cart_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cart_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_list_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("unit_selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_cart_items_qty_pos"),
        sa.CheckConstraint("unit_selling_price >= 0", name="ck_cart_items_price_non_neg"),
        sa.CheckConstraint("line_total >= 0", name="ck_cart_items_line_total_non_neg"),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["carts.id"], name="fk_cart_items_cart_id_carts", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_cart_items_product_id_products",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
        sa.UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
    )
    op.create_index("ix_cart_items_cart_id", "cart_items", ["cart_id"], unique=False)
    op.create_index("ix_cart_items_product_id", "cart_items", ["product_id"], unique=False)


def downgrade() -> None:
    """Drop cart_items and carts tables."""
    op.drop_index("ix_cart_items_product_id", table_name="cart_items")
    op.drop_index("ix_cart_items_cart_id", table_name="cart_items")
    op.drop_table("cart_items")

    op.drop_index("ix_carts_store_id", table_name="carts")
    op.drop_index("ix_carts_simulation_id", table_name="carts")
    op.drop_index("ix_carts_shopper_status", table_name="carts")
    op.drop_index("ix_carts_shopper_id", table_name="carts")
    op.drop_index("ix_carts_retailer_id", table_name="carts")
    op.drop_table("carts")
