"""Regression coverage for profile corrections, future leads and optional editing."""
import os
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import pandas as pd

from agentweather.agents.writer import groq_writer
from agentweather.modeling.estimators import SarimaxForecast


class OutlookTests(TestCase):
    def setUp(self):
        self.model = SarimaxForecast([], "Asia/Karachi", rain_centers=(0.02, 10, 0.2, 2),
                                     recent_profile=True)

    def test_profile_never_reads_future_or_wraps_negative_indices(self):
        x = np.ones(170)
        x[120:] = 99.
        fallback = np.zeros((1, 24))
        np.testing.assert_allclose(self.model.profile(x, np.array([119]), 5, fallback), 1)
        np.testing.assert_allclose(self.model.profile(x, np.array([23]), 5, fallback), 0)

    def test_probabilities_and_extreme_rain_have_distinct_effects(self):
        history = pd.DataFrame({"rain_probability_pct": [0., 90., 90.],
                                "precipitation_mm": [0., 0., 40.]})
        curve = self.model.rain_curve(history, np.arange(3), "precipitation_mm")
        self.assertTrue(np.all(curve[0] < curve[1]))
        self.assertGreater(curve[2, 0], 10)
        self.assertGreater(curve[2, 0], curve[2, -1])

    @patch.dict(os.environ, {"GROQ_API_KEY": "fixture-only"})
    @patch("agentweather.agents.writer.requests.post")
    def test_editor_uses_authenticated_bounded_request(self, post):
        post.return_value.json.return_value = {"choices": [{"message": {"content": "2 1 5 4 3"}}]}
        self.assertEqual(groq_writer("order facts"), "2 1 5 4 3")
        self.assertNotIn("fixture-only", str(post.call_args.kwargs["json"]))
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertIn("timeout", post.call_args.kwargs)
