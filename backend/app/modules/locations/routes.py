"""HTTP endpoints for tenant business locations."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.locations.schemas import (
    LocationCreateRequest,
    LocationResponse,
    LocationUpdateRequest,
)
from backend.app.modules.locations.services import LocationService

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", response_model=list[LocationResponse], summary="List business locations")
def list_locations(
    auth: Annotated[RequestAuthContext, Depends(require_permission("locations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[LocationResponse]:
    return LocationService(db).list_locations(auth)


@router.post(
    "",
    response_model=LocationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create business location",
)
def create_location(
    payload: LocationCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("locations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> LocationResponse:
    return LocationService(db).create_location(auth, payload)


@router.patch(
    "/{location_id}",
    response_model=LocationResponse,
    summary="Update business location",
)
def update_location(
    location_id: uuid.UUID,
    payload: LocationUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("locations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> LocationResponse:
    return LocationService(db).update_location(auth, location_id, payload)
