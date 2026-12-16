from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from agentweather.ingestion.pipeline import Batch
from agentweather.storage.hopsworks import HopsworksStore, PendingWrite


class RecoveryTests(TestCase):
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
