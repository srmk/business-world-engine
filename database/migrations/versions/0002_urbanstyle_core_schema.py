"""Create the 22 core SQLite domain tables for Business World Engine.

Revision ID: 0002_urbanstyle_core_schema
Revises: 0001_baseline
Create Date: 2026-12-08 08:55:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_urbanstyle_core_schema"
down_revision: str | Sequence[str] | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all 22 core retail, simulation, safety, risk, and verdict tables."""
    op.create_table(
        "retailers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("industry", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("shared_inventory_enabled", sa.Boolean(), nullable=False),
        sa.Column("ecommerce_count", sa.Integer(), nullable=False),
        sa.Column("physical_store_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_retailers"),
        sa.UniqueConstraint("code", name="uq_retailers_code"),
    )
    op.create_index("ix_retailers_code", "retailers", ["code"])

    op.create_table(
        "stores",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("country", sa.String(length=8), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_stores"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_stores_retailer_code"),
    )
    op.create_index("ix_stores_retailer_id", "stores", ["retailer_id"])
    op.create_index("ix_stores_retailer_channel", "stores", ["retailer_id", "channel_type"])

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("cost_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("normal_selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("minimum_permitted_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("maximum_permitted_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("current_selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("available_inventory", sa.Integer(), nullable=False),
        sa.Column("loyalty_eligible", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cost_price >= 0", name="ck_products_cost_non_neg"),
        sa.CheckConstraint(
            "minimum_permitted_price <= maximum_permitted_price",
            name="ck_products_price_bounds",
        ),
        sa.CheckConstraint("available_inventory >= 0", name="ck_products_inventory_non_neg"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_products"),
        sa.UniqueConstraint("retailer_id", "sku", name="uq_products_retailer_sku"),
    )
    op.create_index("ix_products_retailer_id", "products", ["retailer_id"])
    op.create_index("ix_products_sku", "products", ["sku"])
    op.create_index("ix_products_retailer_category", "products", ["retailer_id", "category"])

    op.create_table(
        "inventory",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("store_id", sa.Uuid(), nullable=True),
        sa.Column("channel_scope", sa.String(length=32), nullable=False),
        sa.Column("is_shared_pool", sa.Boolean(), nullable=False),
        sa.Column("online_enabled", sa.Boolean(), nullable=False),
        sa.Column("physical_store_enabled", sa.Boolean(), nullable=False),
        sa.Column("total_quantity", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False),
        sa.Column("allocated_quantity", sa.Integer(), nullable=False),
        sa.Column("safety_buffer", sa.Integer(), nullable=False),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("total_quantity >= 0", name="ck_inventory_total_non_neg"),
        sa.CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_non_neg"),
        sa.CheckConstraint("allocated_quantity >= 0", name="ck_inventory_allocated_non_neg"),
        sa.CheckConstraint("available_quantity >= 0", name="ck_inventory_available_non_neg"),
        sa.CheckConstraint("safety_buffer >= 0", name="ck_inventory_safety_non_neg"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_inventory"),
        sa.UniqueConstraint(
            "retailer_id",
            "product_id",
            "channel_scope",
            name="uq_inventory_retailer_product_scope",
        ),
    )
    op.create_index("ix_inventory_retailer_id", "inventory", ["retailer_id"])
    op.create_index("ix_inventory_product_id", "inventory", ["product_id"])
    op.create_index("ix_inventory_store_id", "inventory", ["store_id"])
    op.create_index("ix_inventory_retailer_product", "inventory", ["retailer_id", "product_id"])

    op.create_table(
        "campaigns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("campaign_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("allow_stacking", sa.Boolean(), nullable=False),
        sa.Column("max_discount_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("min_margin_floor_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_campaigns"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_campaigns_retailer_code"),
    )
    op.create_index("ix_campaigns_retailer_id", "campaigns", ["retailer_id"])
    op.create_index("ix_campaigns_retailer_status", "campaigns", ["retailer_id", "status"])

    op.create_table(
        "campaign_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("rule_type", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("rule_config", sa.JSON(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_campaign_rules"),
        sa.UniqueConstraint("campaign_id", "rule_code", name="uq_campaign_rules_code"),
    )
    op.create_index("ix_campaign_rules_campaign_id", "campaign_rules", ["campaign_id"])
    op.create_index("ix_campaign_rules_retailer_id", "campaign_rules", ["retailer_id"])
    op.create_index(
        "ix_campaign_rules_retailer_type", "campaign_rules", ["retailer_id", "rule_type"]
    )

    op.create_table(
        "promotions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("discount_type", sa.String(length=32), nullable=False),
        sa.Column("discount_value", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("stackable", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("applicable_channel", sa.String(length=32), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_promotions"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_promotions_retailer_code"),
    )
    op.create_index("ix_promotions_retailer_id", "promotions", ["retailer_id"])
    op.create_index("ix_promotions_campaign_id", "promotions", ["campaign_id"])
    op.create_index("ix_promotions_campaign_active", "promotions", ["campaign_id", "is_active"])

    op.create_table(
        "coupons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("promotion_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("single_use", sa.Boolean(), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("uses_count", sa.Integer(), nullable=False),
        sa.Column("per_customer_limit", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["promotion_id"], ["promotions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_coupons"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_coupons_retailer_code"),
    )
    op.create_index("ix_coupons_retailer_id", "coupons", ["retailer_id"])
    op.create_index("ix_coupons_promotion_id", "coupons", ["promotion_id"])
    op.create_index("ix_coupons_promotion_active", "coupons", ["promotion_id", "is_active"])

    op.create_table(
        "shopper_personas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("persona_type", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("behavioral_traits", sa.JSON(), nullable=False),
        sa.Column("preferred_channel", sa.String(length=32), nullable=False),
        sa.Column("adversarial", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_shopper_personas"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_shopper_personas_retailer_code"),
    )
    op.create_index("ix_shopper_personas_retailer_id", "shopper_personas", ["retailer_id"])
    op.create_index("ix_shopper_personas_type", "shopper_personas", ["retailer_id", "persona_type"])

    op.create_table(
        "simulations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("concurrency_level", sa.Integer(), nullable=False),
        sa.Column("max_steps", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("gemini_mode", sa.String(length=32), nullable=False),
        sa.Column("total_events", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_simulations"),
    )
    op.create_index("ix_simulations_retailer_id", "simulations", ["retailer_id"])
    op.create_index("ix_simulations_campaign_id", "simulations", ["campaign_id"])
    op.create_index("ix_simulations_retailer_status", "simulations", ["retailer_id", "status"])

    op.create_table(
        "shoppers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("persona_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("preferred_store_id", sa.Uuid(), nullable=True),
        sa.Column("handle", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["persona_id"], ["shopper_personas.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["preferred_store_id"], ["stores.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_shoppers"),
        sa.UniqueConstraint("retailer_id", "handle", name="uq_shoppers_retailer_handle"),
    )
    op.create_index("ix_shoppers_retailer_id", "shoppers", ["retailer_id"])
    op.create_index("ix_shoppers_persona_id", "shoppers", ["persona_id"])
    op.create_index("ix_shoppers_simulation_id", "shoppers", ["simulation_id"])
    op.create_index("ix_shoppers_preferred_store_id", "shoppers", ["preferred_store_id"])
    op.create_index("ix_shoppers_sim_status", "shoppers", ["simulation_id", "status"])

    op.create_table(
        "simulation_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("shopper_id", sa.Uuid(), nullable=True),
        sa.Column("store_id", sa.Uuid(), nullable=True),
        sa.Column("sequence_num", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("command_name", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("state_before", sa.JSON(), nullable=False),
        sa.Column("state_after", sa.JSON(), nullable=False),
        sa.Column("correlation_id", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_simulation_events"),
    )
    op.create_index("ix_simulation_events_simulation_id", "simulation_events", ["simulation_id"])
    op.create_index("ix_simulation_events_retailer_id", "simulation_events", ["retailer_id"])
    op.create_index("ix_simulation_events_shopper_id", "simulation_events", ["shopper_id"])
    op.create_index("ix_simulation_events_store_id", "simulation_events", ["store_id"])
    op.create_index("ix_simulation_events_created_at", "simulation_events", ["created_at"])
    op.create_index(
        "ix_simulation_events_sim_seq", "simulation_events", ["simulation_id", "sequence_num"]
    )
    op.create_index("ix_simulation_events_corr", "simulation_events", ["correlation_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("store_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("shopper_id", sa.Uuid(), nullable=True),
        sa.Column("order_number", sa.String(length=64), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("loyalty_discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("refunded_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("applied_promotion_codes", sa.JSON(), nullable=False),
        sa.Column("applied_coupon_codes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("subtotal_amount >= 0", name="ck_orders_subtotal_non_neg"),
        sa.CheckConstraint("total_amount >= 0", name="ck_orders_total_non_neg"),
        sa.CheckConstraint("refunded_amount >= 0", name="ck_orders_refunded_non_neg"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        sa.UniqueConstraint("retailer_id", "order_number", name="uq_orders_retailer_number"),
    )
    op.create_index("ix_orders_retailer_id", "orders", ["retailer_id"])
    op.create_index("ix_orders_store_id", "orders", ["store_id"])
    op.create_index("ix_orders_simulation_id", "orders", ["simulation_id"])
    op.create_index("ix_orders_shopper_id", "orders", ["shopper_id"])
    op.create_index("ix_orders_sim_channel", "orders", ["simulation_id", "channel_type"])
    op.create_index("ix_orders_idempotency", "orders", ["retailer_id", "idempotency_key"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("returned_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("unit_list_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("unit_paid_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_order_items_qty_pos"),
        sa.CheckConstraint("returned_quantity >= 0", name="ck_order_items_ret_non_neg"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"])

    op.create_table(
        "loyalty_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("shopper_id", sa.Uuid(), nullable=False),
        sa.Column("account_number", sa.String(length=64), nullable=False),
        sa.Column("tier", sa.String(length=32), nullable=False),
        sa.Column("points_balance", sa.Integer(), nullable=False),
        sa.Column("lifetime_points_earned", sa.Integer(), nullable=False),
        sa.Column("lifetime_points_redeemed", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("points_balance >= 0", name="ck_loyalty_balance_non_neg"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_loyalty_accounts"),
        sa.UniqueConstraint("retailer_id", "account_number", name="uq_loyalty_account_num"),
        sa.UniqueConstraint("shopper_id", name="uq_loyalty_account_shopper"),
    )
    op.create_index("ix_loyalty_accounts_retailer_id", "loyalty_accounts", ["retailer_id"])
    op.create_index("ix_loyalty_accounts_shopper_id", "loyalty_accounts", ["shopper_id"])

    op.create_table(
        "loyalty_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("loyalty_account_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("transaction_type", sa.String(length=32), nullable=False),
        sa.Column("points_delta", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["loyalty_account_id"], ["loyalty_accounts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_loyalty_transactions"),
    )
    op.create_index("ix_loyalty_transactions_retailer_id", "loyalty_transactions", ["retailer_id"])
    op.create_index(
        "ix_loyalty_transactions_loyalty_account_id",
        "loyalty_transactions",
        ["loyalty_account_id"],
    )
    op.create_index("ix_loyalty_transactions_order_id", "loyalty_transactions", ["order_id"])
    op.create_index(
        "ix_loyalty_transactions_simulation_id", "loyalty_transactions", ["simulation_id"]
    )
    op.create_index(
        "ix_loyalty_tx_acct_created",
        "loyalty_transactions",
        ["loyalty_account_id", "created_at"],
    )

    op.create_table(
        "returns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_item_id", sa.Uuid(), nullable=False),
        sa.Column("return_store_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("shopper_id", sa.Uuid(), nullable=True),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("restocked", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_returns_qty_pos"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["return_store_id"], ["stores.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_returns"),
    )
    op.create_index("ix_returns_retailer_id", "returns", ["retailer_id"])
    op.create_index("ix_returns_order_id", "returns", ["order_id"])
    op.create_index("ix_returns_order_item_id", "returns", ["order_item_id"])
    op.create_index("ix_returns_return_store_id", "returns", ["return_store_id"])
    op.create_index("ix_returns_simulation_id", "returns", ["simulation_id"])
    op.create_index("ix_returns_shopper_id", "returns", ["shopper_id"])
    op.create_index("ix_returns_order_status", "returns", ["order_id", "status"])

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount >= 0", name="ck_refunds_amount_non_neg"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["return_id"], ["returns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_refunds"),
    )
    op.create_index("ix_refunds_retailer_id", "refunds", ["retailer_id"])
    op.create_index("ix_refunds_return_id", "refunds", ["return_id"])
    op.create_index("ix_refunds_order_id", "refunds", ["order_id"])
    op.create_index("ix_refunds_simulation_id", "refunds", ["simulation_id"])
    op.create_index("ix_refunds_order_idemp", "refunds", ["order_id", "idempotency_key"])

    op.create_table(
        "business_invariants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("rule_expression", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_business_invariants"),
        sa.UniqueConstraint("retailer_id", "code", name="uq_business_invariants_code"),
    )
    op.create_index("ix_business_invariants_retailer_id", "business_invariants", ["retailer_id"])
    op.create_index(
        "ix_business_invariants_cat", "business_invariants", ["retailer_id", "category"]
    )

    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("invariant_id", sa.Uuid(), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("expected_behavior", sa.Text(), nullable=False),
        sa.Column("actual_behavior", sa.Text(), nullable=False),
        sa.Column("affected_entities", sa.JSON(), nullable=False),
        sa.Column("evidence_event_ids", sa.JSON(), nullable=False),
        sa.Column("ai_explanation", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["invariant_id"], ["business_invariants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_findings"),
    )
    op.create_index("ix_findings_retailer_id", "findings", ["retailer_id"])
    op.create_index("ix_findings_simulation_id", "findings", ["simulation_id"])
    op.create_index("ix_findings_invariant_id", "findings", ["invariant_id"])
    op.create_index("ix_findings_sim_sev", "findings", ["simulation_id", "severity"])
    op.create_index("ix_findings_retailer_status", "findings", ["retailer_id", "status"])

    op.create_table(
        "risk_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("estimated_exposure_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("is_estimate", sa.Boolean(), nullable=False),
        sa.Column("formula", sa.String(length=255), nullable=False),
        sa.Column("assumptions", sa.JSON(), nullable=False),
        sa.Column("uncertainty_level", sa.String(length=32), nullable=False),
        sa.Column("verdict_recommendation", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("estimated_exposure_amount >= 0", name="ck_risk_exposure_non_neg"),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_risk_assessments"),
    )
    op.create_index("ix_risk_assessments_retailer_id", "risk_assessments", ["retailer_id"])
    op.create_index("ix_risk_assessments_simulation_id", "risk_assessments", ["simulation_id"])
    op.create_index("ix_risk_assessments_finding_id", "risk_assessments", ["finding_id"])
    op.create_index(
        "ix_risk_assessments_sim_verdict",
        "risk_assessments",
        ["simulation_id", "verdict_recommendation"],
    )

    op.create_table(
        "applied_fixes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_rule_id", sa.Uuid(), nullable=True),
        sa.Column("retest_simulation_id", sa.Uuid(), nullable=True),
        sa.Column("fix_type", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("patch_payload", sa.JSON(), nullable=False),
        sa.Column("applied_by", sa.String(length=120), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campaign_rule_id"], ["campaign_rules.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["retest_simulation_id"], ["simulations.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_applied_fixes"),
    )
    op.create_index("ix_applied_fixes_retailer_id", "applied_fixes", ["retailer_id"])
    op.create_index("ix_applied_fixes_finding_id", "applied_fixes", ["finding_id"])
    op.create_index("ix_applied_fixes_campaign_rule_id", "applied_fixes", ["campaign_rule_id"])
    op.create_index(
        "ix_applied_fixes_retest_simulation_id", "applied_fixes", ["retest_simulation_id"]
    )
    op.create_index(
        "ix_applied_fixes_finding_status", "applied_fixes", ["finding_id", "verification_status"]
    )


def downgrade() -> None:
    """Drop all 22 core tables in reverse dependency order."""
    for table_name in (
        "applied_fixes",
        "risk_assessments",
        "findings",
        "business_invariants",
        "refunds",
        "returns",
        "loyalty_transactions",
        "loyalty_accounts",
        "order_items",
        "orders",
        "simulation_events",
        "shoppers",
        "simulations",
        "shopper_personas",
        "coupons",
        "promotions",
        "campaign_rules",
        "campaigns",
        "inventory",
        "products",
        "stores",
        "retailers",
    ):
        op.drop_table(table_name)
