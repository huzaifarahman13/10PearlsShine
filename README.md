# AgentWeather · Islamabad

A 24-hour weather and air-quality forecast for Islamabad. The system collects data hourly, trains models daily and publishes forecasts, advisories and model explanations through GitHub Pages.

[**Open live dashboard**](https://huzaifarahman13.github.io/agentweather-islamabad/) · [**Project report**](reports/AgentWeather-Project-Report.pdf) · [**Testing & Evaluation**](reports/evaluation/README.md)

[![AgentWeather forecast preview. Open the live dashboard.](docs/dashboard-preview.png)](https://huzaifarahman13.github.io/agentweather-islamabad/)

## Evaluate locally

Run `python -m agentweather.demo` after installing the dependencies below. The demo uses labeled synthetic inputs and runs the same feature transformations, three model families, four LangGraph agents and dashboard exporter. Open `reports/generated/demo/index.html` and inspect the accompanying scores and forecast ledger. It requires no credentials.

The site checks for updates every two minutes while open. An elapsed forecast is labeled as archived. See the [operations guide](docs/INGESTION_RUNBOOK.md#troubleshooting) for restoring hosted writes.

## Dashboard

| View | Try it |
| --- | --- |
| [Forecast](https://huzaifarahman13.github.io/agentweather-islamabad/#forecast) | Select one of eight fields and drag the hour slider. Rain includes amount and probability. Wind includes speed and direction. |
| [Agent activity](https://huzaifarahman13.github.io/agentweather-islamabad/#activity) | Switch between the general public, sensitive groups and outdoor workers. Inspect the four agent decisions. |
| [Insights](https://huzaifarahman13.github.io/agentweather-islamabad/#insights) | Explore the training data, model scores and grouped Shapley explanations for each hour. |
| [Monitoring](https://huzaifarahman13.github.io/agentweather-islamabad/#monitor) | Compare input drift, live prediction errors and 24-hour lead errors. Review failed calls. |

## How it works

1. **Collect and align.** [Python adapters](src/agentweather/sources) fetch Open-Meteo weather and OpenWeather pollution data. The [feature pipeline](src/agentweather/ingestion) aligns UTC timestamps, flags short gaps and computes rolling features. Hopsworks stores raw and derived records in private Parquet feature groups. CAMS pollutant estimates cover unavailable OpenWeather hours.
2. **Train and select.** [Training](src/agentweather/modeling) compares SARIMAX, Ridge and a PyTorch LSTM with yesterday’s readings on the same later week. A candidate must beat both the baseline and the current model to enter production.
3. **Forecast and review.** [Four LangGraph agents](src/agentweather/agents) forecast 24 hours, screen hazards, write a bulletin and check drift. The ledger preserves decisions across runs. Groq can order verified bulletin facts. A template covers failed or unavailable calls.
4. **Publish.** The [exporter](src/agentweather/dashboard.py) checks that explanations reproduce the forecasts and sends public summaries to the [Pages repository](https://github.com/huzaifarahman13/agentweather-islamabad). GitHub Actions verifies the published snapshot anonymously.

[Architecture](docs/ARCHITECTURE.md) · [Data contract](docs/DATA_CONTRACT.md) · [Agent rules](docs/AGENTS.md) · [Operations](docs/INGESTION_RUNBOOK.md)

<details>
<summary><strong>Explore model performance and limitations</strong></summary>

On 30 December 2026, scheduled training selected SARIMAX v19 with a mean relative RMSE of **0.817**. [Review the validation and four days of production evidence](reports/evaluation/README.md).

On the week ending 26 December 2026, SARIMAX v13 improved average relative RMSE to **0.849** against 0.853 for v12 and 1.000 for persistence. Temperature MAE was 0.87 °C. Rainfall remains a weakness. [Read the production results and source changes](reports/evaluation/README.md).

On the validation week ending 17 December 2026 at 17:00 UTC, SARIMAX v10 scored **0.617** on mean relative RMSE against **1.000** for persistence. Lower is better. This development window included few rainy hours. Rainfall amount had an R² of 0.005. Air quality uses OpenWeather’s 1–5 scale. Alerts are experimental.

[Field scores](reports/v10_validation.csv) · [By lead](reports/v10_horizons.csv) · [Alert replay](reports/v10_alerts.csv) · [Full analysis](reports/PROJECT_REPORT.md)

</details>

<details>
<summary><strong>Run the tests locally with Python 3.12</strong></summary>

From the project root, create a virtual environment and install the CPU dependencies. The automated tests use local fixtures.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
.\.venv\Scripts\python.exe -m pip install -e ".[feature-store,training,agents,eda]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` for the remaining commands.

</details>

<details>
<summary><strong>Run ingestion, validation and a local dashboard</strong></summary>

Copy [.env.example](.env.example) to `.env` and supply the OpenWeather and Hopsworks settings. For the migrated production project, set `AGENTWEATHER_STORAGE=parquet`. The following commands read live providers and an existing populated project with a registered champion. Training writes to the local generated folder.

```powershell
.\.venv\Scripts\agentweather-ingest.exe --dry-run hourly
.\.venv\Scripts\agentweather-ingest.exe --dry-run backfill --start 2026-12-10 --end 2026-12-10
.\.venv\Scripts\agentweather-train.exe --rolling
.\.venv\Scripts\agentweather-agents.exe --dry-run
.\.venv\Scripts\python.exe -m agentweather.dashboard
```

Open `dashboard/index.html` after export. For a new Hopsworks project, follow the [ingestion guide](docs/INGESTION_RUNBOOK.md) and [training guide](docs/TRAINING.md) to populate the store first.

</details>

## Automation

[Tests](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/checks.yml) · [Hourly ingestion](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml) · [Daily and drift training](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/training.yml) · [Backup timer](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/hourly-backup.yml)

The hourly workflow checks freshness twice per hour. A backup timer covers delayed starts. Daily training is scheduled for 06:43 Pakistan time. GitHub can delay scheduled starts. The training history shows actual execution times. The dashboard displays the actual publication time so readers can identify delays.

**Syed Huzaifa Rahman** · 10Pearls Shine · Data Science Internship
