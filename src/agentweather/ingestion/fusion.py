"""UTC hourly alignment and deterministic source fusion."""
from __future__ import annotations

import pandas as pd


def align_hourly_sources(
    weather_records: list[dict],
    air_records: list[dict],
) -> pd.DataFrame:
    """Outer-join source observations on city and UTC hour.

    Values remain source-specific; this avoids averaging unlike AQI scales or
    silently replacing missing observations. Source and fetch-time provenance
    are carried through for quality checks and later raw/feature storage.
    """
    weather = _to_hourly_frame(weather_records)
    air = _to_hourly_frame(air_records)
    weather = weather.rename(
        columns={"source": "weather_source", "fetched_at": "weather_fetched_at"}
    )
    air = air.rename(
        columns={"source": "air_source", "fetched_at": "air_fetched_at"}
    )

    if weather.empty and air.empty:
        return pd.DataFrame(columns=["location_id", "timestamp"])
    keys = ["location_id", "timestamp"]
    if weather.empty:
        return air.sort_values(keys).reset_index(drop=True)
    if air.empty:
        return weather.sort_values(keys).reset_index(drop=True)
    return (
        weather.merge(air, on=keys, how="outer", validate="one_to_one")
        .sort_values(keys)
        .reset_index(drop=True)
    )


def _to_hourly_frame(records: list[dict]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(columns=["location_id", "timestamp"])
    frame = pd.DataFrame.from_records(records)
    required = {"location_id", "timestamp"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Records are missing required columns: {sorted(missing)}")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True).dt.floor("h")
    if frame.duplicated(["location_id", "timestamp"]).any():
        raise ValueError("A source returned duplicate location/hour records.")
    return frame
