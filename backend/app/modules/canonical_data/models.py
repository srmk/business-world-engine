"""SQLAlchemy models for normalized canonical retail data and immutable snapshots."""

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


class CanonicalProvenanceMixin:
    """Provenance metadata retained on every canonical entity."""

    source_system: Mapped[str] = mapped_column(String(120), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(255), nullable=False)
    sync_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("integration_sync_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    mapping_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)


class Product(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical product entity."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_products_tenant_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku_code: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class ProductVariant(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical sellable SKU variant."""

    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku", name="uq_product_variants_tenant_sku"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    source_product_id: Mapped[str] = mapped_column(String(255), nullable=False)
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)


class InventoryPosition(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical inventory position by SKU and location code."""

    __tablename__ = "inventory_positions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "sku",
            "location_code",
            name="uq_inventory_positions_tenant_sku_loc",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("business_locations.id", ondelete="SET NULL"), nullable=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allocated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Price(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical selling price and optional cost basis using decimal arithmetic."""

    __tablename__ = "prices"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_prices_tenant_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    list_price: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(19, 4), nullable=True)
    cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(19, 4), nullable=True)
    effective_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Promotion(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical promotion rule imported from retailer data."""

    __tablename__ = "promotions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_promotions_tenant_code"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(32), nullable=False)
    discount_value: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    stackable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Coupon(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical coupon linked to a promotion."""

    __tablename__ = "coupons"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_coupons_tenant_code"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    promotion_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("promotions.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    promotion_code: Mapped[str] = mapped_column(String(64), nullable=False)
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    single_use: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Order(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical historical order."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_orders_tenant_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_code: Mapped[str] = mapped_column(String(64), nullable=False)
    location_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    tax_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    total: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OrderLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical order line item."""

    __tablename__ = "order_lines"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)


class ReturnRecord(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical historical return."""

    __tablename__ = "returns"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_returns_tenant_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )
    source_order_id: Mapped[str] = mapped_column(String(255), nullable=False)
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    returned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Refund(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical historical refund."""

    __tablename__ = "refunds"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_refunds_tenant_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )
    source_order_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_return_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LoyaltyAccount(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical pseudonymous loyalty account."""

    __tablename__ = "loyalty_accounts"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "external_customer_ref", name="uq_loyalty_accounts_tenant_ref"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_customer_ref: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    points_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tier: Mapped[str | None] = mapped_column(String(64), nullable=True)


class LoyaltyEntry(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalProvenanceMixin, Base):
    """Canonical loyalty ledger transaction."""

    __tablename__ = "loyalty_entries"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "source_system", "source_record_id", name="uq_loyalty_entries_source"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loyalty_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    external_customer_ref: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_order_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DigitalTwinSnapshot(UUIDPrimaryKeyMixin, Base):
    """Immutable, content-hashed snapshot of canonical state for simulation reproducibility."""

    __tablename__ = "digital_twin_snapshots"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")
    canonical_schema_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="1.0.0"
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    included_sync_run_ids: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    source_cutoff_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    temporal_warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    data_quality_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    domain_counts: Mapped[dict[str, int]] = mapped_column(JSONType, nullable=False, default=dict)
    currency_assumptions: Mapped[str] = mapped_column(String(16), nullable=False, default="USD")
    timezone_assumptions: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
