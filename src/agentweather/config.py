"""Environment-backed project configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    city_name: str
    city_country_code: str
    city_timezone: str
    latitude: float | None
    longitude: float | None
    openweather_api_key: str | None
    hopsworks_api_key: str | None
    hopsworks_project_name: str | None
    hopsworks_host: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            city_name=os.getenv("CITY_NAME", "Islamabad"),
            city_country_code=os.getenv("CITY_COUNTRY_CODE", "PK"),
            city_timezone=os.getenv("CITY_TIMEZONE", "Asia/Karachi"),
            latitude=_optional_float("CITY_LAT"),
            longitude=_optional_float("CITY_LON"),
            openweather_api_key=os.getenv("OPENWEATHER_API_KEY") or None,
            hopsworks_api_key=os.getenv("HOPSWORKS_API_KEY") or None,
            hopsworks_project_name=os.getenv("HOPSWORKS_PROJECT_NAME") or None,
            hopsworks_host=os.getenv("HOPSWORKS_HOST") or None,
        )


def _optional_float(name: str) -> float | None:
    raw = os.getenv(name)
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number.") from exc
