"""Application service for business configurations, immutability, publishing, and diffing."""

import uuid

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.configurations.diff import (
    compare_policy_payloads,
    compute_policy_hash,
)
from backend.app.modules.configurations.repositories import ConfigurationRepository
from backend.app.modules.configurations.schemas import (
    BusinessConfigurationCreateRequest,
    BusinessConfigurationDetailResponse,
    BusinessConfigurationResponse,
    BusinessConfigurationVersionResponse,
    BusinessPolicyPayload,
    ConfigurationCompareResponse,
    ConfigurationPublishRequest,
    ConfigurationVersionCreateRequest,
    ConfigurationVersionUpdateRequest,
)
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.tenants.repositories import AuditLogRepository


class ConfigurationService:
    """Manages versioned, immutable business policies within a tenant."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = ConfigurationRepository(session)
        self.audit = AuditLogRepository(session)

    def list_configurations(
        self, auth: RequestAuthContext
    ) -> list[BusinessConfigurationResponse]:
        return [
            BusinessConfigurationResponse.model_validate(item)
            for item in self.repo.list_configurations(auth.tenant_id)
        ]

    def get_configuration_detail(
        self, auth: RequestAuthContext, configuration_id: uuid.UUID
    ) -> BusinessConfigurationDetailResponse:
        config = self.repo.get_configuration(auth.tenant_id, configuration_id)
        if config is None:
            raise NotFoundError("Business configuration not found.")
        versions = self.repo.list_versions(auth.tenant_id, configuration_id)
        base = BusinessConfigurationResponse.model_validate(config)
        return BusinessConfigurationDetailResponse(
            **base.model_dump(),
            versions=[
                BusinessConfigurationVersionResponse.model_validate(v) for v in versions
            ],
        )

    def create_configuration(
        self, auth: RequestAuthContext, payload: BusinessConfigurationCreateRequest
    ) -> BusinessConfigurationDetailResponse:
        if self.repo.get_configuration_by_name(auth.tenant_id, payload.name) is not None:
            raise ConflictError(f"Business configuration '{payload.name}' already exists.")

        policy_dict = payload.policy_payload.model_dump(mode="json")
        content_hash = compute_policy_hash(policy_dict)

        config = self.repo.create_configuration(
            tenant_id=auth.tenant_id,
            name=payload.name,
            description=payload.description,
            created_by_user_id=auth.user_id,
        )
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            configuration_id=config.id,
            policy_payload=policy_dict,
            change_reason=payload.change_reason,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="configuration.created",
            resource_type="business_configuration",
            resource_id=str(config.id),
            correlation_id=auth.correlation_id,
            details={
                "version_number": version.version_number,
                "change_reason": payload.change_reason,
                "content_hash": content_hash,
            },
        )
        self.session.commit()
        return self.get_configuration_detail(auth, config.id)

    def create_version(
        self,
        auth: RequestAuthContext,
        configuration_id: uuid.UUID,
        payload: ConfigurationVersionCreateRequest,
    ) -> BusinessConfigurationVersionResponse:
        config = self.repo.get_configuration(auth.tenant_id, configuration_id)
        if config is None:
            raise NotFoundError("Business configuration not found.")

        if payload.policy_payload is not None:
            policy_dict = payload.policy_payload.model_dump(mode="json")
        else:
            assert payload.source_version_id is not None
            source_ver = self.repo.get_version(auth.tenant_id, payload.source_version_id)
            if source_ver is None or source_ver.configuration_id != config.id:
                raise NotFoundError("Source configuration version not found.")
            policy_dict = BusinessPolicyPayload.model_validate(
                source_ver.policy_payload
            ).model_dump(mode="json")

        content_hash = compute_policy_hash(policy_dict)
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            configuration_id=config.id,
            policy_payload=policy_dict,
            change_reason=payload.change_reason,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="configuration.version_created",
            resource_type="business_configuration_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={
                "configuration_id": str(config.id),
                "version_number": version.version_number,
                "change_reason": payload.change_reason,
                "content_hash": content_hash,
            },
        )
        self.session.commit()
        return BusinessConfigurationVersionResponse.model_validate(version)

    def update_draft_version(
        self,
        auth: RequestAuthContext,
        configuration_id: uuid.UUID,
        version_id: uuid.UUID,
        payload: ConfigurationVersionUpdateRequest,
    ) -> BusinessConfigurationVersionResponse:
        version = self.repo.get_version(auth.tenant_id, version_id)
        if version is None or version.configuration_id != configuration_id:
            raise NotFoundError("Configuration version not found.")

        if version.status != "draft":
            raise ConflictError(
                f"Version v{version.version_number} is {version.status} and immutable. "
                "Create a new draft version instead."
            )

        policy_dict = payload.policy_payload.model_dump(mode="json")
        content_hash = compute_policy_hash(policy_dict)
        version.policy_payload = policy_dict
        version.change_reason = payload.change_reason.strip()
        version.content_hash = content_hash
        version.updated_by_user_id = auth.user_id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="configuration.draft_updated",
            resource_type="business_configuration_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={
                "version_number": version.version_number,
                "change_reason": version.change_reason,
                "content_hash": content_hash,
            },
        )
        self.session.commit()
        return BusinessConfigurationVersionResponse.model_validate(version)

    def publish_version(
        self,
        auth: RequestAuthContext,
        configuration_id: uuid.UUID,
        payload: ConfigurationPublishRequest,
        explicit_version_id: uuid.UUID | None = None,
    ) -> BusinessConfigurationVersionResponse:
        config = self.repo.get_configuration(auth.tenant_id, configuration_id)
        if config is None:
            raise NotFoundError("Business configuration not found.")

        target_id = explicit_version_id or payload.version_id
        versions = self.repo.list_versions(auth.tenant_id, configuration_id)
        if target_id is not None:
            version = next((v for v in versions if v.id == target_id), None)
        else:
            version = next((v for v in versions if v.status == "draft"), None)

        if version is None:
            raise NotFoundError("No target draft configuration version found to publish.")

        if version.status != "draft":
            raise ConflictError(
                f"Version v{version.version_number} is already {version.status}."
            )

        # Re-validate full policy payload deterministically prior to immutable freeze
        validated_dict = BusinessPolicyPayload.model_validate(
            version.policy_payload
        ).model_dump(mode="json")
        content_hash = compute_policy_hash(validated_dict)

        for existing in versions:
            if existing.id != version.id and existing.status == "published":
                existing.status = "superseded"

        version.policy_payload = validated_dict
        version.content_hash = content_hash
        version.status = "published"
        version.published_by_user_id = auth.user_id
        version.published_at = utc_now()
        if payload.change_reason:
            version.change_reason = payload.change_reason.strip()
        config.active_published_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="configuration.published",
            resource_type="business_configuration_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={
                "configuration_id": str(config.id),
                "version_number": version.version_number,
                "change_reason": version.change_reason,
                "content_hash": content_hash,
            },
        )
        self.session.commit()
        return BusinessConfigurationVersionResponse.model_validate(version)

    def compare_versions(
        self,
        auth: RequestAuthContext,
        configuration_id: uuid.UUID,
        from_version: int,
        to_version: int,
    ) -> ConfigurationCompareResponse:
        config = self.repo.get_configuration(auth.tenant_id, configuration_id)
        if config is None:
            raise NotFoundError("Business configuration not found.")

        left = self.repo.get_version_by_number(auth.tenant_id, configuration_id, from_version)
        right = self.repo.get_version_by_number(auth.tenant_id, configuration_id, to_version)
        if left is None or right is None:
            raise NotFoundError("One or both requested configuration versions do not exist.")

        diffs = compare_policy_payloads(left.policy_payload, right.policy_payload)
        return ConfigurationCompareResponse(
            configuration_id=config.id,
            from_version=left.version_number,
            to_version=right.version_number,
            from_content_hash=left.content_hash,
            to_content_hash=right.content_hash,
            difference_count=len(diffs),
            differences=diffs,
        )
