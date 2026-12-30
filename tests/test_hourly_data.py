"""Verify alignment, feature-time causality and source-matched raw targets."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from agentweather.dataset import latest_window
from agentweather.ingestion.live import refresh
from agentweather.ingestion.pipeline import (
    AIR_FIELDS, WEATHER_FIELDS, Location, _source_frame, build_batch,
)


class HourlyDataTests(TestCase):
    def setUp(self):
        self.city = Location("islamabad_pk", 33.7, 73.)
        self.config = SimpleNamespace(city_name="Islamabad", city_country_code="PK",
                                      city_timezone="Asia/Karachi")
        self.times = pd.date_range("2026-11-30T18:00Z", periods=30, freq="h")
        self.end = self.times[-1] + pd.Timedelta(hours=1)

    def batch(self, missing=()):
        def raw(fields, source, times):
            rows = [dict(location_id=self.city.id, source=source, timestamp=t,
                         fetched_at=self.end, **dict.fromkeys(fields, float(i + 1)))
                    for i, t in enumerate(times) if i not in missing]
            return _source_frame(rows, fields, self.times[0], self.end, source)

        weather = raw(WEATHER_FIELDS, "weather", self.times + pd.Timedelta(minutes=5))
        air = raw(AIR_FIELDS, "air", self.times.tz_convert("Asia/Karachi") + pd.Timedelta(minutes=39))
        air["aqi_openweather_1_5"] = 3.
        return build_batch(self.config, self.city, weather, air, self.times[0], self.end)

    def loaded(self, batch):
        frames = {"agentweather_air_raw": batch.air, "agentweather_weather_raw": batch.weather,
                  "agentweather_hourly": batch.features}
        store = MagicMock()
        store.read_frame.side_effect = lambda name, version: frames[name]
        return latest_window(store, self.config, hours=len(self.times), now=self.end)

    def test_aligns_utc_hours_and_calendar_rollover_before_rolling(self):
        batch = self.batch()
        rows = batch.features
        self.assertEqual(rows.timestamp.tolist(), list(self.times))
        self.assertEqual(batch.air.reported_at.iloc[0], self.times[0] + pd.Timedelta(minutes=39))
        self.assertEqual(rows.hour_local.iloc[:2].tolist(), [23, 0])
        self.assertEqual(rows.day_of_month_local.iloc[:2].tolist(), [30, 1])
        self.assertEqual(rows.month_local.iloc[:2].tolist(), [11, 12])
        self.assertTrue(pd.isna(rows.temperature_c_mean_24h.iloc[22]))
        self.assertEqual(rows.temperature_c_mean_24h.iloc[23], 12.5)
        self.assertEqual(rows.temperature_c_change_1h.iloc[23], 1.)
        self.assertEqual(rows.temperature_c_mean_3h.iloc[23], 23.)

    def test_two_hour_imputation_boundary_leaves_raw_labels_empty(self):
        data = self.loaded(self.batch(missing=(1, 2, 3)))
        f = data.features.iloc[1:4]
        for name in ("temperature_c", "humidity_pct", "uv_index", "wind_speed_kmh"):
            self.assertEqual(f[name].iloc[:2].tolist(), [1., 1.])
            self.assertTrue(pd.isna(f[name].iloc[2]))
            self.assertEqual(f[name + "_imputed"].tolist(), [1, 1, 0])
            self.assertEqual(f[name + "_missing"].tolist(), [0, 0, 1])
        for name in ("precipitation_mm", "rain_probability_pct", "wind_direction_deg", "aqi_openweather_1_5"):
            self.assertTrue(f[name].isna().all())
        self.assertTrue(f.weather_missing.all() and f.aqi_missing.all())
        self.assertTrue(data.observed.iloc[1:4].isna().all().all())
        self.assertEqual(data.observed.temperature_c.iloc[4], 5.)

    @patch("agentweather.ingestion.live._air", return_value=[])
    @patch("agentweather.ingestion.live._weather")
    def test_retry_of_partially_cached_weather_preserves_complete_fields(self, weather, air):
        batch = self.batch()
        # Both stored hours have temperatures but are missing humidity.
        raw = batch.weather.copy()
        raw["humidity_pct"] = raw["humidity_pct"].mask(raw.timestamp.isin(self.times[-2:]))
        frames = {"agentweather_air_raw": batch.air, "agentweather_weather_raw": raw,
                  "agentweather_hourly": batch.features}
        store = MagicMock()
        store.read_frame.side_effect = lambda name: frames[name].assign(ingested_at_ms=1)
        incoming = batch.weather.tail(2).copy()
        incoming.loc[incoming.index[-1], "uv_index"] = None
        weather.return_value = incoming.to_dict("records")
        self.config.openweather_api_key = "test"
        with patch("agentweather.ingestion.live.Location.resolve", return_value=self.city), \
                patch("agentweather.ingestion.live.pd.Timestamp", wraps=pd.Timestamp) as clock, \
                patch("agentweather.ingestion.pipeline.Batch.write", autospec=True) as write:
            clock.now.return_value = self.end
            refresh(store, self.config, days=1)
        requested = weather.call_args.args[-1]
        self.assertTrue(self.times[-2:].isin(requested).all())
        repaired = write.call_args.args[0]
        self.assertEqual(repaired.weather.timestamp.tolist(), [self.times[-2]])
        self.assertEqual(repaired.weather.humidity_pct.tolist(), [29.])
        self.assertEqual(repaired.features.uv_index.iloc[-1], 30.)
        self.assertEqual(repaired.features.humidity_pct.iloc[-1], 29.)
        self.assertTrue(repaired.features.humidity_pct_imputed.iloc[-1])

    def test_completed_raw_repair_with_older_feature_timestamp_is_rebuilt_once(self):
        batch = self.batch()
        frames = {"agentweather_air_raw": batch.air.assign(ingested_at_ms=1),
                  "agentweather_weather_raw": batch.weather.assign(ingested_at_ms=1),
                  "agentweather_hourly": batch.features.assign(ingested_at_ms=1)}
        frames["agentweather_weather_raw"].loc[28, "ingested_at_ms"] = 2
        store = MagicMock()
        store.read_frame.side_effect = lambda name: frames[name]
        self.config.openweather_api_key = "test"
        with patch("agentweather.ingestion.live.Location.resolve", return_value=self.city), \
                patch("agentweather.ingestion.live.pd.Timestamp", wraps=pd.Timestamp) as clock, \
                patch("agentweather.ingestion.live._air", return_value=[]), \
                patch("agentweather.ingestion.live._weather", return_value=[]), \
                patch("agentweather.ingestion.pipeline.Batch.write", autospec=True) as write:
            clock.now.return_value = self.end
            refresh(store, self.config, days=1)
            self.assertEqual(len(write.call_args.args[0].features), 24)
            self.assertTrue(write.call_args.args[0].weather.empty)
            frames["agentweather_hourly"]["ingested_at_ms"] = 2
            refresh(store, self.config, days=1)
            write.assert_called_once()

    def test_newer_uncommitted_provider_does_not_change_targets_or_attribution(self):
        batch = self.batch()
        newer = self.end + pd.Timedelta(days=3650)
        batch.air = pd.concat([batch.air, batch.air.assign(source="other", ingested_at=newer,
                                                            aqi_openweather_1_5=5.)])
        batch.weather = pd.concat([batch.weather, batch.weather.assign(source="other", ingested_at=newer,
                                                                         temperature_c=99.)])
        batch.features.loc[batch.features.index[0], "air_source"] = "other"
        data = self.loaded(batch)
        self.assertEqual(data.observed.aqi_openweather_1_5.tolist(), [5.] + [3.] * 29)
        self.assertEqual(data.air_source, "air")
        self.assertEqual(data.air_sources.iloc[0], "other")
        self.assertEqual(data.observed.temperature_c.iloc[-1], 30.)
