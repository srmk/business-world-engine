"""Application service for scenario generation, 6-gate validation, and library."""

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from ai.providers.base import AIProvider, AIProviderError
from ai.providers.claude import ClaudeAIProvider
from ai.providers.deterministic_scenarios import (
    CURATED_SCENARIO_TEMPLATES,
    DeterministicScenarioProvider,
)
from ai.scenario_generator.generator import ScenarioGenerationError, ScenarioGenerator
from ai.scenario_generator.validator import validate_scenario_pipeline
from ai.schemas.scenario import (
    SCENARIO_CATEGORY_DESCRIPTIONS,
    ScenarioPayload,
    ScenarioValidationReport,
)
from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationAppError,
)
from backend.app.modules.canonical_data.repositories import SnapshotRepository
from backend.app.modules.configurations.repositories import ConfigurationRepository
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.scenarios.models import ScenarioDefinition
from backend.app.modules.scenarios.repositories import ScenarioRepository
from backend.app.modules.scenarios.schemas import (
    ScenarioCreateRequest,
    ScenarioDetailResponse,
    ScenarioEnableRequest,
    ScenarioGenerateRequest,
    ScenarioGenerateResponse,
    ScenarioResponse,
    ScenarioTemplateResponse,
    ScenarioUpdateRequest,
    ScenarioValidateRequest,
    ScenarioVersionResponse,
)
from backend.app.modules.tenants.repositories import AuditLogRepository


def _hash_scenario(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class ScenarioService:
    """Manages reusable scenarios, AI/template generation, and 6-gate validation."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        ai_provider_override: AIProvider | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.ai_provider_override = ai_provider_override
        self.repo = ScenarioRepository(session)
        self.configs = ConfigurationRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.audit = AuditLogRepository(session)

    def _to_response(self, scenario: ScenarioDefinition) -> ScenarioResponse:
        active_ver = (
            self.repo.get_version(scenario.tenant_id, scenario.active_version_id)
            if scenario.active_version_id
            else None
        )
        return ScenarioResponse(
            id=scenario.id,
            tenant_id=scenario.tenant_id,
            name=scenario.name,
            category=scenario.category,
            source_type=scenario.source_type,
            is_enabled=scenario.is_enabled,
            active_version_id=scenario.active_version_id,
            active_version=(
                ScenarioVersionResponse.model_validate(active_ver) if active_ver else None
            ),
            created_at=scenario.created_at,
            updated_at=scenario.updated_at,
        )

    def _resolve_validation_context(
        self,
        tenant_id: uuid.UUID,
        config_version_id: uuid.UUID | None,
        snapshot_id: uuid.UUID | None,
    ) -> tuple[str | None, dict[str, Any] | None, dict[str, int] | None]:
        config_status: str | None = None
        config_policy: dict[str, Any] | None = None
        if config_version_id is not None:
            cfg = self.configs.get_version(tenant_id, config_version_id)
            if cfg is None:
                raise NotFoundError("Referenced business configuration version not found.")
            config_status = cfg.status
            config_policy = cfg.policy_payload

        domain_counts: dict[str, int] | None = None
        if snapshot_id is not None:
            snap = self.snapshots.get_by_id(tenant_id, snapshot_id)
            if snap is None:
                raise NotFoundError("Referenced Digital Twin snapshot not found.")
            domain_counts = snap.domain_counts

        return config_status, config_policy, domain_counts

    def _run_validation(
        self,
        tenant_id: uuid.UUID,
        payload: ScenarioPayload | dict[str, Any],
        config_version_id: uuid.UUID | None,
        snapshot_id: uuid.UUID | None,
        require_snapshot_data: bool = False,
    ) -> tuple[ScenarioPayload | None, ScenarioValidationReport]:
        config_status, config_policy, domain_counts = self._resolve_validation_context(
            tenant_id, config_version_id, snapshot_id
        )
        return validate_scenario_pipeline(
            payload,
            config_version_id=str(config_version_id) if config_version_id else None,
            config_status=config_status,
            config_policy=config_policy,
            snapshot_id=str(snapshot_id) if snapshot_id else None,
            snapshot_domain_counts=domain_counts,
            require_snapshot_data=require_snapshot_data,
        )

    def list_templates(self) -> list[ScenarioTemplateResponse]:
        return [
            ScenarioTemplateResponse(
                category=cat,
                description=SCENARIO_CATEGORY_DESCRIPTIONS[cat],
                template=ScenarioPayload.model_validate(tmpl),
            )
            for cat, tmpl in CURATED_SCENARIO_TEMPLATES.items()
        ]

    def list_scenarios(
        self,
        auth: RequestAuthContext,
        category: str | None = None,
        enabled_only: bool = False,
        validated_only: bool = False,
    ) -> list[ScenarioResponse]:
        items = self.repo.list_scenarios(
            auth.tenant_id, category=category, enabled_only=enabled_only
        )
        responses = [self._to_response(item) for item in items]
        if validated_only:
            responses = [
                r
                for r in responses
                if r.active_version is not None and r.active_version.status == "validated"
            ]
        return responses

    def get_scenario_detail(
        self, auth: RequestAuthContext, scenario_id: uuid.UUID
    ) -> ScenarioDetailResponse:
        scenario = self.repo.get_scenario(auth.tenant_id, scenario_id)
        if scenario is None:
            raise NotFoundError("Scenario definition not found.")
        versions = self.repo.list_versions(auth.tenant_id, scenario_id)
        base = self._to_response(scenario)
        return ScenarioDetailResponse(
            **base.model_dump(),
            versions=[ScenarioVersionResponse.model_validate(v) for v in versions],
        )

    def create_scenario(
        self, auth: RequestAuthContext, payload: ScenarioCreateRequest
    ) -> ScenarioResponse:
        if self.repo.get_scenario_by_name(auth.tenant_id, payload.scenario.name) is not None:
            raise ConflictError(f"Scenario '{payload.scenario.name}' already exists.")

        validated_payload, report = self._run_validation(
            auth.tenant_id,
            payload.scenario,
            payload.business_configuration_version_id,
            payload.snapshot_id,
            require_snapshot_data=payload.snapshot_id is not None,
        )
        if not report.passed or validated_payload is None:
            raise ValidationAppError(
                message="Scenario failed validation pipeline.",
                code="SCENARIO_VALIDATION_FAILED",
                details=[g.model_dump() for g in report.gates if not g.passed],
            )

        scenario_dict = validated_payload.model_dump(mode="json")
        content_hash = _hash_scenario(scenario_dict)
        scenario = self.repo.create_scenario(
            tenant_id=auth.tenant_id,
            name=validated_payload.name,
            category=validated_payload.category,
            source_type=payload.source_type,
            is_enabled=payload.is_enabled,
            created_by_user_id=auth.user_id,
        )
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            scenario_id=scenario.id,
            status="validated",
            scenario_payload=scenario_dict,
            validation_report=report.model_dump(mode="json"),
            business_configuration_version_id=payload.business_configuration_version_id,
            snapshot_id=payload.snapshot_id,
            provider=payload.source_type,
            model_name=None,
            prompt_version=None,
            generation_seed=None,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        scenario.active_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="scenario.created",
            resource_type="scenario_definition",
            resource_id=str(scenario.id),
            correlation_id=auth.correlation_id,
            details={"category": scenario.category, "source_type": payload.source_type},
        )
        self.session.commit()
        return self._to_response(scenario)

    def update_scenario(
        self,
        auth: RequestAuthContext,
        scenario_id: uuid.UUID,
        payload: ScenarioUpdateRequest,
    ) -> ScenarioDetailResponse:
        scenario = self.repo.get_scenario(auth.tenant_id, scenario_id)
        if scenario is None:
            raise NotFoundError("Scenario definition not found.")

        if payload.scenario.name.strip() != scenario.name:
            other = self.repo.get_scenario_by_name(auth.tenant_id, payload.scenario.name)
            if other is not None and other.id != scenario.id:
                raise ConflictError(f"Scenario '{payload.scenario.name}' already exists.")
            scenario.name = payload.scenario.name.strip()

        validated_payload, report = self._run_validation(
            auth.tenant_id,
            payload.scenario,
            payload.business_configuration_version_id,
            payload.snapshot_id,
            require_snapshot_data=payload.snapshot_id is not None,
        )
        if not report.passed or validated_payload is None:
            raise ValidationAppError(
                message="Updated scenario failed validation pipeline.",
                code="SCENARIO_VALIDATION_FAILED",
                details=[g.model_dump() for g in report.gates if not g.passed],
            )

        scenario.category = validated_payload.category
        if payload.is_enabled is not None:
            scenario.is_enabled = payload.is_enabled

        scenario_dict = validated_payload.model_dump(mode="json")
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            scenario_id=scenario.id,
            status="validated",
            scenario_payload=scenario_dict,
            validation_report=report.model_dump(mode="json"),
            business_configuration_version_id=payload.business_configuration_version_id,
            snapshot_id=payload.snapshot_id,
            provider="manual_edit",
            model_name=None,
            prompt_version=None,
            generation_seed=None,
            content_hash=_hash_scenario(scenario_dict),
            created_by_user_id=auth.user_id,
        )
        scenario.active_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="scenario.updated",
            resource_type="scenario_definition",
            resource_id=str(scenario.id),
            correlation_id=auth.correlation_id,
            details={"version_number": version.version_number},
        )
        self.session.commit()
        return self.get_scenario_detail(auth, scenario.id)

    def validate_existing(
        self,
        auth: RequestAuthContext,
        scenario_id: uuid.UUID,
        payload: ScenarioValidateRequest,
    ) -> ScenarioVersionResponse:
        scenario = self.repo.get_scenario(auth.tenant_id, scenario_id)
        if scenario is None or scenario.active_version_id is None:
            raise NotFoundError("Scenario definition not found.")
        version = self.repo.get_version(auth.tenant_id, scenario.active_version_id)
        if version is None:
            raise NotFoundError("Scenario version not found.")

        _, report = self._run_validation(
            auth.tenant_id,
            version.scenario_payload,
            payload.business_configuration_version_id,
            payload.snapshot_id,
            require_snapshot_data=payload.require_snapshot_data,
        )
        version.validation_report = report.model_dump(mode="json")
        version.status = "validated" if report.passed else "rejected"
        version.business_configuration_version_id = payload.business_configuration_version_id
        version.snapshot_id = payload.snapshot_id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="scenario.validated",
            resource_type="scenario_version",
            resource_id=str(version.id),
            correlation_id=auth.correlation_id,
            details={"passed": report.passed, "status": version.status},
        )
        self.session.commit()
        return ScenarioVersionResponse.model_validate(version)

    def set_enabled(
        self,
        auth: RequestAuthContext,
        scenario_id: uuid.UUID,
        payload: ScenarioEnableRequest,
    ) -> ScenarioResponse:
        scenario = self.repo.get_scenario(auth.tenant_id, scenario_id)
        if scenario is None:
            raise NotFoundError("Scenario definition not found.")
        scenario.is_enabled = payload.is_enabled
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="scenario.enabled_toggled",
            resource_type="scenario_definition",
            resource_id=str(scenario.id),
            correlation_id=auth.correlation_id,
            details={"is_enabled": payload.is_enabled},
        )
        self.session.commit()
        return self._to_response(scenario)

    def _resolve_provider(self, payload: ScenarioGenerateRequest) -> AIProvider:
        if self.ai_provider_override is not None:
            return self.ai_provider_override
        if payload.mode == "deterministic_fixture":
            seed = payload.seed if payload.seed is not None else 42
            return DeterministicScenarioProvider(
                categories=payload.categories, count=payload.count, seed=seed
            )
        return ClaudeAIProvider(
            api_key=self.settings.anthropic_api_key,
            model=self.settings.anthropic_model,
            timeout_seconds=self.settings.ai_timeout_seconds,
        )

    def generate_scenarios(
        self, auth: RequestAuthContext, payload: ScenarioGenerateRequest
    ) -> ScenarioGenerateResponse:
        provider = self._resolve_provider(payload)
        generator = ScenarioGenerator(provider)
        effective_seed = (
            payload.seed
            if payload.seed is not None
            else (42 if payload.mode == "deterministic_fixture" else None)
        )

        try:
            bundle = generator.generate(
                categories=payload.categories,
                count=payload.count,
                retailer_context=payload.retailer_context,
                seed=effective_seed,
            )
        except AIProviderError as exc:
            raise ServiceUnavailableError(
                message=str(exc),
                code="AI_PROVIDER_UNAVAILABLE",
            ) from exc
        except ScenarioGenerationError as exc:
            raise ValidationAppError(
                message=str(exc),
                code="INVALID_AI_OUTPUT",
            ) from exc

        reports: list[ScenarioValidationReport] = []
        for item in bundle.scenarios:
            _, report = self._run_validation(
                auth.tenant_id,
                item,
                payload.business_configuration_version_id,
                payload.snapshot_id,
                require_snapshot_data=payload.snapshot_id is not None,
            )
            if not report.passed:
                raise ValidationAppError(
                    message=f"Generated scenario '{item.name}' failed validation gates.",
                    code="SCENARIO_VALIDATION_FAILED",
                    details=[g.model_dump() for g in report.gates if not g.passed],
                )
            reports.append(report)

        saved_records: list[ScenarioResponse] = []
        if payload.save_to_library:
            source_type = (
                "deterministic_fixture"
                if bundle.provider == "deterministic_fixture"
                else "ai_generated"
            )
            for item, report in zip(bundle.scenarios, reports, strict=True):
                candidate_name = item.name.strip()
                suffix = 1
                while self.repo.get_scenario_by_name(auth.tenant_id, candidate_name) is not None:
                    suffix += 1
                    candidate_name = f"{item.name.strip()[:180]} ({suffix})"

                scenario_dict = item.model_dump(mode="json")
                scenario_dict["name"] = candidate_name
                scenario = self.repo.create_scenario(
                    tenant_id=auth.tenant_id,
                    name=candidate_name,
                    category=item.category,
                    source_type=source_type,
                    is_enabled=True,
                    created_by_user_id=auth.user_id,
                )
                version = self.repo.create_version(
                    tenant_id=auth.tenant_id,
                    scenario_id=scenario.id,
                    status="validated",
                    scenario_payload=scenario_dict,
                    validation_report=report.model_dump(mode="json"),
                    business_configuration_version_id=payload.business_configuration_version_id,
                    snapshot_id=payload.snapshot_id,
                    provider=bundle.provider,
                    model_name=bundle.model_name,
                    prompt_version=bundle.prompt_version,
                    generation_seed=bundle.generation_seed,
                    content_hash=_hash_scenario(scenario_dict),
                    created_by_user_id=auth.user_id,
                )
                scenario.active_version_id = version.id
                saved_records.append(self._to_response(scenario))

            self.audit.record(
                tenant_id=auth.tenant_id,
                actor_user_id=auth.user_id,
                action="scenario.batch_generated",
                resource_type="scenario_definition",
                correlation_id=auth.correlation_id,
                details={
                    "provider": bundle.provider,
                    "count": len(saved_records),
                },
            )
            self.session.commit()

        return ScenarioGenerateResponse(
            provider=bundle.provider,
            model_name=bundle.model_name,
            prompt_version=bundle.prompt_version,
            generation_seed=bundle.generation_seed,
            saved_to_library=payload.save_to_library,
            generated_scenarios=bundle.scenarios,
            validation_reports=reports,
            saved_records=saved_records,
        )
