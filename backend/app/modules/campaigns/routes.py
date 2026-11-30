"""HTTP endpoints for campaigns and immutable campaign versions."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignDetailResponse,
    CampaignPublishRequest,
    CampaignResponse,
    CampaignVersionCreateRequest,
    CampaignVersionResponse,
    CampaignVersionUpdateRequest,
)
from backend.app.modules.campaigns.services import CampaignService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("", response_model=list[CampaignResponse], summary="List campaigns")
def list_campaigns(
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[CampaignResponse]:
    return CampaignService(db).list_campaigns(auth)


@router.post(
    "",
    response_model=CampaignDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create campaign pinned to a published business configuration version",
)
def create_campaign(
    payload: CampaignCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    return CampaignService(db).create_campaign(auth, payload)


@router.get("/{campaign_id}", response_model=CampaignDetailResponse, summary="Get campaign details")
def get_campaign(
    campaign_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    return CampaignService(db).get_campaign_detail(auth, campaign_id)


@router.post(
    "/{campaign_id}/versions",
    response_model=CampaignVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new draft campaign version",
)
def create_campaign_version(
    campaign_id: uuid.UUID,
    payload: CampaignVersionCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignVersionResponse:
    return CampaignService(db).create_version(auth, campaign_id, payload)


@router.put(
    "/{campaign_id}/versions/{version_id}",
    response_model=CampaignVersionResponse,
    summary="Update a draft campaign version",
)
def update_campaign_draft(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: CampaignVersionUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignVersionResponse:
    return CampaignService(db).update_draft_version(auth, campaign_id, version_id, payload)


@router.post(
    "/{campaign_id}/versions/{version_id}/publish",
    response_model=CampaignVersionResponse,
    summary="Publish a campaign version as immutable",
)
def publish_campaign_version(
    campaign_id: uuid.UUID,
    version_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("campaigns:publish"))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: CampaignPublishRequest | None = None,
) -> CampaignVersionResponse:
    return CampaignService(db).publish_version(
        auth, campaign_id, version_id, payload or CampaignPublishRequest()
    )
