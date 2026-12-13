from unittest import TestCase

import numpy as np
import pandas as pd

from agentweather.agents.bulletin import alerts_for
from agentweather.agents.drift import check_drift, decide
from agentweather.agents.graph import run_graph
from agentweather.agents.ledger import Ledger, previous_state
from agentweather.dataset import METRICS, HourlyData
from agentweather.modeling.registry import Champion


class Fixed:
    def __init__(self, values):
        self.values = values

    def predict(self, data, origins):
        return self.values[None, :, :]


class AgentTests(TestCase):
    def setUp(self):
        self.hours = pd.date_range("2026-11-30T00:00Z", periods=120, freq="h")
        self.origin = self.hours[-1]
        frame = pd.DataFrame(0., index=self.hours, columns=list(METRICS))
        frame["wind_direction_deg"] = 1.
        self.data = HourlyData(frame, frame)
        self.reference = {"features": {m: frame[m].tolist() for m in METRICS},
                          "rmse_24h": {m: 2. for m in METRICS}}
        self.values = np.tile([4., 40., 10., 90., 70., 3., 50., 359.], (24, 1))
        self.model = Champion(2, Fixed(self.values), {"family": "test"}, self.reference)
        self.ledger = Ledger(self.origin, 2, "test")

    def run_agents(self, previous=None, writer=None):
        return run_graph(self.data, self.model, pd.DataFrame(), self.ledger, previous or {},
                         "Asia/Karachi", True, writer)

    def test_all_alerts_and_three_audiences_at_boundary(self):
        state = self.run_agents()
        self.assertEqual(set(state["new_alerts"]), {"heat", "rain", "wind", "humidity", "air", "uv"})
        for alert in state["alerts"]:
            self.assertEqual(len(alert["advice"]), 3)
        rows = pd.DataFrame(self.ledger.rows)
        self.assertEqual((rows.kind == "forecast").sum(), 192)
        self.assertEqual((rows.kind == "agent").sum(), 4)
        self.assertEqual((rows.kind == "llm_call").sum(), 0)
        self.assertTrue(rows.event_id.is_unique)
        self.assertEqual(rows.target_utc.max(), self.origin + pd.Timedelta(hours=24))
        self.assertFalse(state["drift"]["retrain"])
        model_checks = [c for c in state["drift"]["checks"] if c["drift_type"] == "model"]
        self.assertTrue(all(c["status"] == "insufficient" for c in model_checks))

    def test_report_uses_durable_state_and_refreshes_on_new_alert_or_day(self):
        first = self.run_agents()
        previous = previous_state(pd.DataFrame(self.ledger.rows))
        self.ledger = Ledger(self.origin, 2, "test")
        self.assertEqual(first["report"], self.run_agents(previous)["report"])
        self.assertFalse(any(row["kind"] == "report" for row in self.ledger.rows))
        previous["active_alerts"].remove("air")
        self.ledger = Ledger(self.origin, 2, "test")
        self.assertEqual(self.run_agents(previous)["new_alerts"], ["air"])
        self.assertTrue(any(row["kind"] == "report" for row in self.ledger.rows))
        previous["active_alerts"].append("air")
        previous["report"]["local_day"] = "2026-01-01"
        self.ledger = Ledger(self.origin, 2, "test")
        self.assertEqual(self.run_agents(previous)["report"]["reason"], "daily")

    def test_wet_probability_or_humidity_alone_is_not_a_hazard(self):
        forecast = pd.DataFrame(self.values, index=self.hours[-24:], columns=list(METRICS))
        forecast["temperature_c"] = 15
        forecast["precipitation_mm"] = 0
        codes = {a["code"] for a in alerts_for(forecast)}
        self.assertFalse({"heat", "humidity", "cold", "rain"} & codes)
        forecast["temperature_c"] = 0
        self.assertIn("cold", {a["code"] for a in alerts_for(forecast)})

    def test_optional_writer_failure_uses_template_and_logs_once(self):
        def unavailable(prompt):
            raise TimeoutError("private error detail")

        state = self.run_agents(writer=unavailable)
        self.assertIn("ISLAMABAD", state["report"]["text"])
        kinds = [r["kind"] for r in self.ledger.rows]
        self.assertEqual(kinds.count("failure"), 1)
        self.assertEqual(kinds.count("llm_call"), 1)
        self.assertNotIn("private error detail", str(self.ledger.rows))

    def test_model_drift_uses_matured_24h_pairs_for_this_version_only(self):
        history = []
        for hour in self.hours[-24:]:
            for name, value in (("temperature_c", 6.), ("wind_direction_deg", 359.)):
                for version, horizon in ((2, 24), (2, 1), (1, 24)):
                    history.append(dict(kind="forecast", model_version=version, horizon=horizon,
                                        metric=name, value=value, target_utc=hour))
        checks = check_drift(self.data, pd.DataFrame(history), 2, self.reference)
        results = {c["metric"]: c for c in checks if c["drift_type"] == "model"}
        self.assertEqual(results["temperature_c"]["n"], 24)
        self.assertEqual(results["temperature_c"]["status"], "drift")
        self.assertEqual(results["wind_direction_deg"]["score"], 2)
        self.assertEqual(results["wind_direction_deg"]["status"], "ok")

    def test_feature_shift_and_training_cooldown(self):
        self.reference["features"]["temperature_c"] = [100.] * 100
        first = self.run_agents()["drift"]
        self.assertTrue(first["retrain"])
        self.assertEqual(len(first["events"]), 1)
        self.assertEqual(first["events"][0]["drift_type"], "data")
        self.assertFalse(decide(first["checks"], first, self.origin + pd.Timedelta(hours=23), True)["retrain"])
        self.assertTrue(decide(first["checks"], first, self.origin + pd.Timedelta(hours=24), True)["retrain"])
        self.assertFalse(decide(first["checks"], {}, self.origin, False)["retrain"])
