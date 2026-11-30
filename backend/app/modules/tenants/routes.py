"""HTTP endpoints for tenants, RBAC roles, team management, and audit logs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import (
    RequestAuthContext,
    get_current_context,
    require_permission,
)
from backend.app.modules.identity.schemas import AuthResponse
from backend.app.modules.tenants.schemas import (
    AuditLogResponse,
    RoleResponse,
    TeamMemberCreateRequest,
    TeamMemberResponse,
    TeamMemberUpdateRequest,
    TenantCreateRequest,
    TenantSummary,
    TenantSwitchRequest,
)
from backend.app.modules.tenants.services import TeamService, TenantService

router = APIRouter(tags=["tenants-and-team"])


@router.get("/tenants", response_model=list[TenantSummary], summary="List accessible tenants")
def list_tenants(
    auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[TenantSummary]:
    return TenantService(db, settings).list_my_tenants(auth)


@router.post(
    "/tenants",
    response_model=TenantSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new tenant workspace",
)
def create_tenant(
    payload: TenantCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantSummary:
    return TenantService(db, settings).create_tenant(auth, payload)


@router.post(
    "/tenants/switch",
    response_model=AuthResponse,
    summary="Switch active tenant context and rotate session token",
)
def switch_tenant(
    payload: TenantSwitchRequest,
    auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    return TenantService(db, settings).switch_tenant(auth, payload)


@router.get("/roles", response_model=list[RoleResponse], summary="List RBAC roles")
def list_roles(
    _auth: Annotated[RequestAuthContext, Depends(require_permission("team:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[RoleResponse]:
    return TeamService(db).list_roles()


@router.get(
    "/team/members",
    response_model=list[TeamMemberResponse],
    summary="List team members in active tenant",
)
def list_team_members(
    auth: Annotated[RequestAuthContext, Depends(require_permission("team:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[TeamMemberResponse]:
    return TeamService(db).list_members(auth)


@router.post(
    "/team/members",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a team member to active tenant",
)
def add_team_member(
    payload: TeamMemberCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("team:manage"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> TeamMemberResponse:
    return TeamService(db).add_member(auth, payload)


@router.patch(
    "/team/members/{membership_id}",
    response_model=TeamMemberResponse,
    summary="Update team member role or status",
)
def update_team_member(
    membership_id: uuid.UUID,
    payload: TeamMemberUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("team:manage"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> TeamMemberResponse:
    return TeamService(db).update_member(auth, membership_id, payload)


@router.delete(
    "/team/members/{membership_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove team member from active tenant",
)
def remove_team_member(
    membership_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("team:manage"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    TeamService(db).remove_member(auth, membership_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/audit-logs",
    response_model=list[AuditLogResponse],
    summary="List tenant audit logs",
)
def list_audit_logs(
    auth: Annotated[RequestAuthContext, Depends(require_permission("audit:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditLogResponse]:
    return TenantService(db, settings).list_audit_logs(auth, limit=limit)
