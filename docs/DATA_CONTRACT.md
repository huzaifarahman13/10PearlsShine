# Data contract — initial proposal

Target location: Islamabad, Pakistan; configured timezone: Asia/Karachi. All stored timestamps are UTC and hourly. Keep source timestamp, fetch timestamp, source, city, coordinates, and quality flags.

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

For each feature row at time t, the target is a 24-value hourly vector for t+1 through t+24, stored with an explicit target_time and horizon. The +24 target satisfies the portal's 24-hour shift requirement. Rows without the complete future window are excluded from training; the newest 24 hours are inference-only. Prevent leakage at every horizon.

The seasonal-naive baseline for a target at time T is the observed value at T-24 hours. Record metrics separately by target and horizon.

## Required logs

- Forecast Ledger: run time, target time, location, model/version, metric, forecast, and status.
- Agent call: agent, time, prompt/input reference, response/output reference, latency, and status.
- Failure: time, component, error category, retry count, and fallback action.
- Drift: time, metric, drift type, score, threshold, and action.

Store logs in Hopsworks. Retain LLM prompt/response text only as provider terms permit; otherwise redact or store references.

## Missing values

Choose a documented per-field policy before production. Short interior gaps may use time interpolation or forward fill where appropriate; long gaps should remain missing or use an explicit fallback. Do not silently fabricate AQI or other high-risk values. Mark imputation and source quality.
