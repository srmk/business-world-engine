"""Pydantic schemas for health, readiness, and safe platform capability reporting."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.ai.gemini.config import GeminiPublicStatus
from backend.app.ai.gemini.telemetry import AIUsageSummary


class LivenessData(BaseModel):
    """Liveness probe payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DependencyHealthSchema(BaseModel):
    """Health report for a single backend dependency."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "unavailable", "degraded"]
    latency_ms: float | None = None
    detail: str | None = None


class ReadinessData(BaseModel):
    """Readiness probe payload verifying database and Gemini config posture."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    checks: dict[str, DependencyHealthSchema]
    gemini: GeminiPublicStatus


class DomainModuleStatus(BaseModel):
    """Status summary for a modular monolith domain capability."""

    model_config = ConfigDict(extra="forbid")

    domain: str
    layer: Literal["intelligence", "runtime", "retail_service", "verification", "foundation"]
    status: Literal["active", "scaffolded"]
    description: str


class PlatformStatusData(BaseModel):
    """Safe architecture overview returned to the React Dashboard."""

    model_config = ConfigDict(extra="forbid")

    service: str
    version: str
    environment: str
    architecture_style: str = "modular_monolith_asyncio_sqlite"
    database_dialect: str
    gemini: GeminiPublicStatus
    domains: list[DomainModuleStatus] = Field(default_factory=list)


class AIStatusData(BaseModel):
    """Non-sensitive Gemini model configuration and centralized token telemetry."""

    model_config = ConfigDict(extra="forbid")

    gemini: GeminiPublicStatus
    usage: AIUsageSummary
