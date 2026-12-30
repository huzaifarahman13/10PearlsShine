"""Open-Meteo geocoding, hourly forecast, and weather archive adapters."""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any

from agentweather.sources.http import ProviderError, get_json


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


def _hours(data):
    """Keep valid UTC stamps in their original positions in each provider array."""
    if not isinstance(data, dict) or not isinstance(data.get("time"), list):
        raise ProviderError("Open-Meteo returned no hourly time array.")
    for index, value in enumerate(data["time"]):
        if not isinstance(value, str):
            continue
        try:
            yield index, _utc_iso(value)
        except (ValueError, OverflowError):
            continue


def _number(values, index):
    if isinstance(values, list) and index < len(values):
        value = values[index]
        if type(value) in (int, float) and isfinite(value):
            return value
    return None


def hourly_records(
    payload: dict[str, Any],
    *,
    location_id: str,
    source: str,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    hourly = payload.get("hourly") or {}
    fetch_time = (fetched_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    records: list[dict[str, Any]] = []
    for index, time_value in _hours(hourly):
        row: dict[str, Any] = {
            "location_id": location_id,
            "timestamp": time_value,
            "source": source,
            "fetched_at": fetch_time.isoformat(),
        }
        for api_field, field in FIELD_MAP.items():
            row[field] = _number(hourly.get(api_field), index)
        records.append(row)
    return records


def _utc_iso(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


# OpenWeather pollutant thresholds in micrograms per cubic metre.
# https://openweathermap.org/api/air-pollution
AIR_BANDS = {
    "pm2_5": ("pm2_5_ug_m3", (10, 25, 50, 75)),
    "pm10": ("pm10_ug_m3", (20, 50, 100, 200)),
    "nitrogen_dioxide": ("no2_ug_m3", (40, 70, 150, 200)),
    "sulphur_dioxide": ("so2_ug_m3", (20, 80, 250, 350)),
    "ozone": ("o3_ug_m3", (60, 100, 140, 180)),
    "carbon_monoxide": ("co_ug_m3", (4400, 9400, 12400, 15400)),
}


def air_estimates(location, hours):
    """Use complete CAMS pollutant vectors only. Never substitute EU or US AQI."""
    from bisect import bisect_right
    import pandas as pd

    payload = get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
        "latitude": location.latitude, "longitude": location.longitude, "timezone": "UTC",
        "start_date": hours[0].date().isoformat(), "end_date": hours[-1].date().isoformat(),
        "hourly": ",".join(AIR_BANDS),
    })
    fetched = datetime.now(timezone.utc).isoformat()
    data = payload.get("hourly") or {}
    records = {}
    for i, stamp in _hours(data):
        hour = pd.Timestamp(stamp)
        if hour not in hours:
            continue
        row = {"timestamp": hour.isoformat(), "fetched_at": fetched, "location_id": location.id,
               "source": "open_meteo_cams_estimate", "no_ug_m3": None, "nh3_ug_m3": None}
        bands = []
        for field, (name, thresholds) in AIR_BANDS.items():
            value = _number(data.get(field), i)
            if value is None or value < 0:
                break
            row[name] = value
            bands.append(1 + bisect_right(thresholds, value))
        else:
            row["aqi_openweather_1_5"] = max(bands)
            records[hour] = row
    return records
