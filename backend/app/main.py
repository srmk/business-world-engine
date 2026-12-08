"""FastAPI application factory and modular monolith entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.agents import agents_router
from backend.app.api.auth import auth_router
from backend.app.api.campaigns import campaigns_router
from backend.app.api.retail import retail_router
from backend.app.api.simulations import simulations_router
from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import Settings, get_settings
from backend.app.core.error_handlers import register_exception_handlers
from backend.app.core.logging import configure_logging
from backend.app.core.middleware import CorrelationIdMiddleware, SecurityHeadersMiddleware
from backend.app.core.rate_limit import RateLimitMiddleware
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.simulation.runtime import SimulationRuntimeManager
from backend.app.events.bus import AsyncEventBus

logger = structlog.get_logger(__name__)

OPENAPI_TAGS = [
    {
        "name": "health",
        "description": "Liveness, SQLite WAL readiness, and safe Gemini configuration status.",
    },
    {
        "name": "retail-catalog",
        "description": "SQLite-backed retailer, stores, products, shared inventory, and campaigns.",
    },
    {
        "name": "campaigns",
        "description": "Plain-English campaign management, parsing interface, and rule storage.",
    },
    {
        "name": "shopper-agents",
        "description": "Gemini Shopper Persona Generator and 20 synthetic SQLite shoppers.",
    },
    {
        "name": "simulations",
        "description": "AsyncIO 20-shopper autonomous simulation runtime, feeds, and cancellation.",
    },
    {
        "name": "retail-services",
        "description": "9 simulated omnichannel retail services (VULNERABLE vs FIXED modes).",
    },
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI modular monolith application."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_json=resolved_settings.log_json,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        db_manager = DatabaseManager(resolved_settings)
        event_bus = AsyncEventBus()
        simulation_manager = SimulationRuntimeManager()
        app_instance.state.db_manager = db_manager
        app_instance.state.event_bus = event_bus
        app_instance.state.simulation_manager = simulation_manager

        await init_database(db_manager)
        async with db_manager.session() as seed_session:
            seed_summary = await seed_urbanstyle_data(seed_session)

        logger.info(
            "app.startup",
            app_name=resolved_settings.app_name,
            app_env=resolved_settings.app_env,
            database_dialect=(
                "sqlite" if resolved_settings.database_url.startswith("sqlite") else "other"
            ),
            seeded_retailer=seed_summary.retailer_code,
            seeded_products=seed_summary.products_count,
            created_new_seed=seed_summary.created_new_retailer,
        )
        try:
            yield
        finally:
            await simulation_manager.shutdown()
            await db_manager.dispose()
            logger.info("app.shutdown", app_name=resolved_settings.app_name)

    expose_docs = resolved_settings.app_env != "production"
    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description=(
            "Gemini-powered Autonomous Omnichannel Retail Simulation & "
            "Business Failure Prevention Platform (Modular Monolith API)."
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url=f"{resolved_settings.api_v1_prefix}/docs" if expose_docs else None,
        redoc_url=f"{resolved_settings.api_v1_prefix}/redoc" if expose_docs else None,
        openapi_url=f"{resolved_settings.api_v1_prefix}/openapi.json" if expose_docs else None,
        lifespan=lifespan,
    )

    application.state.settings = resolved_settings
    application.dependency_overrides[get_settings] = lambda: resolved_settings

    allow_credentials = "*" not in resolved_settings.cors_origins
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Correlation-ID",
            "X-Tenant-ID",
        ],
        expose_headers=["X-Correlation-ID"],
    )
    application.add_middleware(RateLimitMiddleware, settings=resolved_settings)
    application.add_middleware(
        SecurityHeadersMiddleware,
        app_env=resolved_settings.app_env,
        api_prefix=resolved_settings.api_v1_prefix,
    )
    application.add_middleware(CorrelationIdMiddleware)

    register_exception_handlers(application)
    application.include_router(auth_router, prefix="/api")
    application.include_router(campaigns_router, prefix="/api")
    application.include_router(agents_router, prefix="/api")
    application.include_router(simulations_router, prefix="/api")
    application.include_router(retail_router, prefix="/api")
    application.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)

    return application


app = create_app()
