"""Application service for sales channels and channel-location mappings."""

import uuid

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.modules.channels.models import SalesChannel
from backend.app.modules.channels.repositories import ChannelRepository
from backend.app.modules.channels.schemas import (
    ChannelCreateRequest,
    ChannelLocationLinkRequest,
    ChannelLocationResponse,
    ChannelResponse,
    ChannelUpdateRequest,
)
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.locations.repositories import LocationRepository
from backend.app.modules.tenants.repositories import AuditLogRepository


class ChannelService:
    """Manages sales channels and location associations within a tenant."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.channels = ChannelRepository(session)
        self.locations = LocationRepository(session)
        self.audit = AuditLogRepository(session)

    def _to_response(
        self, channel: SalesChannel, location_ids: list[uuid.UUID]
    ) -> ChannelResponse:
        return ChannelResponse(
            id=channel.id,
            tenant_id=channel.tenant_id,
            code=channel.code,
            name=channel.name,
            channel_type=channel.channel_type,
            currency=channel.currency,
            is_active=channel.is_active,
            linked_location_ids=location_ids,
            created_at=channel.created_at,
            updated_at=channel.updated_at,
        )

    def list_channels(self, auth: RequestAuthContext) -> list[ChannelResponse]:
        channels = self.channels.list_for_tenant(auth.tenant_id)
        links = self.channels.list_links_for_tenant(auth.tenant_id)
        by_channel: dict[uuid.UUID, list[uuid.UUID]] = {}
        for link in links:
            by_channel.setdefault(link.channel_id, []).append(link.location_id)
        return [self._to_response(ch, by_channel.get(ch.id, [])) for ch in channels]

    def create_channel(
        self, auth: RequestAuthContext, payload: ChannelCreateRequest
    ) -> ChannelResponse:
        if self.channels.get_by_code(auth.tenant_id, payload.code) is not None:
            raise ConflictError(f"Channel code '{payload.code.upper()}' already exists.")

        channel = self.channels.create(
            tenant_id=auth.tenant_id,
            code=payload.code,
            name=payload.name,
            channel_type=payload.channel_type,
            currency=payload.currency,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="channel.created",
            resource_type="sales_channel",
            resource_id=str(channel.id),
            correlation_id=auth.correlation_id,
            details={"code": channel.code, "type": channel.channel_type},
        )
        self.session.commit()
        return self._to_response(channel, [])

    def update_channel(
        self,
        auth: RequestAuthContext,
        channel_id: uuid.UUID,
        payload: ChannelUpdateRequest,
    ) -> ChannelResponse:
        channel = self.channels.get_by_id(auth.tenant_id, channel_id)
        if channel is None:
            raise NotFoundError("Sales channel not found.")

        if payload.name is not None:
            channel.name = payload.name.strip()
        if payload.channel_type is not None:
            channel.channel_type = payload.channel_type
        if payload.currency is not None:
            channel.currency = payload.currency
        if payload.is_active is not None:
            channel.is_active = payload.is_active

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="channel.updated",
            resource_type="sales_channel",
            resource_id=str(channel.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()

        links = [
            link.location_id
            for link in self.channels.list_links_for_tenant(auth.tenant_id)
            if link.channel_id == channel.id
        ]
        return self._to_response(channel, links)

    def link_location(
        self,
        auth: RequestAuthContext,
        channel_id: uuid.UUID,
        payload: ChannelLocationLinkRequest,
    ) -> ChannelLocationResponse:
        channel = self.channels.get_by_id(auth.tenant_id, channel_id)
        if channel is None:
            raise NotFoundError("Sales channel not found.")

        location = self.locations.get_by_id(auth.tenant_id, payload.location_id)
        if location is None:
            raise NotFoundError("Business location not found.")

        existing = self.channels.get_link(auth.tenant_id, channel_id, payload.location_id)
        if existing is not None:
            existing.priority = payload.priority
            link = existing
        else:
            link = self.channels.create_link(
                tenant_id=auth.tenant_id,
                channel_id=channel_id,
                location_id=payload.location_id,
                priority=payload.priority,
            )

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="channel.location_linked",
            resource_type="channel_location",
            resource_id=str(link.id),
            correlation_id=auth.correlation_id,
            details={"channel_id": str(channel_id), "location_id": str(payload.location_id)},
        )
        self.session.commit()
        return ChannelLocationResponse.model_validate(link)
