"""Weather guidance issued 48 hours before valid time, never a future observation."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from agentweather.sources.http import ProviderError, get_json

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
FIELDS = ("precipitation", "relative_humidity_2m", "wind_direction_10m", "wind_speed_10m")
KEYS = tuple(name + "_previous_day2" for name in FIELDS)


def fetch(settings, first, last):
    # Even the last recursive lead (+28) plus two hours of smoothing was
    # forecast at least 18 hours before the original feature cutoff.
    start, end = first - pd.Timedelta(hours=11), last + pd.Timedelta(hours=2)
    try:
        payload = get_json(URL, {
            "latitude": settings.latitude if settings.latitude is not None else 33.72148,
            "longitude": settings.longitude if settings.longitude is not None else 73.04329,
            "hourly": ",".join(KEYS), "timezone": "UTC",
            "start_date": start.date().isoformat(), "end_date": end.date().isoformat(),
        }, timeout_seconds=10, attempts=2)
        hours = payload["hourly"]
        index = pd.to_datetime(hours["time"], utc=True)
        values = pd.DataFrame({k: hours[k] for k in KEYS}, index=index, dtype=float)
        values = values.reindex(pd.date_range(start, end, freq="h"))
        rain, humidity, angle, speed = values.to_numpy().T
        if not (np.isfinite(values.to_numpy()).all() and (rain >= 0).all() and (speed >= 0).all()
                and humidity.min() >= 0 and humidity.max() <= 100 and angle.min() >= 0 and angle.max() <= 360):
            raise ValueError("Incomplete guidance")
        return values
    except (ProviderError, KeyError, ValueError, TypeError, OverflowError) as exc:
        print(f"::warning::Archived guidance unavailable ({type(exc).__name__}). Using local forecast.")
        return None


def predictors(frame):
    rain, humidity, angle, speed = frame.to_numpy().T
    local = frame[KEYS[0]].rolling(5, center=True).mean().to_numpy()
    past = frame[KEYS[0]].rolling(12).sum().to_numpy()
    return np.column_stack([np.log1p(local * 10), humidity / 50, np.sin(np.radians(angle)),
                            np.cos(np.radians(angle)), speed / 5, np.log1p(past),
                            (rain + local) / 2, angle])


def fit(frame, train):
    if frame is None:
        return None
    x = pd.DataFrame(predictors(frame), index=frame.index).reindex(train.index).to_numpy()[:, :6]
    y = train[["aqi_openweather_1_5", "rain_probability_pct"]].to_numpy()
    valid = np.isfinite(x).all(axis=1) & np.isfinite(y).all(axis=1)
    if valid.sum() < 120:
        return None
    return Ridge(alpha=20).fit(x[valid], y[valid])


def adjust(model, frame, targets, direct):
    if model is None or frame is None:
        return direct
    x = pd.DataFrame(predictors(frame), index=frame.index).reindex(targets).to_numpy()
    valid = np.isfinite(x).all(axis=1)
    if not valid.any():
        return direct
    out = direct.copy()
    rows = out.reshape(-1, 8)
    air, probability = model.predict(x[valid, :6]).T
    # Limit AQI correction to forecast wet spells. Keep the fixed hazard rule.
    wet = x[valid, 5] > 0
    rows[valid, 0] = np.where(wet, np.clip(.75 * rows[valid, 0] + .25 * air, 1, 5), rows[valid, 0])
    rows[valid, 2] = .8 * rows[valid, 2] + .2 * x[valid, 6]
    rows[valid, 3] = np.clip(.2 * rows[valid, 3] + .8 * probability, 0, 100)
    bearing = rows[valid, 7]
    rows[valid, 7] = (bearing + .8 * ((x[valid, 7] - bearing + 180) % 360 - 180)) % 360
    return out
