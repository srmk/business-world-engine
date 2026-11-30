"""Health and readiness endpoints for API v1."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.db.session import DatabaseManager, DependencyStatus, get_db_manager
from backend.app.infrastructure.redis.client import RedisManager, get_redis_manager

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    """Liveness response schema."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DependencyHealthSchema(BaseModel):
    """Health report for a single backend dependency."""

    status: str
    latency_ms: float | None = None
    detail: str | None = None


class ReadinessResponse(BaseModel):
    """Readiness response schema reporting dependency connectivity."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    checks: dict[str, DependencyHealthSchema]


def _to_schema(result: DependencyStatus) -> DependencyHealthSchema:
    return DependencyHealthSchema(
        status=result.status,
        latency_ms=result.latency_ms,
        detail=result.detail,
    )


@router.get("/health", response_model=LivenessResponse, summary="Service liveness check")
def get_health(settings: Annotated[Settings, Depends(get_settings)]) -> LivenessResponse:
    """Confirm the API process is running."""
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Service readiness check",
)
def get_readiness(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
    redis_manager: Annotated[RedisManager, Depends(get_redis_manager)],
) -> ReadinessResponse:
    """Verify PostgreSQL and Redis dependencies are reachable."""
    db_status = db_manager.check_health()
    redis_status = redis_manager.check_health()

    all_ok = db_status.status == "ok" and redis_status.status == "ok"
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_ok else "not_ready",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
        checks={
            "database": _to_schema(db_status),
            "redis": _to_schema(redis_status),
        },
    )
