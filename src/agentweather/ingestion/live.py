"""Incremental ingestion using the registered HopsFS groups, without Spark."""
from __future__ import annotations

import os

import pandas as pd

from agentweather.ingestion.pipeline import (
    AIR_FIELDS, WEATHER_FIELDS, HOUR, LOOKBACK_HOURS, Location, _air, _source_frame, build_batch,
)
from agentweather.sources import open_meteo
from agentweather.sources.http import ProviderError


def _latest(rows, grid):
    rows = rows.loc[rows.timestamp.isin(grid)].sort_values("ingested_at_ms")
    return rows.drop_duplicates("timestamp", keep="last").sort_values("timestamp")


def _merge(saved, records, fields, grid, provider):
    columns = ["location_id", "timestamp", "source", "fetched_at", "reported_at", *fields]
    saved = saved[columns]
    if not records:
        return saved.copy(), pd.DatetimeIndex([], tz="UTC")
    fresh = _source_frame(records, fields, grid[0], grid[-1] + HOUR, provider)[columns]
    # A late repair must add a reading and must not lose any original field.
    # Keep a single provider per hour so every raw label stays attributable.
    old = saved.set_index("timestamp").reindex(fresh.timestamp)[list(fields)].notna().to_numpy()
    new = fresh[list(fields)].notna().to_numpy()
    fresh = fresh.loc[(new & ~old).any(axis=1) & ~(old & ~new).any(axis=1)]
    combined = pd.concat([saved, fresh], ignore_index=True)
    return combined.drop_duplicates("timestamp", keep="last"), fresh.timestamp


def _weather(location, grid, missing):
    """Use the archive for missing or incomplete hours even after HTTP success."""
    if missing.empty:
        return []
    args = (location.latitude, location.longitude)
    readings = {}
    for source in ("open_meteo_forecast", "open_meteo_historical_forecast"):
        if missing.empty:
            break
        try:
            if source == "open_meteo_forecast":
                payload = open_meteo.fetch_hourly_forecast(*args, forecast_hours=1, past_hours=len(grid)+1)
            else:
                payload = open_meteo.fetch_weather_history(*args, missing[0].date().isoformat(),
                                                           missing[-1].date().isoformat())
            rows = open_meteo.hourly_records(payload, location_id=location.id, source=source)
        except ProviderError as exc:
            print(f"::warning::{source} unavailable ({exc}).")
            continue
        for row in rows:
            hour = pd.Timestamp(row["timestamp"])
            if hour not in missing:
                continue
            # Do not mix provider fields within one observation or replace a
            # partial reading with a less complete record.
            previous = readings.get(hour, {})
            if all(row[k] is not None or previous.get(k) is None for k in WEATHER_FIELDS):
                readings[hour] = row
        complete = [h for h, row in readings.items() if all(row[k] is not None for k in WEATHER_FIELDS)]
        missing = missing.difference(complete)
    return list(readings.values())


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

    weather = saved("weather_raw")
    complete_weather = weather.dropna(subset=list(WEATHER_FIELDS))
    air = saved("air_raw").dropna(subset=["aqi_openweather_1_5"])
    features = saved("hourly")
    needed = grid[LOOKBACK_HOURS:]
    # If the prior run stopped after repairing raw data, an older feature row
    # may still exist for that timestamp. Rebuild it before declaring success.
    written = features.set_index("timestamp").ingested_at_ms.reindex(needed)
    stale = written.isna().any() or any(
        raw.set_index("timestamp").ingested_at_ms.reindex(needed).gt(written).any()
        for raw in (weather, air)
    )
    if not stale and all(needed.difference(frame.timestamp).empty for frame in (complete_weather, air)):
        print(f"All {len(needed)} completed hours already stored.", flush=True)
    else:
        weather_rows = _weather(location, grid, grid.difference(complete_weather.timestamp))
        air_rows = _air(location, settings.openweather_api_key, grid.difference(air.timestamp))
        w, changed_weather = _merge(weather, weather_rows, WEATHER_FIELDS, grid, "weather")
        a, changed_air = _merge(air, air_rows, AIR_FIELDS, grid, "air")
        if not ((w.timestamp.eq(grid[-1]) & w.temperature_c.notna()).any()
                and (a.timestamp.eq(grid[-1]) & a.aqi_openweather_1_5.notna()).any()):
            raise ProviderError("Latest completed weather or air hour unavailable.")
        if stale or len(changed_weather) or len(changed_air):
            batch = build_batch(settings, location, w, a, start, end)
            batch.weather = batch.weather.loc[batch.weather.timestamp.isin(changed_weather)]
            batch.air = batch.air.loc[batch.air.timestamp.isin(changed_air)]
            print(f"New or repaired hours: {len(batch.weather)} weather, {len(batch.air)} air. "
                  f"Rebuilt {len(batch.features)} feature rows.", flush=True)
            batch.write(store)
        else:
            print("No partial readings improved. Keeping existing feature rows.", flush=True)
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
