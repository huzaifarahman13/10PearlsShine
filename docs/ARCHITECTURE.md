# Architecture

## Components

- Source adapters use Open-Meteo for hourly weather and historical weather and OpenWeather Free Air Pollution API for AQI, including available history and forecast. Keep AQICN disabled for persistence until its no-archive terms and public-use conditions are clarified.
- Feature pipeline normalizes schema, aligns UTC hourly records, fuses sources, imputes with quality flags, and engineers time/rolling features. Live ingestion and backfill use the same code.
- Hopsworks stores raw/normalized/features, operational logs, and registered models.
- Training uses chronological splits, required model families, a persistence baseline, and validation-gated promotion.
- LangGraph runs forecast, alert, weather report, and drift nodes against shared state.
- GitHub Pages serves the public dashboard. The Python exporter reads the forecast ledger and matching registry version and publishes summaries, charts and explanations.
- GitHub Actions schedules hourly ingestion and daily training; drift requests an additional run.

## Scheduled flow

Hourly Actions -> Weather and AQI APIs -> Normalize and align -> Features in Hopsworks -> Forecast node -> Alert node -> Weather report node -> Drift node -> Forecast Ledger -> Pages.
The Drift node uses real observations and previously issued predictions. When drift crosses a threshold, the Drift node requests extra training. A daily training job compares candidate models with the baseline, then registers and promotes only on validation improvement.

## Resilience

Record provider errors and retry with bounded backoff. Apply documented imputation and quality flags. Hazard decisions use fixed thresholds. An optional Groq editor can order the validated sentences of the deterministic bulletin. Alerts always use fixed rules. Log unavailable models or feature data and retain the last usable forecast when appropriate.

## Implementation decisions and open items

1. Forecast shape is decided: produce 24 hourly points for the coming day. Train direct horizons from +1 to +24 hours; the +24 target preserves the portal requirement. Use the matching value from 24 hours earlier as the seasonal-naive baseline at every horizon.
2. The current location is Islamabad, Pakistan, with Asia/Karachi local calendar features and UTC storage.
3. The [free service policy](decisions/0004-zero-cost-service-policy.md) documents provider choices. Confirm whether the internship accepts OpenWeather AQI without retaining AQICN readings.
4. The [data contract](DATA_CONTRACT.md) defines all eight numeric outputs. Preserve source attribution on the dashboard.
5. [Screening rules](AGENTS.md) are provisional. Confirm local suitability before public deployment.
6. [Training](TRAINING.md) ranks by mean per-field RMSE ratio to yesterday. The incumbent wins ties.
