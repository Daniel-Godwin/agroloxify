"""Application configuration, loaded from environment variables.

Single source of truth for every tunable. Import `settings` anywhere; never read
os.environ directly outside this module.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_env: Literal["development", "staging", "production"] = "development"
    app_secret_key: str = Field(min_length=32)
    app_base_url: str = "http://localhost:8000"
    log_level: str = "INFO"

    # --- Database ---
    database_url: str  # asyncpg driver, used by app
    database_url_sync: str  # psycopg driver, used by Alembic

    # --- Redis / Celery ---
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # --- Auth ---
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_min: int = 60
    jwt_refresh_ttl_days: int = 30
    # Same value as WEB_PROXY_SECRET on the web app. Lets it pass on the visitor's
    # address for rate limits. Optional; see app/core/rate_limit.py.
    web_proxy_secret: str = ""

    # --- R2 storage ---
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "agroloxify-media"
    r2_public_base_url: str = ""

    # --- Sentinel Hub ---
    # Which service the client ID and secret belong to: "planet" (sentinel-hub.com)
    # or "copernicus" (dataspace.copernicus.eu). Keys only work on their own service.
    sh_provider: Literal["planet", "copernicus"] = "planet"
    sh_client_id: str = ""
    sh_client_secret: str = ""
    sh_instance_id: str = ""

    # --- Anthropic ---
    anthropic_api_key: str = ""

    # --- Notifications ---
    # Account emails need all three; see app/core/email.py.
    resend_api_key: str = ""
    email_from: str = ""  # e.g. "Agroloxify <accounts@example.com>"
    web_app_url: str = ""  # where the links in emails lead
    whatsapp_provider: Literal["termii", "meta"] = "termii"
    termii_api_key: str = ""
    termii_sender_id: str = ""

    # --- Geofence / satellite defaults ---
    geofence_buffer_meters: int = 25
    cloud_cover_max_pct: int = 30

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
