"""Authenticated retailer-scoped shopper population endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.agents.persona_generator import ShopperPersonaGeneratorAgent
from backend.app.api.dependencies import get_authenticated_account
from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.database.session import get_db_session
from backend.app.domains.agents.schemas import ShopperPopulationConfiguration
from backend.app.domains.agents.service import (
    GeneratePersonaCohortRequest,
    PersonaCohortGenerationResponse,
    PersonaSummaryResponse,
    ShopperCohortService,
    ShopperSummaryResponse,
)
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.retailers.models import Retailer
from backend.app.schemas.response import ApiResponse, ok_response

agents_router = APIRouter(tags=["shopper-agents"])


def get_shopper_cohort_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ShopperCohortService:
    """Inject ShopperCohortService backed by SQLite."""
    return ShopperCohortService(
        db,
        generator=ShopperPersonaGeneratorAgent(settings=settings),
    )


async def get_shopper_retailer(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> Retailer:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before configuring shoppers.")
    retailer = await db.get(Retailer, account.retailer_id)
    if retailer is None:
        raise NotFoundError(message="Retailer not found.", code="RETAILER_NOT_FOUND")
    return retailer


@agents_router.post(
    "/personas/generate",
    response_model=ApiResponse[PersonaCohortGenerationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate 4 personas and 20 shoppers via Gemini and persist in SQLite",
)
async def generate_persona_cohort(
    payload: GeneratePersonaCohortRequest,
    request: Request,
    service: Annotated[ShopperCohortService, Depends(get_shopper_cohort_service)],
    retailer: Annotated[Retailer, Depends(get_shopper_retailer)],
) -> ApiResponse[PersonaCohortGenerationResponse]:
    data = await service.generate_and_persist_cohort(
        payload,
        retailer_code=retailer.code,
        persist_default_configuration=True,
    )
    return ok_response(request, data)


@agents_router.get(
    "/personas",
    response_model=ApiResponse[list[PersonaSummaryResponse]],
    summary="List persisted shopper personas",
)
async def list_personas(
    request: Request,
    service: Annotated[ShopperCohortService, Depends(get_shopper_cohort_service)],
    retailer: Annotated[Retailer, Depends(get_shopper_retailer)],
) -> ApiResponse[list[PersonaSummaryResponse]]:
    data = await service.list_personas(retailer_code=retailer.code)
    return ok_response(request, data)


@agents_router.get(
    "/shoppers",
    response_model=ApiResponse[list[ShopperSummaryResponse]],
    summary="List persisted synthetic shoppers",
)
async def list_shoppers(
    request: Request,
    service: Annotated[ShopperCohortService, Depends(get_shopper_cohort_service)],
    retailer: Annotated[Retailer, Depends(get_shopper_retailer)],
    persona_id: str | None = None,
) -> ApiResponse[list[ShopperSummaryResponse]]:
    data = await service.list_shoppers(
        retailer_code=retailer.code,
        persona_id=persona_id,
    )
    return ok_response(request, data)


@agents_router.get(
    "/population-configuration",
    response_model=ApiResponse[ShopperPopulationConfiguration],
    summary="Get the authenticated retailer's shopper population configuration",
)
async def get_population_configuration(
    request: Request,
    service: Annotated[ShopperCohortService, Depends(get_shopper_cohort_service)],
    retailer: Annotated[Retailer, Depends(get_shopper_retailer)],
) -> ApiResponse[ShopperPopulationConfiguration]:
    data = await service.get_population_configuration(retailer_code=retailer.code)
    return ok_response(request, data)


@agents_router.put(
    "/population-configuration",
    response_model=ApiResponse[ShopperPopulationConfiguration],
    summary="Validate and save the authenticated retailer's shopper population",
)
async def save_population_configuration(
    payload: ShopperPopulationConfiguration,
    request: Request,
    service: Annotated[ShopperCohortService, Depends(get_shopper_cohort_service)],
    retailer: Annotated[Retailer, Depends(get_shopper_retailer)],
) -> ApiResponse[ShopperPopulationConfiguration]:
    data = await service.save_population_configuration(
        payload,
        retailer_code=retailer.code,
    )
    return ok_response(request, data)
