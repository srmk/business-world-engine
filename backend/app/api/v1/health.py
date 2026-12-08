"""Health, readiness, and safe platform overview endpoints for API v1."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status

from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.telemetry import get_ai_usage_tracker
from backend.app.core.config import Settings, get_settings
from backend.app.database.session import DatabaseManager, DependencyStatus, get_db_manager
from backend.app.schemas.health import (
    AIStatusData,
    DependencyHealthSchema,
    DomainModuleStatus,
    LivenessData,
    PlatformStatusData,
    ReadinessData,
)
from backend.app.schemas.response import ApiResponse, ok_response

router = APIRouter(tags=["health"])

_MODULE_CATALOG: tuple[DomainModuleStatus, ...] = (
    DomainModuleStatus(
        domain="gemini_intelligence",
        layer="intelligence",
        status="active",
        description=(
            "Secure server-side Google Gemini config, structured schema parser, and fallback."
        ),
    ),
    DomainModuleStatus(
        domain="events_bus",
        layer="foundation",
        status="active",
        description="In-process AsyncIO pub/sub event bus for live WebSocket and SSE streaming.",
    ),
    DomainModuleStatus(
        domain="database_sqlite_wal",
        layer="foundation",
        status="active",
        description="Async SQLAlchemy + SQLite WAL persistence with Alembic migration support.",
    ),
    DomainModuleStatus(
        domain="retailers",
        layer="retail_service",
        status="active",
        description="Tenant-isolated retailer, ecommerce channel, and physical store definitions.",
    ),
    DomainModuleStatus(
        domain="products",
        layer="retail_service",
        status="active",
        description="Canonical retail product and variant catalog.",
    ),
    DomainModuleStatus(
        domain="inventory",
        layer="retail_service",
        status="active",
        description="Omnichannel shared stock pool, reservations, and safety buffers.",
    ),
    DomainModuleStatus(
        domain="pricing",
        layer="retail_service",
        status="active",
        description="Channel pricing, cost-basis, and minimum margin floor policies.",
    ),
    DomainModuleStatus(
        domain="promotions",
        layer="retail_service",
        status="active",
        description="Campaign promotions, coupons, and mutual-exclusivity rules.",
    ),
    DomainModuleStatus(
        domain="loyalty",
        layer="retail_service",
        status="active",
        description="Loyalty points earn, redeem, and return clawback ledger.",
    ),
    DomainModuleStatus(
        domain="orders",
        layer="retail_service",
        status="active",
        description="Simulated ecommerce and POS checkout order transactions.",
    ),
    DomainModuleStatus(
        domain="returns",
        layer="retail_service",
        status="active",
        description="Cross-channel return eligibility and idempotent refund processing.",
    ),
    DomainModuleStatus(
        domain="agents",
        layer="runtime",
        status="active",
        description="Gemini-driven autonomous shopper personas and bounded action policies.",
    ),
    DomainModuleStatus(
        domain="simulation",
        layer="runtime",
        status="active",
        description="AsyncIO multi-agent simulation runtime and concurrency barrier orchestrator.",
    ),
    DomainModuleStatus(
        domain="safety",
        layer="verification",
        status="active",
        description="Deterministic business safety invariant engine (no LLM decision-making).",
    ),
    DomainModuleStatus(
        domain="risk",
        layer="verification",
        status="active",
        description="Deterministic financial exposure estimation with formulas and assumptions.",
    ),
    DomainModuleStatus(
        domain="verdict",
        layer="verification",
        status="active",
        description="Deterministic LAUNCH BLOCKED / READY / INCONCLUSIVE gate.",
    ),
    DomainModuleStatus(
        domain="reporting",
        layer="verification",
        status="active",
        description="Evidence timeline and persisted simulation verification report builder.",
    ),
)


def _to_schema(result: DependencyStatus) -> DependencyHealthSchema:
    mapped: Literal["ok", "unavailable", "degraded"] = (
        "ok" if result.status == "ok" else "unavailable"
    )
    return DependencyHealthSchema(
        status=mapped,
        latency_ms=result.latency_ms,
        detail=result.detail,
    )


@router.get(
    "/health",
    response_model=ApiResponse[LivenessData],
    summary="Service liveness check",
    description="Confirm the FastAPI modular monolith process is alive and responding.",
)
async def get_health(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[LivenessData]:
    return ok_response(
        request,
        LivenessData(
            status="ok",
            service=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
            timestamp=datetime.now(UTC),
        ),
    )


@router.get(
    "/health/ready",
    response_model=ApiResponse[ReadinessData],
    summary="Service readiness check",
    description="Verify SQLite database connectivity and safe Gemini configuration posture.",
)
async def get_readiness(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> ApiResponse[ReadinessData]:
    db_status = await db_manager.check_health()
    gemini_cfg = GeminiConfig.from_settings(settings)
    gemini_public = gemini_cfg.public_status()

    gemini_check = DependencyHealthSchema(
        status="ok" if gemini_public.configured else "degraded",
        detail=(
            f"live:{gemini_public.model}"
            if gemini_public.active_mode == "live"
            else "deterministic_fallback"
        ),
    )
    if settings.gemini_mode == "live" and not gemini_public.configured:
        gemini_check = DependencyHealthSchema(
            status="unavailable",
            detail="GEMINI_API_KEY missing while GEMINI_MODE=live",
        )

    is_ready = db_status.status == "ok" and gemini_check.status != "unavailable"
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ok_response(
        request,
        ReadinessData(
            status="ready" if is_ready else "not_ready",
            service=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
            timestamp=datetime.now(UTC),
            checks={
                "database": _to_schema(db_status),
                "gemini": gemini_check,
            },
            gemini=gemini_public,
        ),
    )


@router.get(
    "/system/status",
    response_model=ApiResponse[PlatformStatusData],
    summary="Platform architecture and module status",
    description=(
        "Return non-sensitive runtime architecture metadata, Gemini active mode "
        "(without exposing any API key), and domain module readiness."
    ),
)
async def get_system_status(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[PlatformStatusData]:
    gemini_public = GeminiConfig.from_settings(settings).public_status()
    dialect = "sqlite" if settings.database_url.startswith("sqlite") else "sqlalchemy"
    return ok_response(
        request,
        PlatformStatusData(
            service=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
            database_dialect=dialect,
            gemini=gemini_public,
            domains=list(_MODULE_CATALOG),
        ),
    )


@router.get(
    "/ai/status",
    response_model=ApiResponse[AIStatusData],
    summary="Centralized AI provider configuration and token usage telemetry",
    description="Return Gemini model posture and token accounting without exposing secrets.",
)
async def get_ai_status(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiResponse[AIStatusData]:
    gemini_public = GeminiConfig.from_settings(settings).public_status()
    usage = get_ai_usage_tracker().summary()
    return ok_response(
        request,
        AIStatusData(gemini=gemini_public, usage=usage),
    )
