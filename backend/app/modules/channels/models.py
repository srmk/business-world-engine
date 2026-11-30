"""SQLAlchemy models for sales channels and channel-to-location mappings."""

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SalesChannel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Online storefront, POS, or marketplace sales channel."""

    __tablename__ = "sales_channels"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_sales_channels_tenant_code"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ChannelLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Associates a sales channel with fulfillment/store locations."""

    __tablename__ = "channel_locations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "channel_id",
            "location_id",
            name="uq_channel_locations_tenant_channel_location",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_channels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_locations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
