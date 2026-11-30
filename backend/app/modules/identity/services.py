"""Application services for registration, authentication, and session revocation."""

import re
import uuid

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.identity.repositories import SessionRepository, UserRepository
from backend.app.modules.identity.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    MeResponse,
    RegisterRequest,
    UserResponse,
)
from backend.app.modules.identity.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from backend.app.modules.tenants.rbac import ensure_rbac_defaults
from backend.app.modules.tenants.repositories import (
    AuditLogRepository,
    TenantRepository,
    set_postgres_tenant_context,
)
from backend.app.modules.tenants.schemas import TenantSummary

SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def generate_unique_slug(tenant_repo: TenantRepository, name: str) -> str:
    """Create a URL-safe unique tenant slug."""
    base = SLUG_CLEAN_RE.sub("-", name.strip().lower()).strip("-") or "retailer"
    base = base[:100]
    candidate = base
    suffix = 1
    while tenant_repo.get_tenant_by_slug(candidate) is not None:
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


class IdentityService:
    """Handles registration, login, logout, and current-session introspection."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.tenants = TenantRepository(session)
        self.audit = AuditLogRepository(session)

    def register(
        self, payload: RegisterRequest, correlation_id: str | None = None
    ) -> AuthResponse:
        """Register a new user, initial tenant, and tenant_admin membership."""
        if self.users.get_by_email(payload.email) is not None:
            raise ConflictError("An account with this email already exists.")

        roles = ensure_rbac_defaults(self.session)
        admin_role = roles["tenant_admin"]

        user = self.users.create(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
        )
        slug = generate_unique_slug(self.tenants, payload.tenant_name)
        tenant = self.tenants.create_tenant(name=payload.tenant_name.strip(), slug=slug)
        self.tenants.create_membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role_id=admin_role.id,
            invited_by_user_id=user.id,
        )

        set_postgres_tenant_context(self.session, tenant.id)

        session_id = uuid.uuid4()
        token, expires_at = create_access_token(
            settings=self.settings,
            user_id=user.id,
            session_id=session_id,
            tenant_id=tenant.id,
        )
        self.sessions.create(
            session_id=session_id,
            user_id=user.id,
            active_tenant_id=tenant.id,
            expires_at=expires_at,
        )
        self.audit.record(
            tenant_id=tenant.id,
            actor_user_id=user.id,
            action="auth.register",
            resource_type="tenant",
            resource_id=str(tenant.id),
            correlation_id=correlation_id,
            details={"role": admin_role.name},
        )
        self.session.commit()

        permissions = self.tenants.get_role_permissions(admin_role.id)
        return AuthResponse(
            access_token=token,
            expires_at=expires_at,
            user=UserResponse.model_validate(user),
            active_tenant=TenantSummary(
                id=tenant.id,
                name=tenant.name,
                slug=tenant.slug,
                status=tenant.status,
                role_name=admin_role.name,
            ),
            permissions=permissions,
        )

    def login(
        self, payload: LoginRequest, correlation_id: str | None = None
    ) -> AuthResponse:
        """Authenticate user credentials and create a revocable server session."""
        user = self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise UnauthorizedError("Account is disabled.")

        ensure_rbac_defaults(self.session)
        user_tenants = self.tenants.list_user_tenants(user.id)
        if not user_tenants:
            raise ForbiddenError("No active tenant membership found for this user.")

        selected = user_tenants[0]
        if payload.tenant_id is not None:
            match = [item for item in user_tenants if item[0].id == payload.tenant_id]
            if not match:
                raise ForbiddenError("User does not belong to the requested tenant.")
            selected = match[0]

        tenant, role, _ = selected
        set_postgres_tenant_context(self.session, tenant.id)

        session_id = uuid.uuid4()
        token, expires_at = create_access_token(
            settings=self.settings,
            user_id=user.id,
            session_id=session_id,
            tenant_id=tenant.id,
        )
        self.sessions.create(
            session_id=session_id,
            user_id=user.id,
            active_tenant_id=tenant.id,
            expires_at=expires_at,
        )
        self.audit.record(
            tenant_id=tenant.id,
            actor_user_id=user.id,
            action="auth.login",
            resource_type="user_session",
            resource_id=str(session_id),
            correlation_id=correlation_id,
        )
        self.session.commit()

        permissions = self.tenants.get_role_permissions(role.id)
        return AuthResponse(
            access_token=token,
            expires_at=expires_at,
            user=UserResponse.model_validate(user),
            active_tenant=TenantSummary(
                id=tenant.id,
                name=tenant.name,
                slug=tenant.slug,
                status=tenant.status,
                role_name=role.name,
            ),
            permissions=permissions,
        )

    def logout(self, auth: RequestAuthContext) -> LogoutResponse:
        """Revoke the current server-side session so the bearer token cannot be reused."""
        session_record = self.sessions.get_by_id(auth.session_id)
        if session_record is not None and session_record.revoked_at is None:
            self.sessions.revoke(session_record)
            self.audit.record(
                tenant_id=auth.tenant_id,
                actor_user_id=auth.user_id,
                action="auth.logout",
                resource_type="user_session",
                resource_id=str(auth.session_id),
                correlation_id=auth.correlation_id,
            )
            self.session.commit()
        return LogoutResponse()

    def get_me(self, auth: RequestAuthContext) -> MeResponse:
        """Return current user, active tenant, permissions, and accessible tenants."""
        user = self.users.get_by_id(auth.user_id)
        if user is None:
            raise UnauthorizedError("User not found.")

        memberships = self.tenants.list_user_tenants(auth.user_id)
        tenant_summaries = [
            TenantSummary(
                id=tenant.id,
                name=tenant.name,
                slug=tenant.slug,
                status=tenant.status,
                role_name=role.name,
            )
            for tenant, role, _ in memberships
        ]
        active_tenant = TenantSummary(
            id=auth.tenant_id,
            name=auth.tenant_name,
            slug=auth.tenant_slug,
            status="active",
            role_name=auth.role_name,
        )
        return MeResponse(
            user=UserResponse.model_validate(user),
            active_tenant=active_tenant,
            permissions=sorted(auth.permissions),
            tenants=tenant_summaries,
        )
