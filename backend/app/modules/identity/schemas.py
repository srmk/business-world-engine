"""Pydantic schemas for authentication and user context (never exposes secrets)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.app.modules.tenants.schemas import TenantSummary


class UserResponse(BaseModel):
    """Public user representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool


class RegisterRequest(BaseModel):
    """Registration payload creating user, initial tenant, and admin membership."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    tenant_name: str = Field(min_length=2, max_length=255)


class LoginRequest(BaseModel):
    """Email + password authentication payload."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    tenant_id: uuid.UUID | None = None


class AuthResponse(BaseModel):
    """Authentication response returning bearer token and active tenant context."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_at: datetime
    user: UserResponse
    active_tenant: TenantSummary
    permissions: list[str]


class MeResponse(BaseModel):
    """Current authenticated user, active tenant, permissions, and memberships."""

    user: UserResponse
    active_tenant: TenantSummary
    permissions: list[str]
    tenants: list[TenantSummary]


class LogoutResponse(BaseModel):
    """Session revocation confirmation."""

    status: str = "logged_out"
