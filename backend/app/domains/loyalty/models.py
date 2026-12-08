"""SQLAlchemy models for loyalty accounts and point transactions."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from backend.app.domains.agents.models import Shopper
    from backend.app.domains.orders.models import Order


class LoyaltyAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Loyalty membership balance tied to a simulated shopper."""

    __tablename__ = "loyalty_accounts"
    __table_args__ = (
        UniqueConstraint("retailer_id", "account_number", name="uq_loyalty_account_num"),
        UniqueConstraint("shopper_id", name="uq_loyalty_account_shopper"),
        CheckConstraint("points_balance >= 0", name="ck_loyalty_balance_non_neg"),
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
    account_number: Mapped[str] = mapped_column(String(64), nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    points_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lifetime_points_earned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lifetime_points_redeemed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    shopper: Mapped["Shopper"] = relationship(back_populates="loyalty_account")
    transactions: Mapped[list["LoyaltyTransaction"]] = relationship(
        back_populates="loyalty_account", cascade="all, delete-orphan"
    )


class LoyaltyTransaction(UUIDPrimaryKeyMixin, Base):
    """Immutable ledger entry for loyalty points earn, redeem, and reversal."""

    __tablename__ = "loyalty_transactions"
    __table_args__ = (
        Index("ix_loyalty_tx_acct_created", "loyalty_account_id", "created_at"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    loyalty_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loyalty_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    loyalty_account: Mapped["LoyaltyAccount"] = relationship(back_populates="transactions")
    order: Mapped["Order | None"] = relationship(back_populates="loyalty_transactions")
