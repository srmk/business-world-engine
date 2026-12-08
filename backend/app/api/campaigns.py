"""FastAPI endpoints for plain-English campaign management and structured rule storage."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.agents.campaign_understanding import (
    CampaignUnderstandingAgent,
    CampaignUnderstandingResponse,
    CampaignUnderstandRequest,
)
from backend.app.api.dependencies import get_authenticated_account
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.campaigns.parser import DeterministicRuleCampaignParser
from backend.app.domains.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignDetailResponse,
    CampaignParseInput,
    CampaignParseOutcome,
    CampaignStatus,
    CampaignStatusUpdateRequest,
    CampaignUpdateRequest,
    CampaignValidationRequest,
    CampaignValidationResponse,
)
from backend.app.domains.campaigns.service import CampaignService
from backend.app.domains.retailers.models import Retailer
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


async def get_campaign_retailer(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> Retailer:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before managing campaigns.")
    retailer = await db.get(Retailer, account.retailer_id)
    if retailer is None:
        raise NotFoundError(message="Retailer not found.", code="RETAILER_NOT_FOUND")
    return retailer


@campaigns_router.get(
    "",
    response_model=ApiResponse[list[CampaignDetailResponse]],
    summary="List retailer campaigns and structured rules",
)
async def list_campaigns(
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
    status_filter: CampaignStatus | None = None,
) -> ApiResponse[list[CampaignDetailResponse]]:
    data = await service.list_campaigns(retailer_code=retailer.code, status=status_filter)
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignUnderstandingResponse]:
    correlation_id = getattr(request.state, "correlation_id", None)
    data = await agent.understand(
        payload.model_copy(update={"currency": retailer.currency}),
        correlation_id=correlation_id,
    )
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignParseOutcome]:
    data = await service.parse_preview(payload.model_copy(update={"currency": retailer.currency}))
    return ok_response(request, data)


@campaigns_router.post(
    "/validate",
    response_model=ApiResponse[CampaignValidationResponse],
    summary="Run deterministic campaign configuration pre-checks",
)
async def validate_campaign_configuration(
    payload: CampaignValidationRequest,
    request: Request,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignValidationResponse]:
    data = await service.validate_configuration(payload, retailer_code=retailer.code)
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.create_campaign(payload, retailer_code=retailer.code)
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.get_campaign(campaign_id, retailer_code=retailer.code)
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.update_campaign(
        campaign_id,
        payload,
        retailer_code=retailer.code,
    )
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
    retailer: Annotated[Retailer, Depends(get_campaign_retailer)],
) -> ApiResponse[CampaignDetailResponse]:
    data = await service.update_campaign_status(
        campaign_id,
        payload,
        retailer_code=retailer.code,
    )
    return ok_response(request, data)
