"""Open-Meteo geocoding, hourly forecast, and weather archive adapters."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agentweather.sources.http import get_json


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"

HOURLY_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "precipitation_probability",
    "uv_index",
    "wind_speed_10m",
    "wind_direction_10m",
)

FIELD_MAP = {
    "temperature_2m": "temperature_c",
    "relative_humidity_2m": "humidity_pct",
    "precipitation": "precipitation_mm",
    "precipitation_probability": "rain_probability_pct",
    "uv_index": "uv_index",
    "wind_speed_10m": "wind_speed_kmh",
    "wind_direction_10m": "wind_direction_deg",
}


def resolve_city(city: str, country_code: str = "PK") -> tuple[float, float]:
    payload = get_json(
        GEOCODING_URL,
        {
            "name": city,
            "count": 5,
            "language": "en",
            "format": "json",
            "countryCode": country_code,
        },
    )
    results = payload.get("results") or []
    if not results:
        raise ValueError(f"No geocoding result found for {city}, {country_code}.")
    match = next(
        (item for item in results if item.get("country_code", "").upper() == country_code.upper()),
        None,
    )
    if match is None:
        raise ValueError(f"No geocoding result found in {country_code} for {city}.")
    return float(match["latitude"]), float(match["longitude"])


def fetch_hourly_forecast(
    latitude: float,
    longitude: float,
    *,
    forecast_hours: int = 24,
    past_hours: int = 24,
) -> dict[str, Any]:
    return get_json(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": ",".join(HOURLY_FIELDS),
            "timezone": "UTC",
            "past_hours": past_hours,
            "forecast_hours": forecast_hours,
        },
    )


def fetch_weather_history(
    latitude: float,
    longitude: float,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    return get_json(
        ARCHIVE_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": ",".join(HOURLY_FIELDS),
            "start_date": start_date,
            "end_date": end_date,
            "timezone": "UTC",
        },
    )


def hourly_records(
    payload: dict[str, Any],
    *,
    location_id: str,
    source: str,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    fetch_time = (fetched_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    records: list[dict[str, Any]] = []
    for index, time_value in enumerate(times):
        row: dict[str, Any] = {
            "location_id": location_id,
            "timestamp": _utc_iso(time_value),
            "source": source,
            "fetched_at": fetch_time.isoformat(),
        }
        for api_field, field in FIELD_MAP.items():
            values = hourly.get(api_field) or []
            row[field] = values[index] if index < len(values) else None
        records.append(row)
    return records


def _utc_iso(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()
