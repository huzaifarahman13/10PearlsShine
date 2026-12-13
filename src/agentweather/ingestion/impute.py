"""Conservative short-gap handling for hourly data."""
from __future__ import annotations

import pandas as pd


# Interpolate only continuous measurements where a short linear bridge is
# meaningful. Rainfall amounts and compass bearings remain missing.
INTERPOLATION_COLUMNS = (
    "temperature_c",
    "humidity_pct",
    "uv_index",
    "wind_speed_kmh",
)
PRESERVED_WEATHER_COLUMNS = (
    *INTERPOLATION_COLUMNS,
    "precipitation_mm",
    "rain_probability_pct",
    "wind_direction_deg",
)


def fill_short_weather_gaps(frame: pd.DataFrame, max_gap_hours: int = 2) -> pd.DataFrame:
    """Interpolate complete interior gaps up to max_gap_hours; AQI stays raw."""
    if max_gap_hours < 0:
        raise ValueError("max_gap_hours must be non-negative.")
    if "timestamp" not in frame.columns:
        raise ValueError("Hourly frame requires a timestamp column.")

    result = frame.copy()
    result["timestamp"] = pd.to_datetime(result["timestamp"], utc=True)
    result = result.sort_values("timestamp").drop_duplicates("timestamp", keep="last")
    result = result.set_index("timestamp").asfreq("h")

    for column in INTERPOLATION_COLUMNS:
        if column not in result.columns:
            continue
        original_missing = result[column].isna()
        # Interpolate all bounded gaps, then accept only whole runs within the limit.
        candidate = result[column].interpolate(method="time", limit_area="inside")
        run_id = original_missing.ne(original_missing.shift()).cumsum()
        run_size = original_missing.groupby(run_id).transform("sum")
        fillable = original_missing & run_size.le(max_gap_hours)
        result[column] = result[column].where(~fillable, candidate)
        result[f"{column}_imputed"] = fillable & result[column].notna()

    if "aqi_openweather_1_5" in result.columns:
        result["aqi_missing"] = result["aqi_openweather_1_5"].isna()

    available = [column for column in PRESERVED_WEATHER_COLUMNS if column in result]
    result["weather_missing"] = result[available].isna().any(axis=1) if available else False
    result.index.name = "timestamp"
    return result.reset_index()
