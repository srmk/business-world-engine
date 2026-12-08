"""Authenticated retailer onboarding endpoints."""

import uuid
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.dependencies import authenticate_account
from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import ConflictError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.onboarding.models import RetailerOnboarding
from backend.app.domains.onboarding.schemas import (
    IntegrationSetupStatus,
    OnboardingCompleteRequest,
    OnboardingConfiguration,
    OnboardingDraftRequest,
    OnboardingStateResponse,
)
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.schemas.response import ApiResponse, ok_response

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/onboarding", tags=["onboarding"])

_INTEGRATION_SYSTEMS = (
    ("ecommerce_platform", "Ecommerce platform", "requires_configuration"),
    ("pos_system", "POS system", "requires_configuration"),
    ("inventory_management", "Inventory management system", "not_connected"),
    ("promotion_pricing", "Promotion and pricing system", "not_connected"),
    ("customer_loyalty", "Customer loyalty system", "not_connected"),
    ("returns_refunds", "Returns and refunds system", "not_connected"),
)


def _integration_statuses(*, is_demo: bool) -> list[IntegrationSetupStatus]:
    if is_demo:
        return [
            IntegrationSetupStatus(
                key=key,
                label=label,
                state="demo_connected",
                detail="Simulated demo connection. No external platform is connected.",
            )
            for key, label, _ in _INTEGRATION_SYSTEMS
        ]
    return [
        IntegrationSetupStatus(
            key=key,
            label=label,
            state=state,
            detail=(
                "Configuration is required before connecting this system."
                if state == "requires_configuration"
                else "No external connection has been configured."
            ),
        )
        for key, label, state in _INTEGRATION_SYSTEMS
    ]


async def _authenticated_account(
    authorization: str | None,
    db: AsyncSession,
    settings: Settings,
) -> UserAccount:
    return await authenticate_account(authorization, db, settings)


def _state_response(
    record: RetailerOnboarding | None,
    account: UserAccount,
) -> OnboardingStateResponse:
    raw_configuration: dict[str, Any] = record.configuration if record is not None else {}
    if record is None:
        raw_configuration = {"business_name": account.company_name}
    return OnboardingStateResponse(
        status=(
            record.status
            if record is not None
            else "completed"
            if account.onboarding_completed
            else "not_started"
        ),
        configuration=OnboardingConfiguration.model_validate(raw_configuration),
        integration_systems=_integration_statuses(is_demo=account.is_demo),
        retailer_id=record.retailer_id if record is not None else account.retailer_id,
        retailer_name=account.company_name if account.onboarding_completed else None,
    )


async def _get_record(db: AsyncSession, user_id: uuid.UUID) -> RetailerOnboarding | None:
    return await db.scalar(
        select(RetailerOnboarding).where(RetailerOnboarding.user_id == user_id)
    )


@router.get(
    "",
    response_model=ApiResponse[OnboardingStateResponse],
    summary="Get authenticated retailer onboarding state",
)
async def get_onboarding_state(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[OnboardingStateResponse]:
    account = await _authenticated_account(authorization, db, settings)
    record = await _get_record(db, account.id)
    return ok_response(request, _state_response(record, account))


@router.put(
    "/draft",
    response_model=ApiResponse[OnboardingStateResponse],
    summary="Save authenticated retailer onboarding progress",
)
async def save_onboarding_draft(
    payload: OnboardingDraftRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[OnboardingStateResponse]:
    account = await _authenticated_account(authorization, db, settings)
    if account.is_demo or account.onboarding_completed:
        raise ConflictError(message="This account does not require retailer onboarding.")

    record = await _get_record(db, account.id)
    serialized = payload.configuration.model_dump(mode="json")
    if record is None:
        record = RetailerOnboarding(
            user_id=account.id,
            status="draft",
            configuration=serialized,
        )
        db.add(record)
    else:
        record.configuration = serialized
        record.status = "draft"
    await db.commit()
    await db.refresh(record)
    return ok_response(request, _state_response(record, account))


def _validate_completion(configuration: OnboardingConfiguration) -> None:
    required_fields = {
        "Business name": configuration.business_name,
        "Industry/category": configuration.industry,
        "Country": configuration.country,
        "Currency": configuration.currency,
        "Business description": configuration.business_description,
        "Physical store count": configuration.physical_store_count,
        "Inventory model": configuration.inventory_model,
    }
    missing = [label for label, value in required_fields.items() if value is None]
    if missing:
        raise ConflictError(message=f"Complete these required fields: {', '.join(missing)}.")
    if not configuration.selected_channels:
        raise ConflictError(message="Select at least one sales channel.")
    if (
        "physical_retail" in configuration.selected_channels
        and (configuration.physical_store_count or 0) < 1
    ):
        raise ConflictError(
            message="Add at least one physical store when physical retail is selected."
        )
    if (
        "ecommerce" in configuration.selected_channels
        and not configuration.ecommerce_website_url
    ):
        raise ConflictError(
            message="Add an ecommerce website URL when the ecommerce channel is selected."
        )


def _required[T](value: T | None, label: str) -> T:
    if value is None:
        raise ConflictError(message=f"{label} is required to create the retailer environment.")
    return value


def _create_retailer_environment(
    account: UserAccount,
    configuration: OnboardingConfiguration,
) -> Retailer:
    business_name = _required(configuration.business_name, "Business name")
    industry = _required(configuration.industry, "Industry/category")
    currency = _required(configuration.currency, "Currency")
    inventory_model = _required(configuration.inventory_model, "Inventory model")
    retailer = Retailer(
        code=f"ONBOARD_{account.id.hex.upper()}",
        name=business_name,
        industry=industry,
        currency=currency,
        shared_inventory_enabled=inventory_model == "shared",
        ecommerce_count=int("ecommerce" in configuration.selected_channels),
        physical_store_count=(
            configuration.physical_store_count or 0
            if "physical_retail" in configuration.selected_channels
            else 0
        ),
        status="active",
    )
    return retailer


def _create_channel_stores(
    retailer: Retailer,
    configuration: OnboardingConfiguration,
) -> None:
    country = _required(configuration.country, "Country")
    names = {
        "ecommerce": ("WEB", "Ecommerce website", "ecommerce"),
        "pos": ("POS", "POS system", "pos"),
        "mobile_app": ("APP", "Mobile application", "mobile_app"),
        "marketplace": ("MKT", "Marketplace", "marketplace"),
    }
    for channel in configuration.selected_channels:
        if channel == "physical_retail":
            for number in range(1, (configuration.physical_store_count or 0) + 1):
                retailer.stores.append(
                    Store(
                        code=f"STORE_{number:03}",
                        name=f"{retailer.name} Store {number}",
                        channel_type="physical_store",
                        country=country,
                        is_active=True,
                    )
                )
            continue
        suffix, label, channel_type = names[channel]
        retailer.stores.append(
            Store(
                code=suffix,
                name=f"{retailer.name} {label}",
                channel_type=channel_type,
                country=country,
                is_active=True,
            )
        )


@router.post(
    "/complete",
    response_model=ApiResponse[OnboardingStateResponse],
    summary="Create the retailer environment and complete onboarding",
)
async def complete_onboarding(
    payload: OnboardingCompleteRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[OnboardingStateResponse]:
    account = await _authenticated_account(authorization, db, settings)
    if account.is_demo:
        raise ConflictError(message="The UrbanStyle demo is already configured.")
    if account.onboarding_completed:
        record = await _get_record(db, account.id)
        if record is None:
            raise ConflictError(message="Onboarding is already complete for this account.")
        return ok_response(request, _state_response(record, account))

    configuration = payload.configuration
    _validate_completion(configuration)
    record = await _get_record(db, account.id)
    if record is None:
        record = RetailerOnboarding(
            user_id=account.id,
            status="completed",
            configuration=configuration.model_dump(mode="json"),
        )
        db.add(record)

    retailer = _create_retailer_environment(account, configuration)
    _create_channel_stores(retailer, configuration)
    db.add(retailer)
    await db.flush()

    record.retailer_id = retailer.id
    record.configuration = configuration.model_dump(mode="json")
    record.status = "completed"
    account.retailer_id = retailer.id
    account.company_name = retailer.name
    account.onboarding_completed = True
    await db.commit()
    await db.refresh(record)
    logger.info(
        "onboarding.retailer_created",
        user_id=str(account.id),
        retailer_id=str(retailer.id),
    )
    response = _state_response(record, account)
    response.retailer_name = retailer.name
    return ok_response(request, response)
