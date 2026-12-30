"""OpenWeather Free Air Pollution API adapter."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agentweather.sources.http import ProviderError, get_json


BASE_URL = "https://api.openweathermap.org/data/2.5/air_pollution"


def fetch_current(latitude: float, longitude: float, api_key: str) -> dict[str, Any]:
    return _fetch(BASE_URL, latitude, longitude, api_key)


def fetch_forecast(latitude: float, longitude: float, api_key: str) -> dict[str, Any]:
    return _fetch(f"{BASE_URL}/forecast", latitude, longitude, api_key)


def fetch_history(
    latitude: float,
    longitude: float,
    api_key: str,
    start_utc: datetime,
    end_utc: datetime,
) -> dict[str, Any]:
    return _fetch(
        f"{BASE_URL}/history",
        latitude,
        longitude,
        api_key,
        extra={
            "start": int(start_utc.astimezone(timezone.utc).timestamp()),
            "end": int(end_utc.astimezone(timezone.utc).timestamp()),
        },
    )


def hourly_records(
    payload: dict[str, Any],
    *,
    location_id: str,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    rows = payload.get("list")
    if not isinstance(rows, list):
        raise ProviderError("OpenWeather returned no hourly AQI list.")
    fetch_time = (fetched_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    records = []
    for item in rows:
        # Skip bad entries individually so the fallback can recover only those hours.
        if not isinstance(item, dict) or not isinstance(item.get("main"), dict):
            continue
        try:
            timestamp = datetime.fromtimestamp(int(item["dt"]), tz=timezone.utc)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        main = item["main"]
        if type(main.get("aqi")) not in (int, float) or main["aqi"] not in range(1, 6):
            continue
        components = item.get("components") or {}
        if not isinstance(components, dict):
            components = {}
        records.append(
            {
                "location_id": location_id,
                "timestamp": timestamp.isoformat(),
                "source": "openweather_air_pollution",
                "fetched_at": fetch_time.isoformat(),
                "aqi_openweather_1_5": main.get("aqi"),
                "pm2_5_ug_m3": components.get("pm2_5"),
                "pm10_ug_m3": components.get("pm10"),
                "co_ug_m3": components.get("co"),
                "no_ug_m3": components.get("no"),
                "no2_ug_m3": components.get("no2"),
                "o3_ug_m3": components.get("o3"),
                "so2_ug_m3": components.get("so2"),
                "nh3_ug_m3": components.get("nh3"),
            }
        )
    return records


def _fetch(
    url: str,
    latitude: float,
    longitude: float,
    api_key: str,
    *,
    extra: dict[str, str | int] | None = None,
) -> dict[str, Any]:
    if not api_key:
        raise ValueError("Set OPENWEATHER_API_KEY in the local environment.")
    params: dict[str, str | int | float] = {
        "lat": latitude,
        "lon": longitude,
        "appid": api_key,
    }
    params.update(extra or {})
    if url == f"{BASE_URL}/history":
        return get_json(url, params, timeout_seconds=9, attempts=2)
    return get_json(url, params)
