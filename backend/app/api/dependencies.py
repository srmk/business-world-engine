"""Reusable authenticated account dependencies for API routes."""

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import UnauthorizedError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.auth.service import AuthService


async def authenticate_account(
    authorization: str | None,
    db: AsyncSession,
    settings: Settings,
) -> UserAccount:
    """Resolve an active account from a verified bearer token."""
    if not authorization:
        raise UnauthorizedError(message="Missing Authorization bearer token.")
    parts = authorization.split(" ", maxsplit=1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError(message="Invalid Authorization header format.")
    current_user = await AuthService(db, settings).get_current_user(parts[1].strip())
    account = await db.get(UserAccount, current_user.id)
    if account is None or not account.is_active:
        raise UnauthorizedError(message="User account is inactive or unavailable.")
    return account


async def get_authenticated_account(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> UserAccount:
    """FastAPI dependency that authenticates a request against its persisted session."""
    return await authenticate_account(authorization, db, settings)
