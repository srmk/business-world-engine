"""SQLite-backed read endpoints for retailer and stores."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.dependencies import get_authenticated_account
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.retailers.models import Retailer
from backend.app.schemas.catalog import RetailerSummary
from backend.app.schemas.response import ApiResponse, ok_response

router = APIRouter(tags=["retail-catalog"])


@router.get(
    "/retailer",
    response_model=ApiResponse[RetailerSummary],
    summary="Get active retailer and omnichannel stores",
    description="Return the seeded UrbanStyle retailer profile and its ecommerce + physical store.",
)
async def get_active_retailer(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[RetailerSummary]:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before viewing the retailer.")
    retailer = await db.scalar(
        select(Retailer)
        .options(selectinload(Retailer.stores))
        .where(Retailer.id == account.retailer_id)
    )
    if retailer is None:
        raise NotFoundError(message="Retailer not found.", code="RETAILER_NOT_FOUND")
    return ok_response(request, RetailerSummary.model_validate(retailer))
