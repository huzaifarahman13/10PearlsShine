"""Replay +24-hour hazard decisions against raw provider values without writing to the live ledger."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from agentweather.agents.bulletin import RULES, rule_hours
from agentweather.config import Settings
from agentweather.dataset import METRICS, load_hourly
from agentweather.modeling.common import HORIZON
from agentweather.modeling.registry import load_champion
from agentweather.storage.hopsworks import HopsworksStore


def score_alerts(observed: pd.DataFrame, predicted: pd.DataFrame) -> pd.DataFrame:
    if not observed.index.equals(predicted.index):
        raise ValueError("Expected observations and forecasts at the same target hours.")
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/generated/alert_replay.csv"))
    args = parser.parse_args()
    settings = Settings.from_env()
    store = HopsworksStore.connect(settings)
    champion = load_champion(store)
    if champion is None:
        raise RuntimeError("No registered champion to replay.")
    start, split, end = (pd.Timestamp(champion.manifest[key])
                         for key in ("data_start_utc", "validation_start_utc", "validation_end_utc"))
    champion.check_holdout(split)
    window = load_hourly(start.date(), end.date(), settings=settings, store=store)
    window.features = window.features.loc[start:end]
    window.observed = window.observed.loc[start:end]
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


if __name__ == "__main__":
    main()
