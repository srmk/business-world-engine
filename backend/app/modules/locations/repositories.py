"""Tenant-scoped repository for BusinessLocation entities."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.locations.models import BusinessLocation


class LocationRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_tenant(self, tenant_id: uuid.UUID) -> list[BusinessLocation]:
        stmt = (
            select(BusinessLocation)
            .where(BusinessLocation.tenant_id == tenant_id)
            .order_by(BusinessLocation.created_at.asc())
        )
        return list(self.session.scalars(stmt).all())

    def get_by_id(
        self, tenant_id: uuid.UUID, location_id: uuid.UUID
    ) -> BusinessLocation | None:
        stmt = select(BusinessLocation).where(
            BusinessLocation.tenant_id == tenant_id,
            BusinessLocation.id == location_id,
        )
        return self.session.scalar(stmt)

    def get_by_code(self, tenant_id: uuid.UUID, code: str) -> BusinessLocation | None:
        stmt = select(BusinessLocation).where(
            BusinessLocation.tenant_id == tenant_id,
            BusinessLocation.code == code.strip().upper(),
        )
        return self.session.scalar(stmt)

    def create(
        self,
        tenant_id: uuid.UUID,
        code: str,
        name: str,
        location_type: str,
        country: str,
        timezone: str,
        address_line1: str | None,
        city: str | None,
    ) -> BusinessLocation:
        location = BusinessLocation(
            tenant_id=tenant_id,
            code=code.strip().upper(),
            name=name.strip(),
            location_type=location_type,
            country=country.upper(),
            timezone=timezone,
            address_line1=address_line1.strip() if address_line1 else None,
            city=city.strip() if city else None,
            is_active=True,
        )
        self.session.add(location)
        self.session.flush()
        return location
