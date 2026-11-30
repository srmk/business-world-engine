"""FastAPI application factory and entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import Settings, get_settings
from backend.app.core.error_handlers import register_exception_handlers
from backend.app.core.logging import configure_logging
from backend.app.core.middleware import CorrelationIdMiddleware, SecurityHeadersMiddleware
from backend.app.core.rate_limit import RateLimitMiddleware
from backend.app.infrastructure.db.session import DatabaseManager
from backend.app.infrastructure.redis.client import RedisManager

logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_json=resolved_settings.log_json,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        db_manager = DatabaseManager(resolved_settings)
        redis_manager = RedisManager(resolved_settings)
        app_instance.state.db_manager = db_manager
        app_instance.state.redis_manager = redis_manager
        logger.info(
            "app.startup",
            app_name=resolved_settings.app_name,
            app_env=resolved_settings.app_env,
        )
        try:
            yield
        finally:
            redis_manager.close()
            db_manager.dispose()
            logger.info("app.shutdown", app_name=resolved_settings.app_name)

    expose_docs = resolved_settings.app_env != "production"
    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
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
    application.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)

    return application


app = create_app()
