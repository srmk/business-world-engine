"""Tenant-scoped repository for SalesChannel and ChannelLocation entities."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.channels.models import ChannelLocation, SalesChannel


class ChannelRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_tenant(self, tenant_id: uuid.UUID) -> list[SalesChannel]:
        stmt = (
            select(SalesChannel)
            .where(SalesChannel.tenant_id == tenant_id)
            .order_by(SalesChannel.created_at.asc())
        )
        return list(self.session.scalars(stmt).all())

    def get_by_id(self, tenant_id: uuid.UUID, channel_id: uuid.UUID) -> SalesChannel | None:
        stmt = select(SalesChannel).where(
            SalesChannel.tenant_id == tenant_id,
            SalesChannel.id == channel_id,
        )
        return self.session.scalar(stmt)

    def get_by_code(self, tenant_id: uuid.UUID, code: str) -> SalesChannel | None:
        stmt = select(SalesChannel).where(
            SalesChannel.tenant_id == tenant_id,
            SalesChannel.code == code.strip().upper(),
        )
        return self.session.scalar(stmt)

    def create(
        self,
        tenant_id: uuid.UUID,
        code: str,
        name: str,
        channel_type: str,
        currency: str,
    ) -> SalesChannel:
        channel = SalesChannel(
            tenant_id=tenant_id,
            code=code.strip().upper(),
            name=name.strip(),
            channel_type=channel_type,
            currency=currency.upper(),
            is_active=True,
        )
        self.session.add(channel)
        self.session.flush()
        return channel

    def list_links_for_tenant(self, tenant_id: uuid.UUID) -> list[ChannelLocation]:
        stmt = (
            select(ChannelLocation)
            .where(ChannelLocation.tenant_id == tenant_id)
            .order_by(ChannelLocation.priority.asc())
        )
        return list(self.session.scalars(stmt).all())

    def get_link(
        self, tenant_id: uuid.UUID, channel_id: uuid.UUID, location_id: uuid.UUID
    ) -> ChannelLocation | None:
        stmt = select(ChannelLocation).where(
            ChannelLocation.tenant_id == tenant_id,
            ChannelLocation.channel_id == channel_id,
            ChannelLocation.location_id == location_id,
        )
        return self.session.scalar(stmt)

    def create_link(
        self,
        tenant_id: uuid.UUID,
        channel_id: uuid.UUID,
        location_id: uuid.UUID,
        priority: int,
    ) -> ChannelLocation:
        link = ChannelLocation(
            tenant_id=tenant_id,
            channel_id=channel_id,
            location_id=location_id,
            priority=priority,
        )
        self.session.add(link)
        self.session.flush()
        return link
