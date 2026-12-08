"""Secure server-side Google Gemini configuration and key-isolation guard."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.app.core.config import Settings
from backend.app.core.exceptions import AIServiceError

GeminiExecutionMode = Literal["auto", "live", "deterministic_fallback"]
_SAFE_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._-]{3,64}$")


class GeminiPublicStatus(BaseModel):
    """Non-sensitive Gemini status safe for health checks and React dashboard."""

    model_config = ConfigDict(extra="forbid")

    provider: str = "google_gemini"
    configured: bool
    active_mode: Literal["live", "deterministic_fallback"]
    requested_mode: GeminiExecutionMode
    model: str
    reasoning_model: str | None = None
    allowed_models: list[str] = Field(default_factory=list)
    timeout_seconds: float
    max_output_tokens: int
    max_retries: int = 2
    fallback_on_error: bool = True


@dataclass(frozen=True)
class GeminiConfig:
    """Validated server-side Gemini configuration; API key is wrapped in SecretStr."""

    api_key: SecretStr | None
    model: str
    mode: GeminiExecutionMode
    timeout_seconds: float
    max_output_tokens: int
    temperature: float
    reasoning_model: str | None = None
    allowed_models: tuple[str, ...] = (
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    )
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5
    fallback_on_error: bool = True

    def __repr__(self) -> str:
        return (
            f"GeminiConfig(model={self.model!r}, mode={self.mode!r}, "
            f"configured={self.is_configured})"
        )

    @property
    def is_configured(self) -> bool:
        """Return True when a non-empty Gemini API key is present on the server."""
        if self.api_key is None:
            return False
        return bool(self.api_key.get_secret_value().strip())

    def resolve_active_mode(self) -> Literal["live", "deterministic_fallback"]:
        """Determine active execution mode while guarding live-mode preconditions."""
        if self.mode == "deterministic_fallback":
            return "deterministic_fallback"
        if self.mode == "live":
            if not self.is_configured:
                raise AIServiceError(
                    message=(
                        "GEMINI_MODE=live requires GEMINI_API_KEY to be configured on the server."
                    ),
                    code="GEMINI_NOT_CONFIGURED",
                    status_code=503,
                )
            return "live"
        return "live" if self.is_configured else "deterministic_fallback"

    def resolve_model(
        self,
        model_override: str | None = None,
        *,
        prefer_reasoning: bool = False,
    ) -> str:
        """Select a validated Gemini model identifier for the current task."""
        candidate = model_override.strip() if model_override else None
        if candidate is None:
            if prefer_reasoning and self.reasoning_model:
                candidate = self.reasoning_model.strip()
            else:
                candidate = self.model.strip()

        if not _SAFE_MODEL_ID_RE.match(candidate):
            raise AIServiceError(
                message=f"Invalid Gemini model identifier '{candidate}'.",
                code="INVALID_GEMINI_MODEL",
                status_code=422,
            )

        allowed = set(self.allowed_models)
        if allowed and candidate not in allowed and candidate != self.model.strip():
            raise AIServiceError(
                message=(
                    f"Model '{candidate}' is not in the configured allowed Gemini models list."
                ),
                code="DISALLOWED_GEMINI_MODEL",
                status_code=422,
            )
        return candidate

    def require_api_key(self) -> str:
        """Return raw Gemini API key strictly for server-side SDK initialization."""
        if not self.is_configured or self.api_key is None:
            raise AIServiceError(
                message="GEMINI_API_KEY is not configured on the server.",
                code="GEMINI_NOT_CONFIGURED",
                status_code=503,
            )
        return self.api_key.get_secret_value().strip()

    def public_status(self) -> GeminiPublicStatus:
        """Return safe diagnostic status without ever exposing the API key."""
        active_mode: Literal["live", "deterministic_fallback"] = (
            "live"
            if self.mode != "deterministic_fallback" and self.is_configured
            else "deterministic_fallback"
        )
        return GeminiPublicStatus(
            configured=self.is_configured,
            active_mode=active_mode,
            requested_mode=self.mode,
            model=self.model,
            reasoning_model=self.reasoning_model,
            allowed_models=list(self.allowed_models),
            timeout_seconds=self.timeout_seconds,
            max_output_tokens=self.max_output_tokens,
            max_retries=self.max_retries,
            fallback_on_error=self.fallback_on_error,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "GeminiConfig":
        """Build GeminiConfig from application Settings."""
        allowed = tuple(m.strip() for m in settings.gemini_allowed_models if m.strip())
        return cls(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            reasoning_model=settings.gemini_reasoning_model,
            allowed_models=allowed or (settings.gemini_model,),
            mode=settings.gemini_mode,
            timeout_seconds=settings.gemini_timeout_seconds,
            max_output_tokens=settings.gemini_max_output_tokens,
            temperature=settings.gemini_temperature,
            max_retries=settings.gemini_max_retries,
            retry_backoff_seconds=settings.gemini_retry_backoff_seconds,
            fallback_on_error=settings.gemini_fallback_on_error,
        )
