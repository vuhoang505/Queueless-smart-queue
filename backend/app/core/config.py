from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="QUEUELESS_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "QueueLess API"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"

    database_url: str = ""
    redis_url: str = ""
    celery_broker_url: str = ""
    celery_result_backend: str = ""

    jwt_secret: str = ""
    ticket_token_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=15, ge=5, le=60)
    refresh_token_days: int = Field(default=14, ge=1, le=90)

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    cookie_secure: bool = False
    rate_limit_per_minute: int = Field(default=120, ge=10, le=10_000)

    email_from: str | None = None
    smtp_url: str | None = None
    smtp_timeout_seconds: int = Field(default=15, ge=3, le=120)
    email_confirmation_enabled: bool = False
    web_push_gateway_url: str | None = None
    web_push_gateway_token: SecretStr | None = None

    notification_batch_size: int = Field(default=100, ge=1, le=500)
    notification_max_attempts: int = Field(default=5, ge=1, le=20)
    notification_retry_base_seconds: int = Field(default=30, ge=5, le=3600)
    notification_retry_max_seconds: int = Field(default=3600, ge=30, le=86_400)

    @property
    def email_confirmation_available(self) -> bool:
        return bool(self.email_confirmation_enabled and self.smtp_url and self.email_from)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if value and not value.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must use postgresql+asyncpg")
        return value

    @model_validator(mode="after")
    def validate_required_secrets(self) -> "Settings":
        missing: list[str] = []
        if not self.database_url:
            missing.append("QUEUELESS_DATABASE_URL")
        if len(self.jwt_secret) < 32:
            missing.append("QUEUELESS_JWT_SECRET (minimum 32 characters)")
        if len(self.ticket_token_secret) < 32:
            missing.append("QUEUELESS_TICKET_TOKEN_SECRET (minimum 32 characters)")
        if missing:
            raise ValueError("Missing or unsafe configuration: " + ", ".join(missing))
        if self.environment == "production" and (
            self.jwt_secret.startswith("CHANGE_ME")
            or self.ticket_token_secret.startswith("CHANGE_ME")
            or self.jwt_secret == self.ticket_token_secret
        ):
            raise ValueError("Use independent production secrets for JWT and ticket tokens")
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("QUEUELESS_COOKIE_SECURE must be true in production")
        if self.notification_retry_max_seconds < self.notification_retry_base_seconds:
            raise ValueError(
                "QUEUELESS_NOTIFICATION_RETRY_MAX_SECONDS must be greater than or equal "
                "to QUEUELESS_NOTIFICATION_RETRY_BASE_SECONDS"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

