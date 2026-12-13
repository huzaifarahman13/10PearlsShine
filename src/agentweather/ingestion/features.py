"""Leakage-safe calendar and rolling features for hourly records."""
from __future__ import annotations

import numpy as np
import pandas as pd


ROLLING_COLUMNS = (
    "temperature_c",
    "humidity_pct",
    "aqi_openweather_1_5",
    "wind_speed_kmh",
)


def add_time_features(
    frame: pd.DataFrame, timezone: str = "Asia/Karachi"
) -> pd.DataFrame:
    """Add local calendar features while preserving timestamps in UTC."""
    if "timestamp" not in frame.columns:
        raise ValueError("Feature frame requires a timestamp column.")
    result = frame.copy()
    timestamp = pd.to_datetime(result["timestamp"], utc=True).dt.tz_convert(timezone)
    result["hour_local"] = timestamp.dt.hour
    result["day_of_month_local"] = timestamp.dt.day
    result["month_local"] = timestamp.dt.month
    result["weekday_local"] = timestamp.dt.dayofweek
    result["hour_sin"] = np.sin(2.0 * np.pi * result["hour_local"] / 24.0)
    result["hour_cos"] = np.cos(2.0 * np.pi * result["hour_local"] / 24.0)
    return result


def add_rolling_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Calculate rolling values from data available at or before each timestamp."""
    if "timestamp" not in frame.columns:
        raise ValueError("Feature frame requires a timestamp column.")
    result = frame.copy()
    result["timestamp"] = pd.to_datetime(result["timestamp"], utc=True)
    result = result.sort_values("timestamp").reset_index(drop=True)

    for column in ROLLING_COLUMNS:
        if column not in result.columns:
            continue
        values = pd.to_numeric(result[column], errors="coerce")
        result[f"{column}_change_1h"] = values.diff()
        for window in (3, 6, 24):
            rolling = values.rolling(window=window, min_periods=window)
            result[f"{column}_mean_{window}h"] = rolling.mean()
            result[f"{column}_std_{window}h"] = rolling.std()

    return result
