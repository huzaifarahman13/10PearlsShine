"""Replay +24-hour hazard decisions against raw provider values without writing to the live ledger."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from agentweather.agents.bulletin import RULES, rule_hours
from agentweather.agents.outlook import segments
from agentweather.dataset import HourlyData
from agentweather.config import Settings
from agentweather.dataset import METRICS, load_hourly
from agentweather.modeling.common import HORIZON
from agentweather.modeling.registry import load_champion
from agentweather.storage.hopsworks import HopsworksStore


def _align_targets(observed: pd.DataFrame, predicted: pd.DataFrame) -> pd.DataFrame:
    """Match exact instants across the ledger's microseconds and pandas time grids."""
    actual, issued = observed.index, predicted.index
    if actual.equals(issued):
        return predicted
    if all(isinstance(index, pd.DatetimeIndex) and index.tz is not None for index in (actual, issued)):
        if actual.tz_convert("UTC").as_unit("ns").equals(issued.tz_convert("UTC").as_unit("ns")):
            return predicted.set_axis(actual)
    raise ValueError("Expected observations and forecasts at the same target hours.")


def score_alerts(observed: pd.DataFrame, predicted: pd.DataFrame) -> pd.DataFrame:
    predicted = _align_targets(observed, predicted)
    scores = []
    for rule in RULES:
        actual = rule_hours(observed, rule)
        forecast = rule_hours(predicted, rule)
        valid = actual.notna() & forecast.notna()
        truth, flag = actual[valid], forecast[valid]
        hits = int((truth & flag).sum())
        misses = int((truth & ~flag).sum())
        false_alarms = int((~truth & flag).sum())
        scores.append({
            "rule": rule.code, "hours": len(truth), "hits": hits, "misses": misses,
            "false_alarms": false_alarms,
            "precision": hits / (hits + false_alarms) if hits + false_alarms else None,
            "recall": hits / (hits + misses) if hits + misses else None,
        })
    return pd.DataFrame(scores)


def replay_issuance(model, window, origins, timezone):
    """Measure the usual leads 2 through 25 with exactly the live input history."""
    residuals = []
    for i in origins:
        if i < 119 or i + HORIZON + 1 >= len(window.observed):
            continue
        inputs = HourlyData(window.features.iloc[i-119:i+1], window.observed.iloc[i-119:i+1], guidance=window.guidance)
        truth = window.observed.iloc[i+2:i+2+HORIZON]
        forecast = pd.concat([frame.iloc[part] for _, frame, part in
                              segments(model, inputs, truth.index[0], timezone)])
        errors = _align_targets(truth, forecast) - truth
        errors["wind_direction_deg"] = (errors.wind_direction_deg + 180) % 360 - 180
        residuals.append(errors[list(METRICS)].to_numpy())
    if not residuals:
        raise ValueError("No complete 120-hour input and 25-hour evaluation window.")
    errors = np.stack(residuals)
    return pd.DataFrame({
        "metric": list(METRICS),
        "n": np.isfinite(errors).sum(axis=(0, 1)),
        "rmse": np.sqrt(np.nanmean(errors**2, axis=(0, 1))),
        "mae": np.nanmean(abs(errors), axis=(0, 1)),
        "tail_rmse": np.sqrt(np.nanmean(errors[:, -1, :]**2, axis=0)),
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/generated/alert_replay.csv"))
    parser.add_argument("--issuance", type=Path, help="Also export a replay of future-only issuance.")
    parser.add_argument("--version", type=int, help="Replay a specific registered champion.")
    args = parser.parse_args()
    settings = Settings.from_env()
    store = HopsworksStore.connect(settings)
    champion = load_champion(store, args.version)
    if champion is None:
        raise RuntimeError("No registered champion to replay.")
    start, split, end = (pd.Timestamp(champion.manifest[key])
                         for key in ("data_start_utc", "validation_start_utc", "validation_end_utc"))
    champion.check_holdout(split)
    window = load_hourly(start.date(), end.date(), settings=settings, store=store)
    window.features = window.features.loc[start:end]
    window.observed = window.observed.loc[start:end]
    if getattr(champion.model, "correction", None) is not None:
        from agentweather.modeling.guidance import fetch
        window.guidance = fetch(settings, start, end)
        if window.guidance is None:
            raise RuntimeError("The registered model needs archived guidance for validation replay.")
    hours = window.observed.index
    origins = np.arange(hours.get_loc(split) - 1, len(hours) - HORIZON)
    actual = window.observed.iloc[origins + HORIZON]
    predictions = champion.model.predict(window, origins)[:, -1, :]
    predicted = pd.DataFrame(predictions, index=actual.index, columns=list(METRICS))
    scores = score_alerts(actual, predicted)
    scores.insert(0, "champion_version", champion.version)
    scores.insert(1, "start_utc", actual.index[0].isoformat())
    scores.insert(2, "end_utc", actual.index[-1].isoformat())
    print(scores.to_string(index=False))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    scores.to_csv(args.output, index=False, float_format="%.4f")
    if args.issuance:
        args.issuance.parent.mkdir(parents=True, exist_ok=True)
        replay_issuance(champion.model, window, origins, settings.city_timezone).to_csv(
            args.issuance, index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
