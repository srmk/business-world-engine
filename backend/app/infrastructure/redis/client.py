"""Redis client lifecycle management and readiness probe."""

import time

import redis
import structlog
from fastapi import Request

from backend.app.core.config import Settings
from backend.app.infrastructure.db.session import DependencyStatus

logger = structlog.get_logger(__name__)


class RedisManager:
    """Manages Redis client connection pool and health checks."""

    def __init__(self, settings: Settings) -> None:
        self.client: redis.Redis = redis.Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_timeout=settings.health_check_timeout_seconds,
            socket_connect_timeout=settings.health_check_timeout_seconds,
        )

    def check_health(self) -> DependencyStatus:
        """Verify Redis connectivity via PING."""
        start = time.perf_counter()
        try:
            if bool(self.client.ping()):
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                return DependencyStatus(status="ok", latency_ms=latency_ms)
            return DependencyStatus(status="unavailable", detail="Redis ping returned false")
        except redis.RedisError as exc:
            logger.warning("health.redis_unavailable", error_type=type(exc).__name__)
            return DependencyStatus(status="unavailable", detail="Redis connection failed")

    def close(self) -> None:
        """Close Redis connection pool on shutdown."""
        self.client.close()


def get_redis_manager(request: Request) -> RedisManager:
    """Resolve the application-scoped RedisManager."""
    manager: RedisManager = request.app.state.redis_manager
    return manager
