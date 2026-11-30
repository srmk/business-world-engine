"""HTTP endpoints for findings management, AI explanations, and isolated retesting."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ai.providers.base import AIProvider
from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import DatabaseManager, get_db_manager, get_db_session
from backend.app.modules.findings.schemas import (
    FindingDetailResponse,
    FindingExplainRequest,
    FindingRetestRequest,
    FindingRetestResponse,
    FindingStatusUpdateRequest,
    FindingSummaryResponse,
)
from backend.app.modules.findings.services import FindingsService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(prefix="/findings", tags=["findings"])


def get_root_cause_ai_provider_override() -> AIProvider | None:
    """Dependency hook allowing tests to inject stub/failing AI providers."""
    return None


@router.get("", response_model=list[FindingSummaryResponse], summary="List and filter findings")
def list_findings(
    auth: Annotated[RequestAuthContext, Depends(require_permission("findings:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    severity: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    invariant_id: Annotated[str | None, Query()] = None,
    simulation_run_id: Annotated[uuid.UUID | None, Query()] = None,
    campaign_version_id: Annotated[uuid.UUID | None, Query()] = None,
    sku: Annotated[str | None, Query()] = None,
    channel_code: Annotated[str | None, Query()] = None,
) -> list[FindingSummaryResponse]:
    return FindingsService(db, settings).list_findings(
        auth,
        severity=severity,
        status=status,
        category=category,
        invariant_id=invariant_id,
        simulation_run_id=simulation_run_id,
        campaign_version_id=campaign_version_id,
        sku=sku,
        channel_code=channel_code,
    )


@router.get(
    "/{finding_id}",
    response_model=FindingDetailResponse,
    summary="Get finding details, evidence timeline, and retest history",
)
def get_finding(
    finding_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("findings:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FindingDetailResponse:
    return FindingsService(db, settings).get_finding_detail(auth, finding_id)


@router.patch(
    "/{finding_id}/status",
    response_model=FindingDetailResponse,
    summary="Update finding triage or resolution status",
)
def update_finding_status(
    finding_id: uuid.UUID,
    payload: FindingStatusUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("findings:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FindingDetailResponse:
    return FindingsService(db, settings).update_status(auth, finding_id, payload)


@router.post(
    "/{finding_id}/explain",
    response_model=FindingDetailResponse,
    summary="Generate evidence-grounded AI root-cause explanation",
)
def explain_finding(
    finding_id: uuid.UUID,
    payload: FindingExplainRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("findings:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    ai_provider: Annotated[AIProvider | None, Depends(get_root_cause_ai_provider_override)],
) -> FindingDetailResponse:
    return FindingsService(db, settings, ai_provider_override=ai_provider).explain_finding(
        auth, finding_id, payload
    )


@router.post(
    "/{finding_id}/retest",
    response_model=FindingRetestResponse,
    summary="Retest a finding in a fresh isolated Digital Twin",
)
def retest_finding(
    finding_id: uuid.UUID,
    payload: FindingRetestRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("findings:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> FindingRetestResponse:
    return FindingsService(db, settings, session_factory=db_manager.session).retest_finding(
        auth, finding_id, payload
    )
