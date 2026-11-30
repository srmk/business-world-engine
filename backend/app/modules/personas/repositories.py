"""Tenant-scoped repositories for CustomerPersona and PersonaVersion."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.personas.models import CustomerPersona, PersonaVersion


class PersonaRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_personas(
        self,
        tenant_id: uuid.UUID,
        category: str | None = None,
        selected_only: bool = False,
    ) -> list[CustomerPersona]:
        stmt = select(CustomerPersona).where(CustomerPersona.tenant_id == tenant_id)
        if category is not None:
            stmt = stmt.where(CustomerPersona.category == category)
        if selected_only:
            stmt = stmt.where(CustomerPersona.is_selected.is_(True))
        stmt = stmt.order_by(CustomerPersona.created_at.desc())
        return list(self.session.scalars(stmt).all())

    def get_persona(
        self, tenant_id: uuid.UUID, persona_id: uuid.UUID
    ) -> CustomerPersona | None:
        stmt = select(CustomerPersona).where(
            CustomerPersona.tenant_id == tenant_id,
            CustomerPersona.id == persona_id,
        )
        return self.session.scalar(stmt)

    def get_persona_by_name(self, tenant_id: uuid.UUID, name: str) -> CustomerPersona | None:
        stmt = select(CustomerPersona).where(
            CustomerPersona.tenant_id == tenant_id,
            CustomerPersona.name == name.strip(),
        )
        return self.session.scalar(stmt)

    def create_persona(
        self,
        tenant_id: uuid.UUID,
        name: str,
        category: str,
        source_type: str,
        is_selected: bool,
        created_by_user_id: uuid.UUID,
    ) -> CustomerPersona:
        persona = CustomerPersona(
            tenant_id=tenant_id,
            name=name.strip(),
            category=category,
            source_type=source_type,
            is_selected=is_selected,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(persona)
        self.session.flush()
        return persona

    def list_versions(
        self, tenant_id: uuid.UUID, persona_id: uuid.UUID
    ) -> list[PersonaVersion]:
        stmt = (
            select(PersonaVersion)
            .where(
                PersonaVersion.tenant_id == tenant_id,
                PersonaVersion.persona_id == persona_id,
            )
            .order_by(PersonaVersion.version_number.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_version(
        self, tenant_id: uuid.UUID, version_id: uuid.UUID
    ) -> PersonaVersion | None:
        stmt = select(PersonaVersion).where(
            PersonaVersion.tenant_id == tenant_id,
            PersonaVersion.id == version_id,
        )
        return self.session.scalar(stmt)

    def create_version(
        self,
        tenant_id: uuid.UUID,
        persona_id: uuid.UUID,
        persona_payload: dict[str, Any],
        provider: str,
        model_name: str | None,
        prompt_version: str | None,
        generation_seed: int | None,
        content_hash: str,
        created_by_user_id: uuid.UUID,
    ) -> PersonaVersion:
        max_ver = int(
            self.session.scalar(
                select(func.max(PersonaVersion.version_number)).where(
                    PersonaVersion.tenant_id == tenant_id,
                    PersonaVersion.persona_id == persona_id,
                )
            )
            or 0
        )
        version = PersonaVersion(
            tenant_id=tenant_id,
            persona_id=persona_id,
            version_number=max_ver + 1,
            status="approved",
            persona_payload=persona_payload,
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
