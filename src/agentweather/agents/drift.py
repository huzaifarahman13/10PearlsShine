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


def _matured(history, version, observed, reference, mixed=False):
    """Pair each observed target with the issuing model's own expected error."""
    estimates = pd.DataFrame(index=observed.index, columns=list(METRICS), dtype=float)
    expected = estimates.copy()
    if history.empty:
        return estimates, expected
    rows = history.loc[
        history.kind.eq("forecast") & history.horizon.eq(24) & history.target_utc.isin(observed.index)
    ]
    legacy = {}
    if mixed:
        from pathlib import Path
        from agentweather.modeling.registry import lead_errors
        rows = history.loc[history.kind.eq("forecast") & history.horizon.between(1, 24)
                           & history.target_utc.isin(observed.index)]
        for old in (7, 8, 9):
            path = Path(f"reports/archive/v{old}_horizons.csv")
            if old != version and path.exists() and rows.model_version.eq(old).any():
                legacy[old] = lead_errors(path)
    # Take the most recently issued eligible prediction per distinct observed hour.
    order = "written_at_ms" if "written_at_ms" in rows else "model_version"
    for row in rows.sort_values(order).itertuples():
        if getattr(row, "written_at_ms", 0) >= row.target_utc.timestamp() * 1000:
            continue
        usual = json.loads(getattr(row, "payload", "{}")).get("validation_rmse")
        if mixed and usual is None:
            lookup = reference.get("lead_rmse", {}) if row.model_version == version else legacy.get(row.model_version, {})
            usual = lookup.get((row.horizon, row.metric))
        if usual is None and row.model_version == version and row.horizon == 24:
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
        checks.append(_error_check("model", metric, estimates, observed, expected,
                                   reference["rmse_24h"].get(metric)))
    if reference.get("lead_rmse") and "written_at_ms" in history:
        estimates, expected = _matured(history, version, observed, reference, mixed=True)
        for metric in METRICS:
            checks.append(_error_check("mixed", metric, estimates, observed, expected, None))
    return checks


def _error_check(kind, metric, estimates, observed, expected, fallback):
    errors = (estimates[metric] - observed[metric]).dropna()
    residuals = errors.to_numpy()
    if metric == "wind_direction_deg":
        residuals = (residuals + 180) % 360 - 180
    paired = expected.loc[errors.index, metric].to_numpy()
    usual = float(np.sqrt(np.mean(paired ** 2))) if len(paired) else fallback
    threshold = None if usual is None else ERROR_MULTIPLIER * usual
    rmse = float(np.sqrt(np.mean(residuals ** 2))) if len(residuals) >= 24 else None
    return _check(kind, metric, len(residuals), rmse, threshold)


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
