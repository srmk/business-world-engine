"""Tenant-scoped repositories for tenants, memberships, RBAC, and audit logs."""

import uuid
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.modules.identity.models import User
from backend.app.modules.tenants.models import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    Tenant,
    TenantMembership,
)


def set_postgres_tenant_context(session: Session, tenant_id: uuid.UUID) -> None:
    """Bind PostgreSQL session-local tenant_id for Row-Level Security enforcement."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(tenant_id)},
        )


class TenantRepository:
    """Persistence operations for tenants, memberships, and roles."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_tenant_by_id(self, tenant_id: uuid.UUID) -> Tenant | None:
        return self.session.get(Tenant, tenant_id)

    def get_tenant_by_slug(self, slug: str) -> Tenant | None:
        return self.session.scalar(select(Tenant).where(Tenant.slug == slug))

    def create_tenant(self, name: str, slug: str) -> Tenant:
        tenant = Tenant(name=name, slug=slug, status="active")
        self.session.add(tenant)
        self.session.flush()
        return tenant

    def list_user_tenants(self, user_id: uuid.UUID) -> list[tuple[Tenant, Role, TenantMembership]]:
        stmt = (
            select(Tenant, Role, TenantMembership)
            .join(TenantMembership, TenantMembership.tenant_id == Tenant.id)
            .join(Role, Role.id == TenantMembership.role_id)
            .where(
                TenantMembership.user_id == user_id,
                TenantMembership.status == "active",
                Tenant.status == "active",
            )
            .order_by(Tenant.created_at.asc())
        )
        return [(row[0], row[1], row[2]) for row in self.session.execute(stmt).all()]

    def get_active_membership(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[TenantMembership, Role] | None:
        stmt = (
            select(TenantMembership, Role)
            .join(Role, Role.id == TenantMembership.role_id)
            .where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user_id,
                TenantMembership.status == "active",
            )
        )
        row = self.session.execute(stmt).first()
        if row is None:
            return None
        return row[0], row[1]

    def get_membership_by_id(
        self, tenant_id: uuid.UUID, membership_id: uuid.UUID
    ) -> TenantMembership | None:
        stmt = select(TenantMembership).where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.id == membership_id,
        )
        return self.session.scalar(stmt)

    def get_membership_by_user(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID
    ) -> TenantMembership | None:
        stmt = select(TenantMembership).where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user_id,
        )
        return self.session.scalar(stmt)

    def create_membership(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        invited_by_user_id: uuid.UUID | None = None,
    ) -> TenantMembership:
        membership = TenantMembership(
            tenant_id=tenant_id,
            user_id=user_id,
            role_id=role_id,
            status="active",
            invited_by_user_id=invited_by_user_id,
        )
        self.session.add(membership)
        self.session.flush()
        return membership

    def list_members(
        self, tenant_id: uuid.UUID
    ) -> list[tuple[TenantMembership, User, Role]]:
        stmt = (
            select(TenantMembership, User, Role)
            .join(User, User.id == TenantMembership.user_id)
            .join(Role, Role.id == TenantMembership.role_id)
            .where(TenantMembership.tenant_id == tenant_id)
            .order_by(TenantMembership.created_at.asc())
        )
        return [(row[0], row[1], row[2]) for row in self.session.execute(stmt).all()]

    def count_active_admins(self, tenant_id: uuid.UUID) -> int:
        stmt = (
            select(func.count(TenantMembership.id))
            .join(Role, Role.id == TenantMembership.role_id)
            .where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.status == "active",
                Role.name == "tenant_admin",
            )
        )
        return int(self.session.scalar(stmt) or 0)

    def get_role_by_name(self, name: str) -> Role | None:
        return self.session.scalar(select(Role).where(Role.name == name))

    def get_role_permissions(self, role_id: uuid.UUID) -> list[str]:
        stmt = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.code.asc())
        )
        return list(self.session.scalars(stmt).all())

    def list_roles_with_permissions(self) -> list[tuple[Role, list[str]]]:
        roles = list(self.session.scalars(select(Role).order_by(Role.name.asc())).all())
        return [(role, self.get_role_permissions(role.id)) for role in roles]


class AuditLogRepository:
    """Tenant-scoped audit log persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def record(
        self,
        tenant_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        correlation_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            correlation_id=correlation_id,
            details=details or {},
        )
        self.session.add(entry)
        self.session.flush()
        return entry

    def list_for_tenant(self, tenant_id: uuid.UUID, limit: int = 50) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.tenant_id == tenant_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt).all())
