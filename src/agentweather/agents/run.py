"""Run the four agents after a successful hourly ingestion."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import pandas as pd

from agentweather.agents.graph import run_graph
from agentweather.agents.outlook import window_start
from agentweather.agents.writer import groq_writer
from agentweather.agents.ledger import CITY, Ledger, previous_state, read_history
from agentweather.config import Settings
from agentweather.dataset import expected_origin, latest_window
from agentweather.modeling.registry import Champion, load_champion, monitoring_reference
from agentweather.storage.hopsworks import HopsworksStore


def _pilot_reference(store: HopsworksStore, champion: Champion) -> dict:
    """Reconstruct the first pre-monitoring bundle from its exact pilot window."""
    folder = Path("reports/training")
    pilot = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    if champion.version != 1 or champion.manifest["benchmark_id"] != pilot["benchmark_id"]:
        raise ValueError("Cannot identify the training reference for this champion.")
    features = store.read_frame(name="agentweather_hourly", version=pilot["feature_group_version"])
    times = pd.to_datetime(features.timestamp, utc=True)
    features = features.loc[features.location_id.eq(CITY) &
                            times.between(pilot["data_start_utc"], pilot["training_end_utc"])]
    scores = pd.read_csv(folder / "scores_by_horizon.csv")
    return monitoring_reference(features, scores, champion.family)


def _summary(text: str) -> None:
    print(text, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            print(text, file=file)


def _output(request: bool) -> None:
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
            print(f"retrain={str(request).lower()}", file=file)


def execute(store: HopsworksStore, settings: Settings, *, dry_run: bool, training_enabled: bool, require_current: bool = False) -> None:
    now = pd.Timestamp.now(tz="UTC")
    target = expected_origin(now) if require_current else None
    cutoff = target + pd.Timedelta(hours=1) if require_current else now
    data = latest_window(store, settings, hours=120, now=cutoff)
    origin = data.features.index[-1]
    if require_current and origin != target:
        raise ValueError("Latest feature hour is missing. Retry ingestion before publication.")
    champion = load_champion(store)
    if not champion:
        raise ValueError("Register a validated champion before forecasting.")
    if champion.monitoring is None:
        champion.monitoring = _pilot_reference(store, champion)
    history = read_history(store, now)
    previous = previous_state(history)
    writer = groq_writer if os.getenv("GROQ_API_KEY") and not dry_run else None
    verify_editor = bool(writer and os.getenv("AGENTWEATHER_VERIFY_EDITOR") == "true")
    if verify_editor and not history.empty:
        calls = history.kind.eq("llm_call") & history.origin_utc.eq(origin)
        verify_editor = not calls.any()
    # A manual editor check can refresh the bulletin once for a completed hour.
    # Preserve the original forecasts and let the ledger select the latest complete run.
    reissue = (require_current and previous and pd.Timestamp(previous["origin_utc"]) == origin
              and (not previous.get("forecast_start") or champion.version > previous["version"]
                   or "order" not in previous.get("report", {})
                   or verify_editor or (
                       pd.Timestamp(previous["forecast_start"]) <= now
                       and pd.Timestamp(previous["forecast_start"]) < window_start(origin, now)
                   )))
    if previous and pd.Timestamp(previous["origin_utc"]) >= origin and not dry_run and not reissue:
        _summary(f"Already forecast through the latest input hour {origin}. No duplicate run.")
        _output(False)
        return
    if verify_editor:
        previous = {**previous, "report": {}}
    ledger = Ledger(origin, champion.version, champion.family)
    if getattr(champion.model, "correction", None) is not None:
        from agentweather.modeling.guidance import fetch
        data.guidance = fetch(settings, origin + pd.Timedelta(hours=1), origin + pd.Timedelta(hours=28))
        # Preserve exact inputs for deterministic export even if the provider revises a run.
        ledger.log("guidance", "previous_day2", {
            "source": "previous_day2" if data.guidance is not None else "unavailable",
            "values": data.guidance.values.tolist() if data.guidance is not None else [],
            "start": data.guidance.index[0].isoformat() if data.guidance is not None else None,
        })
    try:
        state = run_graph(data, champion, history, ledger, previous, settings.city_timezone,
                          training_enabled and not dry_run,
                          writer=writer,
                          start=window_start(origin, pd.Timestamp.now(tz="UTC")))
    except Exception:
        if ledger.rows and not dry_run:
            ledger.save(store)
        raise
    if not dry_run:
        ledger.save(store)
    _summary(f"### Islamabad forecast from {origin}\n\n"
             f"{champion.family} v{champion.version} produced {state['forecast'].size} values. "
             f"Alerts {len(state['alerts'])} · Drift events {len(state['drift']['events'])}.\n\n"
             + state["report"]["text"])
    for event in state["drift"]["events"]:
        message = (f"{event['metric']} {event['drift_type']} drift. "
                   f"Score {event['score']:.3f} exceeds {event['threshold']:.3f}. "
                   f"Action {event['action']}.")
        print("::warning title=AgentWeather drift::" + message)
        _summary("- " + message)
    _output(state["drift"]["retrain"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Read current data without writing the ledger.")
    parser.add_argument("--require-current", action="store_true", help="Reject stale hourly inputs.")
    args = parser.parse_args()
    settings = Settings.from_env()
    enabled = os.getenv("AGENTWEATHER_TRAINING_ENABLED") == "true" and bool(os.getenv("GITHUB_OUTPUT"))
    execute(HopsworksStore.connect(settings), settings, dry_run=args.dry_run, training_enabled=enabled, require_current=args.require_current)


if __name__ == "__main__":
    main()
