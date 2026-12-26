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

Eight fields cover six categories. Precipitation and wind have two outputs each. Features include local calendar fields, hourly changes, trailing means and standard deviations, source indicators and missingness flags.

## Labels and forecasts

For each feature row at time t, the target is a 24-value hourly vector for t+1 through t+24, stored with an explicit target_time and horizon. Training requires a complete 24-hour target window. The latest 24 origins are reserved for inference.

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

The active ingestion groups use version 3, backed by private Parquet files in Hopsworks. The original Hudi groups remain available. The v2 and v3 schemas have the same model inputs.

OpenWeather supplies the 1-5 air quality scale. When its history endpoint times out or omits hours, the pipeline uses [CAMS estimates](https://open-meteo.com/en/docs/air-quality-api) for PM2.5, PM10, NO2, SO2, ozone and CO. It computes the highest pollutant band using the [published thresholds](https://openweathermap.org/api/air-pollution). This approximation is labeled `open_meteo_cams_estimate`. The pipeline keeps missing NO and ammonia as nulls. Previous fallbacks retain their provenance and can be used as estimated targets. They are not station measurements.

- agentweather_weather_raw and agentweather_air_raw store the provider values before imputation, keyed by location, UTC hour, and source. Each record includes the original reported timestamp and fetch time.
- agentweather_hourly stores the aligned feature rows, keyed by location and UTC hour. Repeating a batch upserts the same keys. Hourly ingestion repairs missing rows across the last 120 completed UTC hours and uses the earlier 26 hours for feature context. Historical ingestion uses the same transformations.
- agentweather_forecast_ledger version 2 stores predictions and graph decisions as separate record types. The field origin_utc is the last completed feature hour. The target_utc field equals origin_utc plus horizon hours, and written_at_ms records the graph run time before Pages deployment. See the [ledger schema and monitoring guide](AGENTS.md).
- Provider forecasts for future hours are excluded from the ingestion groups. Open-Meteo recent and archived values are model estimates, which the report should distinguish from station observations.
