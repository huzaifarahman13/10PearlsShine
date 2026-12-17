# Project plan

## End-to-end flow

1. Ingest weather and AQI data hourly; retain raw payloads and source health.
2. Normalize units and timestamps; align to UTC hourly records; resolve duplicates, impute gaps, add calendar/change/rolling features.
3. Backfill history through the same pipeline and perform EDA on every target.
4. Train chronological models: SARIMAX/Prophet, Ridge/Random Forest, and LSTM. Compare to persistence (value 24 hours ago) with RMSE, MAE, R². Promote only if validation improves.
5. Forecast with the promoted model; write to Hopsworks and a Forecast Ledger.
6. Run LangGraph forecast, fixed-rule alert, weather report, and drift nodes with shared state. Log every forecast, agent failure, and drift event; record zero LLM calls when the optional provider is disabled.
7. Serve the public dashboard on GitHub Pages and schedule ingestion hourly and training daily with GitHub Actions. Drift can request extra training.
8. Publish the repository and dashboard; write the required report.

## Milestones

### 0. Foundations
Use Islamabad, Pakistan, with Asia/Karachi timezone. Use no-card/free provider plans only. Confirm OpenWeather Free and Hopsworks access, AQICN policy with the mentor, and hazard thresholds. Verify provider-resolved coordinates, then freeze the data contract before implementation.

### 1. Data and features
Implement Open-Meteo weather and OpenWeather AQI adapters, permitted raw capture, unit/time normalization, hourly alignment, source fusion, documented imputation, engineered features, Hopsworks writes, and historical backfill. Make reruns idempotent.

### 2. EDA and modeling
Create EDA artifacts; implement the naive baseline, three required model families, chronological validation, metrics, registry, and promotion rule.

### 3. Agents and monitoring
Build the four LangGraph nodes, shared ledger, fixed-rule alerts for each audience, deterministic report templates, feature and model drift checks, and Hopsworks logs.

### 4. Dashboard and deployment
Show forecasts, report, alerts, agent activity, EDA, explanations, drift, and failed calls. Add GitHub Actions, hosted secrets, and deployment instructions.

### 5. Final review
Rehearse from a clean setup; assess alert quality and drift detection, and report whether any optional LLM calls were enabled or failed; finalize the report and URLs.

## Definition of done

The README supports a clean setup; live and historical data share one schema; models are evaluated chronologically against baseline; promotion requires validation improvement; forecasts and logs are retrievable; deterministic fallbacks work; every portal dashboard/report component is present; repository and dashboard are accessible to evaluators.
