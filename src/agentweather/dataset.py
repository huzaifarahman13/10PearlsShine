"""An hourly modeling window built from Feature Store inputs and raw labels."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from agentweather.config import Settings
from agentweather.storage.hopsworks import INGESTION_GROUP_VERSION, HopsworksStore


METRICS = {
    "aqi_openweather_1_5": ("AQI", "1–5"),
    "temperature_c": ("Temperature", "°C"),
    "precipitation_mm": ("Precipitation", "mm"),
    "rain_probability_pct": ("Rain probability", "%"),
    "humidity_pct": ("Humidity", "%"),
    "uv_index": ("UV index", "index"),
    "wind_speed_kmh": ("Wind speed", "km/h"),
    "wind_direction_deg": ("Wind direction", "°"),
}
WEATHER_TARGETS = [name for name in METRICS if name != "aqi_openweather_1_5"]


@dataclass
class HourlyData:
    features: pd.DataFrame
    observed: pd.DataFrame
    air_source: str | None = None
    air_sources: pd.Series | None = None
    guidance: pd.DataFrame | None = None


def load_hourly(
    start: date, end: date, *, settings: Settings | None = None, store: HopsworksStore | None = None,
) -> HourlyData:
    """Read the UTC date range inclusive; preserve timestamp gaps and raw labels."""
    if start > end:
        raise ValueError("The start date must precede or match the end date.")
    settings = settings or Settings.from_env()
    slug = "_".join(settings.city_name.casefold().split())
    location = f"{slug}_{settings.city_country_code.lower()}"
    hours = pd.date_range(start, pd.Timestamp(end) + pd.Timedelta(hours=23), freq="h", tz="UTC")
    hours.name = "timestamp"
    store = store or HopsworksStore.connect(settings)
    feature_rows = _rows(store, "agentweather_hourly", location, hours)
    if feature_rows.empty:
        raise ValueError("No Feature Store rows were available for the selected date range.")
    weather = _rows(store, "agentweather_weather_raw", location, hours)
    air = _rows(store, "agentweather_air_raw", location, hours)

    # A backfill or partial raw write can leave two providers at one timestamp.
    # Prefer the provider committed with the features, then the latest raw reading.
    def matched(raw, column):
        rows = raw.reset_index()
        expected = feature_rows[column].reindex(rows["timestamp"]).to_numpy()
        rows["source_matches"] = rows["source"].eq(expected)
        rows = rows.sort_values(["source_matches", "ingested_at"])
        return rows.drop_duplicates("timestamp", keep="last").set_index("timestamp")

    weather = matched(weather, "weather_source")
    air = matched(air, "air_source")
    raw = weather[WEATHER_TARGETS].join(air[["aqi_openweather_1_5"]], how="outer")
    observed = raw.reindex(index=hours, columns=list(METRICS)).apply(pd.to_numeric, errors="coerce")
    observed = observed.replace([np.inf, -np.inf], np.nan)
    # Provenance and location fields are useful for audits. Numeric features
    # and quality flags are the inputs consumed by Ridge and LSTM.
    features = feature_rows.select_dtypes(include=["number", "bool"]).drop(
        columns=["latitude", "longitude", "ingested_at_ms"], errors="ignore"
    )
    features = features.reindex(hours).astype("float64").replace([np.inf, -np.inf], np.nan)
    sources = air["source"].reindex(hours).astype(object)
    return HourlyData(features=features, observed=observed, air_sources=sources.where(sources.notna(), None))


def expected_origin(now: pd.Timestamp) -> pd.Timestamp:
    """Use this run's ingestion cutoff even when publishing crosses the hour."""
    latest = now.floor("h") - pd.Timedelta(hours=1)
    pinned = os.getenv("AGENTWEATHER_ORIGIN")
    if not pinned:
        return latest
    origin = pd.Timestamp(pinned)
    if origin not in (latest, latest - pd.Timedelta(hours=1)):
        raise ValueError("Invalid or expired ingestion cutoff. Restart ingestion.")
    return origin


def latest_window(
    store: HopsworksStore, settings: Settings, *, hours: int = 28 * 24,
    now: pd.Timestamp | None = None,
) -> HourlyData:
    """End on a real, completed feature hour, never on the padded end of a UTC day."""
    ceiling = (now if now is not None else pd.Timestamp.now(tz="UTC")).floor("h")
    start = ceiling - pd.Timedelta(hours=hours + 3)
    data = load_hourly(start.date(), ceiling.date(), settings=settings, store=store)
    available = data.features.loc[data.features.index < ceiling, "hour_local"].dropna()
    if available.empty or ceiling - available.index[-1] > pd.Timedelta(hours=3):
        raise ValueError("No recent completed feature hour. Check the ingestion run.")
    end = available.index[-1]
    window = slice(end - pd.Timedelta(hours=hours - 1), end)
    sources = data.air_sources.loc[window] if data.air_sources is not None else None
    return HourlyData(data.features.loc[window], data.observed.loc[window],
                      air_source=sources.get(end) if sources is not None else None, air_sources=sources)


def _rows(store: HopsworksStore, name: str, location: str, hours: pd.DatetimeIndex) -> pd.DataFrame:
    rows = store.read_frame(name=name, version=INGESTION_GROUP_VERSION)
    rows = rows.loc[rows["location_id"].eq(location)].copy()
    rows["timestamp"] = pd.to_datetime(rows["timestamp"], utc=True)
    rows["ingested_at"] = pd.to_datetime(rows["ingested_at"], utc=True)
    rows = rows.loc[rows["timestamp"].between(hours[0], hours[-1])]
    return rows.sort_values(["timestamp", "ingested_at"]).set_index("timestamp")
