"""Centralized AI request logging and token usage accounting without secret exposure."""

from collections import deque
from datetime import UTC, datetime
from threading import Lock
from typing import Literal

import structlog
from pydantic import BaseModel, ConfigDict, Field

logger = structlog.get_logger(__name__)


class TokenUsageRecord(BaseModel):
    """Token consumption reported by Google Gen AI SDK for a single request."""

    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int = Field(default=0, ge=0)
    candidates_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)


class AIRequestLogEntry(BaseModel):
    """Structured telemetry record for a Gemini / deterministic fallback invocation."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    task_type: str
    provider: Literal["google_gemini", "deterministic_fallback"]
    model: str
    status: Literal["success", "fallback", "error"]
    attempts: int = Field(ge=1)
    latency_ms: float = Field(ge=0.0)
    token_usage: TokenUsageRecord
    error_code: str | None = None
    correlation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AIUsageSummary(BaseModel):
    """Aggregated non-sensitive token and request statistics for platform telemetry."""

    model_config = ConfigDict(extra="forbid")

    total_requests: int = 0
    live_requests: int = 0
    fallback_requests: int = 0
    failed_requests: int = 0
    total_prompt_tokens: int = 0
    total_candidates_tokens: int = 0
    total_tokens: int = 0
    recent_requests: list[AIRequestLogEntry] = Field(default_factory=list)


class AIUsageTracker:
    """Thread-safe in-memory AI telemetry log emitting structured logs and usage summaries."""

    def __init__(self, *, max_entries: int = 100) -> None:
        self._lock = Lock()
        self._entries: deque[AIRequestLogEntry] = deque(maxlen=max_entries)
        self._total_requests = 0
        self._live_requests = 0
        self._fallback_requests = 0
        self._failed_requests = 0
        self._total_prompt_tokens = 0
        self._total_candidates_tokens = 0
        self._total_tokens = 0

    def record(self, entry: AIRequestLogEntry) -> None:
        """Persist telemetry entry in bounded ring buffer and emit structured log."""
        with self._lock:
            self._entries.appendleft(entry)
            self._total_requests += 1
            if entry.provider == "google_gemini":
                self._live_requests += 1
            if entry.status == "fallback":
                self._fallback_requests += 1
            elif entry.status == "error":
                self._failed_requests += 1
            self._total_prompt_tokens += entry.token_usage.prompt_tokens
            self._total_candidates_tokens += entry.token_usage.candidates_tokens
            self._total_tokens += entry.token_usage.total_tokens

        log_method = logger.warning if entry.status in {"fallback", "error"} else logger.info
        log_method(
            "ai.request",
            request_id=entry.request_id,
            task_type=entry.task_type,
            provider=entry.provider,
            model=entry.model,
            status=entry.status,
            attempts=entry.attempts,
            latency_ms=entry.latency_ms,
            prompt_tokens=entry.token_usage.prompt_tokens,
            candidates_tokens=entry.token_usage.candidates_tokens,
            total_tokens=entry.token_usage.total_tokens,
            error_code=entry.error_code,
        )

    def summary(self, *, recent_limit: int = 15) -> AIUsageSummary:
        """Return safe aggregated usage totals and recent request entries."""
        with self._lock:
            return AIUsageSummary(
                total_requests=self._total_requests,
                live_requests=self._live_requests,
                fallback_requests=self._fallback_requests,
                failed_requests=self._failed_requests,
                total_prompt_tokens=self._total_prompt_tokens,
                total_candidates_tokens=self._total_candidates_tokens,
                total_tokens=self._total_tokens,
                recent_requests=list(self._entries)[:recent_limit],
            )


_GLOBAL_USAGE_TRACKER = AIUsageTracker()


def get_ai_usage_tracker() -> AIUsageTracker:
    """Return process-wide centralized AI usage tracker."""
    return _GLOBAL_USAGE_TRACKER
