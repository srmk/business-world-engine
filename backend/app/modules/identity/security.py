"""Password hashing (Argon2) and JWT token issuance/verification."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from backend.app.core.config import Settings
from backend.app.core.exceptions import UnauthorizedError

_PASSWORD_HASHER = PasswordHasher()
_TOKEN_ISSUER = "business-world-engine"  # noqa: S105


@dataclass(frozen=True)
class TokenClaims:
    """Validated JWT claims extracted from a bearer token."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    tenant_id: uuid.UUID
    expires_at: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, plain_password))
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(
    settings: Settings,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> tuple[str, datetime]:
    """Issue a signed JWT bound to a persisted UserSession and active tenant."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "jti": str(session_id),
        "tid": str(tenant_id),
        "iss": _TOKEN_ISSUER,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_access_token(settings: Settings, token: str) -> TokenClaims:
    """Decode and validate a signed JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=_TOKEN_ISSUER,
            options={"require": ["sub", "jti", "tid", "exp", "iat", "iss"]},
        )
        return TokenClaims(
            user_id=uuid.UUID(str(payload["sub"])),
            session_id=uuid.UUID(str(payload["jti"])),
            tenant_id=uuid.UUID(str(payload["tid"])),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise UnauthorizedError(message="Invalid or expired access token.") from exc
