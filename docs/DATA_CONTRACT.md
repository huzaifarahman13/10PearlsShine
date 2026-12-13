# Data contract — initial proposal

All timestamps are UTC and hourly. Keep source timestamp, fetch timestamp, source, city, coordinates, and quality flags.

## Observation and feature fields

One fused record per location and timestamp, with raw observations retained separately. Candidate normalized numeric fields:

- aqi
- temperature_c
- precipitation_mm
- rain_probability
- humidity_pct
- uv_index
- wind_speed_mps
- wind_direction_deg

These are six portal headline categories with separate sub-values for precipitation and wind. Add hour, day, month, weekday, rate-of-change, rolling mean/std, source indicators, and missingness flags. Document lookback windows and never use future data in features.

## Labels and forecasts

For the 24-hour target, features at time t are paired with observations at t plus 24 hours. The newest 24 hours have no labels and are for inference. Store target_time explicitly and prevent leakage.

The output shape remains open: a single 24-hour-ahead point versus 24 hourly steps for the upcoming day. Decide before model implementation.

## Required logs

- Forecast Ledger: run time, target time, location, model/version, metric, forecast, and status.
- Agent call: agent, time, prompt/input reference, response/output reference, latency, and status.
- Failure: time, component, error category, retry count, and fallback action.
- Drift: time, metric, drift type, score, threshold, and action.

Store logs in Hopsworks. Retain LLM prompt/response text only as provider terms permit; otherwise redact or store references.

## Missing values

Choose a documented per-field policy before production. Short interior gaps may use time interpolation or forward fill where appropriate; long gaps should remain missing or use an explicit fallback. Do not silently fabricate AQI or other high-risk values. Mark imputation and source quality.
