"""HTTP endpoints for AI Customer Behavior Studio personas."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ai.providers.base import AIProvider
from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.personas.schemas import (
    PersonaCategoryInfo,
    PersonaCreateRequest,
    PersonaDetailResponse,
    PersonaGenerateRequest,
    PersonaGenerateResponse,
    PersonaResponse,
    PersonaSelectionRequest,
    PersonaUpdateRequest,
)
from backend.app.modules.personas.services import PersonaService

router = APIRouter(prefix="/personas", tags=["personas"])


def get_ai_provider_override() -> AIProvider | None:
    """Dependency hook allowing tests to inject stub/failing AI providers."""
    return None


@router.get(
    "/categories",
    response_model=list[PersonaCategoryInfo],
    summary="List supported shopping behavior persona categories",
)
def list_persona_categories(
    _auth: Annotated[RequestAuthContext, Depends(require_permission("personas:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[PersonaCategoryInfo]:
    return PersonaService(db, settings).list_categories()


@router.get("", response_model=list[PersonaResponse], summary="List saved customer personas")
def list_personas(
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    category: Annotated[str | None, Query()] = None,
    selected_only: Annotated[bool, Query()] = False,
) -> list[PersonaResponse]:
    return PersonaService(db, settings).list_personas(
        auth, category=category, selected_only=selected_only
    )


@router.post(
    "",
    response_model=PersonaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer persona manually",
)
def create_persona(
    payload: PersonaCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PersonaResponse:
    return PersonaService(db, settings).create_manual_persona(auth, payload)


@router.post(
    "/generate",
    response_model=PersonaGenerateResponse,
    summary="Generate structured behavioral personas via deterministic fixture or AI",
)
def generate_personas(
    payload: PersonaGenerateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:generate"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    ai_provider: Annotated[AIProvider | None, Depends(get_ai_provider_override)],
) -> PersonaGenerateResponse:
    return PersonaService(db, settings, ai_provider_override=ai_provider).generate_personas(
        auth, payload
    )


@router.get(
    "/{persona_id}",
    response_model=PersonaDetailResponse,
    summary="Get persona details and version history",
)
def get_persona(
    persona_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PersonaDetailResponse:
    return PersonaService(db, settings).get_persona_detail(auth, persona_id)


@router.put(
    "/{persona_id}",
    response_model=PersonaDetailResponse,
    summary="Create a new version of an existing persona",
)
def update_persona(
    persona_id: uuid.UUID,
    payload: PersonaUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PersonaDetailResponse:
    return PersonaService(db, settings).update_persona(auth, persona_id, payload)


@router.patch(
    "/{persona_id}/selection",
    response_model=PersonaResponse,
    summary="Toggle persona selection for upcoming simulation runs",
)
def update_persona_selection(
    persona_id: uuid.UUID,
    payload: PersonaSelectionRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("personas:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PersonaResponse:
    return PersonaService(db, settings).set_selection(auth, persona_id, payload)
