"""HTTP endpoints for isolated Digital Twin creation, commands, execution, and traces."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import DatabaseManager, get_db_manager, get_db_session
from backend.app.modules.digital_twin.schemas import (
    AuditRunDetailResponse,
    AuditRunSummaryResponse,
    ExecuteCommandRequest,
    ExecuteScenarioRequest,
    ExecuteScenarioResponse,
    TwinCreateRequest,
    TwinInventoryResponse,
    TwinOrderResponse,
    TwinTraceEventResponse,
    TwinWorkspaceResponse,
)
from backend.app.modules.digital_twin.services import DigitalTwinService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from simulation.commands.schemas import CommandExecutionResult

router = APIRouter(prefix="/digital-twins", tags=["digital-twins"])


@router.get("", response_model=list[TwinWorkspaceResponse], summary="List Digital Twins")
def list_digital_twins(
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[TwinWorkspaceResponse]:
    return DigitalTwinService(db).list_workspaces(auth)


@router.post(
    "",
    response_model=TwinWorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an isolated Digital Twin from snapshot and configuration version",
)
def create_digital_twin(
    payload: TwinCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> TwinWorkspaceResponse:
    return DigitalTwinService(db).create_workspace(auth, payload)


@router.get(
    "/{twin_id}",
    response_model=TwinWorkspaceResponse,
    summary="Get Digital Twin state and hash",
)
def get_digital_twin(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> TwinWorkspaceResponse:
    return DigitalTwinService(db).get_workspace(auth, twin_id)


@router.post(
    "/{twin_id}/reset",
    response_model=TwinWorkspaceResponse,
    summary="Reset Digital Twin mutable state back to snapshot baseline",
)
def reset_digital_twin(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> TwinWorkspaceResponse:
    return DigitalTwinService(db).reset_workspace(auth, twin_id)


@router.post(
    "/{twin_id}/commands",
    response_model=CommandExecutionResult,
    summary="Execute a single allowlisted command inside the Digital Twin",
)
def execute_digital_twin_command(
    twin_id: uuid.UUID,
    payload: ExecuteCommandRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> object:
    return DigitalTwinService(db, session_factory=db_manager.session).execute_command(
        auth, twin_id, payload
    )


@router.post(
    "/{twin_id}/execute-scenario",
    response_model=ExecuteScenarioResponse,
    summary="Execute a validated scenario deterministically inside the Digital Twin",
)
def execute_digital_twin_scenario(
    twin_id: uuid.UUID,
    payload: ExecuteScenarioRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> ExecuteScenarioResponse:
    return DigitalTwinService(db, session_factory=db_manager.session).execute_scenario(
        auth, twin_id, payload
    )


@router.get(
    "/{twin_id}/inventory",
    response_model=list[TwinInventoryResponse],
    summary="List Digital Twin inventory positions",
)
def list_digital_twin_inventory(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[TwinInventoryResponse]:
    return DigitalTwinService(db).list_inventory(auth, twin_id)


@router.get(
    "/{twin_id}/orders",
    response_model=list[TwinOrderResponse],
    summary="List Digital Twin simulated orders",
)
def list_digital_twin_orders(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[TwinOrderResponse]:
    return DigitalTwinService(db).list_orders(auth, twin_id)


@router.get(
    "/{twin_id}/traces",
    response_model=list[TwinTraceEventResponse],
    summary="List Digital Twin event and transaction traces",
)
def list_digital_twin_traces(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[TwinTraceEventResponse]:
    return DigitalTwinService(db).list_traces(auth, twin_id, limit=limit)


@router.post(
    "/{twin_id}/audit",
    response_model=AuditRunDetailResponse,
    summary="Run deterministic invariant audit across Digital Twin state and traces",
)
def audit_digital_twin(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> AuditRunDetailResponse:
    return DigitalTwinService(db).run_audit(auth, twin_id)


@router.get(
    "/{twin_id}/audits",
    response_model=list[AuditRunSummaryResponse],
    summary="List deterministic invariant audit runs for a Digital Twin",
)
def list_digital_twin_audits(
    twin_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[AuditRunSummaryResponse]:
    return DigitalTwinService(db).list_audits(auth, twin_id)


@router.get(
    "/{twin_id}/audits/{audit_run_id}",
    response_model=AuditRunDetailResponse,
    summary="Get full invariant results and findings for an audit run",
)
def get_digital_twin_audit_detail(
    twin_id: uuid.UUID,
    audit_run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> AuditRunDetailResponse:
    return DigitalTwinService(db).get_audit_detail(auth, twin_id, audit_run_id)
