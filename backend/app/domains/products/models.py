"""SQLAlchemy model for canonical retail products."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.inventory.models import Inventory
    from backend.app.domains.orders.models import OrderItem
    from backend.app.domains.retailers.models import Retailer


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Retail product catalog entry with explicit price bounds and loyalty flag."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("retailer_id", "sku", name="uq_products_retailer_sku"),
        Index("ix_products_retailer_category", "retailer_id", "category"),
        CheckConstraint("cost_price >= 0", name="ck_products_cost_non_neg"),
        CheckConstraint(
            "minimum_permitted_price <= maximum_permitted_price",
            name="ck_products_price_bounds",
        ),
        CheckConstraint("available_inventory >= 0", name="ck_products_inventory_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    normal_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    minimum_permitted_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    maximum_permitted_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    current_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    available_inventory: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    loyalty_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="products")
    inventory_records: Mapped[list["Inventory"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="product")
