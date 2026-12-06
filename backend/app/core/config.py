"""Application settings, loaded from environment variables or a .env file.

Why: secrets and machine-specific values (passwords, hosts) must never be
hardcoded. pydantic-settings reads them from the environment, checks their
types, and fails at startup if something required is missing.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# The project root (clouddesk/), where the .env file lives.
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # ignore variables in .env that we don't use
    )

    # --- Application ---
    app_name: str = "CloudDesk API"
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    api_v1_prefix: str = "/api/v1"

    # --- PostgreSQL (no defaults for credentials: they MUST be provided) ---
    postgres_user: str
    postgres_password: SecretStr  # SecretStr hides the value in logs/prints
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    # libpq sslmode, e.g. "require" for hosted databases such as Neon. Empty = libpq default.
    postgres_sslmode: str = ""

    # --- Redis (cache, rate limiting, background job queue) ---
    # Optional. Empty = in-memory cache and rate limits inside each process (fine for
    # local development). Production: a Redis URL, e.g. a free Upstash "rediss://..." URL.
    redis_url: str = ""
    # How long busy dashboard answers are cached (seconds). 0 turns caching off.
    cache_ttl_seconds: int = Field(default=30, ge=0, le=3600)  # overview, server list
    analytics_cache_ttl_seconds: int = Field(default=60, ge=0, le=3600)  # charts, reports
    # Run the background jobs (uptime checks, alerts, cleanup) on a thread inside the API
    # instead of separate Celery worker/beat processes. For single-instance free hosting
    # (e.g. Render's free plan, which has no background workers). Use ONE API worker
    # (WEB_CONCURRENCY=1) with this on, or every worker would run the jobs.
    run_jobs_in_api: bool = False

    # --- Email (Mailpit catches all emails locally: http://localhost:8025) ---
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_use_tls: bool = False
    mail_from: str = "CloudDesk <alerts@clouddesk.local>"
    app_base_url: str = "http://localhost:3000"  # used for links inside emails

    # --- Security ---
    jwt_secret_key: SecretStr  # signs access tokens; required, no default
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    # Header holding the real visitor IP when a trusted platform proxy sets it
    # (e.g. "True-Client-IP" on Render). Empty = use the connection address, which
    # --proxy-headers / FORWARDED_ALLOW_IPS already resolve. Used by rate limits and logs.
    client_ip_header: str = ""
    # Browser origins allowed to call the API (comma-separated), e.g. the Next.js dev server.
    allowed_origins: str = "http://localhost:3000"

    @model_validator(mode="after")
    def refuse_weak_secrets_in_production(self):
        """Starting production with a placeholder or short secret would be unsafe."""
        if self.environment == "production":
            secret = self.jwt_secret_key.get_secret_value()
            if len(secret) < 32 or "change-me" in secret:
                raise ValueError("JWT_SECRET_KEY must be a random value of 32+ characters.")
            if "change-me" in self.postgres_password.get_secret_value():
                raise ValueError("POSTGRES_PASSWORD still has the placeholder value.")
        return self

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def cookie_secure(self) -> bool:
        """Secure cookies are only sent over HTTPS, so we enable them in production."""
        return self.environment == "production"

    @property
    def database_url(self) -> URL:
        """Build the SQLAlchemy connection URL from the individual settings.

        URL.create safely escapes special characters in the password.
        """
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query={"sslmode": self.postgres_sslmode} if self.postgres_sslmode else {},
        )


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and then reused (cached)."""
    return Settings()
