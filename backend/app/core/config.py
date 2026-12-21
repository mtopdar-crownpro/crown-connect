from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-specific configuration. Never hard-code secrets (spec 6.5, 9.1)."""

    model_config = SettingsConfigDict(env_prefix="CC_", env_file=".env", extra="ignore")

    env: str = "development"
    # Public path prefix when served under a shared site, e.g. "/crown" (proxy strips it).
    root_path: str = ""
    database_url: str = "postgresql+psycopg://crown:crown@localhost:5432/crown"
    jwt_secret: str = "dev-only-secret-change-me-in-every-environment"
    jwt_issuer: str = "crown-connect"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    cors_origins: list[str] = ["*"]
    # Rates older than this are shown as stale (FR-01, proposed 5 min for intraday feeds).
    intraday_stale_seconds: int = 300
    # News, events and videos need a second person to approve them (spec SEC-07). Turn this on
    # only while one person runs the desk; each such approval is marked in the audit history.
    allow_self_review: bool = False
    # Share of a video that must be reached before it counts as completed (FR-14).
    learning_completion_percent: int = Field(default=90, ge=1, le=100)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.env == "production" and s.jwt_secret.startswith("dev-only"):
        raise RuntimeError("Set CC_JWT_SECRET for production")
    return s
