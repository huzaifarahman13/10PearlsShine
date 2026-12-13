"""Fixed screening rules and the guaranteed no-LLM weather desk."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    metric: str
    threshold: float
    public: str
    sensitive: str
    workers: str
    below: bool = False


RULES = (
    Rule("air", "Poor air quality", "aqi_openweather_1_5", 4,
         "Check local air quality before exercising outside.",
         "Consider moving strenuous exercise indoors.",
         "Plan strenuous tasks for cleaner periods where possible."),
    Rule("heat", "High temperature", "temperature_c", 40,
         "Seek shade and avoid unnecessary midday exertion.",
         "Plan access to a cooler indoor space.",
         "Use the site heat plan and schedule water and shade breaks."),
    Rule("cold", "Freezing temperature", "temperature_c", 0,
         "Check for ice before travelling.",
         "Plan access to a warm space.",
         "Review cold exposure and footing before starting work.", below=True),
    Rule("rain", "Heavy hourly rain", "precipitation_mm", 10,
         "Avoid flooded crossings.",
         "Arrange a route away from low-lying roads.",
         "Check site drainage and avoid flowing water."),
    Rule("humidity", "Hot and humid conditions", "humidity_pct", 70,
         "Plan breaks in a cool place.",
         "Limit strenuous outdoor activity in the heat.",
         "Review heat stress controls with the site supervisor."),
    Rule("uv", "Elevated UV", "uv_index", 3,
         "Seek shade and use sun protection around midday.",
         "Plan extra shade for children and sun-sensitive people.",
         "Use protective clothing and arrange shaded breaks."),
    Rule("wind", "Strong wind", "wind_speed_kmh", 50,
         "Keep clear of loose objects and branches.",
         "Choose a sheltered route.",
         "Check site wind limits before exposed work."),
)


def rule_hours(forecast: pd.DataFrame, rule: Rule) -> pd.Series:
    """Return missing where the provider lacks any input for this rule."""
    series = forecast[rule.metric].astype("Float64")
    mask = series.le(rule.threshold) if rule.below else series.ge(rule.threshold)
    if rule.code == "humidity":
        temperature = forecast["temperature_c"].astype("Float64")
        mask = (mask & temperature.ge(30)).mask(series.isna() | temperature.isna())
    return mask


def alerts_for(forecast: pd.DataFrame) -> list[dict]:
    alerts = []
    for rule in RULES:
        affected = forecast.loc[rule_hours(forecast, rule), rule.metric]
        if affected.empty:
            continue
        peak = affected.idxmin() if rule.below else affected.idxmax()
        alerts.append({
            "code": rule.code, "title": rule.title, "metric": rule.metric,
            "threshold": rule.threshold, "peak": float(affected.loc[peak]),
            "peak_utc": peak.isoformat(), "hours_utc": [hour.isoformat() for hour in affected.index],
            "advice": {"general_public": rule.public, "sensitive_groups": rule.sensitive,
                       "outdoor_workers": rule.workers},
        })
    return alerts


def write_report(forecast: pd.DataFrame, alerts: list[dict], timezone: str) -> str:
    local = forecast.tz_convert(timezone)
    temp = local.temperature_c
    wind = local.loc[local.wind_speed_kmh.idxmax()]
    compass = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    bearing = compass[int((wind.wind_direction_deg + 22.5) // 45) % 8]
    lead = "The outlook flags " + ", ".join(a["title"].lower().replace("uv", "UV") for a in alerts) + "." if alerts else (
        "None of the project's screening thresholds were reached."
    )
    return (
        f"ISLAMABAD, {local.index[0]:%d %b %H:%M} to {local.index[-1]:%d %b %H:%M} PKT — "
        f"{lead} Temperatures are forecast to range from {temp.min():.1f} to {temp.max():.1f} °C, "
        f"with the high around {temp.idxmax():%H:%M}. "
        f"The model projects {local.precipitation_mm.sum():.1f} mm of precipitation, "
        f"with an hourly rain chance peaking at {local.rain_probability_pct.max():.0f}%. "
        f"Humidity ranges from {local.humidity_pct.min():.0f}% to {local.humidity_pct.max():.0f}%. "
        f"Winds could reach {wind.wind_speed_kmh:.0f} km/h from the {bearing}. "
        f"Peak UV is {local.uv_index.max():.1f} and the OpenWeather air quality index "
        f"could reach {local.aqi_openweather_1_5.max():.1f} on its 1–5 scale. "
        "Experimental forecast. Check official local advisories."
    )
