"""Isolated Digital Twin relational state models (never touching production systems)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import (
    Base,
    JSONType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class DigitalTwinWorkspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Isolated, resettable Digital Twin workspace hydrated from an immutable snapshot."""

    __tablename__ = "dt_workspaces"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("digital_twin_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    business_configuration_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_configuration_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    campaign_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaign_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    baseline_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class TwinProduct(UUIDPrimaryKeyMixin, Base):
    """Digital Twin product copy."""

    __tablename__ = "dt_products"
    __table_args__ = (
        UniqueConstraint("twin_id", "sku_code", name="uq_dt_products_twin_code"),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku_code: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class TwinVariant(UUIDPrimaryKeyMixin, Base):
    """Digital Twin sellable SKU variant."""

    __tablename__ = "dt_variants"
    __table_args__ = (UniqueConstraint("twin_id", "sku", name="uq_dt_variants_twin_sku"),)

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dt_products.id", ondelete="SET NULL"), nullable=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)


class TwinInventoryPosition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Digital Twin inventory position with version counter for atomic concurrency control."""

    __tablename__ = "dt_inventory_positions"
    __table_args__ = (
        UniqueConstraint(
            "twin_id", "sku", "location_code", name="uq_dt_inventory_twin_sku_loc"
        ),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allocated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class TwinInventoryReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Digital Twin inventory reservation record."""

    __tablename__ = "dt_inventory_reservations"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class TwinPrice(UUIDPrimaryKeyMixin, Base):
    """Digital Twin decimal pricing and optional cost basis."""

    __tablename__ = "dt_prices"
    __table_args__ = (
        UniqueConstraint("twin_id", "sku", "channel_code", name="uq_dt_prices_twin_sku_ch"),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    list_price: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(19, 4), nullable=True)
    cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(19, 4), nullable=True)


class TwinPromotion(UUIDPrimaryKeyMixin, Base):
    """Digital Twin promotion rule."""

    __tablename__ = "dt_promotions"
    __table_args__ = (UniqueConstraint("twin_id", "code", name="uq_dt_promotions_twin_code"),)

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(32), nullable=False)
    discount_value: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    stackable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TwinCoupon(UUIDPrimaryKeyMixin, Base):
    """Digital Twin coupon with atomic usage tracking."""

    __tablename__ = "dt_coupons"
    __table_args__ = (UniqueConstraint("twin_id", "code", name="uq_dt_coupons_twin_code"),)

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    promotion_code: Mapped[str] = mapped_column(String(64), nullable=False)
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    single_use: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uses_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TwinCouponRedemption(UUIDPrimaryKeyMixin, Base):
    """Recorded coupon redemptions inside a Digital Twin."""

    __tablename__ = "dt_coupon_redemptions"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    coupon_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class TwinCart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Virtual shopper cart inside Digital Twin."""

    __tablename__ = "dt_carts"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False)
    applied_coupon_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    applied_promotion_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    redeemed_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class TwinCartLine(UUIDPrimaryKeyMixin, Base):
    """Virtual cart line item."""

    __tablename__ = "dt_cart_lines"
    __table_args__ = (UniqueConstraint("cart_id", "sku", name="uq_dt_cart_lines_cart_sku"),)

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)


class TwinOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated omnichannel order inside Digital Twin."""

    __tablename__ = "dt_orders"
    __table_args__ = (
        UniqueConstraint("twin_id", "idempotency_key", name="uq_dt_orders_twin_idempotency"),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    loyalty_discount_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    total: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    refunded_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    points_earned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points_redeemed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    applied_promotions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    applied_coupons: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class TwinOrderLine(UUIDPrimaryKeyMixin, Base):
    """Simulated order line item."""

    __tablename__ = "dt_order_lines"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    unit_cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(19, 4), nullable=True)
    line_total: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)


class TwinReturn(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated return inside Digital Twin."""

    __tablename__ = "dt_returns"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False)
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class TwinRefund(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated refund with unique idempotency protection inside Digital Twin."""

    __tablename__ = "dt_refunds"
    __table_args__ = (
        UniqueConstraint("twin_id", "idempotency_key", name="uq_dt_refunds_twin_idempotency"),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    return_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_returns.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)


class TwinLoyaltyAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated pseudonymous loyalty account inside Digital Twin."""

    __tablename__ = "dt_loyalty_accounts"
    __table_args__ = (
        UniqueConstraint("twin_id", "actor_key", name="uq_dt_loyalty_accounts_twin_actor"),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    points_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tier: Mapped[str | None] = mapped_column(String(64), nullable=True)


class TwinLoyaltyEntry(UUIDPrimaryKeyMixin, Base):
    """Simulated loyalty ledger transaction inside Digital Twin."""

    __tablename__ = "dt_loyalty_entries"

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_loyalty_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class TwinTraceEvent(UUIDPrimaryKeyMixin, Base):
    """Immutable command & transaction trace preserving before/after state and IDs."""

    __tablename__ = "dt_trace_events"
    __table_args__ = (
        UniqueConstraint(
            "twin_id",
            "command_name",
            "idempotency_key",
            name="uq_dt_trace_events_idempotency",
        ),
    )

    twin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    scenario_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    command_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    validated_inputs: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    state_before: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    state_after: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    result_status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(120), nullable=False)
    causation_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    entity_refs: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
