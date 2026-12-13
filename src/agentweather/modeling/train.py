"""Train and compare the three forecast families on a chronological holdout."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from agentweather.config import Settings
from agentweather.dataset import METRICS, load_hourly
from agentweather.modeling.common import HORIZON, LEADS, LOOKBACK, previous_day, score, target_hours
from agentweather.modeling.estimators import LstmForecast, RidgeForecast, SarimaxForecast
from agentweather.storage.hopsworks import INGESTION_GROUP_VERSION, HopsworksStore


def _save_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _benchmark_id(hours: pd.DatetimeIndex, observed: np.ndarray, baseline: np.ndarray) -> str:
    digest = hashlib.sha256()
    digest.update("|".join(timestamp.isoformat() for timestamp in hours).encode())
    for array in (observed, baseline):
        finite = np.isfinite(array)
        digest.update(finite.tobytes())
        digest.update(np.where(finite, array, 0).astype("<f8").tobytes())
    return digest.hexdigest()[:20]


def _registry_run(
    store: HopsworksStore, output: Path, ratios: dict[str, float], benchmark_id: str,
) -> dict:
    registry = store.project.get_model_registry()
    suffix = f"benchmark={benchmark_id}"
    registered = {}
    for family, ratio in ratios.items():
        if family == "previous_day":
            continue
        name = f"agentweather_{family}"
        description = f"Islamabad {family}; {suffix}"
        matching = [
            candidate for candidate in registry.get_models(name)
            if candidate.description == description
            and abs(candidate.training_metrics.get("rmse_ratio", -1) - ratio) < 1e-6
        ]
        if matching:
            candidate = max(matching, key=lambda model: model.version)
        else:
            candidate = registry.python.create_model(
                name, metrics={"rmse_ratio": ratio}, description=description,
            )
            candidate.save(str(output / family), keep_original_files=True)
        registered[family] = candidate.version

    champion_name = "agentweather_champion"
    versions = registry.get_models(champion_name)
    incumbent = max(versions, key=lambda model: model.version, default=None)
    winner = min(ratios, key=ratios.get)
    state = {
        "candidate_versions": registered,
        "promoted": False,
        "champion_version": incumbent.version if incumbent else None,
    }
    if winner == "previous_day" or ratios[winner] >= 1:
        return {**state, "reason": "No candidate strictly beat the 24-hour baseline."}
    if incumbent is not None:
        if not (incumbent.description or "").endswith(suffix):
            return {**state, "reason": "The incumbent must be scored on this same holdout before replacement."}
        if ratios[winner] >= float(incumbent.training_metrics["rmse_ratio"]) - 1e-6:
            return {**state, "reason": "The incumbent matched or beat the best candidate."}

    model = registry.python.create_model(
        champion_name, metrics={"rmse_ratio": ratios[winner]},
        description=f"Islamabad champion from {winner}; {suffix}",
    )
    model.save(str(output / winner), keep_original_files=True)
    return {**state, "promoted": True, "family": winner, "champion_version": model.version}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path("reports/generated/training"))
    parser.add_argument("--register", action="store_true", help="Register candidates and apply the promotion rule.")
    args = parser.parse_args()

    settings = Settings.from_env()
    store = HopsworksStore.connect(settings)
    data = load_hourly(args.start, args.end, settings=settings, store=store)
    n_hours = len(data.observed)
    split = int(n_hours * 0.75)
    training_origins = np.arange(LOOKBACK - 1, split - HORIZON)
    validation_origins = np.arange(split - 1, n_hours - HORIZON)
    if not training_origins.size or not validation_origins.size:
        parser.error("Choose a date range with enough hours for the 24-hour input and validation windows.")

    actuals = data.observed.to_numpy()
    truth = actuals[target_hours(validation_origins)]
    baseline = previous_day(actuals, validation_origins)
    predictions = {"previous_day": baseline}
    models = {}
    factories = {
        "sarimax": lambda: SarimaxForecast.fit(data, split, settings.city_timezone),
        "ridge": lambda: RidgeForecast.fit(data, training_origins, split),
        "lstm": lambda: LstmForecast.fit(data, training_origins, split),
    }
    for name, fit in factories.items():
        print(f"Training {name} on the earlier hours.", flush=True)
        model = fit()
        models[name] = model
        predictions[name] = model.predict(data, validation_origins)

    summary, by_lead, ratios = score(truth, predictions)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out / "scores_by_metric.csv", index=False, float_format="%.6f")
    by_lead.to_csv(out / "scores_by_horizon.csv", index=False, float_format="%.6f")

    hours = data.observed.index
    benchmark = _benchmark_id(hours[split:], truth, baseline)
    winner = min(ratios, key=ratios.get)
    if ratios[winner] >= 1:
        winner = "previous_day"
    manifest = {
        "data_start_utc": hours[0].isoformat(),
        "training_end_utc": hours[split - 1].isoformat(),
        "validation_start_utc": hours[split].isoformat(),
        "validation_end_utc": hours[-1].isoformat(),
        "feature_group_version": INGESTION_GROUP_VERSION,
        "train_origins": len(training_origins),
        "validation_origins": len(validation_origins),
        "forecast_only_origins": HORIZON,
        "metric_fields": list(METRICS),
        "benchmark_id": benchmark,
        "macro_rmse_ratio": ratios,
        "selected_family": winner,
        "libraries": {package: version(package) for package in (
            "pandas", "numpy", "statsmodels", "scikit-learn", "torch", "joblib",
        )},
    }
    for name, model in models.items():
        folder = out / name
        folder.mkdir(exist_ok=True)
        joblib.dump(model, folder / "model.joblib", compress=3)
        _save_json(folder / "manifest.json", {**manifest, "family": name})
    _save_json(out / "summary.json", manifest)

    latest = np.array([n_hours - 1])
    forecast = previous_day(actuals, latest) if winner == "previous_day" else models[winner].predict(data, latest)
    forecast = pd.DataFrame(forecast[0], columns=list(METRICS))
    forecast.insert(0, "target_time", hours[-1] + pd.to_timedelta(LEADS, unit="h"))
    forecast.to_csv(out / "example_forecast.csv", index=False, float_format="%.6f")
    print("Validation macro RMSE ratio (lower is better):", json.dumps(ratios), flush=True)
    if args.register:
        result = _registry_run(store, out, ratios, benchmark)
        _save_json(out / "registry.json", result)
        print("Registry result:", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
