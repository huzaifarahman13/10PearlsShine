"""Incremental ingestion using the registered HopsFS groups, without Spark."""
from __future__ import annotations

import os

import pandas as pd

from agentweather.ingestion.pipeline import (
    AIR_FIELDS, WEATHER_FIELDS, HOUR, LOOKBACK_HOURS, Location, _source_frame, build_batch,
)
from agentweather.sources import open_meteo, openweather
from agentweather.sources.http import ProviderError, get_json


def _latest(rows, grid):
    rows = rows.loc[rows.timestamp.isin(grid)].sort_values("ingested_at_ms")
    return rows.drop_duplicates("timestamp", keep="last").sort_values("timestamp")


def _air(location, key, missing):
    # Work from newest to oldest. A timeout on yesterday must not stall today.
    readings = {}
    pending = missing
    while len(pending):
        last = pending[-1]
        first = last
        while first - HOUR in pending and last - first < 11 * HOUR:
            first -= HOUR
        try:
            payload = get_json(openweather.BASE_URL + "/history", {
                "lat": location.latitude, "lon": location.longitude, "appid": key,
                "start": int(first.timestamp()), "end": int((last + HOUR).timestamp()) - 1,
            }, timeout_seconds=9, attempts=2)
            for row in openweather.hourly_records(payload, location_id=location.id):
                hour = pd.Timestamp(row["timestamp"])
                if first <= hour <= last and row["aqi_openweather_1_5"] in range(1, 6):
                    readings[hour] = row
        except ProviderError as exc:
            print(f"::warning::OpenWeather {first} to {last} unavailable ({exc}).")
            break
        pending = pending[pending < first]
    remaining = missing.difference(list(readings))
    if len(remaining):
        try:
            backup = open_meteo.air_estimates(location, remaining)
            readings.update(backup)
            print(f"::warning::Using {len(backup)} CAMS pollutant estimates on the 1-5 scale.")
        except ProviderError as exc:
            print(f"::warning::CAMS unavailable ({exc}). Retaining gaps in history.")
    return list(readings.values())


def _merge(saved, records, fields, grid, provider):
    columns = ["location_id", "timestamp", "source", "fetched_at", "reported_at", *fields]
    frames = [saved[columns]]
    if records:
        frames.append(_source_frame(records, fields, grid[0], grid[-1] + HOUR, provider)[columns])
    return pd.concat(frames, ignore_index=True).drop_duplicates("timestamp", keep="first")


def refresh(store, settings, *, days=5):
    """Recompute the active grid from stored originals and newly received readings."""
    if not settings.openweather_api_key:
        raise ValueError("Missing OPENWEATHER_API_KEY.")
    location = Location.resolve(settings)
    end = pd.Timestamp.now(tz="UTC").floor("h")
    start = end - pd.Timedelta(days=days)
    grid = pd.date_range(start - LOOKBACK_HOURS * HOUR, end, freq="h", inclusive="left")

    def saved(name):
        rows = store.read_frame(name="agentweather_" + name)
        return _latest(rows.loc[rows.location_id.eq(location.id)], grid)

    weather = saved("weather_raw").dropna(subset=["temperature_c"])
    air = saved("air_raw").dropna(subset=["aqi_openweather_1_5"])
    features = saved("hourly")
    needed = grid[LOOKBACK_HOURS:]
    if all(needed.difference(frame.timestamp).empty for frame in (weather, air, features)):
        print(f"All {len(needed)} completed hours already stored.", flush=True)
    else:
        weather_rows = []
        if len(weather) < len(grid):
            args = (location.latitude, location.longitude)
            try:
                payload = open_meteo.fetch_hourly_forecast(*args, forecast_hours=1, past_hours=len(grid)+1)
                source = "open_meteo_forecast"
            except ProviderError:
                payload = open_meteo.fetch_weather_history(*args, grid[0].date().isoformat(),
                                                           grid[-1].date().isoformat())
                source = "open_meteo_historical_forecast"
            weather_rows = open_meteo.hourly_records(payload, location_id=location.id, source=source)
        air_rows = _air(location, settings.openweather_api_key, grid.difference(air.timestamp))
        w = _merge(weather, weather_rows, WEATHER_FIELDS, grid, "weather")
        a = _merge(air, air_rows, AIR_FIELDS, grid, "air")
        if not all(grid[-1] in set(frame.timestamp) for frame in (w, a)):
            raise ProviderError("Latest completed weather or air hour unavailable.")
        batch = build_batch(settings, location, w, a, start, end)
        batch.weather = batch.weather.loc[~batch.weather.timestamp.isin(weather.timestamp)]
        batch.air = batch.air.loc[~batch.air.timestamp.isin(air.timestamp)]
        print(f"New hours: {len(batch.weather)} weather, {len(batch.air)} air. "
              f"Rebuilt {len(batch.features)} feature rows.", flush=True)
        batch.write(store)
    origin = grid[-1].isoformat()
    if os.getenv("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
            print(f"AGENTWEATHER_ORIGIN={origin}", file=file)
    print("Confirmed completed input hour", origin, flush=True)


if __name__ == "__main__":
    import sys
    from agentweather.config import Settings
    from agentweather.storage.hopsworks import HopsworksStore
    settings = Settings.from_env()
    refresh(HopsworksStore.connect(settings), settings, days=28 if "--training" in sys.argv else 5)
