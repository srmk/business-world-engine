"""Tenant-scoped repository for Campaign and CampaignVersion entities."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.campaigns.models import Campaign, CampaignVersion


class CampaignRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_campaigns(self, tenant_id: uuid.UUID) -> list[Campaign]:
        stmt = (
            select(Campaign)
            .where(Campaign.tenant_id == tenant_id)
            .order_by(Campaign.created_at.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_campaign(self, tenant_id: uuid.UUID, campaign_id: uuid.UUID) -> Campaign | None:
        stmt = select(Campaign).where(
            Campaign.tenant_id == tenant_id,
            Campaign.id == campaign_id,
        )
        return self.session.scalar(stmt)

    def get_campaign_by_name(self, tenant_id: uuid.UUID, name: str) -> Campaign | None:
        stmt = select(Campaign).where(
            Campaign.tenant_id == tenant_id,
            Campaign.name == name.strip(),
        )
        return self.session.scalar(stmt)

    def create_campaign(
        self,
        tenant_id: uuid.UUID,
        name: str,
        description: str,
        created_by_user_id: uuid.UUID,
    ) -> Campaign:
        campaign = Campaign(
            tenant_id=tenant_id,
            name=name.strip(),
            description=description.strip(),
            created_by_user_id=created_by_user_id,
        )
        self.session.add(campaign)
        self.session.flush()
        return campaign

    def list_versions(
        self, tenant_id: uuid.UUID, campaign_id: uuid.UUID
    ) -> list[CampaignVersion]:
        stmt = (
            select(CampaignVersion)
            .where(
                CampaignVersion.tenant_id == tenant_id,
                CampaignVersion.campaign_id == campaign_id,
            )
            .order_by(CampaignVersion.version_number.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_version(
        self, tenant_id: uuid.UUID, version_id: uuid.UUID
    ) -> CampaignVersion | None:
        stmt = select(CampaignVersion).where(
            CampaignVersion.tenant_id == tenant_id,
            CampaignVersion.id == version_id,
        )
        return self.session.scalar(stmt)

    def create_version(
        self,
        tenant_id: uuid.UUID,
        campaign_id: uuid.UUID,
        business_configuration_version_id: uuid.UUID,
        target_channel_codes: list[str],
        target_location_codes: list[str],
        promotion_codes: list[str],
        coupon_codes: list[str],
        starts_at: datetime | None,
        ends_at: datetime | None,
        change_reason: str,
        content_hash: str,
        created_by_user_id: uuid.UUID,
    ) -> CampaignVersion:
        max_ver = int(
            self.session.scalar(
                select(func.max(CampaignVersion.version_number)).where(
                    CampaignVersion.tenant_id == tenant_id,
                    CampaignVersion.campaign_id == campaign_id,
                )
            )
            or 0
        )
        version = CampaignVersion(
            tenant_id=tenant_id,
            campaign_id=campaign_id,
            version_number=max_ver + 1,
            status="draft",
            business_configuration_version_id=business_configuration_version_id,
            target_channel_codes=target_channel_codes,
            target_location_codes=target_location_codes,
            promotion_codes=promotion_codes,
            coupon_codes=coupon_codes,
            starts_at=starts_at,
            ends_at=ends_at,
            change_reason=change_reason.strip(),
            content_hash=content_hash,
            created_by_user_id=created_by_user_id,
            updated_by_user_id=created_by_user_id,
        )
        self.session.add(version)
        self.session.flush()
        return version
