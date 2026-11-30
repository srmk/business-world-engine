"""HTTP endpoints for business profile and onboarding workflow."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.businesses.schemas import (
    BusinessProfileResponse,
    BusinessProfileUpsertRequest,
    OnboardingStatusResponse,
)
from backend.app.modules.businesses.services import BusinessService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(tags=["businesses-and-onboarding"])


@router.get(
    "/business-profile",
    response_model=BusinessProfileResponse | None,
    summary="Get active tenant business profile",
)
def get_business_profile(
    auth: Annotated[RequestAuthContext, Depends(require_permission("business:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessProfileResponse | None:
    return BusinessService(db).get_profile(auth)


@router.put(
    "/business-profile",
    response_model=BusinessProfileResponse,
    summary="Create or update active tenant business profile",
)
def upsert_business_profile(
    payload: BusinessProfileUpsertRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("business:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessProfileResponse:
    return BusinessService(db).upsert_profile(auth, payload)


@router.get(
    "/onboarding/status",
    response_model=OnboardingStatusResponse,
    summary="Get retailer onboarding checklist status",
)
def get_onboarding_status(
    auth: Annotated[RequestAuthContext, Depends(require_permission("business:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> OnboardingStatusResponse:
    return BusinessService(db).get_onboarding_status(auth)


@router.post(
    "/onboarding/complete",
    response_model=OnboardingStatusResponse,
    summary="Mark retailer onboarding complete",
)
def complete_onboarding(
    auth: Annotated[RequestAuthContext, Depends(require_permission("business:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> OnboardingStatusResponse:
    return BusinessService(db).complete_onboarding(auth)
