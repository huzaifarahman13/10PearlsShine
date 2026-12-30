"""Build the public weather snapshot from completed Islamabad forecasts."""
import argparse
import json
import shutil
import subprocess
from time import sleep
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
import pandas as pd

from agentweather.agents.ledger import previous_state, read_history
from agentweather.config import Settings
from agentweather.dataset import METRICS, HourlyData, expected_origin, load_hourly
from agentweather.modeling.common import DIRECTION, decode
from agentweather.modeling.estimators import _daily_design
from agentweather.modeling.registry import load_champion
from agentweather.storage.hopsworks import HopsworksStore


def explain(champion, data, forecast):
    """Exact two-player Shapley values, in displayed units."""
    model = champion.model
    y = forecast.to_numpy()
    if champion.family == "sarimax":
        design = _daily_design(forecast.index, model.timezone)
        weights = np.stack(model.parameters)[:, :5].T
        base = np.tile(weights[0], (24, 1))
        calendar = design @ weights
        # Recover the filtered residual in encoded space before clipping or decoding.
        from agentweather.modeling.common import encode
        from agentweather.modeling.estimators import _sarimax
        history = data.observed
        x = _daily_design(history.index, model.timezone)
        residual = np.stack([
            _sarimax(v, x).filter(p).filtered_state[0, -1] * p[5] ** np.arange(1, 25)
            for v, p in zip(encode(history.to_numpy()).T, model.parameters, strict=True)
        ], axis=1)
        temp = history.columns.get_loc("temperature_c")
        residual[:, temp] = model.adjust_temperature(
            history, np.array([len(history) - 1]), x, residual[None, :, temp]
        )[0]
        if model.recent_profile:
            encoded = encode(history.to_numpy())
            for channel in (5, 7, 8):
                direct = calendar[:, channel] + residual[:, channel]
                revised = model.profile(encoded[:, channel], np.array([len(history)-1]),
                                        channel, direct[None, :])[0]
                residual[:, channel] += revised - direct
        if model.rain_centers is not None:
            for i, center in enumerate(model.rain_centers[:2], 2):
                base[:, i] = calendar[:, i] = center
                residual[:, i] = model.rain_curve(history, [-1], history.columns[i])[0] - center
        baseline, first, second, full = map(decode, (base, calendar, base + residual, calendar + residual))
        labels = ["Daily cycle", "Recent readings"]
        if model.correction is not None and data.guidance is not None:
            from agentweather.modeling.guidance import adjust
            second = adjust(model.correction, data.guidance, forecast.index, second)
            full = adjust(model.correction, data.guidance, forecast.index, full)
            labels[1] = "Readings and weather guidance"
    else:
        # An all-missing feature group uses the model's fitted training medians.
        def masked(weather, time):
            frame = data.features.copy()
            clock = frame.columns.str.contains("local|hour_sin|hour_cos")
            if not weather:
                frame.loc[:, ~clock] = np.nan
            if not time:
                frame.loc[:, clock] = np.nan
            return model.predict(HourlyData(frame, data.observed), np.array([len(frame)-1]))[0]
        baseline, first, second, full = (masked(False, False), masked(False, True),
                                         masked(True, False), masked(True, True))
        labels = ["Calendar features", "Weather history"]
    if not np.allclose(y, full, atol=0.0001):
        raise ValueError("Explanation inputs differ from the issued model forecast.")
    def offset(a):
        diff = a - baseline
        diff[:, DIRECTION] = (diff[:, DIRECTION] + 180) % 360 - 180
        return diff
    a = (offset(first) + offset(full) - offset(second)) / 2
    b = offset(full) - a
    return {"labels": labels, "parts": np.stack([baseline, a, b], axis=2).round(6).tolist()}


def build(rows, champion, data, output, *, data_mode="production", scores=None):
    state = previous_state(rows)
    origin = pd.Timestamp(state["origin_utc"])
    current = rows[(rows.origin_utc == origin) & (rows.model_version == state["version"])]
    completed = current.loc[current.kind == "state", "written_at_ms"].max()
    current = current[current.written_at_ms == completed]
    forecast = current[current.kind == "forecast"].pivot(
        index="target_utc", columns="metric", values="value").sort_index()[list(METRICS)]
    if len(forecast) != 24 or not np.isfinite(forecast.values).all():
        raise ValueError("Incomplete public forecast")
    def records(kind):
        return [json.loads(p) for p in current[current.kind == kind].payload]
    guidance = records("guidance")
    if guidance and guidance[0]["values"]:
        from agentweather.modeling.guidance import KEYS
        values = guidance[0]["values"]
        index = pd.date_range(guidance[0]["start"], periods=len(values), freq="h")
        data.guidance = pd.DataFrame(values, index=index, columns=KEYS)
    agents = records("agent")
    checks = next(a["checks"] for a in agents if a["agent"] == "drift")
    details = []
    events = rows[rows.kind.isin(["failure", "drift"])].sort_values("written_at_ms", ascending=False)
    for row in events.itertuples():
        event = json.loads(row.payload)
        details.append(dict(kind=row.kind, time=row.origin_utc.isoformat(),
                            version=int(row.model_version),
                            issued=pd.Timestamp(row.written_at_ms, unit="ms", tz="UTC").isoformat(), **{
            k: event[k] for k in ("metric", "drift_type", "score", "threshold", "action",
                                    "agent", "error_type", "fallback") if k in event}))
    same = champion.version == state["version"] and data.features.index[-1] == origin
    explanation = None
    if same:
        from agentweather.agents.outlook import segments
        parts = []
        for inputs, block, selection in segments(champion.model, data, forecast.index[0], "Asia/Karachi"):
            if not np.allclose(block.iloc[selection], forecast.loc[block.index[selection]], atol=0.0001):
                raise ValueError("Issued values differ from reconstructed forecast.")
            explanation = explain(champion, inputs, block)
            parts.extend(explanation["parts"][selection])
        explanation["parts"] = parts
    snapshot = {
        "data_mode": data_mode,
        "start": forecast.index[0].isoformat(),
        "validation": getattr(champion, "manifest", {}).get("validation", []),
        "validation_end": getattr(champion, "manifest", {}).get("validation_end_utc"),
        "origin": origin.isoformat(), "published": int(current.written_at_ms.max()),
        "model": current.iloc[0].family.upper(), "version": state["version"],
        "fields": METRICS, "values": forecast.round(6).values.tolist(),
        "report": state["report"], "alerts": records("alert"), "checks": checks, "events": details,
        "agents": [{k: a[k] for k in ("agent", "status", "latency_ms", "llm_calls", "action") if k in a}
                   for a in agents],
        "explanation": explanation,
    }
    snapshot["air_source"] = data.air_source
    snapshot["guidance"] = guidance[0]["source"] if guidance else None
    for name, path in (("eda","eda_coverage"), ("scores","training/scores_by_metric"),
                       ("quality","alert_replay"), ("correlations","eda_correlations")):
        table = scores if name == "scores" and scores is not None else pd.read_csv(f"reports/{path}.csv")
        snapshot[name] = json.loads(table.to_json(orient="records"))
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    for image in ('daily_patterns', 'timeseries', 'distributions'):
        (path.parent / f'{image}.png').write_bytes(Path(f'reports/figures/{image}.png').read_bytes())
    path.write_text("window.outlook=" + json.dumps(snapshot, allow_nan=False) + ";\n", encoding="utf-8")
    print("Public snapshot", origin, snapshot["model"], state["version"], "explanations", same)


def _snapshot(path: Path) -> dict:
    source = path.read_text(encoding="utf-8").strip()
    return json.loads(source.removeprefix("window.outlook=").removesuffix(";"))


def _snapshot_origin(path):
    return pd.Timestamp(_snapshot(path)["origin"])


def _issue(snapshot):
    return pd.Timestamp(snapshot["origin"]), int(snapshot["published"])


def verify_public():
    """Wait for the anonymous Pages response to match the exact exported snapshot."""
    import requests
    from time import sleep, time_ns

    expected = Path("dashboard/outlook.js").read_bytes().strip()
    url = "https://huzaifarahman13.github.io/agentweather-islamabad/outlook.js"
    for attempt in range(12):
        if attempt:
            sleep(15)
        try:
            response = requests.get(url, params={"check": time_ns()}, timeout=10)
            if response.status_code == 200 and response.content.strip() == expected:
                print("Verified public forecast", _snapshot_origin(Path("dashboard/outlook.js")))
                return
        except requests.RequestException:
            pass
    raise RuntimeError("GitHub Pages has not served the exported outlook. Check Pages deployment.")


def _retryable_git(exc):
    if isinstance(exc, subprocess.TimeoutExpired):
        return True
    if exc.cmd[1] not in ("clone", "push"):
        return False
    detail = (exc.stderr or "").lower()
    return any(token in detail for token in (
        "error: 403", "error: 408", "error: 429", "error: 50", "timed out",
        "could not resolve", "failed to connect", "connection reset", "early eof",
        "http/2 stream", "non-fast-forward", "fetch first",
    ))


def _network_timeout(snapshot, delay=0):
    if snapshot is None:
        return 35
    remaining = (pd.Timestamp(snapshot["start"]) - pd.Timestamp.now(tz="UTC")).total_seconds()
    if remaining <= delay + 1:
        raise ValueError("First target too close or elapsed. Refresh hourly ingestion.")
    return min(35, remaining - delay - 1)


def publish(*, ui_only=False):
    """Retry transient transport failures from a fresh checkout of the current tip."""
    snapshot = None if ui_only else _snapshot(Path("dashboard/outlook.js"))
    if snapshot is not None and snapshot.get("data_mode") != "production":
        raise ValueError("Only a production snapshot can be published.")
    for attempt, delay in enumerate((0, 20, 45), start=1):
        if delay:
            _network_timeout(snapshot, delay)
            sleep(delay)
        try:
            _publish_once(snapshot)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            # Never print remote diagnostic text, URLs or authentication details.
            reason = "timeout" if isinstance(exc, subprocess.TimeoutExpired) else f"exit {exc.returncode}"
            message = f"Git {exc.cmd[1]} failed on attempt {attempt} ({reason})."
            if attempt == 3 or not _retryable_git(exc):
                raise RuntimeError(message) from None
            print(f"::warning::{message} Retrying from the latest revision.", flush=True)


def _publish_once(snapshot):
    ui_only = snapshot is None
    url = "https://github.com/huzaifarahman13/agentweather-islamabad.git"
    files = ("index.html", "style.css", "app.js")
    if not ui_only:
        files += ("outlook.js", "daily_patterns.png", "timeseries.png", "distributions.png")
    with TemporaryDirectory(prefix="islamabad-pages-") as folder:
        def git(*args):
            return subprocess.run(["git", *args], cwd=folder, check=True, timeout=_network_timeout(snapshot),
                                  capture_output=True, text=True, errors="replace").stdout
        git("clone", "--depth=1", "--branch", "main", url, ".")
        current = Path(folder) / "outlook.js"
        if not ui_only and current.exists() and _issue(_snapshot(current)) > _issue(snapshot):
            print("Public forecast already has a newer issue.")
            return
        for file in files:
            shutil.copyfile(Path("dashboard") / file, Path(folder) / file)
        git("add", "--", *files)
        if not git("diff", "--cached", "--name-only"):
            print("Published files already match.")
            return
        git("-c", "user.name=AgentWeather", "-c", "user.email=huzaifarahman13@users.noreply.github.com",
            "commit", "-m", "Update forecast dashboard interface" if ui_only else "Refresh public Islamabad forecast")
        git("push", "origin", "main")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true", help="Build and update the public Pages site.")
    mode.add_argument("--publish-only", action="store_true", help="Publish an already built snapshot.")
    mode.add_argument("--publish-ui-only", action="store_true", help="Update UI files while preserving the public snapshot.")
    parser.add_argument("--require-current", action="store_true", help="Do not export a stale ledger snapshot.")
    mode.add_argument("--verify-public", action="store_true", help="Compare public Pages with the local export.")
    args = parser.parse_args()
    if args.verify_public:
        verify_public()
        return
    if args.publish_only or args.publish_ui_only:
        publish(ui_only=args.publish_ui_only)
        return
    settings = Settings.from_env()
    store = HopsworksStore.connect(settings)
    rows = read_history(store, pd.Timestamp.now(tz="UTC"))
    state = previous_state(rows)
    if not state:
        raise ValueError("No completed forecast in the last five days. Check hourly ingestion.")
    origin = pd.Timestamp(state["origin_utc"])
    if args.require_current and origin != expected_origin(pd.Timestamp.now(tz="UTC")):
        raise ValueError("Latest ledger commit is not visible yet. Retry dashboard export.")
    champion = load_champion(store, state["version"])
    if champion is None:
        raise ValueError("The model that issued this forecast is unavailable.")
    start = origin - pd.Timedelta(hours=119)
    history = load_hourly(start.date(), origin.date(), settings=settings, store=store)
    data = HourlyData(history.features.loc[start:origin], history.observed.loc[start:origin])
    data.air_source = history.air_sources.get(origin)
    build(rows, champion, data, "dashboard/outlook.js")
    if args.require_current:
        if pd.Timestamp(state["forecast_start"]) <= pd.Timestamp.now(tz="UTC"):
            raise ValueError("First target elapsed. Restart hourly ingestion.")
    if args.publish:
        publish()


if __name__ == "__main__":
    main()
