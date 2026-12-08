"""SQLAlchemy models for cross-channel returns and refunds."""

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
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.agents.models import Shopper
    from backend.app.domains.orders.models import Order, OrderItem


class ReturnRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated item return (supports cross-channel online-to-store returns)."""

    __tablename__ = "returns"
    __table_args__ = (
        Index("ix_returns_order_status", "order_id", "status"),
        CheckConstraint("quantity > 0", name="ck_returns_qty_pos"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("order_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    return_store_id: Mapped[uuid.UUID] = mapped_column(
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
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    restocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")

    order: Mapped["Order"] = relationship(back_populates="returns")
    order_item: Mapped["OrderItem"] = relationship(back_populates="returns")
    shopper: Mapped["Shopper | None"] = relationship(back_populates="returns")
    refunds: Mapped[list["Refund"]] = relationship(
        back_populates="return_record", cascade="all, delete-orphan"
    )


class Refund(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Simulated monetary refund issued for a return."""

    __tablename__ = "refunds"
    __table_args__ = (
        Index("ix_refunds_order_idemp", "order_id", "idempotency_key"),
        CheckConstraint("amount >= 0", name="ck_refunds_amount_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    return_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("returns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)

    return_record: Mapped["ReturnRecord"] = relationship(back_populates="refunds")
    order: Mapped["Order"] = relationship(back_populates="refunds")
