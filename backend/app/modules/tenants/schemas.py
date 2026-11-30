"""Pydantic schemas for tenants, roles, team management, and audit logs."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TenantSummary(BaseModel):
    """Tenant summary visible to an authenticated member."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    status: str
    role_name: str


class TenantCreateRequest(BaseModel):
    """Request to create an additional tenant owned by the current user."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=255)


class TenantSwitchRequest(BaseModel):
    """Request to switch the active tenant on the current session."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: uuid.UUID


class RoleResponse(BaseModel):
    """Available RBAC role description."""

    id: uuid.UUID
    name: str
    description: str
    permissions: list[str]


class TeamMemberResponse(BaseModel):
    """Team member within the active tenant (never exposes password hashes)."""

    membership_id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role_name: str
    status: str
    created_at: datetime


class TeamMemberCreateRequest(BaseModel):
    """Add or create a team member within the active tenant."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    role_name: Literal["tenant_admin", "retail_operator", "qa_analyst", "viewer"]
    temporary_password: str | None = Field(default=None, min_length=10, max_length=128)


class TeamMemberUpdateRequest(BaseModel):
    """Update a team member's role or status within the active tenant."""

    model_config = ConfigDict(extra="forbid")

    role_name: Literal["tenant_admin", "retail_operator", "qa_analyst", "viewer"] | None = None
    status: Literal["active", "disabled"] | None = None


class AuditLogResponse(BaseModel):
    """Tenant-scoped audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    correlation_id: str | None
    details: dict[str, Any]
    created_at: datetime
