# AgentWeather acceptance checklist

[Overview](../README.md) · [Test evidence](../reports/verification/README.md) · [Report](../reports/PROJECT_REPORT.md)

## Data and training

- [x] Fetch Islamabad weather and pollutants. Align sources to an hourly UTC grid and store raw and derived records in Hopsworks. [Data contract](DATA_CONTRACT.md)
- [x] Apply documented gap handling, local calendar fields, rolling statistics and changes. Use the same logic for historical data. [Pipeline](../src/agentweather/ingestion)
- [x] Explore every output field before modelling. [EDA](../reports/EDA.md)
- [x] Create leads 1–24, reserve the newest 24 incomplete origins for forecasting and split chronologically. [Training design](TRAINING.md)
- [x] Compare SARIMAX, Ridge and LSTM with 24-hour persistence using RMSE, MAE and R². [Fresh comparison](../reports/verification/scores_by_metric.csv)
- [x] Register models and require validation improvement. [Promotion run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50125205619)

## Automation and agents

- [x] Schedule ingestion and forecasting hourly, with retries and a backup check. [Hourly run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50145929121)
- [x] Run training [daily](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50003590439) and [on drift](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49789875598).
- [x] Persist decisions and forecasts across four LangGraph nodes. [Agent guide](AGENTS.md)
- [x] Screen six categories and provide advice to three audiences. Refresh the bulletin daily and when alerts change. [Alert evaluation](../reports/v10_alerts.csv)
- [x] Verify Groq editing, prompt and response logging, latency, status and fallback behavior. [Live run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50130051495) · [Failure tests](../tests/test_agents.py)
- [x] Compare live inputs with training and recent errors with validation. Log drift, warn the team through Actions and trigger eligible retraining. [Monitoring](https://huzaifarahman13.github.io/agentweather-islamabad/#monitor)

## Delivery

- [x] Publish a public [dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) with 24 forecast slots, report, alerts, EDA, explanations, drift and failed calls.
- [x] Provide the project report in [PDF](../reports/AgentWeather-Project-Report.pdf) and [Markdown](../reports/PROJECT_REPORT.md).
- [ ] Submit the [single repository URL](https://github.com/huzaifarahman13/10PearlsShine) in the internship portal.

## Limits of the evidence

The mixed-lead check reached 35 observed hours per field. The separate +24-hour monitor had 10 of its required 24 pairs at the audit. Rainfall and rare hazards need more observations. GitHub can delay scheduled starts. Open-Meteo supplies weather alongside OpenWeather pollution data. The interactive site uses GitHub Pages. See the [report](../reports/PROJECT_REPORT.md) for source choices and validation limits.
