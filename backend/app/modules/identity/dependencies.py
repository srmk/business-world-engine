"""FastAPI authentication, tenant-context, and RBAC permission dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

import structlog
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import ForbiddenError, UnauthorizedError
from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.repositories import SessionRepository, UserRepository
from backend.app.modules.identity.security import decode_access_token
from backend.app.modules.tenants.repositories import (
    TenantRepository,
    set_postgres_tenant_context,
)

_bearer_scheme = HTTPBearer(auto_error=False)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


@dataclass(frozen=True)
class RequestAuthContext:
    """Server-verified identity, tenant boundary, and RBAC permissions for a request."""

    user_id: uuid.UUID
    email: str
    full_name: str
    session_id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_name: str
    tenant_slug: str
    role_name: str
    permissions: frozenset[str]
    correlation_id: str | None = None


def get_current_context(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db_session)],
    x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-ID")] = None,
) -> RequestAuthContext:
    """Authenticate bearer token, verify active session, and enforce server-side tenant scope."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid authorization header.")

    claims = decode_access_token(settings, credentials.credentials)

    session_repo = SessionRepository(db)
    session_record = session_repo.get_by_id(claims.session_id)
    if (
        session_record is None
        or session_record.user_id != claims.user_id
        or session_record.revoked_at is not None
        or _as_utc(session_record.expires_at) <= datetime.now(UTC)
    ):
        raise UnauthorizedError("Session is invalid, expired, or revoked.")

    user_repo = UserRepository(db)
    user = user_repo.get_by_id(claims.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User account is inactive or unavailable.")

    target_tenant_id = session_record.active_tenant_id
    if x_tenant_id is not None:
        try:
            target_tenant_id = uuid.UUID(x_tenant_id.strip())
        except ValueError as exc:
            raise ForbiddenError("Invalid tenant scope requested.") from exc

    tenant_repo = TenantRepository(db)
    tenant = tenant_repo.get_tenant_by_id(target_tenant_id)
    if tenant is None or tenant.status != "active":
        raise ForbiddenError("Tenant is inactive or inaccessible.")

    membership_info = tenant_repo.get_active_membership(target_tenant_id, user.id)
    if membership_info is None:
        raise ForbiddenError("Access denied for the requested tenant.")

    _, role = membership_info
    permissions = frozenset(tenant_repo.get_role_permissions(role.id))

    set_postgres_tenant_context(db, target_tenant_id)

    structlog.contextvars.bind_contextvars(
        tenant_id=str(target_tenant_id),
        user_id=str(user.id),
    )

    correlation_id = getattr(request.state, "correlation_id", None)
    return RequestAuthContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        session_id=session_record.id,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        tenant_slug=tenant.slug,
        role_name=role.name,
        permissions=permissions,
        correlation_id=str(correlation_id) if correlation_id is not None else None,
    )


def require_permission(permission_code: str) -> Callable[[RequestAuthContext], RequestAuthContext]:
    """Dependency factory enforcing that the authenticated member holds a required permission."""

    def _checker(
        auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    ) -> RequestAuthContext:
        if permission_code not in auth.permissions:
            raise ForbiddenError(
                message=f"Missing required permission: {permission_code}"
            )
        return auth

    return _checker
