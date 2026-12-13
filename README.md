# 10PearlsShine — AgentWeather

An internship project for an automated weather and air-quality forecasting system for Islamabad, Pakistan.

## Portal requirements

- Hourly weather and AQI collection, time alignment, documented missing-data handling, and storage of permitted raw observations and features in Hopsworks.
- Historical backfill and 24 hourly forecast horizons (the +24 target preserves the required 24-hour shift).
- Statistical, classical ML, and deep learning models compared with a 24-hour persistence baseline using a time-based split, RMSE, MAE, and R².
- Model Registry promotion only when validation performance improves.
- Four-node LangGraph workflow: forecast, alert, weather report, and drift. Save forecasts and logs in Hopsworks.
- GitHub Actions for hourly ingestion, daily training, and drift-triggered training.
- Public dashboard with forecasts, report, alerts, EDA, explanations, drift, and failed agent calls.
- Submission: repository URL, dashboard URL, and project report.

## Six headline categories

AQI, temperature, precipitation, humidity, UV index, and wind. Preserve precipitation amount and rain probability, plus wind speed and direction, as separate numeric fields.

## Proposed stack

Python; pandas and NumPy for time-series preparation; scikit-learn for classical ML and metrics; statsmodels SARIMAX or Prophet for statistical forecasting; PyTorch for LSTM; Open-Meteo for hourly weather and weather history; OpenWeather Free Air Pollution API for AQI; Hopsworks Free Feature Store and Model Registry; LangGraph for agents; deterministic alert and report templates without a required cloud LLM; SHAP or LIME for explanations; Streamlit Community Cloud for the dashboard; GitHub Actions for schedules; Git for version control. AQICN persistence is deferred until its terms are clarified.

The design avoids paid APIs and metered LLMs. Free hosted services still have quotas, sleep behavior, and changing terms; see docs/decisions/0004-zero-cost-service-policy.md. Credentials belong in environment variables and GitHub Actions secrets, never in committed files.

## Status

Planning scaffold only. No integrations, API keys, or model code yet. See docs/PROJECT_PLAN.md for milestones and docs/ARCHITECTURE.md for the run flow.
