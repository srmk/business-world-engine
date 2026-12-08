"""SQLAlchemy models for persistent simulated shopping carts and cart line items."""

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
    from backend.app.domains.products.models import Product
    from backend.app.domains.retailers.models import Retailer, Store
    from backend.app.domains.simulation.models import Simulation


class Cart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persistent shopping cart for a simulated omnichannel customer."""

    __tablename__ = "carts"
    __table_args__ = (
        Index("ix_carts_shopper_status", "retailer_id", "shopper_id", "status"),
        CheckConstraint("subtotal_amount >= 0", name="ck_carts_subtotal_non_neg"),
        CheckConstraint("discount_amount >= 0", name="ck_carts_discount_non_neg"),
        CheckConstraint("total_amount >= 0", name="ck_carts_total_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shopper_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shoppers.id", ondelete="CASCADE"),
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
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ecommerce")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    applied_promotion_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    applied_coupon_codes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    subtotal_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )

    retailer: Mapped["Retailer"] = relationship()
    shopper: Mapped["Shopper"] = relationship()
    store: Mapped["Store"] = relationship()
    simulation: Mapped["Simulation | None"] = relationship()
    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )


class CartItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Line item inside a persisted simulated shopping cart."""

    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
        CheckConstraint("quantity > 0", name="ck_cart_items_qty_pos"),
        CheckConstraint("unit_selling_price >= 0", name="ck_cart_items_price_non_neg"),
        CheckConstraint("line_total >= 0", name="ck_cart_items_line_total_non_neg"),
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("carts.id", ondelete="CASCADE"),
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
    unit_list_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    cart: Mapped["Cart"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship()
