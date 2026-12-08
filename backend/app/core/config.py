"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the Business World Engine modular monolith."""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Business World Engine"
    app_version: str = "0.2.0"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False

    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    trusted_proxies: list[str] = Field(default_factory=list)

    # SQLite modular monolith persistence (WAL mode enabled in DatabaseManager)
    database_url: str = "sqlite+aiosqlite:///./data/bwe.db"
    db_echo: bool = False
    health_check_timeout_seconds: float = Field(default=2.0, gt=0.1, le=10.0)
    object_storage_dir: str = "local_storage"

    # Server-side Google Gemini configuration (never exposed to frontend)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_reasoning_model: str | None = None
    gemini_allowed_models: list[str] = Field(
        default_factory=lambda: [
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash",
        ]
    )
    gemini_mode: Literal["auto", "live", "deterministic_fallback"] = "auto"
    gemini_timeout_seconds: float = Field(default=30.0, gt=1.0, le=120.0)
    gemini_max_output_tokens: int = Field(default=2048, ge=128, le=8192)
    gemini_temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_retry_backoff_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    gemini_fallback_on_error: bool = True

    # Auth & JWT sessions
    jwt_secret_key: str = (
        "local-dev-jwt-secret-do-not-use-in-production-32bytes"  # noqa: S105
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)

    # Sliding-window rate limiting
    rate_limit_enabled: bool = True
    rate_limit_auth_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_auth_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_write_requests: int = Field(default=240, ge=1, le=10000)
    rate_limit_write_window_seconds: int = Field(default=60, ge=1, le=3600)

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous SQLAlchemy URL for Alembic migrations."""
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite+pysqlite://", 1)
        return self.database_url

    @model_validator(mode="after")
    def validate_security_posture(self) -> "Settings":
        """Enforce safe CORS, debug, and JWT secret settings outside local/test."""
        if len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters.")
        if self.app_env in {"staging", "production"}:
            if self.debug:
                raise ValueError("DEBUG must be false in staging and production environments.")
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origins are forbidden outside local/test.")
            if "local-dev-jwt-secret" in self.jwt_secret_key:
                raise ValueError("Default JWT_SECRET_KEY is forbidden outside local/test.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
