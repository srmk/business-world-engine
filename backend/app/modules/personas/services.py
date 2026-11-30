"""Application service for AI Customer Behavior Studio personas."""

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from ai.persona_generator.generator import PersonaGenerationError, PersonaGenerator
from ai.providers.base import AIProvider, AIProviderError
from ai.providers.claude import ClaudeAIProvider
from ai.providers.deterministic import DeterministicFixtureProvider
from ai.schemas.persona import PERSONA_CATEGORY_DESCRIPTIONS
from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationAppError,
)
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.personas.models import CustomerPersona
from backend.app.modules.personas.repositories import PersonaRepository
from backend.app.modules.personas.schemas import (
    PersonaCategoryInfo,
    PersonaCreateRequest,
    PersonaDetailResponse,
    PersonaGenerateRequest,
    PersonaGenerateResponse,
    PersonaResponse,
    PersonaSelectionRequest,
    PersonaUpdateRequest,
    PersonaVersionResponse,
)
from backend.app.modules.tenants.repositories import AuditLogRepository


def _hash_persona(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class PersonaService:
    """Manages customer persona generation, validation, versioning, and selection."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        ai_provider_override: AIProvider | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.ai_provider_override = ai_provider_override
        self.repo = PersonaRepository(session)
        self.audit = AuditLogRepository(session)

    def _to_response(self, persona: CustomerPersona) -> PersonaResponse:
        active_ver = (
            self.repo.get_version(persona.tenant_id, persona.active_version_id)
            if persona.active_version_id
            else None
        )
        return PersonaResponse(
            id=persona.id,
            tenant_id=persona.tenant_id,
            name=persona.name,
            category=persona.category,
            source_type=persona.source_type,
            is_selected=persona.is_selected,
            active_version_id=persona.active_version_id,
            active_version=(
                PersonaVersionResponse.model_validate(active_ver) if active_ver else None
            ),
            created_at=persona.created_at,
            updated_at=persona.updated_at,
        )

    def list_categories(self) -> list[PersonaCategoryInfo]:
        return [
            PersonaCategoryInfo(category=cat, description=desc)
            for cat, desc in PERSONA_CATEGORY_DESCRIPTIONS.items()
        ]

    def list_personas(
        self,
        auth: RequestAuthContext,
        category: str | None = None,
        selected_only: bool = False,
    ) -> list[PersonaResponse]:
        items = self.repo.list_personas(
            auth.tenant_id, category=category, selected_only=selected_only
        )
        return [self._to_response(p) for p in items]

    def get_persona_detail(
        self, auth: RequestAuthContext, persona_id: uuid.UUID
    ) -> PersonaDetailResponse:
        persona = self.repo.get_persona(auth.tenant_id, persona_id)
        if persona is None:
            raise NotFoundError("Customer persona not found.")
        versions = self.repo.list_versions(auth.tenant_id, persona_id)
        base = self._to_response(persona)
        return PersonaDetailResponse(
            **base.model_dump(),
            versions=[PersonaVersionResponse.model_validate(v) for v in versions],
        )

    def create_manual_persona(
        self, auth: RequestAuthContext, payload: PersonaCreateRequest
    ) -> PersonaResponse:
        if self.repo.get_persona_by_name(auth.tenant_id, payload.persona.name) is not None:
            raise ConflictError(f"Persona '{payload.persona.name}' already exists.")

        persona_dict = payload.persona.model_dump(mode="json")
        content_hash = _hash_persona(persona_dict)
        persona = self.repo.create_persona(
            tenant_id=auth.tenant_id,
            name=payload.persona.name,
            category=payload.persona.category,
            source_type="manual",
            is_selected=payload.is_selected,
            created_by_user_id=auth.user_id,
        )
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            persona_id=persona.id,
            persona_payload=persona_dict,
            provider="manual",
            model_name=None,
            prompt_version=None,
            generation_seed=None,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        persona.active_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="persona.created",
            resource_type="customer_persona",
            resource_id=str(persona.id),
            correlation_id=auth.correlation_id,
            details={"category": persona.category, "source_type": "manual"},
        )
        self.session.commit()
        return self._to_response(persona)

    def update_persona(
        self,
        auth: RequestAuthContext,
        persona_id: uuid.UUID,
        payload: PersonaUpdateRequest,
    ) -> PersonaDetailResponse:
        persona = self.repo.get_persona(auth.tenant_id, persona_id)
        if persona is None:
            raise NotFoundError("Customer persona not found.")

        if payload.persona.name.strip() != persona.name:
            existing_other = self.repo.get_persona_by_name(auth.tenant_id, payload.persona.name)
            if existing_other is not None and existing_other.id != persona.id:
                raise ConflictError(f"Persona '{payload.persona.name}' already exists.")
            persona.name = payload.persona.name.strip()

        persona.category = payload.persona.category
        if payload.is_selected is not None:
            persona.is_selected = payload.is_selected

        persona_dict = payload.persona.model_dump(mode="json")
        content_hash = _hash_persona(persona_dict)
        version = self.repo.create_version(
            tenant_id=auth.tenant_id,
            persona_id=persona.id,
            persona_payload=persona_dict,
            provider="manual_edit",
            model_name=None,
            prompt_version=None,
            generation_seed=None,
            content_hash=content_hash,
            created_by_user_id=auth.user_id,
        )
        persona.active_version_id = version.id

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="persona.updated",
            resource_type="customer_persona",
            resource_id=str(persona.id),
            correlation_id=auth.correlation_id,
            details={"version_number": version.version_number},
        )
        self.session.commit()
        return self.get_persona_detail(auth, persona.id)

    def set_selection(
        self,
        auth: RequestAuthContext,
        persona_id: uuid.UUID,
        payload: PersonaSelectionRequest,
    ) -> PersonaResponse:
        persona = self.repo.get_persona(auth.tenant_id, persona_id)
        if persona is None:
            raise NotFoundError("Customer persona not found.")
        persona.is_selected = payload.is_selected
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="persona.selection_updated",
            resource_type="customer_persona",
            resource_id=str(persona.id),
            correlation_id=auth.correlation_id,
            details={"is_selected": payload.is_selected},
        )
        self.session.commit()
        return self._to_response(persona)

    def _resolve_provider(self, payload: PersonaGenerateRequest) -> AIProvider:
        if self.ai_provider_override is not None:
            return self.ai_provider_override
        if payload.mode == "deterministic_fixture":
            seed = payload.seed if payload.seed is not None else 42
            return DeterministicFixtureProvider(
                categories=payload.categories, count=payload.count, seed=seed
            )
        return ClaudeAIProvider(
            api_key=self.settings.anthropic_api_key,
            model=self.settings.anthropic_model,
            timeout_seconds=self.settings.ai_timeout_seconds,
        )

    def generate_personas(
        self, auth: RequestAuthContext, payload: PersonaGenerateRequest
    ) -> PersonaGenerateResponse:
        provider = self._resolve_provider(payload)
        generator = PersonaGenerator(provider)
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
        except PersonaGenerationError as exc:
            raise ValidationAppError(
                message=str(exc),
                code="INVALID_AI_OUTPUT",
            ) from exc

        saved_records: list[PersonaResponse] = []
        if payload.save_to_library:
            source_type = (
                "deterministic_fixture"
                if bundle.provider == "deterministic_fixture"
                else "ai_generated"
            )
            for item in bundle.personas:
                candidate_name = item.name.strip()
                suffix = 1
                while self.repo.get_persona_by_name(auth.tenant_id, candidate_name) is not None:
                    suffix += 1
                    candidate_name = f"{item.name.strip()[:105]} ({suffix})"

                persona_dict = item.model_dump(mode="json")
                persona_dict["name"] = candidate_name
                content_hash = _hash_persona(persona_dict)

                persona = self.repo.create_persona(
                    tenant_id=auth.tenant_id,
                    name=candidate_name,
                    category=item.category,
                    source_type=source_type,
                    is_selected=True,
                    created_by_user_id=auth.user_id,
                )
                version = self.repo.create_version(
                    tenant_id=auth.tenant_id,
                    persona_id=persona.id,
                    persona_payload=persona_dict,
                    provider=bundle.provider,
                    model_name=bundle.model_name,
                    prompt_version=bundle.prompt_version,
                    generation_seed=bundle.generation_seed,
                    content_hash=content_hash,
                    created_by_user_id=auth.user_id,
                )
                persona.active_version_id = version.id
                saved_records.append(self._to_response(persona))

            self.audit.record(
                tenant_id=auth.tenant_id,
                actor_user_id=auth.user_id,
                action="persona.batch_generated",
                resource_type="customer_persona",
                correlation_id=auth.correlation_id,
                details={
                    "provider": bundle.provider,
                    "model_name": bundle.model_name,
                    "prompt_version": bundle.prompt_version,
                    "count": len(saved_records),
                },
            )
            self.session.commit()

        return PersonaGenerateResponse(
            provider=bundle.provider,
            model_name=bundle.model_name,
            prompt_version=bundle.prompt_version,
            generation_seed=bundle.generation_seed,
            saved_to_library=payload.save_to_library,
            generated_personas=bundle.personas,
            saved_records=saved_records,
        )
