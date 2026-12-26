"""One LangGraph, four decisions, and a durable state record per forecast run."""
from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
import pandas as pd

from agentweather.agents.outlook import segments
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


def _arrange(text: str, order: list[str]) -> str:
    if sorted(order) != list("12345"):
        raise ValueError("Invalid editorial order")
    sentences = text.split(". ")
    return ". ".join([sentences[0], *(sentences[int(i)] for i in order), *sentences[6:]])


def _optional_writer(writer: Callable[[str], str], fallback: str, ledger: Ledger) -> tuple[str, list[str]]:
    # Editorial ordering is constrained so an LLM cannot change facts or safety advice.
    sentences = fallback.split(". ")
    prompt = ("Edit this Islamabad weather bulletin for newsworthiness. Keep the lead and "
              "disclaimer fixed. Order the five middle facts by importance, most relevant "
              "to the flagged hazards first. Reply with only five space-separated indices "
              "using 1 through 5 once each. Lead: " + sentences[0] + " Facts: " +
              " ".join(f"{i}. {fact}." for i, fact in enumerate(sentences[1:6], 1)))
    started = perf_counter()
    response = ""
    failure = None
    try:
        response = writer(prompt)
        if not isinstance(response, str) or not response.strip():
            response = ""
            raise ValueError("Empty bulletin")
        order = response.strip().split()
        edited = _arrange(fallback, order)
    except Exception as exc:
        failure = type(exc).__name__
    record = {"agent": "weather_report", "prompt": prompt, "response": response,
              "latency_ms": round(1000 * (perf_counter() - started)),
              "status": "failed" if failure else "ok", "error_type": failure,
              "fallback": "template" if failure else None, "retries": 0}
    ledger.log("llm_call", str(ledger.written), record)
    if failure:
        ledger.log("failure", f"writer_{ledger.written}", record)
        return fallback, []
    return edited, order


def build_graph(data: HourlyData, champion: Champion, history: pd.DataFrame, ledger: Ledger,
                timezone: str, training_enabled: bool, writer: Callable[[str], str] | None = None, start=None):
    """Keep SDK handles and credentials out of shared LangGraph state."""
    origin = data.features.index[-1]
    targets = pd.date_range(start or origin + pd.Timedelta(hours=1), periods=HORIZON, freq="h")

    def forecast_agent(state: State):
        frame = pd.concat([block.iloc[part] for _, block, part in
                           segments(champion.model, data, targets[0], timezone)])
        ledger.forecasts(frame, (champion.monitoring or {}).get("rmse_24h", {}),
                         (champion.monitoring or {}).get("lead_rmse", {}))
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
        # The editorial order can carry over. Every changed forecast needs fresh facts.
        previous_origin = pd.Timestamp(prior["origin_utc"]) if prior else None
        same_alerts = set(state["previous"].get("active_alerts", [])) == {
            alert["code"] for alert in state["alerts"]
        }
        reuse = (prior.get("local_day") == day and same_alerts
                 and state["previous"].get("version", champion.version) == champion.version
                 and origin - previous_origin < pd.Timedelta(hours=12))
        text = write_report(state["forecast"], state["alerts"], timezone)
        order = prior.get("order", []) if reuse else []
        if order and sorted(order) == list("12345"):
            text = _arrange(text, order)
        elif writer is not None:
            text, order = _optional_writer(writer, text, ledger)
        else:
            order = []
        if reuse and previous_origin == origin and text == prior.get("text") and prior.get("order") == order:
            return {"report": prior}
        reason = ("new_alert" if state["new_alerts"] else
                  "daily" if prior.get("local_day") != day else
                  "cleared_alert" if not same_alerts else "refresh")
        report = {"local_day": day, "origin_utc": origin.isoformat(), "text": text,
                  "start": targets[0].isoformat(),
                  "editor": "Groq" if order else "template", "order": order, "reason": reason}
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
              previous: dict, timezone: str, training_enabled: bool, writer=None, start=None) -> State:
    graph = build_graph(data, champion, history, ledger, timezone, training_enabled, writer, start)
    state = graph.invoke({"previous": previous})
    ledger.log("state", "shared", {
        "forecast_start": state["forecast"].index[0].isoformat(),
        "origin_utc": ledger.origin.isoformat(), "version": champion.version,
        "previous_origin_utc": previous.get("origin_utc"),
        "active_alerts": [a["code"] for a in state["alerts"]],
        "report": state["report"], "last_request_utc": state["drift"]["last_request_utc"],
    })
    return state
