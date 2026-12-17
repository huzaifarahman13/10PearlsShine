# AgentWeather delivery checklist

Updated December 17, 2026. The submission deadline shown in the internship portal is January 11, 2027 at 11:59 PM.

## Data and storage

- [x] Set up the repository (now public), ignored local credentials and Actions secrets.
- [x] Collect hourly Islamabad weather, air quality and pollutants using Open-Meteo and OpenWeather.
- [x] Align UTC timestamps, flag missing data, fill short gaps with past values and engineer local time, change and rolling features.
- [x] Store raw records and derived features in Hopsworks and backfill four weeks with the same pipeline.
- [x] Automate [hourly ingestion](INGESTION_RUNBOOK.md) at minutes 07 and 37 and configure a GitHub environment timer to recover from missed starts.
- [x] Document the OpenWeather 1-5 AQI scale and the reason for avoiding redistribution of stored AQICN data. Verify that the public dashboard credits both live data sources.

## Analytics and models

- [x] Complete [EDA](../reports/EDA.md) on each field and record missing values and seasonal patterns.
- [x] Forecast +1 through +24 hours, exclude incomplete target windows, and evaluate against the same hour yesterday on a later week.
- [x] Train SARIMAX, Ridge and LSTM. Record RMSE, MAE and R² per field and horizon in the [benchmark](../reports/TRAINING_RESULTS.md).
- [x] Register candidates and require a strict improvement over baseline and incumbent on the same validation window.
- [x] Enable [daily training](TRAINING.md) at 06:43 PKT and verify a hosted run. The [first run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49124625069) promoted SARIMAX v2. Drift-triggered training then promoted v3.
- [x] Add grouped Shapley explanations and verify reconstruction for all 192 values in the v3 snapshot.

## Agents and monitoring

- [x] Connect [four LangGraph nodes](AGENTS.md) with saved state across runs.
- [x] Write 192 numeric forecasts per origin and record each agent decision in the Hopsworks Forecast Ledger.
- [x] Evaluate six hazard categories, produce guidance for three audiences and publish an Islamabad bulletin daily and on a new alert.
- [x] Use deterministic text, test optional writer logging and simulate failed calls without spending on a hosted API.
- [x] Check changes in live inputs and matured forecast errors, log team warnings in Actions and Hopsworks, and verify [automatic drift-triggered training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49125446605).
- [x] Replay +24h decisions and document [alert quality and gaps](../reports/AGENT_RESULTS.md).
- [x] Verify that the live error monitor shows insufficient data when it has fewer than 24 matched hours per field. Record the sample limit in the report.

## Dashboard and submission

- [x] Build the dashboard with all forecasts, bulletin, alerts and agent activity, EDA, explanations, both types of drift and call failures.
- [x] Deploy on a free host. Test public access without signing in, validate units, source credits and timestamp labels, and link the dashboard in the README.
- [x] Finish the project report in [PDF](../reports/AgentWeather-Project-Report.pdf) and [Markdown](../reports/PROJECT_REPORT.md), covering data, imputation, modeling, issues and fixes, alert quality, drift and LLM behavior.
- [x] Rebuild the forecast snapshot from a fresh clone and isolated Python environment. Check public exports and tracked files for credential values.
- [x] Review Hopsworks Free and GitHub included usage. Recheck tracked history, completed Actions logs and the public export for configured API keys and common credential formats.
- [x] Confirm an [unattended hourly run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49216944472) succeeded. The [manual training run after the freshness fix](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49338363024) also passed.
- [x] Confirm the first successful scheduled training run after the freshness fix. [Scheduled training run #4](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49645031784) refreshed features, compared models and promoted SARIMAX as champion v5 on December 16 PKT.
- [x] Add the public dashboard export and publish steps to the hourly workflow.
- [x] Configure `DASHBOARD_PUBLISH_TOKEN` and confirm the 14 Dec 21:00 PKT origin reached the public site through [hourly run #7](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49345725962) and [Pages commit `01d5971`](https://github.com/huzaifarahman13/agentweather-islamabad/commit/01d5971).
- [x] Verify that all four public dashboard views work on GitHub Pages and document how the deployment meets the dashboard requirement.
- [x] Verify [submission audit recovery](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49775139486). It published SARIMAX v5 for the December 16, 14:00 PKT origin. All four dashboard views worked without login.
- [x] Recheck the public forecast on December 16 before release. SARIMAX v5 was serving the 14:00 PKT origin, about two hours old at the time of the check.
- [x] Make the [repository public](https://github.com/huzaifarahman13/10PearlsShine) and verify that evaluators can open the repository, report and dashboard without signing in.
- [x] Recover missing observations and verify all eight fields across the latest 96 hours. Confirm that [temperature drift triggered retraining](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49789875598).
- [x] Verify [SARIMAX v7 promotion](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49791244735), run 21 automated tests, and publish the [updated model and alert evaluation](../reports/PROJECT_REPORT.md#recovery-and-temperature-validation-on-16-december).
- [x] Verify that [the next hourly run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49791475165) published v7 and matched the anonymous Pages response. Both post-repair workflows were manually dispatched. Continued scheduled delivery needs observation.
- [x] Verify the [GitHub backup trigger](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50072287964) dispatched [ingestion, publication and drift training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50072311349). The run repaired six hours and verified the public forecast. The [repeat check](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50074073880) skipped duplicate processing.
- [x] Pass all 22 local tests, including the UTC hour rollover regression.
- [x] Confirm the [timer restarted automatically](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50077957680) and [published the next hour](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50083712173). The public forecast advanced from 18:00 to 19:00 PKT on December 17 with all 192 values.
- [x] Run 30 automated checks, including late-target exclusion, repeated forecasts, editor validation, extreme rainfall and causal UV profiles.
- [x] Evaluate [future-only issuance](../reports/issuance_replay.csv) at 144 rolling origins and verify live error scoring on 32 distinct target hours per field.
- [x] Verify a [live Groq call](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50130051495), Hopsworks call logging, the public bulletin and the fallback tests.
- [x] Verify [v10 registration](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50125205619) and compare [alert replay results](../reports/v10_alerts.csv) with the same v9 holdout.
- [ ] Submit only the [GitHub repository URL](https://github.com/huzaifarahman13/10PearlsShine).

## Follow-up monitoring

The mixed-lead monitor is active. Review the separate +24-hour check once 24 genuine pairs mature in its 72-hour window. Expand alert evaluation when live data include hazards absent from the winter pilot. See the [monitoring and release guide](INGESTION_RUNBOOK.md#monitoring-and-release).
