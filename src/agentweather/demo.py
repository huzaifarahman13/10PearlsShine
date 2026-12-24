"""Run a local evaluator demo or a read-only preview with live providers."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

import numpy as np
import pandas as pd

from agentweather.agents.graph import run_graph
from agentweather.agents.ledger import Ledger, previous_state
from agentweather.agents.outlook import window_start
from agentweather.config import Settings
from agentweather.dashboard import build
from agentweather.dataset import HourlyData, METRICS, WEATHER_TARGETS
from agentweather.ingestion.pipeline import (
    AIR_FIELDS, HOUR, LOOKBACK_HOURS, WEATHER_FIELDS, Batch, Location, _source_frame,
    build_batch, collect,
)
from agentweather.modeling.common import score, target_hours
from agentweather.modeling.registry import Champion, load_champion, monitoring_reference
from agentweather.modeling.train import fit_holdout, training_windows
from agentweather.storage.hopsworks import HopsworksStore


def fixture(settings: Settings) -> Batch:
    """Produce deterministic synthetic provider records including a weather gap."""
    city = Location("islamabad_pk", 33.72148, 73.04329)
    end = pd.Timestamp("2026-01-29T00:00Z")
    start = end - 28 * 24 * HOUR
    read_start = start - LOOKBACK_HOURS * HOUR
    weather, air = [], []
    rng = np.random.default_rng(26)
    for offset, timestamp in enumerate(pd.date_range(read_start, end, freq="h", inclusive="left")):
        diurnal = np.sin(2 * np.pi * (timestamp.hour - 3) / 24)
        uv = max(0, np.sin(np.pi * (timestamp.hour - 2) / 12))
        slow = np.sin(2 * np.pi * offset / 121)
        storm = max(0, 0.8 * slow + rng.normal(0, 0.35) - 0.5)
        common = {"timestamp": timestamp, "fetched_at": timestamp + HOUR, "location_id": city.id}
        weather.append({
            **common, "source": "synthetic_weather",
            "temperature_c": None if offset in (100, 101) else 16 + 8 * diurnal + 2 * slow,
            "humidity_pct": 65 - 18 * diurnal + 8 * slow, "uv_index": 5 * uv,
            "wind_speed_kmh": 14 + 7 * slow + 2 * diurnal,
            "wind_direction_deg": (330 + 65 * slow + 7 * diurnal) % 360,
            "precipitation_mm": 4 * storm, "rain_probability_pct": min(100, 110 * storm),
        })
        air.append({
            **common, "source": "synthetic_air", **dict.fromkeys(AIR_FIELDS, 8.0),
            "aqi_openweather_1_5": int(np.clip(np.rint(3 + 1.35 * slow - 0.4 * diurnal), 1, 5)),
            "pm2_5_ug_m3": 40 + 20 * slow,
        })
    return build_batch(
        settings, city, _source_frame(weather, WEATHER_FIELDS, read_start, end, "fixture weather"),
        _source_frame(air, AIR_FIELDS, read_start, end, "fixture air"), start, end,
    )


def model_data(batch: Batch) -> HourlyData:
    features = batch.features.set_index("timestamp").select_dtypes(include=["number", "bool"])
    features = features.drop(columns=["latitude", "longitude"]).astype(float)
    weather = batch.weather.set_index("timestamp")[WEATHER_TARGETS]
    air = batch.air.set_index("timestamp")[["aqi_openweather_1_5"]]
    observed = weather.join(air, how="outer").reindex(index=features.index, columns=list(METRICS))
    return HourlyData(features, observed)


def fit_demo(data, timezone):
    split, training, validation = training_windows(len(data.observed))
    models, predictions = fit_holdout(data, split, training, validation, timezone)
    summary, by_lead, ratios = score(data.observed.to_numpy()[target_hours(validation)], predictions)
    # Pick the best trained model so the demo exercises the model and its explanations.
    family = min(models, key=ratios.get)
    reference = monitoring_reference(data.features.iloc[:split], by_lead, family)
    lead_rows = by_lead[by_lead.model.eq(family)].dropna(subset=["rmse"])
    reference["lead_rmse"] = {(r.horizon_hours, r.metric): r.rmse for r in lead_rows.itertuples()}
    manifest = {
        "family": family, "validation_end_utc": data.features.index[-1].isoformat(),
        "validation": summary.loc[summary.model.eq(family)].to_dict("records"),
    }
    return Champion(0, models[family], manifest, reference), summary


def run(output: Path, *, live: bool) -> None:
    settings = Settings.from_env()
    if live:
        end = pd.Timestamp.now(tz="UTC").floor("h")
        batch = collect(settings, Location.resolve(settings), end - 48 * HOUR, end,
                        historical=False)
        champion = load_champion(HopsworksStore.connect(settings))
        if champion is None:
            raise ValueError("No registered champion is available.")
        scores = None
        mode = "provider-preview"
    else:
        batch = fixture(settings)
        mode = "demo"
    data = model_data(batch)
    if not live:
        champion, scores = fit_demo(data, settings.city_timezone)
    previous = {}
    rows = pd.DataFrame()
    history_size = 120
    for last in (len(data.features) - 1, len(data.features)):
        window = slice(max(0, last - history_size), last)
        inputs = HourlyData(data.features.iloc[window], data.observed.iloc[window])
        origin = inputs.features.index[-1]
        ledger = Ledger(origin, champion.version, champion.family)
        start = window_start(origin, pd.Timestamp.now(tz="UTC")) if live else origin + 2 * HOUR
        run_graph(inputs, champion, rows, ledger, previous, settings.city_timezone, False, start=start)
        rows = pd.concat([rows, pd.DataFrame(ledger.rows)], ignore_index=True)
        previous = previous_state(rows)
    output.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "app.js", "style.css"):
        shutil.copyfile(Path("dashboard") / name, output / name)
    build(rows, champion, inputs, output / "outlook.js", data_mode=mode, scores=scores)
    rows.to_json(output / "ledger.jsonl", orient="records", lines=True, date_format="iso")
    if scores is not None:
        scores.to_csv(output / "scores_by_metric.csv", index=False)
    print(f"{mode}: 24 hours, eight fields, and four agents. Open {output / 'index.html'}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/generated/demo"))
    parser.add_argument("--live", action="store_true",
                        help="Fetch current readings and load the registry model without cloud writes.")
    args = parser.parse_args()
    if args.output.resolve() == Path("dashboard").resolve():
        parser.error("Use a separate directory for preview files.")
    run(args.output, live=args.live)


if __name__ == "__main__":
    main()
