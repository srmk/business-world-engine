"""HTTP endpoints for authentication and session management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import RequestAuthContext, get_current_context
from backend.app.modules.identity.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    MeResponse,
    RegisterRequest,
)
from backend.app.modules.identity.services import IdentityService

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register user and initial retailer tenant",
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    correlation_id = getattr(request.state, "correlation_id", None)
    return IdentityService(db, settings).register(payload, correlation_id=correlation_id)


@router.post("/login", response_model=AuthResponse, summary="Authenticate and issue session token")
def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    correlation_id = getattr(request.state, "correlation_id", None)
    return IdentityService(db, settings).login(payload, correlation_id=correlation_id)


@router.post("/logout", response_model=LogoutResponse, summary="Revoke active session token")
def logout(
    auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LogoutResponse:
    return IdentityService(db, settings).logout(auth)


@router.get("/me", response_model=MeResponse, summary="Get authenticated user and tenant context")
def get_me(
    auth: Annotated[RequestAuthContext, Depends(get_current_context)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MeResponse:
    return IdentityService(db, settings).get_me(auth)
