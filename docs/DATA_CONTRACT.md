# Hourly data contract

Target location: Islamabad, Pakistan; configured timezone: Asia/Karachi. All stored timestamps are UTC and hourly. Keep source timestamp, fetch timestamp, source, city, coordinates, and quality flags.

## Observation and feature fields

One fused record per location and timestamp, with raw observations retained separately. The normalized forecast fields are listed below.

- aqi_openweather_1_5
- temperature_c
- precipitation_mm
- rain_probability_pct
- humidity_pct
- uv_index
- wind_speed_kmh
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

The feature pipeline carries temperature, humidity, UV, and wind speed forward for at most two hours. Precipitation amount, rain probability, wind direction, AQI, and pollutant concentrations retain nulls. The published features include per-field missing and imputation flags for weather, plus an AQI missing flag. Raw records retain provider values and timestamps. Use raw values as labels and forecast verification data when they are available.

## Storage

The active ingestion groups use version 2. Version 1 remains as a copy of the original historical load. Version 2 orders corrections to the same key by the integer ingested_at_ms field. This avoids the Hudi update error when comparing timestamp types.

- agentweather_weather_raw and agentweather_air_raw store the provider values before imputation, keyed by location, UTC hour, and source. Each record includes the original reported timestamp and fetch time.
- agentweather_hourly stores the aligned feature rows, keyed by location and UTC hour. Repeating a batch upserts the same keys. Hourly ingestion repairs missing rows across the last 96 completed UTC hours and uses the earlier 26 hours for feature context. Historical ingestion uses the same transformations.
- agentweather_forecast_ledger version 1 stores predictions and graph decisions as separate record types. The field origin_utc is the last completed feature hour. The target_utc field equals origin_utc plus horizon hours, and written_at_ms records actual publication time. See the [ledger schema and monitoring guide](AGENTS.md).
- Provider forecasts for future hours are excluded from the ingestion groups. Open-Meteo recent and archived values are model estimates, which the report should distinguish from station observations.
