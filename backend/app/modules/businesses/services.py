"""Application service for retailer business profile and onboarding workflow."""

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.businesses.repositories import BusinessProfileRepository
from backend.app.modules.businesses.schemas import (
    BusinessProfileResponse,
    BusinessProfileUpsertRequest,
    OnboardingStatusResponse,
    OnboardingStepStatus,
)
from backend.app.modules.channels.repositories import ChannelRepository
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.identity.repositories import UserRepository
from backend.app.modules.locations.repositories import LocationRepository
from backend.app.modules.tenants.repositories import AuditLogRepository, TenantRepository


class BusinessService:
    """Manages retailer business profile and onboarding progression."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.profiles = BusinessProfileRepository(session)
        self.locations = LocationRepository(session)
        self.channels = ChannelRepository(session)
        self.tenants = TenantRepository(session)
        self.users = UserRepository(session)
        self.audit = AuditLogRepository(session)

    def get_profile(self, auth: RequestAuthContext) -> BusinessProfileResponse | None:
        profile = self.profiles.get_by_tenant(auth.tenant_id)
        if profile is None:
            return None
        return BusinessProfileResponse.model_validate(profile)

    def upsert_profile(
        self, auth: RequestAuthContext, payload: BusinessProfileUpsertRequest
    ) -> BusinessProfileResponse:
        admin_user_id = payload.administrator_user_id or auth.user_id
        admin_name = payload.administrator_name
        admin_email = str(payload.administrator_email) if payload.administrator_email else None

        if payload.administrator_user_id is not None:
            membership = self.tenants.get_active_membership(
                auth.tenant_id, payload.administrator_user_id
            )
            if membership is None:
                raise ForbiddenError(
                    "Administrator user must belong to the active tenant."
                )
            admin_user = self.users.get_by_id(payload.administrator_user_id)
            if admin_user is not None:
                admin_name = admin_name or admin_user.full_name
                admin_email = admin_email or admin_user.email
        else:
            admin_name = admin_name or auth.full_name
            admin_email = admin_email or auth.email

        existing = self.profiles.get_by_tenant(auth.tenant_id)
        if existing is None:
            profile = self.profiles.create(
                tenant_id=auth.tenant_id,
                business_name=payload.business_name,
                industry=payload.industry,
                country=payload.country,
                default_currency=payload.default_currency,
                timezone=payload.timezone,
                website=payload.website,
                administrator_user_id=admin_user_id,
                administrator_name=admin_name,
                administrator_email=admin_email,
            )
            action = "business_profile.created"
        else:
            existing.business_name = payload.business_name.strip()
            existing.industry = payload.industry.strip()
            existing.country = payload.country
            existing.default_currency = payload.default_currency
            existing.timezone = payload.timezone
            existing.website = payload.website
            existing.administrator_user_id = admin_user_id
            existing.administrator_name = admin_name.strip() if admin_name else None
            existing.administrator_email = admin_email.lower() if admin_email else None
            profile = existing
            action = "business_profile.updated"

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action=action,
            resource_type="business_profile",
            resource_id=str(profile.id),
            correlation_id=auth.correlation_id,
            details={"business_name": profile.business_name},
        )
        self.session.commit()
        return BusinessProfileResponse.model_validate(profile)

    def get_onboarding_status(self, auth: RequestAuthContext) -> OnboardingStatusResponse:
        profile = self.profiles.get_by_tenant(auth.tenant_id)
        locations = self.locations.list_for_tenant(auth.tenant_id)
        channels = self.channels.list_for_tenant(auth.tenant_id)
        links = self.channels.list_links_for_tenant(auth.tenant_id)

        steps = [
            OnboardingStepStatus(
                key="business_profile",
                title="Configure retailer business profile",
                completed=profile is not None,
                detail=(
                    f"Configured for {profile.business_name}"
                    if profile is not None
                    else (
                        "Add business name, industry, country, currency, "
                        "timezone, and administrator."
                    )
                ),
            ),
            OnboardingStepStatus(
                key="locations",
                title="Add store or warehouse locations",
                completed=len(locations) > 0,
                detail=f"{len(locations)} location(s) configured.",
            ),
            OnboardingStepStatus(
                key="channels",
                title="Configure sales channels",
                completed=len(channels) > 0,
                detail=f"{len(channels)} sales channel(s) configured.",
            ),
            OnboardingStepStatus(
                key="channel_mapping",
                title="Link channels to fulfillment locations",
                completed=len(links) > 0,
                detail=f"{len(links)} channel-to-location association(s) active.",
            ),
        ]
        completed_count = sum(1 for step in steps if step.completed)
        status_value = profile.onboarding_status if profile is not None else "in_progress"
        return OnboardingStatusResponse(
            tenant_id=auth.tenant_id,
            onboarding_status=status_value,
            is_complete=status_value == "completed",
            dashboard_accessible=True,
            completed_steps=completed_count,
            total_steps=len(steps),
            steps=steps,
        )

    def complete_onboarding(self, auth: RequestAuthContext) -> OnboardingStatusResponse:
        profile = self.profiles.get_by_tenant(auth.tenant_id)
        if profile is None:
            raise NotFoundError("Complete your business profile before finishing onboarding.")

        locations = self.locations.list_for_tenant(auth.tenant_id)
        channels = self.channels.list_for_tenant(auth.tenant_id)
        if not locations or not channels:
            raise ConflictError(
                "Add at least one business location and one sales channel "
                "before completing onboarding."
            )

        profile.onboarding_status = "completed"
        if profile.onboarding_completed_at is None:
            profile.onboarding_completed_at = utc_now()

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="onboarding.completed",
            resource_type="business_profile",
            resource_id=str(profile.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        return self.get_onboarding_status(auth)
