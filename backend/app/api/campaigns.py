"""FastAPI endpoints for plain-English campaign management and structured rule storage."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.agents.campaign_understanding import (
    CampaignUnderstandingAgent,
    CampaignUnderstandingResponse,
    CampaignUnderstandRequest,
)
from backend.app.database.session import get_db_session
from backend.app.domains.campaigns.parser import DeterministicRuleCampaignParser
from backend.app.domains.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignDetailResponse,
    CampaignParseInput,
    CampaignParseOutcome,
    CampaignStatus,
    CampaignStatusUpdateRequest,
    CampaignUpdateRequest,
)
from backend.app.domains.campaigns.service import CampaignService
from backend.app.schemas.response import ApiResponse, ok_response

campaigns_router = APIRouter(prefix="/campaigns", tags=["campaigns"])


def get_campaign_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> CampaignService:
    """Inject CampaignService with the configured CampaignParserInterface."""
    return CampaignService(db, parser=DeterministicRuleCampaignParser())


def get_campaign_understanding_agent() -> CampaignUnderstandingAgent:
    """Inject Gemini CampaignUnderstandingAgent for review-before-save extraction."""
    return CampaignUnderstandingAgent()


@campaigns_router.get(
    "",
    response_model=ApiResponse[list[CampaignDetailResponse]],
    summary="List retailer campaigns and structured rules",
)
async def list_campaigns(
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
    status_filter: CampaignStatus | None = None,
) -> ApiResponse[list[CampaignDetailResponse]]:
    data = await service.list_campaigns(status=status_filter)
    return ok_response(request, data)


@campaigns_router.post(
    "/understand",
    response_model=ApiResponse[CampaignUnderstandingResponse],
    summary="Analyze plain-English campaign with Gemini Agent for review or clarification",
)
async def understand_campaign(
    payload: CampaignUnderstandRequest,
    request: Request,
    agent: Annotated[CampaignUnderstandingAgent, Depends(get_campaign_understanding_agent)],
) -> ApiResponse[CampaignUnderstandingResponse]:
    correlation_id = getattr(request.state, "correlation_id", None)
    data = await agent.understand(payload, correlation_id=correlation_id)
    return ok_response(request, data)


@campaigns_router.post(
    "/parse",
    response_model=ApiResponse[CampaignParseOutcome],
    summary="Parse plain-English campaign text into validated structured rules",
)
async def parse_campaign_description(
    payload: CampaignParseInput,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> ApiResponse[CampaignParseOutcome]:
    data = await service.parse_preview(payload)
    return ok_response(request, data)


@campaigns_router.post(
    "",
    response_model=ApiResponse[CampaignDetailResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new campaign from plain-English description",
)
async def create_campaign(
    payload: CampaignCreateRequest,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.create_campaign(payload)
    return ok_response(request, data)


@campaigns_router.get(
    "/{campaign_id}",
    response_model=ApiResponse[CampaignDetailResponse],
    summary="Get campaign details and structured rules by ID or code",
)
async def get_campaign(
    campaign_id: str,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.get_campaign(campaign_id)
    return ok_response(request, data)


@campaigns_router.patch(
    "/{campaign_id}",
    response_model=ApiResponse[CampaignDetailResponse],
    summary="Edit campaign metadata, plain-English brief, or structured rules",
)
@campaigns_router.put(
    "/{campaign_id}",
    response_model=ApiResponse[CampaignDetailResponse],
    summary="Replace or edit campaign details and structured rules",
)
async def update_campaign(
    campaign_id: str,
    payload: CampaignUpdateRequest,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.update_campaign(campaign_id, payload)
    return ok_response(request, data)


@campaigns_router.patch(
    "/{campaign_id}/status",
    response_model=ApiResponse[CampaignDetailResponse],
    summary="Activate, pause, archive, or revert a campaign to draft",
)
async def update_campaign_status(
    campaign_id: str,
    payload: CampaignStatusUpdateRequest,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.update_campaign_status(campaign_id, payload)
    return ok_response(request, data)
