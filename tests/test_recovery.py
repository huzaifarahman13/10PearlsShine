from unittest import TestCase
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

from agentweather.modeling.estimators import SarimaxForecast

from agentweather.dataset import expected_origin
from agentweather.ingestion.pipeline import Batch
from agentweather.storage.hopsworks import HopsworksStore, PendingWrite, read_query


@patch("builtins.print", new=lambda *args, **kwargs: None)
class RecoveryTests(TestCase):
    @patch.dict("os.environ", {"AGENTWEATHER_ORIGIN": "2026-12-16T15:00:00+00:00"})
    def test_ingestion_cutoff_survives_hour_rollover(self):
        for time in ("16:59", "17:05"):
            now = pd.Timestamp(f"2026-12-16 {time}", tz="UTC")
            self.assertEqual(expected_origin(now), pd.Timestamp("2026-12-16 15:00", tz="UTC"))
        for hour in (15, 18):
            with self.assertRaises(ValueError):
                expected_origin(pd.Timestamp(f"2026-12-16 {hour}:00", tz="UTC"))

    @patch("agentweather.storage.hopsworks.sleep")
    def test_retry_wrapped_query_timeout(self, sleep):
        query = MagicMock()
        failure = RuntimeError("Feature store read failed")
        failure.__cause__ = TimeoutError("Deadline Exceeded")
        query.read.side_effect = [failure, "recovered"]
        self.assertEqual(read_query(query), "recovered")
        self.assertEqual(query.read.call_count, 2)
        self.assertEqual(query.read.call_args.kwargs["read_options"]["arrow_flight_config"]["timeout"], 60)

    @patch("agentweather.storage.hopsworks.sleep")
    def test_stop_on_permanent_query_error(self, sleep):
        query = MagicMock()
        query.read.side_effect = ValueError("Invalid schema")
        with self.assertRaises(ValueError):
            read_query(query)
        sleep.assert_not_called()

    @patch("time.sleep")
    @patch("requests.get")
    @patch("pathlib.Path.read_bytes", return_value=b"new")
    @patch("agentweather.dashboard._snapshot_origin")
    def test_pages_must_serve_current_export(self, origin, read, get, sleep):
        from agentweather.dashboard import verify_public
        stale = MagicMock(status_code=200, content=b"old")
        get.side_effect = [stale, MagicMock(status_code=200, content=b"new")]
        verify_public()
        sleep.assert_called_once_with(15)
        get.side_effect = [stale] * 12
        with self.assertRaisesRegex(RuntimeError, "Pages"):
            verify_public()

    def test_temperature_adjustment_never_uses_future_values(self):
        data = pd.DataFrame({"temperature_c": np.arange(48, dtype=float)})
        legacy = SarimaxForecast([np.zeros(6)], "UTC")
        model = SarimaxForecast([np.zeros(6)], "UTC", True)
        args = (data, np.array([23]), np.zeros((48, 5)), np.ones((1, 24)))
        np.testing.assert_array_equal(legacy.adjust_temperature(*args), args[-1])
        expected = (np.arange(24) + 11.5) / 2
        np.testing.assert_allclose(model.adjust_temperature(*args)[0], expected)
        data.loc[24:, "temperature_c"] = 999
        np.testing.assert_allclose(model.adjust_temperature(*args)[0], expected)
        data.loc[:20, "temperature_c"] = np.nan
        np.testing.assert_array_equal(model.adjust_temperature(*args), args[-1])

    def test_partial_write_repairs_only_absent_hours_per_group(self):
        hours = pd.date_range("2026-12-01", periods=96, freq="h", tz="UTC")
        rows = pd.DataFrame({"timestamp": hours, "location_id": "islamabad_pk"})
        store = MagicMock()
        groups = []
        for saved in (rows, rows.iloc[:30], rows.iloc[::2]):
            group = MagicMock()
            group.__getitem__.return_value = 9999999999999
            group.filter.return_value.read.return_value = saved
            groups.append(group)
        store.feature_store.get_feature_group.side_effect = groups
        batch = Batch(rows, rows, rows).missing_only(store)
        self.assertTrue(batch.weather.empty)
        self.assertEqual(list(batch.air.timestamp), list(hours[30:]))
        self.assertEqual(list(batch.features.timestamp), list(hours[1::2]))

    @patch("agentweather.storage.hopsworks.sleep")
    def test_retry_only_failed_upsert(self, sleep):
        done, failed, retry = MagicMock(), MagicMock(), MagicMock()
        done.get_final_state.return_value = "SUCCEEDED"
        failed.get_final_state.return_value = "FAILED"
        retry.return_value = done
        HopsworksStore.wait_for_writes({"raw": done, "ledger": PendingWrite(failed, retry)})
        retry.assert_called_once()
        self.assertEqual(done.get_final_state.call_count, 2)

    @patch("agentweather.storage.hopsworks.sleep")
    def test_second_failure_stops_publication(self, sleep):
        failed, retry = MagicMock(), MagicMock()
        failed.get_final_state.return_value = "FAILED"
        retry.return_value = failed
        with self.assertRaisesRegex(RuntimeError, "ledger"):
            HopsworksStore.wait_for_writes({"ledger": PendingWrite(failed, retry)})
        retry.assert_called_once()
