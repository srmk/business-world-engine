"""FastAPI endpoints for authentication, registration, password reset, and demo access."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import UnauthorizedError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.schemas import (
    AuthSessionResponse,
    AuthUserResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RegisterRequest,
)
from backend.app.domains.auth.service import AuthService
from backend.app.schemas.response import ApiResponse, ok_response

auth_router = APIRouter(prefix="/auth", tags=["auth"])


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise UnauthorizedError(message="Missing Authorization bearer token.")
    parts = authorization.split(" ", maxsplit=1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError(message="Invalid Authorization header format.")
    return parts[1].strip()


@auth_router.post(
    "/register",
    response_model=ApiResponse[AuthSessionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new enterprise operator account",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[AuthSessionResponse]:
    data = await AuthService(db, settings).register_user(payload)
    return ok_response(request, data)


@auth_router.post(
    "/login",
    response_model=ApiResponse[AuthSessionResponse],
    summary="Authenticate operator with email and password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[AuthSessionResponse]:
    data = await AuthService(db, settings).login_user(payload)
    return ok_response(request, data)


@auth_router.post(
    "/demo",
    response_model=ApiResponse[AuthSessionResponse],
    summary="Issue an authenticated session for the preconfigured UrbanStyle demo",
)
async def demo_login(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[AuthSessionResponse]:
    data = await AuthService(db, settings).login_demo_urbanstyle()
    return ok_response(request, data)


@auth_router.post(
    "/forgot-password",
    response_model=ApiResponse[ForgotPasswordResponse],
    summary="Submit a password reset request",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[ForgotPasswordResponse]:
    data = await AuthService(db, settings).request_password_reset(payload)
    return ok_response(request, data)


@auth_router.get(
    "/me",
    response_model=ApiResponse[AuthUserResponse],
    summary="Validate bearer token and retrieve current authenticated user",
)
async def get_me(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[AuthUserResponse]:
    token = _extract_bearer_token(authorization)
    data = await AuthService(db, settings).get_current_user(token)
    return ok_response(request, data)


@auth_router.post(
    "/logout",
    response_model=ApiResponse[dict[str, bool]],
    summary="Revoke the active authenticated session",
)
async def logout(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[dict[str, bool]]:
    token = _extract_bearer_token(authorization)
    await AuthService(db, settings).logout_session(token)
    return ok_response(request, {"revoked": True})
