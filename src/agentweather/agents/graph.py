"""One LangGraph, four decisions, and a durable state record per forecast run."""
from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
import numpy as np
import pandas as pd

from agentweather.agents.bulletin import alerts_for, write_report
from agentweather.agents.drift import check_drift, decide
from agentweather.agents.ledger import Ledger
from agentweather.dataset import METRICS, HourlyData
from agentweather.modeling.common import HORIZON
from agentweather.modeling.registry import Champion


class State(TypedDict, total=False):
    previous: dict
    forecast: pd.DataFrame
    alerts: list[dict]
    new_alerts: list[str]
    report: dict
    drift: dict


def _optional_writer(writer: Callable[[str], str], fallback: str, ledger: Ledger) -> str:
    prompt = "Write one short weather bulletin. Preserve the figures and advisory disclaimer. " + fallback
    started = perf_counter()
    response = ""
    failure = None
    try:
        response = writer(prompt)
        if not isinstance(response, str) or not response.strip():
            response = ""
            raise ValueError("Empty bulletin")
    except Exception as exc:
        failure = type(exc).__name__
    record = {"agent": "weather_report", "prompt": prompt, "response": response,
              "latency_ms": round(1000 * (perf_counter() - started)),
              "status": "failed" if failure else "ok", "error_type": failure,
              "fallback": "template" if failure else None, "retries": 0}
    ledger.log("llm_call", str(ledger.written), record)
    if failure:
        ledger.log("failure", f"writer_{ledger.written}", record)
        return fallback
    return response


def build_graph(data: HourlyData, champion: Champion, history: pd.DataFrame, ledger: Ledger,
                timezone: str, training_enabled: bool, writer: Callable[[str], str] | None = None):
    """Keep SDK handles and credentials out of shared LangGraph state."""
    origin = data.features.index[-1]
    targets = pd.date_range(origin + pd.Timedelta(hours=1), periods=HORIZON, freq="h")

    def forecast_agent(state: State):
        y = champion.model.predict(data, np.array([len(data.features) - 1]))
        if y.shape != (1, HORIZON, len(METRICS)) or not np.isfinite(y).all():
            raise ValueError("Incomplete forecast from the registered model.")
        frame = pd.DataFrame(y[0], index=targets, columns=list(METRICS))
        ledger.forecasts(frame, (champion.monitoring or {}).get("rmse_24h", {}))
        return {"forecast": frame}

    def alert_agent(state: State):
        alerts = alerts_for(state["forecast"])
        previous = set(state["previous"].get("active_alerts", []))
        new = [a["code"] for a in alerts if a["code"] not in previous]
        for alert in alerts:
            ledger.log("alert", alert["code"], {**alert, "new": alert["code"] in new},
                       metric=alert["metric"], value=alert["peak"])
        return {"alerts": alerts, "new_alerts": new}

    def report_agent(state: State):
        day = targets[0].tz_convert(timezone).date().isoformat()
        prior = state["previous"].get("report", {})
        # Reuse only while the prior bulletin still covers the current outlook
        # and its listed hazards remain active. Refresh after a long interruption.
        previous_origin = pd.Timestamp(prior["origin_utc"]) if prior else None
        same_alerts = set(state["previous"].get("active_alerts", [])) == {
            alert["code"] for alert in state["alerts"]
        }
        if (prior.get("local_day") == day and same_alerts
                and origin - previous_origin < pd.Timedelta(hours=12)):
            return {"report": prior}
        text = write_report(state["forecast"], state["alerts"], timezone)
        if writer is not None:
            text = _optional_writer(writer, text, ledger)
        reason = ("new_alert" if state["new_alerts"] else
                  "daily" if prior.get("local_day") != day else
                  "cleared_alert" if not same_alerts else "refresh")
        report = {"local_day": day, "origin_utc": origin.isoformat(), "text": text,
                  "reason": reason}
        ledger.log("report", "bulletin", report)
        return {"report": report}

    def drift_agent(state: State):
        if not champion.monitoring:
            raise ValueError("Missing champion training reference.")
        checks = check_drift(data, history, champion.version, champion.monitoring)
        drift = decide(checks, state["previous"], origin, training_enabled)
        for event in drift["events"]:
            ledger.log("drift", event["drift_type"] + "_" + event["metric"], event,
                       metric=event["metric"], value=event["score"])
        if drift["events"]:
            ledger.log("team_alert", "drift", {"events": drift["events"], "retrain": drift["retrain"]})
        return {"drift": drift}

    def audited(name, node):
        def run(state: State):
            started = perf_counter()
            try:
                result = node(state)
            except Exception as exc:
                ledger.log("failure", f"{name}_{ledger.written}",
                           {"agent": name, "error_type": type(exc).__name__, "status": "failed",
                            "fallback": "retain_prior_state", "retries": 0})
                raise
            decision = {"agent": name, "latency_ms": round(1000 * (perf_counter() - started)),
                        "status": "ok", "llm_calls": int(name == "weather_report" and
                                                         any(r["kind"] == "llm_call" for r in ledger.rows))}
            if name == "forecast":
                decision.update(family=champion.family, horizons=HORIZON, fields=len(METRICS))
            elif name == "alert":
                decision.update(count=len(result["alerts"]), new=result["new_alerts"])
            elif name == "weather_report":
                decision.update(action="published" if result["report"]["origin_utc"] == origin.isoformat()
                                else "reused")
            else:
                decision.update(result["drift"])
            ledger.log("agent", name, decision)
            return result
        return run

    graph = StateGraph(State)
    prior = START
    for name, node in (("forecast_agent", forecast_agent), ("alert", alert_agent),
                       ("weather_report", report_agent), ("drift_agent", drift_agent)):
        graph.add_node(name, audited(name.removesuffix("_agent"), node))
        graph.add_edge(prior, name)
        prior = name
    graph.add_edge(prior, END)
    return graph.compile()


def run_graph(data: HourlyData, champion: Champion, history: pd.DataFrame, ledger: Ledger,
              previous: dict, timezone: str, training_enabled: bool, writer=None) -> State:
    graph = build_graph(data, champion, history, ledger, timezone, training_enabled, writer)
    state = graph.invoke({"previous": previous})
    ledger.log("state", "shared", {
        "origin_utc": ledger.origin.isoformat(), "version": champion.version,
        "previous_origin_utc": previous.get("origin_utc"),
        "active_alerts": [a["code"] for a in state["alerts"]],
        "report": state["report"], "last_request_utc": state["drift"]["last_request_utc"],
    })
    return state
