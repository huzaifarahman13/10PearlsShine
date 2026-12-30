import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import pandas as pd

from agentweather.agents.bulletin import alerts_for
from agentweather.agents.drift import check_drift, decide
from agentweather.agents.evaluate import score_alerts
from agentweather.agents.graph import run_graph
from agentweather.agents.ledger import Ledger, previous_state
from agentweather.dataset import METRICS, HourlyData
from agentweather.modeling.registry import Champion
from agentweather.agents.run import execute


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

    def test_future_window_preserves_direct_leads_and_actual_times(self):
        from agentweather.agents.outlook import window_start
        self.values[:, 1] = np.arange(24)
        now = self.origin + pd.Timedelta(minutes=118)
        start = window_start(self.origin, now)
        state = run_graph(self.data, self.model, pd.DataFrame(), self.ledger, {},
                          "Asia/Karachi", False, start=start)
        rows = pd.DataFrame(self.ledger.rows)
        forecasts = rows[rows.kind == "forecast"]
        self.assertEqual(len(forecasts), 192)
        self.assertEqual(forecasts.horizon.unique().tolist(), list(range(3, 27)))
        self.assertTrue((forecasts.target_utc > now).all())
        self.assertEqual(state["forecast"].temperature_c.tolist(), list(range(2, 24)) + [22, 23])
        self.assertEqual(len(self.data.observed), 120)

    def test_editor_reorders_facts_without_changing_them(self):
        report = self.run_agents(writer=lambda _: "5 4 3 2 1")["report"]
        self.assertEqual(report["editor"], "Groq")
        self.assertLess(report["text"].index("Peak UV"), report["text"].index("Temperatures"))
        self.assertIn("Check official local advisories", report["text"])

    def test_same_alerts_reuse_order_but_refresh_forecast_facts(self):
        self.run_agents(writer=lambda _: "5 4 3 2 1")
        previous = previous_state(pd.DataFrame(self.ledger.rows))
        self.values[:, 3] = 88
        self.ledger = Ledger(self.origin, 2, "test")
        report = self.run_agents(previous, writer=lambda _: self.fail("Unnecessary call"))["report"]
        self.assertIn("peaking at 88%", report["text"])
        self.assertNotIn("peaking at 90%", report["text"])
        self.assertLess(report["text"].index("Peak UV"), report["text"].index("Temperatures"))
        self.assertFalse(any(row["kind"] == "llm_call" for row in self.ledger.rows))
        self.assertTrue(any(row["kind"] == "report" for row in self.ledger.rows))

    def test_untrusted_editor_output_is_logged_and_discarded(self):
        report = self.run_agents(writer=lambda _: "invented temperature")["report"]
        self.assertNotIn("invented", report["text"])
        self.assertEqual(report["editor"], "template")
        self.assertTrue(any(r["kind"] == "failure" and "invented" in r["payload"]
                            for r in self.ledger.rows))

    def test_live_errors_exclude_late_and_duplicate_forecasts(self):
        self.reference["lead_rmse"] = {(2, "temperature_c"): 1., (3, "temperature_c"): 1.}
        rows = pd.DataFrame([
            dict(kind="forecast", model_version=2, target_utc=t, horizon=lead, value=value,
                 metric="temperature_c", written_at_ms=int(t.timestamp()*1000) - delta)
            for t in self.hours[-24:] for lead, value, delta in [(3, 8, 5000), (2, 1, 2000), (2, 99, 0)]
        ])
        checks = check_drift(self.data, rows, 2, self.reference)
        result = next(c for c in checks if c["drift_type"] == "mixed" and c["metric"] == "temperature_c")
        self.assertEqual((result["n"], result["score"], result["threshold"]), (24, 1., 1.5))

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

    def test_report_refreshes_after_clearance_or_long_gap(self):
        self.run_agents()
        previous = previous_state(pd.DataFrame(self.ledger.rows))
        previous["active_alerts"].append("cold")
        self.ledger = Ledger(self.origin, 2, "test")
        self.assertEqual(self.run_agents(previous)["report"]["reason"], "cleared_alert")
        previous["active_alerts"].remove("cold")
        previous["report"]["origin_utc"] = (self.origin - pd.Timedelta(hours=12)).isoformat()
        self.ledger = Ledger(self.origin, 2, "test")
        self.assertEqual(self.run_agents(previous)["report"]["reason"], "refresh")
        state = previous_state(pd.DataFrame(self.ledger.rows))
        self.assertEqual(state["previous_origin_utc"], previous["origin_utc"])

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

    def test_bad_forecast_is_logged_without_publishing_state(self):
        self.model.model.values[0, 1] = np.nan
        with self.assertRaisesRegex(ValueError, "Incomplete forecast"):
            self.run_agents()
        self.assertEqual([r["kind"] for r in self.ledger.rows], ["failure"])

    @patch("agentweather.agents.run._summary")
    @patch("agentweather.agents.run._output")
    @patch("agentweather.agents.run.read_history")
    @patch("agentweather.agents.run.load_champion")
    @patch("agentweather.agents.run.latest_window")
    def test_same_hour_retry_skips_duplicate_forecasts_and_training(
        self, window, champion, history, output, summary
    ):
        self.run_agents()
        history.return_value = pd.DataFrame(self.ledger.rows)
        champion.return_value = self.model
        window.return_value = self.data
        execute(None, None, dry_run=False, training_enabled=True)
        output.assert_called_once_with(False)
        self.assertIn("No duplicate run", summary.call_args.args[0])

    @patch.dict(os.environ, {"AGENTWEATHER_VERIFY_EDITOR": "true", "GROQ_API_KEY": "test-key"})
    @patch("agentweather.agents.run._summary")
    @patch("agentweather.agents.run.groq_writer", return_value="5 4 3 2 1")
    def test_manual_editor_check_refreshes_existing_hour_only_once(self, writer, summary):
        self.run_agents()
        stored = list(self.ledger.rows)
        settings = SimpleNamespace(city_timezone="Asia/Karachi")

        with (
            patch("agentweather.agents.run.expected_origin", return_value=self.origin),
            patch("agentweather.agents.run.latest_window", return_value=self.data),
            patch("agentweather.agents.run.load_champion", return_value=self.model),
            patch("agentweather.agents.run.read_history", side_effect=lambda *_: pd.DataFrame(stored)),
            patch("agentweather.agents.run.window_start", return_value=self.origin + pd.Timedelta(hours=1)),
            patch.object(Ledger, "save", autospec=True, side_effect=lambda ledger, _: stored.extend(ledger.rows)),
        ):
            execute(None, settings, dry_run=False, training_enabled=False, require_current=True)
            execute(None, settings, dry_run=False, training_enabled=False, require_current=True)

        writer.assert_called_once()
        self.assertEqual(sum(row["kind"] == "llm_call" for row in stored), 1)
        self.assertEqual(sum(row["kind"] == "state" for row in stored), 2)
        self.assertIn("No duplicate run", summary.call_args.args[0])

    def test_daily_promotions_keep_usable_forecast_errors(self):
        history = pd.DataFrame([
            dict(kind="forecast", model_version=1 if i < 12 else 2, horizon=24, metric="temperature_c",
                 value=4., target_utc=hour, payload='{"validation_rmse": 4}' if i < 12 else '{}')
            for i, hour in enumerate(self.hours[-24:])
        ])
        checks = check_drift(self.data, history, 2, self.reference)
        check = next(c for c in checks if c["metric"] == "temperature_c" and c["drift_type"] == "model")
        self.assertEqual(check["n"], 24)
        self.assertAlmostEqual(check["threshold"], 1.5 * np.sqrt(10.))
        self.assertEqual(check["status"], "ok")

    def test_replay_matches_ledger_microseconds_only_for_identical_instants(self):
        actual = self.data.observed.iloc[:4].copy()
        actual.index = actual.index.as_unit("ns")
        predicted = actual.set_axis(actual.index.tz_convert("Etc/UTC").as_unit("us"))
        pd.testing.assert_frame_equal(score_alerts(actual, predicted), score_alerts(actual, actual))
        self.assertEqual(predicted.index.unit, "us")
        for bad in (predicted.iloc[::-1], predicted.shift(1, freq="ns"), predicted.tz_localize(None)):
            with self.assertRaisesRegex(ValueError, "same target hours"):
                score_alerts(actual, bad)

    def test_replay_excludes_unknown_labels_and_undefined_rates(self):
        actual = self.data.observed.iloc[:4].copy()
        actual["uv_index"] = [float("nan"), 3., 3., 1.]
        predicted = actual.copy()
        predicted["uv_index"] = [4., 3., 0., 3.]
        scores = score_alerts(actual, predicted).set_index("rule")
        self.assertEqual(scores.loc["uv", "hours"], 3)
        self.assertEqual(scores.loc["uv", "precision"], 0.5)
        self.assertEqual(scores.loc["uv", "recall"], 0.5)
        self.assertTrue(pd.isna(scores.loc["wind", "recall"]))

    def test_feature_shift_and_training_cooldown(self):
        self.reference["features"]["temperature_c"] = [100.] * 100
        first = self.run_agents()["drift"]
        self.assertTrue(first["retrain"])
        self.assertEqual(len(first["events"]), 1)
        self.assertEqual(first["events"][0]["drift_type"], "data")
        self.assertFalse(decide(first["checks"], first, self.origin + pd.Timedelta(hours=23), True)["retrain"])
        self.assertTrue(decide(first["checks"], first, self.origin + pd.Timedelta(hours=24), True)["retrain"])
        self.assertFalse(decide(first["checks"], {}, self.origin, False)["retrain"])
