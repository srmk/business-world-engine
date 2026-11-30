"""Application service for tenant-scoped business locations."""

import uuid

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.locations.repositories import LocationRepository
from backend.app.modules.locations.schemas import (
    LocationCreateRequest,
    LocationResponse,
    LocationUpdateRequest,
)
from backend.app.modules.tenants.repositories import AuditLogRepository


class LocationService:
    """Manages stores, warehouses, and fulfillment locations within a tenant."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = LocationRepository(session)
        self.audit = AuditLogRepository(session)

    def list_locations(self, auth: RequestAuthContext) -> list[LocationResponse]:
        return [
            LocationResponse.model_validate(item)
            for item in self.repo.list_for_tenant(auth.tenant_id)
        ]

    def create_location(
        self, auth: RequestAuthContext, payload: LocationCreateRequest
    ) -> LocationResponse:
        if self.repo.get_by_code(auth.tenant_id, payload.code) is not None:
            raise ConflictError(f"Location code '{payload.code.upper()}' already exists.")

        location = self.repo.create(
            tenant_id=auth.tenant_id,
            code=payload.code,
            name=payload.name,
            location_type=payload.location_type,
            country=payload.country,
            timezone=payload.timezone,
            address_line1=payload.address_line1,
            city=payload.city,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="location.created",
            resource_type="business_location",
            resource_id=str(location.id),
            correlation_id=auth.correlation_id,
            details={"code": location.code, "type": location.location_type},
        )
        self.session.commit()
        return LocationResponse.model_validate(location)

    def update_location(
        self,
        auth: RequestAuthContext,
        location_id: uuid.UUID,
        payload: LocationUpdateRequest,
    ) -> LocationResponse:
        location = self.repo.get_by_id(auth.tenant_id, location_id)
        if location is None:
            raise NotFoundError("Business location not found.")

        if payload.name is not None:
            location.name = payload.name.strip()
        if payload.location_type is not None:
            location.location_type = payload.location_type
        if payload.country is not None:
            location.country = payload.country
        if payload.timezone is not None:
            location.timezone = payload.timezone
        if payload.address_line1 is not None:
            location.address_line1 = payload.address_line1.strip() or None
        if payload.city is not None:
            location.city = payload.city.strip() or None
        if payload.is_active is not None:
            location.is_active = payload.is_active

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="location.updated",
            resource_type="business_location",
            resource_id=str(location.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        return LocationResponse.model_validate(location)
