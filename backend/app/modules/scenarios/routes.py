"""HTTP endpoints for Scenario Engine templates, generation, validation, and library."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ai.providers.base import AIProvider
from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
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
from backend.app.modules.scenarios.services import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


def get_scenario_ai_provider_override() -> AIProvider | None:
    """Dependency hook allowing tests to inject stub/failing AI providers."""
    return None


@router.get(
    "/templates",
    response_model=list[ScenarioTemplateResponse],
    summary="List curated omnichannel scenario templates",
)
def list_scenario_templates(
    _auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[ScenarioTemplateResponse]:
    return ScenarioService(db, settings).list_templates()


@router.get("", response_model=list[ScenarioResponse], summary="List saved scenarios")
def list_scenarios(
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    category: Annotated[str | None, Query()] = None,
    enabled_only: Annotated[bool, Query()] = False,
    validated_only: Annotated[bool, Query()] = False,
) -> list[ScenarioResponse]:
    return ScenarioService(db, settings).list_scenarios(
        auth,
        category=category,
        enabled_only=enabled_only,
        validated_only=validated_only,
    )


@router.post(
    "",
    response_model=ScenarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and validate a scenario manually or from template",
)
def create_scenario(
    payload: ScenarioCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioResponse:
    return ScenarioService(db, settings).create_scenario(auth, payload)


@router.post(
    "/generate",
    response_model=ScenarioGenerateResponse,
    summary="Generate and validate scenarios via deterministic fixture or AI",
)
def generate_scenarios(
    payload: ScenarioGenerateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:generate"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    ai_provider: Annotated[AIProvider | None, Depends(get_scenario_ai_provider_override)],
) -> ScenarioGenerateResponse:
    return ScenarioService(db, settings, ai_provider_override=ai_provider).generate_scenarios(
        auth, payload
    )


@router.get(
    "/{scenario_id}",
    response_model=ScenarioDetailResponse,
    summary="Get scenario details and version history",
)
def get_scenario(
    scenario_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioDetailResponse:
    return ScenarioService(db, settings).get_scenario_detail(auth, scenario_id)


@router.put(
    "/{scenario_id}",
    response_model=ScenarioDetailResponse,
    summary="Validate and save a new version of an existing scenario",
)
def update_scenario(
    scenario_id: uuid.UUID,
    payload: ScenarioUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioDetailResponse:
    return ScenarioService(db, settings).update_scenario(auth, scenario_id, payload)


@router.post(
    "/{scenario_id}/validate",
    response_model=ScenarioVersionResponse,
    summary="Run 6-gate validation against a configuration version and snapshot",
)
def validate_scenario(
    scenario_id: uuid.UUID,
    payload: ScenarioValidateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioVersionResponse:
    return ScenarioService(db, settings).validate_existing(auth, scenario_id, payload)


@router.patch(
    "/{scenario_id}/enabled",
    response_model=ScenarioResponse,
    summary="Enable or disable a scenario in the reusable library",
)
def toggle_scenario_enabled(
    scenario_id: uuid.UUID,
    payload: ScenarioEnableRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("scenarios:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioResponse:
    return ScenarioService(db, settings).set_enabled(auth, scenario_id, payload)
