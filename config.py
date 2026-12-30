"""Application configuration and environment-backed settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent

UNIT = "BDT Crore"
SCOPES = ["All", "Conventional", "Islamic"]
AMOUNT_DIVISOR = 1
RATIO_MODE = "percent"
THRESHOLDS: dict[str, float] = {
    "ratio_fraction_warning": 1.5,
    "ratio_plausible_max": 1.0,
    "ad_good_max": 0.85,
    "ad_watch_max": 1.0,
    "npl_good_max": 0.05,
    "npl_watch_max": 0.10,
    "casa_good_min": 0.30,
    "spread_risk_below": 0.0,
}
COLORS = {
    "Conventional": "#19C3B1",
    "Islamic": "#F5B942",
}
TOLERANCE = 0.05
CACHE_TTL_SECONDS = 300


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or the project .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    oracle_user: str | None = None
    oracle_password: str | None = None
    oracle_dsn: str | None = None
    data_source: Literal["oracle", "file"] = "file"
    oracle_tcp_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    oracle_query_timeout_ms: int = Field(default=30_000, gt=0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide validated application settings."""

    return Settings()


DATA_SOURCE: Literal["oracle", "file"] = get_settings().data_source
ORACLE_QUERY_TIMEOUT_MS = get_settings().oracle_query_timeout_ms
