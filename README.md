# 10PearlsShine — AgentWeather

An internship project for an automated weather and air-quality forecasting system for Islamabad, Pakistan.

## Portal requirements

- Hourly weather and AQI collection, time alignment, documented missing-data handling, and storage of permitted raw observations and features in Hopsworks.
- Historical backfill and 24 hourly forecast horizons (the +24 target preserves the required 24-hour shift).
- Statistical, classical ML, and deep learning models compared to a 24-hour persistence baseline using a time-based split, RMSE, MAE, and R².
- Model Registry promotion only when validation performance improves.
- Four-node LangGraph workflow: forecast, alert, weather report, and drift. Save forecasts and logs in Hopsworks.
- GitHub Actions for hourly ingestion and daily training; drift can trigger additional training.
- Dashboard with forecasts, report, alerts, agent activity, EDA, explanations, drift, and failed agent calls.
- Submission: repository URL, dashboard URL, and project report.

## Stack and why

- Python with pandas/NumPy for time-series processing; scikit-learn for classical ML and metrics.
- Open-Meteo for hourly weather and historical weather; OpenWeather Free Air Pollution API for AQI.
- Hopsworks Free for the Feature Store and Model Registry, subject to its free quota.
- statsmodels SARIMAX (or Prophet), scikit-learn Ridge/Random Forest, and PyTorch LSTM for different model families.
- LangGraph for the four-agent workflow. Alerts and reports will use deterministic templates first, so the system does not depend on a paid or expiring LLM API.
- SHAP or LIME for explanations; Streamlit Community Cloud for the dashboard; GitHub Actions for scheduled runs.
- Git and GitHub for version control. AQICN storage is deferred until its data-use terms are confirmed.

Free services can have quotas, sleep after inactivity, and change their terms. This plan does not require a credit card or paid service. See [the zero-cost policy](docs/decisions/0004-zero-cost-service-policy.md) and [the source contract](docs/decisions/0005-initial-source-contract.md).

## Current implementation

- Environment-backed configuration and bounded, sanitized HTTP provider requests.
- Open-Meteo geocoding, hourly forecast, and archive adapters.
- OpenWeather air-pollution current, forecast, and history adapters.
- UTC-hour normalization and source-specific outer alignment.
- Conservative short-gap imputation and local calendar/rolling features.
- Optional Hopsworks Feature Store adapter using versioned Hudi Feature Groups; install it with the feature-store extra.

The API adapters and transformations are ready to be composed by the scheduled ingestion command. Hopsworks writes require your free project name and API key. Historical orchestration, model training, registry promotion, agents, dashboard, and schedules are later milestones. Use the project plan to follow progress. Never commit credentials; copy .env.example to .env locally or use GitHub Actions secrets.
