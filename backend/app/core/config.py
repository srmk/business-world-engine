"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the Business World Engine backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Business World Engine"
    app_version: str = "0.1.0"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    database_url: str = (
        "postgresql+psycopg://bwe_app:bwe_dev_password_change_me@localhost:5432/bwe_dev"
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_echo: bool = False

    redis_url: str = "redis://localhost:6379/0"
    health_check_timeout_seconds: float = Field(default=2.0, gt=0.1, le=10.0)
    object_storage_dir: str = "local_storage"

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-3-5-sonnet-latest"
    ai_timeout_seconds: float = Field(default=30.0, gt=1.0, le=120.0)

    jwt_secret_key: str = (
        "local-dev-jwt-secret-do-not-use-in-production-32bytes"  # noqa: S105
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)

    rate_limit_enabled: bool = True
    rate_limit_backend: Literal["memory", "redis"] = "memory"
    rate_limit_auth_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_auth_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_write_requests: int = Field(default=240, ge=1, le=10000)
    rate_limit_write_window_seconds: int = Field(default=60, ge=1, le=3600)

    @model_validator(mode="after")
    def validate_security_posture(self) -> "Settings":
        """Enforce safe CORS, debug, and JWT secret settings outside local/test environments."""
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
