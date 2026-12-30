from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, MagicMock

import pandas as pd

from agentweather.ingestion.live import _weather
from agentweather.ingestion.pipeline import Location, _air, _collect_air
from agentweather.sources.http import ProviderError
from agentweather.sources.open_meteo import AIR_BANDS, HOURLY_FIELDS, air_estimates
from agentweather.storage.parquet import ParquetStore


@patch("builtins.print", new=lambda *args, **kwargs: None)
class LiveTests(TestCase):
    def setUp(self):
        self.grid = pd.date_range("2026-12-22", periods=24, freq="h", tz="UTC")
        self.city = Location("islamabad_pk", 33.7, 73.0)

    @patch("agentweather.sources.open_meteo.get_json")
    def test_cams_boundary_and_missing_component(self, get):
        metrics = {key: [0, 0, 0, 0] for key in AIR_BANDS}
        metrics["pm2_5"] = [9.9, 10, 75, 90]
        metrics["ozone"][-1] = None
        get.return_value = {"hourly": dict(metrics, time=self.grid[:4].astype(str).tolist())}
        rows = air_estimates(self.city, self.grid)
        self.assertEqual([r["aqi_openweather_1_5"] for r in rows.values()], [1, 2, 5])
        self.assertTrue(all(r["source"] == "open_meteo_cams_estimate" for r in rows.values()))

    @patch("agentweather.ingestion.live.open_meteo.air_estimates")
    @patch("agentweather.sources.openweather.get_json")
    def test_older_timeout_does_not_discard_current_air(self, get, backup):
        get.side_effect = [{"list": [{"dt": int(h.timestamp()), "main": {"aqi": 3}}
                                     for h in self.grid[12:]]}, ProviderError("timeout")]
        backup.side_effect = ProviderError("timeout")
        rows = _air(self.city, "test", self.grid)
        self.assertEqual(len(rows), 12)
        self.assertEqual(pd.Timestamp(rows[-1]["timestamp"]), self.grid[-1])
        self.assertTrue(backup.call_args.args[1].equals(self.grid[:12]))

    def test_complete_cache_needs_no_calls(self):
        with patch("agentweather.sources.openweather.get_json") as get:
            self.assertEqual(_air(self.city, "test", self.grid[:0]), [])
            get.assert_not_called()

    @patch("agentweather.sources.open_meteo.air_estimates")
    @patch("agentweather.sources.openweather.get_json")
    def test_dry_run_and_backfill_use_the_same_bounded_fallback(self, get, backup):
        get.side_effect = ProviderError("timeout")
        backup.return_value = {h: {"timestamp": h, "source": "open_meteo_cams_estimate"}
                               for h in self.grid}
        rows = _collect_air(MagicMock(openweather_api_key="test"), self.city,
                            self.grid[0], self.grid[-1] + pd.Timedelta(hours=1), None)
        self.assertEqual(get.call_args.kwargs, {"attempts": 2, "timeout_seconds": 9})
        self.assertEqual(len(rows), 24)
        self.assertTrue(backup.call_args.args[1].equals(self.grid))
        self.assertEqual([r["timestamp"] for r in rows], list(self.grid))

    @patch("agentweather.sources.open_meteo.fetch_weather_history")
    @patch("agentweather.sources.open_meteo.fetch_hourly_forecast")
    def test_weather_archive_recovers_incomplete_success_without_overwriting_primary(self, live, history):
        times = self.grid[:3].astype(str).tolist()
        fields = {key: [1, 2, 3] for key in HOURLY_FIELDS}
        fields["temperature_2m"][1] = None
        live.return_value = {"hourly": dict(fields, time=[times[0], times[1], "bad time"])}
        archive = {key: [4, 5, 6] for key in HOURLY_FIELDS}
        history.return_value = {"hourly": dict(archive, time=times)}
        rows = _weather(self.city, self.grid, self.grid[:3])
        self.assertEqual([r["temperature_c"] for r in rows], [1, 5, 6])
        self.assertEqual(rows[0]["source"], "open_meteo_forecast")
        self.assertEqual(rows[1]["source"], "open_meteo_historical_forecast")

    @patch("agentweather.sources.open_meteo.get_json")
    @patch("agentweather.sources.openweather.fetch_history")
    def test_invalid_air_entries_are_isolated_and_missing_hours_recovered(self, live, backup):
        timestamps = [int(t.timestamp()) for t in self.grid[:3]]
        live.return_value = {"list": [
            {}, {"dt": "invalid", "main": {"aqi": 2}}, {"dt": timestamps[0], "main": {"aqi": 4}},
            {"dt": timestamps[1], "main": {"aqi": True}}, {"dt": timestamps[2], "main": None},
        ]}
        fields = {key: [0, 0, 0] for key in AIR_BANDS}
        fields["ozone"][2] = "bad"
        backup.return_value = {"hourly": dict(fields, time=self.grid[:3].astype(str).tolist())}
        rows = _air(self.city, "test", self.grid[:3])
        self.assertEqual([r["aqi_openweather_1_5"] for r in rows], [4, 1])
        self.assertEqual(rows[1]["source"], "open_meteo_cams_estimate")

    def test_restore_interrupted_move(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.parquet"
            pd.DataFrame({"id": [1]}).to_parquet(path)
            api = MagicMock()
            api.exists.side_effect = [False, True]
            api.download.return_value = str(path)
            store = ParquetStore(MagicMock())
            store.api = api
            store.paths["test"] = "dataset/test"
            self.assertEqual(store.read_frame(name="test").id.tolist(), [1])
            api.copy.assert_called_once_with("dataset/test.previous", "dataset/test")

    def test_second_write_preserves_prior_generations_without_delete_scope(self):
        store = ParquetStore(MagicMock())
        store.paths["test"] = "dataset/test"
        store.cache["test"] = pd.DataFrame({"id": [1]})
        api = store.api
        def download(*args):
            return api.upload.call_args.args[0]
        api.download.side_effect = download
        api.exists.return_value = True
        store.write_frame(pd.DataFrame({"id": [2]}), name="test", primary_key=["id"])
        self.assertEqual(store.read_frame(name="test").id.tolist(), [1, 2])
        self.assertEqual(api.move.call_count, 3)
        self.assertTrue(api.move.call_args_list[0].args[1].endswith(".archive"))
        self.assertFalse(any(call.kwargs.get("overwrite") for call in api.method_calls))
        api.remove.assert_not_called()

    def test_corrupt_staging_does_not_replace_current_file(self):
        store = ParquetStore(MagicMock())
        store.paths["test"] = "dataset/test"
        store.cache["test"] = pd.DataFrame({"id": [1]})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "corrupt"
            path.write_bytes(b"truncated")
            store.api.download.return_value = str(path)
            with self.assertRaises(IOError):
                store.write_frame(pd.DataFrame({"id": [2]}), name="test", primary_key=["id"])
            store.api.move.assert_not_called()
            self.assertEqual(store.read_frame(name="test").id.tolist(), [1])
