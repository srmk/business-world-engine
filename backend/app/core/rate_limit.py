"""In-memory sliding-window rate-limiting ASGI middleware."""

import json
import threading
import time
from collections import deque

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.core.config import Settings

logger = structlog.get_logger(__name__)


class RateLimitMiddleware:
    """Enforce per-client IP sliding-window rate limits on auth and mutating routes."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def _client_key(self, scope: Scope) -> str:
        client = scope.get("client")
        peer_ip = str(client[0]) if isinstance(client, tuple) and client else "unknown"
        if peer_ip in self.settings.trusted_proxies:
            headers = {k.lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            forwarded = headers.get("x-forwarded-for")
            if forwarded:
                first_ip = str(forwarded).split(",")[0].strip()
                if first_ip:
                    return first_ip
        return peer_ip

    def _classify(self, method: str, path: str) -> tuple[str, int, int] | None:
        prefix = self.settings.api_v1_prefix.rstrip("/")
        if path.startswith(f"{prefix}/auth/login") or path.startswith(f"{prefix}/auth/register"):
            return (
                "auth",
                self.settings.rate_limit_auth_requests,
                self.settings.rate_limit_auth_window_seconds,
            )
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            return (
                "write",
                self.settings.rate_limit_write_requests,
                self.settings.rate_limit_write_window_seconds,
            )
        return None

    def _check_memory(self, bucket_key: str, limit: int, window: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - float(window)
        with self._lock:
            dq = self._buckets.setdefault(bucket_key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + float(window) - now) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.settings.rate_limit_enabled:
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", ""))
        rule = self._classify(method, path)
        if rule is None:
            await self.app(scope, receive, send)
            return

        group, limit, window = rule
        client_id = self._client_key(scope)
        bucket_key = f"{group}:{client_id}"
        allowed, retry_after = self._check_memory(bucket_key, limit, window)

        if allowed:
            await self.app(scope, receive, send)
            return

        correlation_id = scope.get("state", {}).get("correlation_id")
        logger.warning(
            "rate_limit.exceeded",
            group=group,
            path=path,
            limit=limit,
            window_seconds=window,
        )
        body = json.dumps(
            {
                "success": False,
                "error": {
                    "code": "RATE_LIMITED",
                    "message": "Too many requests. Please retry after a short delay.",
                    "details": [],
                    "correlation_id": str(correlation_id) if correlation_id else None,
                },
            }
        ).encode("utf-8")
        headers: list[tuple[bytes, bytes]] = [
            (b"content-type", b"application/json"),
            (b"retry-after", str(retry_after).encode("ascii")),
            (b"x-content-type-options", b"nosniff"),
        ]
        if correlation_id:
            headers.append((b"x-correlation-id", str(correlation_id).encode("ascii")))

        start_msg: Message = {
            "type": "http.response.start",
            "status": 429,
            "headers": headers,
        }
        await send(start_msg)
        await send({"type": "http.response.body", "body": body})
