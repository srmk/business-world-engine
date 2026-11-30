"""HTTP endpoints for tenant sales channels."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.channels.schemas import (
    ChannelCreateRequest,
    ChannelLocationLinkRequest,
    ChannelLocationResponse,
    ChannelResponse,
    ChannelUpdateRequest,
)
from backend.app.modules.channels.services import ChannelService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(prefix="/channels", tags=["channels"])


@router.get("", response_model=list[ChannelResponse], summary="List sales channels")
def list_channels(
    auth: Annotated[RequestAuthContext, Depends(require_permission("channels:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[ChannelResponse]:
    return ChannelService(db).list_channels(auth)


@router.post(
    "",
    response_model=ChannelResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create sales channel",
)
def create_channel(
    payload: ChannelCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("channels:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ChannelResponse:
    return ChannelService(db).create_channel(auth, payload)


@router.patch(
    "/{channel_id}",
    response_model=ChannelResponse,
    summary="Update sales channel",
)
def update_channel(
    channel_id: uuid.UUID,
    payload: ChannelUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("channels:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ChannelResponse:
    return ChannelService(db).update_channel(auth, channel_id, payload)


@router.post(
    "/{channel_id}/locations",
    response_model=ChannelLocationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Associate location with sales channel",
)
def link_channel_location(
    channel_id: uuid.UUID,
    payload: ChannelLocationLinkRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("channels:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ChannelLocationResponse:
    return ChannelService(db).link_location(auth, channel_id, payload)
