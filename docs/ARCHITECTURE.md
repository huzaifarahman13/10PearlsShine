# Architecture

## Components

- Source adapters for OpenWeather and AQICN retain raw responses and fetch status.
- Feature pipeline normalizes schema, aligns UTC hourly records, fuses sources, imputes with quality flags, and engineers time/rolling features. Live ingestion and backfill use the same code.
- Hopsworks stores raw/normalized/features, operational logs, and registered models.
- Training uses chronological splits, required model families, a persistence baseline, and validation-gated promotion.
- LangGraph runs forecast, alert, weather report, and drift nodes against shared state.
- Streamlit reads stored forecasts, alerts, report, EDA/explanation artifacts, drift events, and failed-call records.
- GitHub Actions schedules hourly ingestion and daily training; drift requests an additional run.

## Scheduled flow

Hourly Actions -> Weather and AQI APIs -> Normalize and align -> Features in Hopsworks -> Forecast node -> Forecast Ledger -> Alert node -> Weather report node.
The Alert and Forecast nodes also pass current observations to the Drift node. When drift crosses a threshold, the Drift node requests extra training. A daily training job compares candidate models with the baseline, then registers and promotes only on validation improvement.

## Resilience

Record provider errors and retry with bounded backoff. Apply documented imputation and quality flags. Hazard decisions use fixed thresholds. LLM errors fall back to deterministic templates. Log unavailable models or feature data and retain the last usable forecast when appropriate.

## Decisions to settle before implementation

1. Forecast shape is decided: produce 24 hourly points for the coming day. Train direct horizons from +1 to +24 hours; the +24 target preserves the portal requirement. Use the matching value from 24 hours earlier as the seasonal-naive baseline at every horizon.
2. Location is Islamabad, Pakistan. Use Islamabad city-center coordinates as the initial point and Asia/Karachi as timezone; verify the exact provider geocoding and units during source setup.
3. Confirm provider endpoints, account access, and quotas.
4. Confirm units and required sub-values for precipitation and wind.
5. Define authoritative hazard thresholds.
6. Choose the primary validation metric and tie-breaker for model promotion.
