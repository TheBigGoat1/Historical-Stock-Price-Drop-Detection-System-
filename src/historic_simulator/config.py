from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(alias="DATABASE_URL")

    polygon_api_key: str = Field(alias="POLYGON_API_KEY")
    fmp_api_key: str = Field(alias="FMP_API_KEY")

    app_tz: str = Field(default="America/New_York", alias="APP_TZ")
    charts_dir: str = Field(default="charts", alias="CHARTS_DIR")
    exports_dir: str = Field(default="exports", alias="EXPORTS_DIR")

    #: Min seconds between Polygon HTTP calls (same client instance). 0 = no throttle.
    polygon_min_request_interval_seconds: float = Field(
        default=0.0,
        alias="POLYGON_MIN_REQUEST_INTERVAL_SECONDS",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

