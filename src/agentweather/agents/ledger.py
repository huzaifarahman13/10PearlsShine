"""Store forecasts, operational logs and the next run's state in one Hopsworks write."""
from __future__ import annotations

import json
from time import time_ns

import pandas as pd

from agentweather.storage.hopsworks import HopsworksStore, read_query


GROUP = "agentweather_forecast_ledger"
CITY = "islamabad_pk"


def read_history(store: HopsworksStore, now: pd.Timestamp) -> pd.DataFrame:
    from agentweather.storage.parquet import ParquetStore
    if isinstance(store, ParquetStore):
        rows = store.read_frame(name=GROUP)
        return rows.loc[rows.location_id.eq(CITY) & (rows.origin_utc >= now - pd.Timedelta(days=5))].copy()
    group = store.feature_store.get_feature_group(name=GROUP, version=1)
    if group is None:
        return pd.DataFrame()
    # 72 evaluation hours plus 24 lead hours and one extra day for delayed runs.
    since = int((now - pd.Timedelta(days=5)).timestamp() * 1000)
    history = read_query(group.filter(group["origin_ms"] >= since))
    history = history.loc[history.location_id == CITY].copy()
    # A failed write may leave the latest commit temporarily invisible to a
    # filtered query. Check the ledger directly before resetting shared state.
    if not history.kind.eq("state").any() or history.origin_ms.max() < since + 4 * 86400000:
        all_rows = read_query(group)
        history = all_rows.loc[(all_rows.location_id == CITY) & (all_rows.origin_ms >= since)].copy()
    for field in ("origin_utc", "target_utc"):
        history[field] = pd.to_datetime(history[field], utc=True)
    return history


def previous_state(history: pd.DataFrame) -> dict:
    if history.empty:
        return {}
    states = history.loc[history.kind == "state"].sort_values(["origin_utc", "written_at_ms"])
    return json.loads(states.iloc[-1].payload) if len(states) else {}


class Ledger:
    def __init__(self, origin: pd.Timestamp, version: int, family: str):
        self.origin = origin
        self.version = version
        self.family = family
        self.rows = []
        self.written = time_ns() // 1_000_000

    def log(self, kind: str, key: str, payload: dict, *, metric: str = "-", horizon: int = 0,
            value: float | None = None) -> None:
        origin_ms = int(self.origin.timestamp() * 1000)
        self.rows.append({
            "location_id": CITY, "origin_utc": self.origin, "origin_ms": origin_ms,
            "target_utc": self.origin + pd.Timedelta(hours=horizon), "horizon": horizon,
            "model_version": self.version, "family": self.family, "metric": metric,
            "kind": kind, "event_id": f"{origin_ms}_{self.version}_{self.written}_{kind}_{key}",
            "value": float(value) if value is not None else float("nan"),
            "payload": json.dumps(payload, allow_nan=False, separators=(",", ":")),
            "written_at_ms": self.written,
        })

    def forecasts(self, forecast: pd.DataFrame, rmse_24h: dict, references=None) -> None:
        for timestamp, row in forecast.iterrows():
            horizon = int((timestamp - self.origin) / pd.Timedelta(hours=1))
            for metric, value in row.items():
                # A promotion can happen before an observation arrives for this target.
                payload = {"status": "ok"}
                if references and (horizon, metric) in references:
                    payload["validation_rmse"] = references[horizon, metric]
                elif horizon == 24:
                    payload["validation_rmse"] = rmse_24h.get(metric)
                self.log("forecast", f"{horizon}_{metric}", payload, metric=metric, horizon=horizon, value=value)

    def save(self, store: HopsworksStore) -> None:
        job = store.write_frame(
            pd.DataFrame(self.rows), name=GROUP, primary_key=["location_id", "event_id"],
            event_time="origin_utc", precombine_key="written_at_ms",
            description="Hourly predictions, shared agent state, decisions, alerts and drift logs",
            wait=False,
        )
        store.wait_for_writes({GROUP: job})
