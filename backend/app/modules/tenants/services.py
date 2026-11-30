"""Application services for tenants, tenant switching, team RBAC, and audit logs."""

import secrets
import uuid

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.identity.repositories import SessionRepository, UserRepository
from backend.app.modules.identity.schemas import AuthResponse, UserResponse
from backend.app.modules.identity.security import create_access_token, hash_password
from backend.app.modules.identity.services import generate_unique_slug
from backend.app.modules.tenants.rbac import ensure_rbac_defaults
from backend.app.modules.tenants.repositories import (
    AuditLogRepository,
    TenantRepository,
    set_postgres_tenant_context,
)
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


class TenantService:
    """Tenant creation, listing, switching, and audit log viewing."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.tenants = TenantRepository(session)
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.audit = AuditLogRepository(session)

    def list_my_tenants(self, auth: RequestAuthContext) -> list[TenantSummary]:
        rows = self.tenants.list_user_tenants(auth.user_id)
        return [
            TenantSummary(
                id=tenant.id,
                name=tenant.name,
                slug=tenant.slug,
                status=tenant.status,
                role_name=role.name,
            )
            for tenant, role, _ in rows
        ]

    def create_tenant(
        self, auth: RequestAuthContext, payload: TenantCreateRequest
    ) -> TenantSummary:
        roles = ensure_rbac_defaults(self.session)
        admin_role = roles["tenant_admin"]
        slug = generate_unique_slug(self.tenants, payload.name)
        tenant = self.tenants.create_tenant(name=payload.name.strip(), slug=slug)
        self.tenants.create_membership(
            tenant_id=tenant.id,
            user_id=auth.user_id,
            role_id=admin_role.id,
            invited_by_user_id=auth.user_id,
        )
        set_postgres_tenant_context(self.session, tenant.id)
        self.audit.record(
            tenant_id=tenant.id,
            actor_user_id=auth.user_id,
            action="tenant.created",
            resource_type="tenant",
            resource_id=str(tenant.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        return TenantSummary(
            id=tenant.id,
            name=tenant.name,
            slug=tenant.slug,
            status=tenant.status,
            role_name=admin_role.name,
        )

    def switch_tenant(
        self, auth: RequestAuthContext, payload: TenantSwitchRequest
    ) -> AuthResponse:
        tenant = self.tenants.get_tenant_by_id(payload.tenant_id)
        if tenant is None or tenant.status != "active":
            raise NotFoundError("Tenant not found.")

        membership_info = self.tenants.get_active_membership(tenant.id, auth.user_id)
        if membership_info is None:
            raise ForbiddenError("You do not belong to the requested tenant.")

        _, role = membership_info
        user = self.users.get_by_id(auth.user_id)
        if user is None:
            raise NotFoundError("User not found.")

        old_session = self.sessions.get_by_id(auth.session_id)
        if old_session is not None and old_session.revoked_at is None:
            self.sessions.revoke(old_session)

        set_postgres_tenant_context(self.session, tenant.id)
        new_session_id = uuid.uuid4()
        token, expires_at = create_access_token(
            settings=self.settings,
            user_id=user.id,
            session_id=new_session_id,
            tenant_id=tenant.id,
        )
        self.sessions.create(
            session_id=new_session_id,
            user_id=user.id,
            active_tenant_id=tenant.id,
            expires_at=expires_at,
        )
        self.audit.record(
            tenant_id=tenant.id,
            actor_user_id=user.id,
            action="tenant.switched",
            resource_type="tenant",
            resource_id=str(tenant.id),
            correlation_id=auth.correlation_id,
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

    def list_audit_logs(self, auth: RequestAuthContext, limit: int = 50) -> list[AuditLogResponse]:
        entries = self.audit.list_for_tenant(auth.tenant_id, limit=limit)
        return [AuditLogResponse.model_validate(entry) for entry in entries]


class TeamService:
    """Tenant-scoped RBAC team-member management."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.tenants = TenantRepository(session)
        self.users = UserRepository(session)
        self.audit = AuditLogRepository(session)

    def list_roles(self) -> list[RoleResponse]:
        ensure_rbac_defaults(self.session)
        roles_with_perms = self.tenants.list_roles_with_permissions()
        return [
            RoleResponse(
                id=role.id,
                name=role.name,
                description=role.description,
                permissions=perms,
            )
            for role, perms in roles_with_perms
        ]

    def list_members(self, auth: RequestAuthContext) -> list[TeamMemberResponse]:
        rows = self.tenants.list_members(auth.tenant_id)
        return [
            TeamMemberResponse(
                membership_id=membership.id,
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                role_name=role.name,
                status=membership.status,
                created_at=membership.created_at,
            )
            for membership, user, role in rows
        ]

    def add_member(
        self, auth: RequestAuthContext, payload: TeamMemberCreateRequest
    ) -> TeamMemberResponse:
        roles = ensure_rbac_defaults(self.session)
        target_role = roles.get(payload.role_name)
        if target_role is None:
            raise NotFoundError("Requested role not found.")

        user = self.users.get_by_email(payload.email)
        if user is None:
            raw_password = payload.temporary_password or secrets.token_urlsafe(24)
            user = self.users.create(
                email=payload.email,
                full_name=payload.full_name,
                password_hash=hash_password(raw_password),
            )
        elif self.tenants.get_membership_by_user(auth.tenant_id, user.id) is not None:
            raise ConflictError("User is already a member of this tenant.")

        membership = self.tenants.create_membership(
            tenant_id=auth.tenant_id,
            user_id=user.id,
            role_id=target_role.id,
            invited_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="team.member_added",
            resource_type="tenant_membership",
            resource_id=str(membership.id),
            correlation_id=auth.correlation_id,
            details={"member_user_id": str(user.id), "role": target_role.name},
        )
        self.session.commit()

        return TeamMemberResponse(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role_name=target_role.name,
            status=membership.status,
            created_at=membership.created_at,
        )

    def update_member(
        self,
        auth: RequestAuthContext,
        membership_id: uuid.UUID,
        payload: TeamMemberUpdateRequest,
    ) -> TeamMemberResponse:
        membership = self.tenants.get_membership_by_id(auth.tenant_id, membership_id)
        if membership is None:
            raise NotFoundError("Team member not found in this tenant.")

        current_role = self.session.get(
            type(ensure_rbac_defaults(self.session)["tenant_admin"]), membership.role_id
        )
        current_role_name = current_role.name if current_role is not None else ""

        new_role_name = payload.role_name or current_role_name
        new_status = payload.status or membership.status

        if (
            current_role_name == "tenant_admin"
            and membership.status == "active"
            and (new_role_name != "tenant_admin" or new_status != "active")
            and self.tenants.count_active_admins(auth.tenant_id) <= 1
        ):
            raise ConflictError("Tenant must retain at least one active administrator.")

        if payload.role_name is not None:
            roles = ensure_rbac_defaults(self.session)
            role_obj = roles.get(payload.role_name)
            if role_obj is None:
                raise NotFoundError("Requested role not found.")
            membership.role_id = role_obj.id
            new_role_name = role_obj.name

        if payload.status is not None:
            membership.status = payload.status

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="team.member_updated",
            resource_type="tenant_membership",
            resource_id=str(membership.id),
            correlation_id=auth.correlation_id,
            details={"role": new_role_name, "status": membership.status},
        )
        self.session.commit()

        user = self.users.get_by_id(membership.user_id)
        if user is None:
            raise NotFoundError("Member user not found.")

        return TeamMemberResponse(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role_name=new_role_name,
            status=membership.status,
            created_at=membership.created_at,
        )

    def remove_member(self, auth: RequestAuthContext, membership_id: uuid.UUID) -> None:
        membership = self.tenants.get_membership_by_id(auth.tenant_id, membership_id)
        if membership is None:
            raise NotFoundError("Team member not found in this tenant.")

        roles = ensure_rbac_defaults(self.session)
        admin_role = roles["tenant_admin"]
        if (
            membership.role_id == admin_role.id
            and membership.status == "active"
            and self.tenants.count_active_admins(auth.tenant_id) <= 1
        ):
            raise ConflictError("Cannot remove the sole active tenant administrator.")

        self.session.delete(membership)
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="team.member_removed",
            resource_type="tenant_membership",
            resource_id=str(membership_id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
