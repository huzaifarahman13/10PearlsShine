"""Fill short gaps without looking beyond the row's forecast origin."""
from __future__ import annotations

import pandas as pd


FORWARD_FILL_COLUMNS = ("temperature_c", "humidity_pct", "uv_index", "wind_speed_kmh")
WEATHER_COLUMNS = (
    *FORWARD_FILL_COLUMNS,
    "precipitation_mm",
    "rain_probability_pct",
    "wind_direction_deg",
)


def fill_short_weather_gaps(frame: pd.DataFrame, max_gap_hours: int = 2) -> pd.DataFrame:
    """Carry the last reading through up to two missing hours on a UTC grid."""
    if max_gap_hours < 0:
        raise ValueError("max_gap_hours must be non-negative.")
    result = frame.copy()
    result["timestamp"] = pd.to_datetime(result["timestamp"], utc=True)
    result = result.sort_values("timestamp").set_index("timestamp", verify_integrity=True)
    result = result.asfreq("h")
    for column in WEATHER_COLUMNS:
        if column not in result:
            continue
        original_missing = result[column].isna()
        if max_gap_hours and column in FORWARD_FILL_COLUMNS:
            result[column] = result[column].ffill(limit=max_gap_hours)
        result[f"{column}_imputed"] = original_missing & result[column].notna()
        result[f"{column}_missing"] = result[column].isna()

    if "aqi_openweather_1_5" in result:
        result["aqi_missing"] = result["aqi_openweather_1_5"].isna()
    weather_columns = [column for column in WEATHER_COLUMNS if column in result]
    result["weather_missing"] = result[weather_columns].isna().any(axis=1)
    return result.reset_index()
