from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from agentweather.dataset import HourlyData, latest_window
from agentweather.modeling.registry import Champion
from agentweather.modeling.train import promotion_decision


class TrainingTests(TestCase):
    def test_promotion_requires_both_wins(self):
        ratios = {"previous_day": 1.0, "ridge": 0.79, "lstm": 1.2}
        self.assertEqual(promotion_decision(ratios, 0.8), ("ridge", ""))
        self.assertTrue(promotion_decision(ratios, 0.79)[1])
        self.assertTrue(promotion_decision(ratios, 0.70)[1])
        self.assertTrue(promotion_decision({"previous_day": 1.0, "ridge": 1.1}, 1.2)[1])

    def test_incumbent_must_predate_validation(self):
        champion = Champion(1, None, {"training_end_utc": "2026-12-04T23:00Z"}, None)
        champion.check_holdout(pd.Timestamp("2026-12-05T00:00Z"))
        with self.assertRaises(ValueError):
            champion.check_holdout(pd.Timestamp("2026-12-04T23:00Z"))

    @patch("agentweather.dataset.load_hourly")
    def test_ignores_future_padding_and_rejects_stale_data(self, load):
        hours = pd.date_range("2026-11-01", periods=36, freq="h", tz="UTC")
        frame = pd.DataFrame({"hour_local": [1.] * 30 + [float("nan")] * 6}, index=hours)
        load.return_value = HourlyData(frame, frame)
        result = latest_window(None, None, hours=24, now=hours[30])
        self.assertEqual(result.features.index[-1], hours[29])
        self.assertEqual(len(result.observed), 24)
        with self.assertRaises(ValueError):
            latest_window(None, None, hours=24, now=hours[35])
