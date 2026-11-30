"""Tenant-scoped repository for ScenarioDefinition and ScenarioVersion."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.scenarios.models import ScenarioDefinition, ScenarioVersion


class ScenarioRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_scenarios(
        self,
        tenant_id: uuid.UUID,
        category: str | None = None,
        enabled_only: bool = False,
    ) -> list[ScenarioDefinition]:
        stmt = select(ScenarioDefinition).where(ScenarioDefinition.tenant_id == tenant_id)
        if category is not None:
            stmt = stmt.where(ScenarioDefinition.category == category)
        if enabled_only:
            stmt = stmt.where(ScenarioDefinition.is_enabled.is_(True))
        stmt = stmt.order_by(ScenarioDefinition.created_at.desc())
        return list(self.session.scalars(stmt).all())

    def get_scenario(
        self, tenant_id: uuid.UUID, scenario_id: uuid.UUID
    ) -> ScenarioDefinition | None:
        stmt = select(ScenarioDefinition).where(
            ScenarioDefinition.tenant_id == tenant_id,
            ScenarioDefinition.id == scenario_id,
        )
        return self.session.scalar(stmt)

    def get_scenario_by_name(
        self, tenant_id: uuid.UUID, name: str
    ) -> ScenarioDefinition | None:
        stmt = select(ScenarioDefinition).where(
            ScenarioDefinition.tenant_id == tenant_id,
            ScenarioDefinition.name == name.strip(),
        )
        return self.session.scalar(stmt)

    def create_scenario(
        self,
        tenant_id: uuid.UUID,
        name: str,
        category: str,
        source_type: str,
        is_enabled: bool,
        created_by_user_id: uuid.UUID,
    ) -> ScenarioDefinition:
        scenario = ScenarioDefinition(
            tenant_id=tenant_id,
            name=name.strip(),
            category=category,
            source_type=source_type,
            is_enabled=is_enabled,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(scenario)
        self.session.flush()
        return scenario

    def list_versions(
        self, tenant_id: uuid.UUID, scenario_id: uuid.UUID
    ) -> list[ScenarioVersion]:
        stmt = (
            select(ScenarioVersion)
            .where(
                ScenarioVersion.tenant_id == tenant_id,
                ScenarioVersion.scenario_id == scenario_id,
            )
            .order_by(ScenarioVersion.version_number.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_version(
        self, tenant_id: uuid.UUID, version_id: uuid.UUID
    ) -> ScenarioVersion | None:
        stmt = select(ScenarioVersion).where(
            ScenarioVersion.tenant_id == tenant_id,
            ScenarioVersion.id == version_id,
        )
        return self.session.scalar(stmt)

    def create_version(
        self,
        tenant_id: uuid.UUID,
        scenario_id: uuid.UUID,
        status: str,
        scenario_payload: dict[str, Any],
        validation_report: dict[str, Any],
        business_configuration_version_id: uuid.UUID | None,
        snapshot_id: uuid.UUID | None,
        provider: str,
        model_name: str | None,
        prompt_version: str | None,
        generation_seed: int | None,
        content_hash: str,
        created_by_user_id: uuid.UUID,
    ) -> ScenarioVersion:
        max_ver = int(
            self.session.scalar(
                select(func.max(ScenarioVersion.version_number)).where(
                    ScenarioVersion.tenant_id == tenant_id,
                    ScenarioVersion.scenario_id == scenario_id,
                )
            )
            or 0
        )
        version = ScenarioVersion(
            tenant_id=tenant_id,
            scenario_id=scenario_id,
            version_number=max_ver + 1,
            status=status,
            scenario_payload=scenario_payload,
            validation_report=validation_report,
            business_configuration_version_id=business_configuration_version_id,
            snapshot_id=snapshot_id,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            generation_seed=generation_seed,
            content_hash=content_hash,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(version)
        self.session.flush()
        return version
