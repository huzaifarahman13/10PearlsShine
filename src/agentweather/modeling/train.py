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
from agentweather.dataset import METRICS, latest_window, load_hourly
from agentweather.modeling.registry import Champion, load_champion, monitoring_reference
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


def promotion_decision(ratios: dict[str, float], incumbent_ratio: float | None, *, missing_guidance: bool = False) -> tuple[str, str]:
    winner = min(ratios, key=ratios.get)
    if missing_guidance:
        return winner, "Guidance unavailable. Keep the guided incumbent until a complete comparison."
    if winner == "previous_day" or ratios[winner] >= 1:
        return winner, "No candidate strictly beat the 24-hour baseline."
    if incumbent_ratio is not None and ratios[winner] >= incumbent_ratio - 1e-6:
        return winner, "The incumbent matched or beat the best candidate."
    return winner, ""


def _registry_run(
    store: HopsworksStore, output: Path, ratios: dict[str, float], benchmark_id: str,
    incumbent: Champion | None, incumbent_ratio: float | None, *, missing_guidance: bool = False,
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
    current = max((int(m.version) for m in registry.get_models(champion_name)), default=None)
    if current != (incumbent.version if incumbent else None):
        raise RuntimeError("The champion changed during validation. Rerun before promoting.")
    winner, reason = promotion_decision(ratios, incumbent_ratio, missing_guidance=missing_guidance)
    state = {
        "candidate_versions": registered,
        "promoted": False,
        "champion_version": incumbent.version if incumbent else None,
    }
    state["incumbent_rmse_ratio"] = incumbent_ratio
    if reason:
        return {**state, "reason": reason}

    model = registry.python.create_model(
        champion_name, metrics={"rmse_ratio": ratios[winner]},
        description=f"Islamabad champion from {winner}; {suffix}",
    )
    model.save(str(output / winner), keep_original_files=True)
    return {**state, "promoted": True, "family": winner, "champion_version": model.version}


def training_windows(n_hours):
    """Return disjoint train and validation origin sets for a chronological split."""
    split = int(n_hours * 0.75)
    training_origins = np.arange(LOOKBACK - 1, split - HORIZON)
    validation_origins = np.arange(split - 1, n_hours - HORIZON)
    if not training_origins.size or not validation_origins.size:
        raise ValueError("Choose a date range with enough hours for the 24-hour input and validation windows.")
    return split, training_origins, validation_origins


def fit_holdout(data, split, training_origins, validation_origins, timezone):
    """Use the same estimators and persistence baseline in production and the demo."""
    predictions = {"previous_day": previous_day(data.observed.to_numpy(), validation_origins)}
    models = {}
    factories = {
        "sarimax": lambda: SarimaxForecast.fit(data, split, timezone),
        "ridge": lambda: RidgeForecast.fit(data, training_origins, split),
        "lstm": lambda: LstmForecast.fit(data, training_origins, split),
    }
    for name, fit in factories.items():
        print(f"Training {name} on the earlier hours.", flush=True)
        model = fit()
        models[name] = model
        predictions[name] = model.predict(data, validation_origins)
    return models, predictions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--rolling", action="store_true", help="Use the latest 28 days of completed hours.")
    parser.add_argument("--output", type=Path, default=Path("reports/generated/training"))
    parser.add_argument("--register", action="store_true", help="Register candidates and apply the promotion rule.")
    args = parser.parse_args()

    if args.rolling:
        if args.start or args.end:
            parser.error("Choose either --rolling or a fixed date range.")
    elif not (args.start and args.end):
        parser.error("Supply --rolling or both --start and --end.")
    settings = Settings.from_env()
    store = HopsworksStore.connect(settings)
    if args.rolling:
        data = latest_window(store, settings)
        print(f"Rolling window {data.features.index[0]} through {data.features.index[-1]}", flush=True)
    else:
        data = load_hourly(args.start, args.end, settings=settings, store=store)
    n_hours = len(data.observed)
    try:
        split, training_origins, validation_origins = training_windows(n_hours)
    except ValueError as exc:
        parser.error(str(exc))
    from agentweather.modeling.guidance import fetch
    data.guidance = fetch(settings, data.observed.index[0], data.observed.index[-1])
    actuals = data.observed.to_numpy()
    truth = actuals[target_hours(validation_origins)]
    models, predictions = fit_holdout(data, split, training_origins, validation_origins,
                                     settings.city_timezone)
    baseline = predictions["previous_day"]

    incumbent = load_champion(store) if args.register else None
    missing_guidance = bool(incumbent and getattr(incumbent.model, "correction", None) is not None
                            and data.guidance is None)
    if missing_guidance:
        print("::warning::Evaluating local fallbacks only. Promotion is disabled for this run.")
    if incumbent:
        incumbent.check_holdout(data.observed.index[split])
        predictions["incumbent"] = incumbent.model.predict(data, validation_origins)
    summary, by_lead, ratios = score(truth, predictions)
    incumbent_ratio = ratios.pop("incumbent", None)
    if args.register:
        counts = summary.loc[summary.model == "previous_day", "n"]
        if counts.min() == 0 or not np.isfinite(list(ratios.values())).all():
            raise ValueError("Cannot register models with missing validation metrics.")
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
        "feature_group_version": getattr(store, "group_version", INGESTION_GROUP_VERSION),
        "train_origins": len(training_origins),
        "validation_origins": len(validation_origins),
        "forecast_only_origins": HORIZON,
        "metric_fields": list(METRICS),
        "benchmark_id": benchmark,
        "guidance": "previous_day2" if data.guidance is not None else None,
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
        _save_json(folder / "monitoring.json", monitoring_reference(data.features.iloc[:split], by_lead, name))
        summary.loc[summary.model == name].to_csv(folder / "validation.csv", index=False)
        by_lead.loc[by_lead.model == name].to_csv(folder / "horizons.csv", index=False)
    _save_json(out / "summary.json", manifest)

    latest = np.array([n_hours - 1])
    forecast = previous_day(actuals, latest) if winner == "previous_day" else models[winner].predict(data, latest)
    forecast = pd.DataFrame(forecast[0], columns=list(METRICS))
    forecast.insert(0, "target_time", hours[-1] + pd.to_timedelta(LEADS, unit="h"))
    forecast.to_csv(out / "example_forecast.csv", index=False, float_format="%.6f")
    print("Validation macro RMSE ratio (lower is better):", json.dumps(ratios), flush=True)
    if args.register:
        result = _registry_run(store, out, ratios, benchmark, incumbent, incumbent_ratio,
                               missing_guidance=missing_guidance)
        _save_json(out / "registry.json", result)
        print("Registry result:", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
