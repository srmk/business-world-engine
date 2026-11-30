"""Phase 7 isolated Digital Twin state and transaction trace tables.

Revision ID: 0007_phase7_digital_twin
Revises: 0006_phase6_scenarios
Create Date: 2026-11-30 15:05:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_phase7_digital_twin"
down_revision: str | Sequence[str] | None = "0006_phase6_scenarios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE7_TENANT_TABLES = (
    "dt_workspaces",
    "dt_products",
    "dt_variants",
    "dt_inventory_positions",
    "dt_inventory_reservations",
    "dt_prices",
    "dt_promotions",
    "dt_coupons",
    "dt_coupon_redemptions",
    "dt_carts",
    "dt_cart_lines",
    "dt_orders",
    "dt_order_lines",
    "dt_returns",
    "dt_refunds",
    "dt_loyalty_accounts",
    "dt_loyalty_entries",
    "dt_trace_events",
)


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create isolated Digital Twin tables and RLS policies."""
    op.create_table(
        "dt_workspaces",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_configuration_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("campaign_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("baseline_hash", sa.String(length=64), nullable=False),
        sa.Column("baseline_payload", _json_type(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_configuration_version_id"],
            ["business_configuration_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_version_id"], ["campaign_versions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["digital_twin_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_workspaces")),
    )
    op.create_index(op.f("ix_dt_workspaces_tenant_id"), "dt_workspaces", ["tenant_id"])
    op.create_index(op.f("ix_dt_workspaces_snapshot_id"), "dt_workspaces", ["snapshot_id"])
    op.create_index(
        op.f("ix_dt_workspaces_business_configuration_version_id"),
        "dt_workspaces",
        ["business_configuration_version_id"],
    )

    op.create_table(
        "dt_products",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku_code", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_products")),
        sa.UniqueConstraint("twin_id", "sku_code", name="uq_dt_products_twin_code"),
    )
    op.create_index(op.f("ix_dt_products_twin_id"), "dt_products", ["twin_id"])
    op.create_index(op.f("ix_dt_products_tenant_id"), "dt_products", ["tenant_id"])

    op.create_table(
        "dt_variants",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("attributes", _json_type(), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["dt_products.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_variants")),
        sa.UniqueConstraint("twin_id", "sku", name="uq_dt_variants_twin_sku"),
    )
    op.create_index(op.f("ix_dt_variants_twin_id"), "dt_variants", ["twin_id"])
    op.create_index(op.f("ix_dt_variants_tenant_id"), "dt_variants", ["tenant_id"])
    op.create_index(op.f("ix_dt_variants_sku"), "dt_variants", ["sku"])

    op.create_table(
        "dt_inventory_positions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("on_hand", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("allocated", sa.Integer(), nullable=False),
        sa.Column("safety_stock", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_inventory_positions")),
        sa.UniqueConstraint(
            "twin_id", "sku", "location_code", name="uq_dt_inventory_twin_sku_loc"
        ),
    )
    op.create_index(
        op.f("ix_dt_inventory_positions_twin_id"), "dt_inventory_positions", ["twin_id"]
    )
    op.create_index(
        op.f("ix_dt_inventory_positions_tenant_id"), "dt_inventory_positions", ["tenant_id"]
    )
    op.create_index(op.f("ix_dt_inventory_positions_sku"), "dt_inventory_positions", ["sku"])
    op.create_index(
        op.f("ix_dt_inventory_positions_location_code"),
        "dt_inventory_positions",
        ["location_code"],
    )

    op.create_table(
        "dt_inventory_reservations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_inventory_reservations")),
    )
    op.create_index(
        op.f("ix_dt_inventory_reservations_twin_id"), "dt_inventory_reservations", ["twin_id"]
    )
    op.create_index(
        op.f("ix_dt_inventory_reservations_tenant_id"),
        "dt_inventory_reservations",
        ["tenant_id"],
    )
    op.create_index(
        op.f("ix_dt_inventory_reservations_actor_key"),
        "dt_inventory_reservations",
        ["actor_key"],
    )
    op.create_index(
        op.f("ix_dt_inventory_reservations_sku"), "dt_inventory_reservations", ["sku"]
    )

    op.create_table(
        "dt_prices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("list_price", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("sale_price", sa.Numeric(precision=19, scale=4), nullable=True),
        sa.Column("cost_basis", sa.Numeric(precision=19, scale=4), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_prices")),
        sa.UniqueConstraint("twin_id", "sku", "channel_code", name="uq_dt_prices_twin_sku_ch"),
    )
    op.create_index(op.f("ix_dt_prices_twin_id"), "dt_prices", ["twin_id"])
    op.create_index(op.f("ix_dt_prices_tenant_id"), "dt_prices", ["tenant_id"])
    op.create_index(op.f("ix_dt_prices_sku"), "dt_prices", ["sku"])

    op.create_table(
        "dt_promotions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("discount_type", sa.String(length=32), nullable=False),
        sa.Column("discount_value", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("stackable", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_promotions")),
        sa.UniqueConstraint("twin_id", "code", name="uq_dt_promotions_twin_code"),
    )
    op.create_index(op.f("ix_dt_promotions_twin_id"), "dt_promotions", ["twin_id"])
    op.create_index(op.f("ix_dt_promotions_tenant_id"), "dt_promotions", ["tenant_id"])

    op.create_table(
        "dt_coupons",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("promotion_code", sa.String(length=64), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("per_customer_limit", sa.Integer(), nullable=True),
        sa.Column("single_use", sa.Boolean(), nullable=False),
        sa.Column("uses_count", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_coupons")),
        sa.UniqueConstraint("twin_id", "code", name="uq_dt_coupons_twin_code"),
    )
    op.create_index(op.f("ix_dt_coupons_twin_id"), "dt_coupons", ["twin_id"])
    op.create_index(op.f("ix_dt_coupons_tenant_id"), "dt_coupons", ["tenant_id"])

    op.create_table(
        "dt_coupon_redemptions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("coupon_code", sa.String(length=64), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_coupon_redemptions")),
    )
    op.create_index(
        op.f("ix_dt_coupon_redemptions_twin_id"), "dt_coupon_redemptions", ["twin_id"]
    )
    op.create_index(
        op.f("ix_dt_coupon_redemptions_tenant_id"), "dt_coupon_redemptions", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_dt_coupon_redemptions_coupon_code"), "dt_coupon_redemptions", ["coupon_code"]
    )
    op.create_index(
        op.f("ix_dt_coupon_redemptions_actor_key"), "dt_coupon_redemptions", ["actor_key"]
    )

    op.create_table(
        "dt_carts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("applied_coupon_codes", _json_type(), nullable=False),
        sa.Column("applied_promotion_codes", _json_type(), nullable=False),
        sa.Column("redeemed_points", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_carts")),
    )
    op.create_index(op.f("ix_dt_carts_twin_id"), "dt_carts", ["twin_id"])
    op.create_index(op.f("ix_dt_carts_tenant_id"), "dt_carts", ["tenant_id"])
    op.create_index(op.f("ix_dt_carts_actor_key"), "dt_carts", ["actor_key"])

    op.create_table(
        "dt_cart_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cart_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["cart_id"], ["dt_carts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_cart_lines")),
        sa.UniqueConstraint("cart_id", "sku", name="uq_dt_cart_lines_cart_sku"),
    )
    op.create_index(op.f("ix_dt_cart_lines_twin_id"), "dt_cart_lines", ["twin_id"])
    op.create_index(op.f("ix_dt_cart_lines_tenant_id"), "dt_cart_lines", ["tenant_id"])
    op.create_index(op.f("ix_dt_cart_lines_cart_id"), "dt_cart_lines", ["cart_id"])

    op.create_table(
        "dt_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("discount_total", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("loyalty_discount_total", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("total", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("refunded_total", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("points_earned", sa.Integer(), nullable=False),
        sa.Column("points_redeemed", sa.Integer(), nullable=False),
        sa.Column("applied_promotions", _json_type(), nullable=False),
        sa.Column("applied_coupons", _json_type(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_orders")),
        sa.UniqueConstraint("twin_id", "idempotency_key", name="uq_dt_orders_twin_idempotency"),
    )
    op.create_index(op.f("ix_dt_orders_twin_id"), "dt_orders", ["twin_id"])
    op.create_index(op.f("ix_dt_orders_tenant_id"), "dt_orders", ["tenant_id"])
    op.create_index(op.f("ix_dt_orders_actor_key"), "dt_orders", ["actor_key"])

    op.create_table(
        "dt_order_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("returned_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("unit_cost_basis", sa.Numeric(precision=19, scale=4), nullable=True),
        sa.Column("line_total", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["dt_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_order_lines")),
    )
    op.create_index(op.f("ix_dt_order_lines_twin_id"), "dt_order_lines", ["twin_id"])
    op.create_index(op.f("ix_dt_order_lines_tenant_id"), "dt_order_lines", ["tenant_id"])
    op.create_index(op.f("ix_dt_order_lines_order_id"), "dt_order_lines", ["order_id"])

    op.create_table(
        "dt_returns",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["dt_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_returns")),
    )
    op.create_index(op.f("ix_dt_returns_twin_id"), "dt_returns", ["twin_id"])
    op.create_index(op.f("ix_dt_returns_tenant_id"), "dt_returns", ["tenant_id"])
    op.create_index(op.f("ix_dt_returns_order_id"), "dt_returns", ["order_id"])

    op.create_table(
        "dt_refunds",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("return_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("amount", sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["dt_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["return_id"], ["dt_returns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_refunds")),
        sa.UniqueConstraint("twin_id", "idempotency_key", name="uq_dt_refunds_twin_idempotency"),
    )
    op.create_index(op.f("ix_dt_refunds_twin_id"), "dt_refunds", ["twin_id"])
    op.create_index(op.f("ix_dt_refunds_tenant_id"), "dt_refunds", ["tenant_id"])
    op.create_index(op.f("ix_dt_refunds_order_id"), "dt_refunds", ["order_id"])

    op.create_table(
        "dt_loyalty_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("points_balance", sa.Integer(), nullable=False),
        sa.Column("tier", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_loyalty_accounts")),
        sa.UniqueConstraint(
            "twin_id", "actor_key", name="uq_dt_loyalty_accounts_twin_actor"
        ),
    )
    op.create_index(op.f("ix_dt_loyalty_accounts_twin_id"), "dt_loyalty_accounts", ["twin_id"])
    op.create_index(
        op.f("ix_dt_loyalty_accounts_tenant_id"), "dt_loyalty_accounts", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_dt_loyalty_accounts_actor_key"), "dt_loyalty_accounts", ["actor_key"]
    )

    op.create_table(
        "dt_loyalty_entries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("entry_type", sa.String(length=32), nullable=False),
        sa.Column("points_delta", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["dt_loyalty_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_loyalty_entries")),
    )
    op.create_index(op.f("ix_dt_loyalty_entries_twin_id"), "dt_loyalty_entries", ["twin_id"])
    op.create_index(
        op.f("ix_dt_loyalty_entries_tenant_id"), "dt_loyalty_entries", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_dt_loyalty_entries_account_id"), "dt_loyalty_entries", ["account_id"]
    )
    op.create_index(
        op.f("ix_dt_loyalty_entries_actor_key"), "dt_loyalty_entries", ["actor_key"]
    )

    op.create_table(
        "dt_trace_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("twin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("scenario_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_key", sa.String(length=120), nullable=False),
        sa.Column("channel_code", sa.String(length=64), nullable=False),
        sa.Column("command_name", sa.String(length=64), nullable=False),
        sa.Column("validated_inputs", _json_type(), nullable=False),
        sa.Column("state_before", _json_type(), nullable=False),
        sa.Column("state_after", _json_type(), nullable=False),
        sa.Column("result_status", sa.String(length=32), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("correlation_id", sa.String(length=120), nullable=False),
        sa.Column("causation_id", sa.String(length=120), nullable=True),
        sa.Column("entity_refs", _json_type(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["twin_id"], ["dt_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dt_trace_events")),
        sa.UniqueConstraint(
            "twin_id",
            "command_name",
            "idempotency_key",
            name="uq_dt_trace_events_idempotency",
        ),
    )
    op.create_index(op.f("ix_dt_trace_events_twin_id"), "dt_trace_events", ["twin_id"])
    op.create_index(op.f("ix_dt_trace_events_tenant_id"), "dt_trace_events", ["tenant_id"])
    op.create_index(op.f("ix_dt_trace_events_run_id"), "dt_trace_events", ["run_id"])
    op.create_index(op.f("ix_dt_trace_events_actor_key"), "dt_trace_events", ["actor_key"])
    op.create_index(
        op.f("ix_dt_trace_events_command_name"), "dt_trace_events", ["command_name"]
    )
    op.create_index(
        op.f("ix_dt_trace_events_created_at"), "dt_trace_events", ["created_at"]
    )

    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE7_TENANT_TABLES:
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
    """Drop Phase 7 Digital Twin tables."""
    if op.get_bind().dialect.name == "postgresql":
        for table_name in reversed(PHASE7_TENANT_TABLES):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")
    for table_name in reversed(PHASE7_TENANT_TABLES):
        op.drop_table(table_name)
