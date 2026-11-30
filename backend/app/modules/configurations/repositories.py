"""Tenant-scoped repositories for BusinessConfiguration and versions."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.configurations.models import (
    BusinessConfiguration,
    BusinessConfigurationVersion,
)


class ConfigurationRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_configurations(self, tenant_id: uuid.UUID) -> list[BusinessConfiguration]:
        stmt = (
            select(BusinessConfiguration)
            .where(BusinessConfiguration.tenant_id == tenant_id)
            .order_by(BusinessConfiguration.created_at.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_configuration(
        self, tenant_id: uuid.UUID, configuration_id: uuid.UUID
    ) -> BusinessConfiguration | None:
        stmt = select(BusinessConfiguration).where(
            BusinessConfiguration.tenant_id == tenant_id,
            BusinessConfiguration.id == configuration_id,
        )
        return self.session.scalar(stmt)

    def get_configuration_by_name(
        self, tenant_id: uuid.UUID, name: str
    ) -> BusinessConfiguration | None:
        stmt = select(BusinessConfiguration).where(
            BusinessConfiguration.tenant_id == tenant_id,
            BusinessConfiguration.name == name.strip(),
        )
        return self.session.scalar(stmt)

    def create_configuration(
        self,
        tenant_id: uuid.UUID,
        name: str,
        description: str,
        created_by_user_id: uuid.UUID,
    ) -> BusinessConfiguration:
        config = BusinessConfiguration(
            tenant_id=tenant_id,
            name=name.strip(),
            description=description.strip(),
            created_by_user_id=created_by_user_id,
        )
        self.session.add(config)
        self.session.flush()
        return config

    def list_versions(
        self, tenant_id: uuid.UUID, configuration_id: uuid.UUID
    ) -> list[BusinessConfigurationVersion]:
        stmt = (
            select(BusinessConfigurationVersion)
            .where(
                BusinessConfigurationVersion.tenant_id == tenant_id,
                BusinessConfigurationVersion.configuration_id == configuration_id,
            )
            .order_by(BusinessConfigurationVersion.version_number.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_version(
        self, tenant_id: uuid.UUID, version_id: uuid.UUID
    ) -> BusinessConfigurationVersion | None:
        stmt = select(BusinessConfigurationVersion).where(
            BusinessConfigurationVersion.tenant_id == tenant_id,
            BusinessConfigurationVersion.id == version_id,
        )
        return self.session.scalar(stmt)

    def get_version_by_number(
        self, tenant_id: uuid.UUID, configuration_id: uuid.UUID, version_number: int
    ) -> BusinessConfigurationVersion | None:
        stmt = select(BusinessConfigurationVersion).where(
            BusinessConfigurationVersion.tenant_id == tenant_id,
            BusinessConfigurationVersion.configuration_id == configuration_id,
            BusinessConfigurationVersion.version_number == version_number,
        )
        return self.session.scalar(stmt)

    def create_version(
        self,
        tenant_id: uuid.UUID,
        configuration_id: uuid.UUID,
        policy_payload: dict[str, Any],
        change_reason: str,
        content_hash: str,
        created_by_user_id: uuid.UUID,
    ) -> BusinessConfigurationVersion:
        max_ver = int(
            self.session.scalar(
                select(func.max(BusinessConfigurationVersion.version_number)).where(
                    BusinessConfigurationVersion.tenant_id == tenant_id,
                    BusinessConfigurationVersion.configuration_id == configuration_id,
                )
            )
            or 0
        )
        version = BusinessConfigurationVersion(
            tenant_id=tenant_id,
            configuration_id=configuration_id,
            version_number=max_ver + 1,
            status="draft",
            policy_payload=policy_payload,
            change_reason=change_reason.strip(),
            content_hash=content_hash,
            created_by_user_id=created_by_user_id,
            updated_by_user_id=created_by_user_id,
        )
        self.session.add(version)
        self.session.flush()
        return version
