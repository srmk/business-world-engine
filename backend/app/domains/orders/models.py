"""SQLAlchemy models for simulated orders and order line items."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.agents.models import Shopper
    from backend.app.domains.loyalty.models import LoyaltyTransaction
    from backend.app.domains.products.models import Product
    from backend.app.domains.retailers.models import Retailer, Store
    from backend.app.domains.returns.models import Refund, ReturnRecord
    from backend.app.domains.simulation.models import Simulation


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated retail order across ecommerce or physical store POS."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("retailer_id", "order_number", name="uq_orders_retailer_number"),
        Index("ix_orders_sim_channel", "simulation_id", "channel_type"),
        Index("ix_orders_idempotency", "retailer_id", "idempotency_key"),
        CheckConstraint("subtotal_amount >= 0", name="ck_orders_subtotal_non_neg"),
        CheckConstraint("total_amount >= 0", name="ck_orders_total_non_neg"),
        CheckConstraint("refunded_amount >= 0", name="ck_orders_refunded_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    store_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    shopper_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shoppers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    order_number: Mapped[str] = mapped_column(String(64), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    loyalty_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    refunded_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    applied_promotion_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    applied_coupon_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="orders")
    store: Mapped["Store"] = relationship(back_populates="orders")
    simulation: Mapped["Simulation | None"] = relationship(back_populates="orders")
    shopper: Mapped["Shopper | None"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    loyalty_transactions: Mapped[list["LoyaltyTransaction"]] = relationship(back_populates="order")
    returns: Mapped[list["ReturnRecord"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    refunds: Mapped[list["Refund"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Line item within a simulated retail order."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_qty_pos"),
        CheckConstraint("returned_quantity >= 0", name="ck_order_items_ret_non_neg"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unit_cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_list_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_paid_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship(back_populates="order_items")
    returns: Mapped[list["ReturnRecord"]] = relationship(back_populates="order_item")
