"""Persistence for the active authentication flow's retailer onboarding wizard."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class RetailerOnboarding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Draft or completed configuration owned by one authenticated account."""

    __tablename__ = "retailer_onboarding"
    __table_args__ = (UniqueConstraint("user_id", name="uq_retailer_onboarding_user"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
