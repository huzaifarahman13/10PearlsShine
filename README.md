# 10PearlsShine — AgentWeather

An internship project for an automated weather and air-quality forecasting system for Islamabad, Pakistan.

## Submission

Submit only the public [10PearlsShine repository URL](https://github.com/huzaifarahman13/10PearlsShine). The repository, report and dashboard are accessible without signing in.

- **Public dashboard** · [Open AgentWeather Islamabad](https://huzaifarahman13.github.io/agentweather-islamabad/)
- **Project report** · [PDF](reports/AgentWeather-Project-Report.pdf) · [Latest report with recovery and temperature validation](reports/PROJECT_REPORT.md)
- **Forecasting system** · [Architecture](docs/ARCHITECTURE.md) · [Hourly ingestion and agents](.github/workflows/ingestion.yml) · [Daily and drift training](.github/workflows/training.yml)

[Latest validation](reports/v7_validation.csv) · [v7 alert replay](reports/v7_alerts.csv) · [Progress checklist](docs/CHECKLIST.md) · [Agent guide](docs/AGENTS.md) · [Alert accuracy](reports/AGENT_RESULTS.md)

## Dashboard

Use the hour slider or select a point on the chart to explore all 24 hours. Switch between audience advisories in Agent activity. Insights shows model explanations, historical charts, registered model validation and pilot scores. Monitoring separates feature changes, forecast errors and failed calls. The live monitor scores the latest eligible direct forecast per distinct target hour. A separate +24 h monitor waits for 24 matching observations. Both compare against version-specific validation RMSE.

The public site shows the last published snapshot. The hourly workflow writes to Hopsworks and publishes the snapshot when its [dashboard credential](docs/INGESTION_RUNBOOK.md#dashboard-publishing) is configured. To rebuild the dashboard locally, use Python 3.12 from the project root with the environment configured as below.

    python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
    python -m pip install -e ".[feature-store,training,agents,eda]"
    python -m agentweather.dashboard

Open `dashboard/index.html` in a browser. To rebuild and publish using the dashboard repository owner's existing Git login, run the following command.

    python -m agentweather.dashboard --publish

On Windows, use `.\.venv\Scripts\python.exe -m agentweather.dashboard --publish` from the project root to run it without activating the virtual environment.

Publication includes only the HTML, CSS, JavaScript, generated outlook and three EDA charts. The website is hosted in a separate GitHub Pages repository. The exporter loads the registered version that issued the forecast and checks that its predictions match before writing explanations.

## Portal requirements

- Hourly weather and AQI collection, time alignment, documented missing-data handling, and storage of permitted raw observations and features in Hopsworks.
- Historical backfill and 24 hourly forecast horizons (the +24 target preserves the required 24-hour shift).
- Statistical, classical ML, and deep learning models compared to a 24-hour persistence baseline using a time-based split, RMSE, MAE, and R².
- Model Registry promotion only when validation performance improves.
- Four-node LangGraph workflow: forecast, alert, weather report, and drift. Save forecasts and logs in Hopsworks.
- GitHub Actions for hourly ingestion and daily training; drift can trigger additional training.
- Dashboard with forecasts, report, alerts, agent activity, EDA, explanations, drift, and failed agent calls.
- Submit the GitHub repository URL. Include the deployed dashboard URL and project report in the repository.

## Stack and why

- Python with pandas/NumPy for time-series processing; scikit-learn for classical ML and metrics.
- Open-Meteo for hourly weather and historical weather; OpenWeather Free Air Pollution API for AQI.
- Hopsworks Free for the Feature Store and Model Registry, subject to its free quota.
- statsmodels SARIMAX, scikit-learn Ridge, and CPU PyTorch LSTM for different model families.
- LangGraph for the four-agent workflow. Rules determine alerts. An optional Groq editor orders verified bulletin facts. Without a key or on error the complete template still runs. To enable it, save a free-tier key as the Actions secret `GROQ_API_KEY`. Never commit it.
- Grouped Shapley contributions for explanations, GitHub Pages for the interactive dashboard and GitHub Actions for scheduled runs.
- Git and GitHub for version control. AQICN storage is deferred until its data-use terms are confirmed.

Free services can have quotas, sleep after inactivity, and change their terms. This plan does not require a credit card or paid service. See [the zero-cost policy](docs/decisions/0004-zero-cost-service-policy.md) and [the source contract](docs/decisions/0005-initial-source-contract.md).

## Current implementation

- Environment-backed configuration and bounded, sanitized HTTP provider requests.
- Open-Meteo geocoding, hourly forecast, and archive adapters.
- OpenWeather air-pollution current, forecast, and history adapters.
- UTC-hour normalization and source-specific outer alignment.
- Short gap handling using past values and local calendar and rolling features.
- One ingestion command for recent completed hours and historical date ranges.
- Versioned Hopsworks groups for raw weather records, raw air pollution records, and aligned features.
- Hourly forecasts with freshness checks at minutes 07 and 37 plus a [GitHub timer](.github/workflows/hourly-backup.yml) for delayed schedules. Missing observations are recovered across the last 96 hours without fabricating forecasts. One LangGraph runs Forecast, Alert, Weather Report and Drift nodes, with shared state and logs in Hopsworks.
- Daily training at 06:43 PKT and extra training on drift. The previous champion competes with all three candidates and the baseline on the same week.
- An experimental 24-hour outlook with 192 values per origin, three audiences for advisories and a dated Islamabad news bulletin.
- Historical evaluation, monitoring tests and an optional dashboard publish step in the hourly job.

## Run ingestion locally

Use Python 3.12. Create a virtual environment and run the commands below from the repository root. Copy the blank .env.example template to .env and fill in the OpenWeather key, Hopsworks API key, project name, and host. The local .env is ignored by Git.

    pip install -e ".[feature-store]"
    agentweather-ingest --dry-run hourly
    agentweather-ingest hourly
    agentweather-ingest --dry-run backfill --start 2026-10-01 --end 2026-10-07

Backfill dates are inclusive UTC dates. Remove the dry-run option to store a batch in Hopsworks. Both commands process completed hours and use the same feature functions.

## Automation and model evaluation

- [Hourly GitHub Actions ingestion, agents and free usage budget](docs/INGESTION_RUNBOOK.md)
- [Local graph commands, thresholds, monitoring and logs](docs/AGENTS.md)
- [Alert-quality replay and limitations](reports/AGENT_RESULTS.md)
- [Islamabad exploratory data analysis](reports/EDA.md)
- [Model training and validation](docs/TRAINING.md)
- [Initial forecast benchmark](reports/TRAINING_RESULTS.md)
- [Project plan](docs/PROJECT_PLAN.md)
