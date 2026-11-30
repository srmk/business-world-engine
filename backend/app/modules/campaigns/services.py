"""Application service for campaigns pinned to published configuration versions."""

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.campaigns.repositories import CampaignRepository
from backend.app.modules.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignDetailResponse,
    CampaignPublishRequest,
    CampaignResponse,
    CampaignVersionCreateRequest,
    CampaignVersionPayloadBase,
    CampaignVersionResponse,
    CampaignVersionUpdateRequest,
)
from backend.app.modules.configurations.repositories import ConfigurationRepository
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.tenants.repositories import AuditLogRepository


def _compute_campaign_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class CampaignService:
    """Manages tenant campaigns and immutable version bindings to config versions."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = CampaignRepository(session)
        self.configs = ConfigurationRepository(session)
        self.audit = AuditLogRepository(session)

    def _require_published_config_version(
        self, tenant_id: uuid.UUID, config_version_id: uuid.UUID
    ) -> None:
        config_ver = self.configs.get_version(tenant_id, config_version_id)
        if config_ver is None:
            raise NotFoundError("Referenced business configuration version not found.")
        if config_ver.status not in {"published", "superseded"}:
            raise ConflictError(
                "Campaigns must reference an immutable published configuration version, "
                "not a draft."
            )

    def _hash_payload(self, payload: CampaignVersionPayloadBase) -> str:
        return _compute_campaign_hash(
            {
                "business_configuration_version_id": str(
                    payload.business_configuration_version_id
                ),
                "target_channel_codes": payload.target_channel_codes,
                "target_location_codes": payload.target_location_codes,
                "promotion_codes": payload.promotion_codes,
                "coupon_codes": payload.coupon_codes,
                "starts_at": payload.starts_at.isoformat() if payload.starts_at else None,
                "ends_at": payload.ends_at.isoformat() if payload.ends_at else None,
            }
        )

    def list_campaigns(self, auth: RequestAuthContext) -> list[CampaignResponse]:
        return [
            CampaignResponse.model_validate(c) for c in self.repo.list_campaigns(auth.tenant_id)
        ]

    def get_campaign_detail(
        self, auth: RequestAuthContext, campaign_id: uuid.UUID
    ) -> CampaignDetailResponse:
        campaign = self.repo.get_campaign(auth.tenant_id, campaign_id)
        if campaign is None:
            raise NotFoundError("Campaign not found.")
        versions = self.repo.list_versions(auth.tenant_id, campaign_id)
        base = CampaignResponse.model_validate(campaign)
        return CampaignDetailResponse(
            **base.model_dump(),
            versions=[CampaignVersionResponse.model_validate(v) for v in versions],
        )

    def create_campaign(
        self, auth: RequestAuthContext, payload: CampaignCreateRequest
    ) -> CampaignDetailResponse:
        if self.repo.get_campaign_by_name(auth.tenant_id, payload.name) is not None:
            raise ConflictError(f"Campaign '{payload.name}' already exists.")

        self._require_published_config_version(
            auth.tenant_id, payload.business_configuration_version_id
        )
        content_hash = self._hash_payload(payload)

        campaign = self.repo.create_campaign(
            tenant_id=auth.tenant_id,
            name=payload.name,
            description=payload.description,
            created_by_user_id=auth.user_id,
        )
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            campaign_id=campaign.id,
            business_configuration_version_id=payload.business_configuration_version_id,
            target_channel_codes=payload.target_channel_codes,
            target_location_codes=payload.target_location_codes,
            promotion_codes=payload.promotion_codes,
            coupon_codes=payload.coupon_codes,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            change_reason=payload.change_reason,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="campaign.created",
            resource_type="campaign",
            resource_id=str(campaign.id),
            correlation_id=auth.correlation_id,
            details={
                "version_number": version.version_number,
                "business_configuration_version_id": str(
                    payload.business_configuration_version_id
                ),
            },
        )
        self.session.commit()
        return self.get_campaign_detail(auth, campaign.id)

    def create_version(
        self,
        auth: RequestAuthContext,
        campaign_id: uuid.UUID,
        payload: CampaignVersionCreateRequest,
    ) -> CampaignVersionResponse:
        campaign = self.repo.get_campaign(auth.tenant_id, campaign_id)
        if campaign is None:
            raise NotFoundError("Campaign not found.")

        self._require_published_config_version(
            auth.tenant_id, payload.business_configuration_version_id
        )
        content_hash = self._hash_payload(payload)
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            campaign_id=campaign.id,
            business_configuration_version_id=payload.business_configuration_version_id,
            target_channel_codes=payload.target_channel_codes,
            target_location_codes=payload.target_location_codes,
            promotion_codes=payload.promotion_codes,
            coupon_codes=payload.coupon_codes,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            change_reason=payload.change_reason,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="campaign.version_created",
            resource_type="campaign_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={"version_number": version.version_number},
        )
        self.session.commit()
        return CampaignVersionResponse.model_validate(version)

    def update_draft_version(
        self,
        auth: RequestAuthContext,
        campaign_id: uuid.UUID,
        version_id: uuid.UUID,
        payload: CampaignVersionUpdateRequest,
    ) -> CampaignVersionResponse:
        version = self.repo.get_version(auth.tenant_id, version_id)
        if version is None or version.campaign_id != campaign_id:
            raise NotFoundError("Campaign version not found.")
        if version.status != "draft":
            raise ConflictError(
                f"Campaign version v{version.version_number} is {version.status} and immutable."
            )

        self._require_published_config_version(
            auth.tenant_id, payload.business_configuration_version_id
        )
        version.business_configuration_version_id = payload.business_configuration_version_id
        version.target_channel_codes = payload.target_channel_codes
        version.target_location_codes = payload.target_location_codes
        version.promotion_codes = payload.promotion_codes
        version.coupon_codes = payload.coupon_codes
        version.starts_at = payload.starts_at
        version.ends_at = payload.ends_at
        version.change_reason = payload.change_reason.strip()
        version.content_hash = self._hash_payload(payload)
        version.updated_by_user_id = auth.user_id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="campaign.draft_updated",
            resource_type="campaign_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        return CampaignVersionResponse.model_validate(version)

    def publish_version(
        self,
        auth: RequestAuthContext,
        campaign_id: uuid.UUID,
        version_id: uuid.UUID,
        payload: CampaignPublishRequest,
    ) -> CampaignVersionResponse:
        campaign = self.repo.get_campaign(auth.tenant_id, campaign_id)
        if campaign is None:
            raise NotFoundError("Campaign not found.")
        version = self.repo.get_version(auth.tenant_id, version_id)
        if version is None or version.campaign_id != campaign_id:
            raise NotFoundError("Campaign version not found.")
        if version.status != "draft":
            raise ConflictError(
                f"Campaign version v{version.version_number} is already {version.status}."
            )

        self._require_published_config_version(
            auth.tenant_id, version.business_configuration_version_id
        )

        for existing in self.repo.list_versions(auth.tenant_id, campaign_id):
            if existing.id != version.id and existing.status == "published":
                existing.status = "superseded"

        version.status = "published"
        version.published_by_user_id = auth.user_id
        version.published_at = utc_now()
        if payload.change_reason:
            version.change_reason = payload.change_reason.strip()
        campaign.active_published_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="campaign.published",
            resource_type="campaign_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={
                "version_number": version.version_number,
                "business_configuration_version_id": str(
                    version.business_configuration_version_id
                ),
            },
        )
        self.session.commit()
        return CampaignVersionResponse.model_validate(version)
