"""SQLAlchemy model for shared omnichannel inventory."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.products.models import Product
    from backend.app.domains.retailers.models import Retailer, Store


class Inventory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Shared inventory pool accessible by both ecommerce website and physical store."""

    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint(
            "retailer_id",
            "product_id",
            "channel_scope",
            name="uq_inventory_retailer_product_scope",
        ),
        Index("ix_inventory_retailer_product", "retailer_id", "product_id"),
        CheckConstraint("total_quantity >= 0", name="ck_inventory_total_non_neg"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_non_neg"),
        CheckConstraint("allocated_quantity >= 0", name="ck_inventory_allocated_non_neg"),
        CheckConstraint("available_quantity >= 0", name="ck_inventory_available_non_neg"),
        CheckConstraint("safety_buffer >= 0", name="ck_inventory_safety_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel_scope: Mapped[str] = mapped_column(
        String(32), nullable=False, default="shared_omnichannel"
    )
    is_shared_pool: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    online_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    physical_store_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allocated_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    safety_buffer: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    retailer: Mapped["Retailer"] = relationship(back_populates="inventory_records")
    product: Mapped["Product"] = relationship(back_populates="inventory_records")
    store: Mapped["Store | None"] = relationship(back_populates="inventory_records")
