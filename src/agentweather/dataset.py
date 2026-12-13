"""An hourly modeling window built from Feature Store inputs and raw labels."""
from __future__ import annotations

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

    # Weather sources may overlap after a recent range is backfilled. Use the
    # same source as each stored feature row when that source has a raw reading.
    weather = weather.reset_index()
    expected_source = feature_rows["weather_source"].reindex(weather["timestamp"]).to_numpy()
    weather["source_matches"] = weather["source"].eq(expected_source)
    weather = weather.sort_values(["source_matches", "ingested_at"])
    weather = weather.drop_duplicates("timestamp", keep="last").set_index("timestamp")
    air = air.loc[~air.index.duplicated(keep="last")]
    raw = weather[WEATHER_TARGETS].join(air[["aqi_openweather_1_5"]], how="outer")
    observed = raw.reindex(index=hours, columns=list(METRICS)).apply(pd.to_numeric, errors="coerce")
    observed = observed.replace([np.inf, -np.inf], np.nan)
    # Provenance and location fields are useful for audits. Numeric features
    # and quality flags are the inputs consumed by Ridge and LSTM.
    features = feature_rows.select_dtypes(include=["number", "bool"]).drop(
        columns=["latitude", "longitude", "ingested_at_ms"], errors="ignore"
    )
    features = features.reindex(hours).astype("float64").replace([np.inf, -np.inf], np.nan)
    return HourlyData(features=features, observed=observed)


def _rows(store: HopsworksStore, name: str, location: str, hours: pd.DatetimeIndex) -> pd.DataFrame:
    rows = store.read_frame(name=name, version=INGESTION_GROUP_VERSION)
    rows = rows.loc[rows["location_id"].eq(location)].copy()
    rows["timestamp"] = pd.to_datetime(rows["timestamp"], utc=True)
    rows["ingested_at"] = pd.to_datetime(rows["ingested_at"], utc=True)
    rows = rows.loc[rows["timestamp"].between(hours[0], hours[-1])]
    return rows.sort_values(["timestamp", "ingested_at"]).set_index("timestamp")
