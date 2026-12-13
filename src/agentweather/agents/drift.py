"""Compare recent features and matured 24-hour forecasts with training references."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

from agentweather.dataset import METRICS, HourlyData


DATA_THRESHOLD = 0.40
ERROR_MULTIPLIER = 1.50
COOLDOWN = pd.Timedelta(hours=24)


def _distance(reference: np.ndarray, live: np.ndarray, metric: str) -> float:
    def ks(left, right):
        return float(ks_2samp(left, right, method="asymp").statistic)

    if metric != "wind_direction_deg":
        return ks(reference, live)
    return max(ks(fn(np.deg2rad(reference)), fn(np.deg2rad(live))) for fn in (np.sin, np.cos))


def _matured(history: pd.DataFrame, version: int, observed: pd.DataFrame) -> pd.DataFrame:
    if history.empty:
        return pd.DataFrame(index=observed.index, columns=list(METRICS), dtype=float)
    rows = history.loc[
        history.kind.eq("forecast") & history.horizon.eq(24) & history.model_version.eq(version)
        & history.target_utc.isin(observed.index)
    ]
    return rows.pivot(index="target_utc", columns="metric", values="value").reindex_like(observed)


def check_drift(data: HourlyData, history: pd.DataFrame, version: int, reference: dict) -> list[dict]:
    observed = data.observed.tail(72)
    estimates = _matured(history, version, observed)
    checks = []
    for metric in METRICS:
        live = data.features[metric].tail(72).dropna().to_numpy()
        training = np.asarray(reference["features"][metric])
        distance = _distance(training, live, metric) if min(len(training), len(live)) >= 48 else None
        checks.append(_check("data", metric, len(live), distance, DATA_THRESHOLD))
        residuals = (estimates[metric] - observed[metric]).dropna().to_numpy()
        if metric == "wind_direction_deg":
            residuals = (residuals + 180) % 360 - 180
        usual = reference["rmse_24h"].get(metric)
        threshold = None if usual is None else ERROR_MULTIPLIER * usual
        rmse = float(np.sqrt(np.mean(residuals ** 2))) if len(residuals) >= 24 else None
        checks.append(_check("model", metric, len(residuals), rmse, threshold))
    return checks


def _check(kind, metric, n, score, threshold):
    enough = score is not None and threshold is not None
    return {"drift_type": kind, "metric": metric, "n": n, "score": score,
            "threshold": threshold, "status": ("insufficient" if not enough else
                                               "drift" if score > threshold else "ok")}


def decide(checks: list[dict], previous: dict, origin: pd.Timestamp, enabled: bool) -> dict:
    events = [dict(c) for c in checks if c["status"] == "drift"]
    last = previous.get("last_request_utc")
    ready = not last or origin - pd.Timestamp(last) >= COOLDOWN
    request = bool(events and ready and enabled)
    action = "training_requested" if request else ("cooldown" if enabled else "training_paused")
    for event in events:
        event.update(time_utc=origin.isoformat(), action=action)
    return {"checks": checks, "events": events, "retrain": request,
            "last_request_utc": origin.isoformat() if request else last}
