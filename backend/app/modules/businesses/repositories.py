"""Tenant-scoped repository for BusinessProfile."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.businesses.models import BusinessProfile


class BusinessProfileRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_tenant(self, tenant_id: uuid.UUID) -> BusinessProfile | None:
        stmt = select(BusinessProfile).where(BusinessProfile.tenant_id == tenant_id)
        return self.session.scalar(stmt)

    def create(
        self,
        tenant_id: uuid.UUID,
        business_name: str,
        industry: str,
        country: str,
        default_currency: str,
        timezone: str,
        website: str | None,
        administrator_user_id: uuid.UUID | None,
        administrator_name: str | None,
        administrator_email: str | None,
    ) -> BusinessProfile:
        profile = BusinessProfile(
            tenant_id=tenant_id,
            business_name=business_name.strip(),
            industry=industry.strip(),
            country=country.upper(),
            default_currency=default_currency.upper(),
            timezone=timezone,
            website=website,
            administrator_user_id=administrator_user_id,
            administrator_name=administrator_name.strip() if administrator_name else None,
            administrator_email=administrator_email.lower() if administrator_email else None,
            onboarding_status="in_progress",
        )
        self.session.add(profile)
        self.session.flush()
        return profile
