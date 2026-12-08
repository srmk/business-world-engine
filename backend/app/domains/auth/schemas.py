"""Pydantic request and response schemas for authentication endpoints."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"\d")
_SYMBOL_RE = re.compile(r"[^A-Za-z0-9]")


class LoginRequest(BaseModel):
    """Email + password sign-in request."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=256)
    remember_me: bool = False


class RegisterRequest(BaseModel):
    """New enterprise operator registration request."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    company_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=10, max_length=256)
    accepted_terms: bool

    @field_validator("full_name", "company_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_policy(cls, value: str) -> str:
        if not (
            _LOWER_RE.search(value)
            and _UPPER_RE.search(value)
            and _DIGIT_RE.search(value)
            and _SYMBOL_RE.search(value)
        ):
            raise ValueError(
                "Password must include uppercase, lowercase, numeric, and symbol characters."
            )
        return value

    @field_validator("accepted_terms")
    @classmethod
    def require_terms(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the Terms and Conditions to create an account.")
        return value


class ForgotPasswordRequest(BaseModel):
    """Password reset link request."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    """Neutral confirmation response avoiding user-enumeration leaks."""

    submitted: bool = True
    email: str
    message: str


class AuthUserResponse(BaseModel):
    """Sanitized authenticated user profile returned to frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    company_name: str
    role: str
    retailer_id: uuid.UUID | None = None
    onboarding_completed: bool
    is_demo: bool


class AuthSessionResponse(BaseModel):
    """Issued bearer token, user profile, and server-determined destination."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    redirect_to: str
    user: AuthUserResponse
