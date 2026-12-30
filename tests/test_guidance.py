"""Causal weather features, bounded correction and catch-up decisions."""
import datetime as dt
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import pandas as pd

from agentweather.modeling import guidance
from agentweather.sources.http import ProviderError


class GuidanceTests(TestCase):
    def setUp(self):
        self.times = pd.date_range("2026-12-12", periods=200, freq="h", tz="UTC")
        self.data = pd.DataFrame(np.tile([.3, 70., 1., 5.], (200, 1)),
                                 index=self.times, columns=guidance.KEYS)
        self.settings = SimpleNamespace(latitude=33.7, longitude=73.)

    @patch("agentweather.modeling.guidance.get_json")
    @patch("builtins.print")
    def test_only_previous_runs_and_fail_closed(self, warning, get):
        payload = self.data.to_dict("list")
        payload["time"] = self.times.astype(str).tolist()
        get.return_value = {"hourly": payload}
        start, end = self.times[11], self.times[-3]
        result = guidance.fetch(self.settings, start, end)
        self.assertTrue(result.equals(self.data))
        self.assertTrue(all(k.endswith("_previous_day2") for k in get.call_args.args[1]["hourly"].split(",")))
        payload[guidance.KEYS[0]][20] = None
        self.assertIsNone(guidance.fetch(self.settings, start, end))
        get.side_effect = ProviderError("offline")
        self.assertIsNone(guidance.fetch(self.settings, start, end))

        self.assertEqual(warning.call_count, 2)

    def test_adjustment_wraps_angles_and_missing_guidance_is_identity(self):
        model = SimpleNamespace(predict=lambda x: np.tile([3, 120], (len(x), 1)))
        direct = np.tile([4., 20., 0., 50., 60., 1., 7., 359.], (1, 24, 1))
        times = self.times[120:144]
        pred = guidance.adjust(model, self.data, times, direct)
        np.testing.assert_allclose(pred[0, 0], [3.75, 20, .06, 100, 60, 1, 7, .6])
        np.testing.assert_array_equal(guidance.adjust(model, None, times, direct), direct)
        np.testing.assert_array_equal(guidance.adjust(None, self.data, times, direct), direct)
        changed = self.data.copy()
        changed.loc[times[-1] + pd.Timedelta(hours=3):] = 0
        np.testing.assert_allclose(pred, guidance.adjust(model, changed, times, direct))

    def test_outage_prevents_replacing_guided_incumbent(self):
        from agentweather.modeling.train import promotion_decision
        ratios = {"previous_day": 1, "sarimax": .7}
        self.assertTrue(promotion_decision(ratios, .8, missing_guidance=True)[1])
        self.assertFalse(promotion_decision(ratios, .8)[1])

    def test_holdout_observations_never_enter_fit(self):
        labels = pd.DataFrame({"aqi_openweather_1_5": 3., "rain_probability_pct": 10.}, index=self.times)
        model = guidance.fit(self.data, labels.iloc[:150])
        labels.iloc[150:] = 99
        other = guidance.fit(self.data, labels.iloc[:150])
        np.testing.assert_allclose(model.intercept_, other.intercept_)
        self.assertIsNone(guidance.fit(self.data, labels.iloc[:100]))


class ScheduleTests(TestCase):
    def test_catch_up_window_deduplication_and_retry_budget(self):
        decide = runpy.run_path(str(Path(__file__).resolve().parents[1] / ".github/daily_guard.py"))["decision"]
        now = dt.datetime(2026, 12, 30, 2, 15, tzinfo=dt.timezone.utc)
        run = dict(id=10, created_at=now.isoformat(), head_branch="main",
                   event="workflow_dispatch", status="completed", conclusion="success")
        self.assertEqual(decide(now, [], timer=True), "run")
        self.assertEqual(decide(now.replace(hour=1), [], timer=True), "outside window")
        self.assertEqual(decide(now, [run], timer=False), "already trained")
        self.assertEqual(decide(now, [run], timer=False, current_id=10), "run")
        self.assertEqual(decide(now, [dict(run, conclusion=None, status="queued")], timer=True), "already running")
        failed = dict(run, conclusion="failure")
        self.assertEqual(decide(now, [failed], timer=True), "run")
        self.assertEqual(decide(now, [failed, dict(failed,id=11)], timer=True), "retry budget reached")

class InventoryTests(TestCase):
    def test_only_known_completed_archives_are_counted(self):
        from agentweather.storage.inventory import summarize
        now = dt.datetime.now(dt.timezone.utc)
        prefix = "agentweather_hourly.parquet"
        archive = prefix + "." + "a" * 32 + ".archive"
        row = dict(name=archive, size=25, dir=False, underConstruction=False,
                   modificationTime=(now - dt.timedelta(days=8)).isoformat())
        rows = [row, dict(row, name=prefix), dict(row, name=prefix + ".previous"),
                dict(row, name="other.archive"), dict(row, underConstruction=True),
                dict(row, modificationTime=now.isoformat())]
        self.assertEqual(summarize(rows, now), (2, 50, 1, 25))
