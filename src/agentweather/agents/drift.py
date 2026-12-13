"""Compare recent features and matured 24-hour forecasts with training references."""
from __future__ import annotations

import json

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


def _matured(history, version, observed, reference):
    """Pair each observed target with the issuing model's own expected error."""
    estimates = pd.DataFrame(index=observed.index, columns=list(METRICS), dtype=float)
    expected = estimates.copy()
    if history.empty:
        return estimates, expected
    rows = history.loc[
        history.kind.eq("forecast") & history.horizon.eq(24) & history.target_utc.isin(observed.index)
    ]
    for row in rows.sort_values("model_version").itertuples():
        usual = json.loads(getattr(row, "payload", "{}")).get("validation_rmse")
        if usual is None and row.model_version == version:
            # Legacy rows don't contain a reference. Never assign another model's error to them.
            usual = reference["rmse_24h"].get(row.metric)
        if usual is not None:
            estimates.at[row.target_utc, row.metric] = row.value
            expected.at[row.target_utc, row.metric] = usual
    return estimates, expected


def check_drift(data: HourlyData, history: pd.DataFrame, version: int, reference: dict) -> list[dict]:
    observed = data.observed.tail(72)
    estimates, expected = _matured(history, version, observed, reference)
    checks = []
    for metric in METRICS:
        live = data.features[metric].tail(72).dropna().to_numpy()
        training = np.asarray(reference["features"][metric])
        distance = _distance(training, live, metric) if min(len(training), len(live)) >= 48 else None
        checks.append(_check("data", metric, len(live), distance, DATA_THRESHOLD))
        errors = (estimates[metric] - observed[metric]).dropna()
        residuals = errors.to_numpy()
        if metric == "wind_direction_deg":
            residuals = (residuals + 180) % 360 - 180
        paired = expected.loc[errors.index, metric].to_numpy()
        usual = float(np.sqrt(np.mean(paired ** 2))) if len(paired) else reference["rmse_24h"].get(metric)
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
