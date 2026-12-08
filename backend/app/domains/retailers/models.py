"""SQLAlchemy models for retailers and omnichannel stores."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.agents.models import Shopper, ShopperPersona
    from backend.app.domains.inventory.models import Inventory
    from backend.app.domains.orders.models import Order
    from backend.app.domains.products.models import Product
    from backend.app.domains.promotions.models import Campaign, Promotion
    from backend.app.domains.safety.models import BusinessInvariant
    from backend.app.domains.simulation.models import Simulation


class Retailer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Retailer organization configured for omnichannel simulation."""

    __tablename__ = "retailers"

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    shared_inventory_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    ecommerce_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    physical_store_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    stores: Mapped[list["Store"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    products: Mapped[list["Product"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    inventory_records: Mapped[list["Inventory"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    campaigns: Mapped[list["Campaign"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    promotions: Mapped[list["Promotion"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    shopper_personas: Mapped[list["ShopperPersona"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    shoppers: Mapped[list["Shopper"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    simulations: Mapped[list["Simulation"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    business_invariants: Mapped[list["BusinessInvariant"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )


class Store(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Retail sales channel or physical store location belonging to a retailer."""

    __tablename__ = "stores"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_stores_retailer_code"),
        Index("ix_stores_retailer_channel", "retailer_id", "channel_type"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country: Mapped[str] = mapped_column(String(8), nullable=False, default="IN")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="stores")
    inventory_records: Mapped[list["Inventory"]] = relationship(back_populates="store")
    orders: Mapped[list["Order"]] = relationship(back_populates="store")
