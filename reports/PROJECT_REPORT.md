# AgentWeather
**Islamabad weather and air quality forecasting**<br />
10Pearls Shine Data Science Internship | Syed Huzaifa Rahman | December 2026

[Public dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) · [Source repository](https://github.com/huzaifarahman13/10PearlsShine) · [Project checklist](../docs/CHECKLIST.md)

## 1. Forecasting system

AgentWeather forecasts the next 24 hourly values for Islamabad. The six categories are air quality, temperature, rain, humidity, UV index and wind. Rain includes amount and probability. Wind includes speed and direction. Each forecast origin produces 192 numeric predictions across eight fields.

GitHub Actions checks hourly collection at minutes 07 and 37 and daily training at 06:43 PKT. On 17 December, three successful scheduled runs started several hours apart. A separate GitHub environment timer now requests an additional freshness check approximately every 27 minutes. Each run uses its original ingestion cutoff through publication, even across an hour boundary. GitHub can still delay starts. Hopsworks stores raw provider readings and derived features, and its Model Registry holds candidates and the selected model. After ingestion writes finish, one LangGraph runs Forecast, Alert, Weather Report and Drift. The forecast ledger stores their results and state in Hopsworks. The hourly workflow then exports the latest completed forecast and publishes the static dashboard to GitHub Pages.

## 2. Data sources, alignment and imputation

| Input | Source and role |
| --- | --- |
| Weather | Open-Meteo Forecast API for recent weather and the Historical Forecast API for backfill. Data include temperature, rain, humidity, UV and wind. |
| Air quality | OpenWeather Air Pollution API for pollutant concentrations and the provider’s 1–5 air quality index. |

Both sources are sampled for Islamabad (33.72148° N, 73.04329° E). Records are normalized to UTC and aligned by location and hour. Raw source records are retained separately. The combined hourly grid preserves missing hours. Local time in Asia/Karachi supplies calendar and cyclic features. Trailing means and standard deviations use 3, 6 and 24 hours of past data, alongside one-hour changes.

Temperature, humidity, UV and wind speed can carry forward for up to two hours, with flags showing where this happened. AQI, pollutants, precipitation, rain probability and wind direction preserve their gaps. Unfilled inputs use medians fitted on training data in Ridge and LSTM. SARIMAX uses its state-space treatment of missing observations. Validation uses raw provider values with no imputation.

The same feature logic backfilled 672 hours from 15 November to 12 December 2026. Open-Meteo values include weather model estimates, and its rain probability is a provider estimate. OpenWeather’s AQI uses its own scale. AQICN was evaluated as a source and is omitted from storage and publication because its API terms limit redistribution of cached or archived data.

[Data contract](../docs/DATA_CONTRACT.md) · [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-forecast-api) · [OpenWeather air pollution](https://openweathermap.org/api/air-pollution) · [AQICN terms](https://aqicn.org/api/)

## 3. Exploratory analysis and model evaluation

The [EDA](EDA.md) found 96 missing AQI hours and 24 hours with measurable precipitation out of 672. Temperature and UV showed a strong daily pattern. This motivated the persistence baseline and a statistical model with a daily cycle. Low rainfall frequency and winter-only coverage limit conclusions for rare events and other seasons.

### Validation design

Each origin uses input data available at issue time and targets hours +1 through +24. The +24 target implements the required 24-hour shift. The newest 24 origins lack complete targets and are used for inference. The baseline predicts the same hour on the previous day for each target. The pilot used 21 days for fitting and a later seven-day validation window with 145 rolling origins. Models are compared on the same available targets. Wind direction uses shortest-angle errors.

| Model | Why it was included | Pilot relative RMSE |
| --- | --- | ---: |
| Previous day | Simple baseline for a repeating daily pattern. | 1.000 |
| SARIMAX | Models daily cycles with an autoregressive residual. | **0.785** |
| Ridge | Regularized linear model for each metric and horizon. | 1.232 |
| LSTM | Recurrent model for 24-hour input sequences. | 1.089 |

Relative RMSE averages each eligible field’s RMSE divided by the baseline RMSE. Lower is better. RMSE, MAE and R² are also recorded by field and by lead. SARIMAX reduced the pilot aggregate by 21.5%. Its temperature RMSE was 2.76 °C compared with 1.99 °C for persistence. Its AQI RMSE improved from 1.13 to 0.89, with negative R² on that field.

### Registry and explanations

Daily and drift-triggered jobs use a rolling 28-day window. They rescore the incumbent and promote a candidate only when it improves on both the incumbent and persistence. [Scheduled run #4](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49645031784) refreshed features and promoted **SARIMAX as champion v5** on 16 December PKT. The candidate scored 0.755739 versus 0.764561 for the incumbent on that window.

The dashboard uses grouped Shapley values to show what contributed to an issued forecast. For SARIMAX, the two groups are the daily cycle and recent readings. The exporter checks that the explanation inputs reconstruct the issued prediction. The contributions describe model behavior and carry no causal interpretation.

[Model setup and evaluation](../docs/TRAINING.md) · [Per-field scores](training/scores_by_metric.csv) · [Per-horizon scores](training/scores_by_horizon.csv) · [Dashboard explanations](https://huzaifarahman13.github.io/agentweather-islamabad/#insights)

## 4. Agent performance and monitoring

| Agent | Job and output |
| --- | --- |
| Forecast | Loads the selected model and inputs, then writes 24 forecast hours, target times and model identifiers to Hopsworks. |
| Alert | Applies fixed rules to all six categories and writes advice for the public, sensitive groups and outdoor workers. |
| Weather Report | Writes an Islamabad briefing once a day and when a new alert appears. |
| Drift | Checks changes in inputs and forecast error, writes warnings to the ledger and Actions, and can request extra training. |

### Alert quality

The [24-hour-lead replay](AGENT_RESULTS.md) used 145 target hours from 7 to 13 December. It compared the v2 forecast flags against the same rules applied to raw provider data on the model-selection window.

| Rule | Hits | Misses | False alarms | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Poor air | 81 | 29 | 25 | 76.4% | 73.6% |
| Elevated UV | 10 | 6 | 2 | 83.3% | 62.5% |

The validation week had no positive examples for heat, freezing, heavy rain, combined heat and humidity, or strong wind. The replay therefore gives no accuracy estimate for those rules. The dashboard labels the alerts as experimental and links to official advisories.

### Drift and language model failures

For data drift, the agent compares recent inputs from a 72-hour window to the training distribution. Its KS distance threshold is 0.40, with at least 48 available values required in each sample. Live drift flags for AQI, temperature and humidity triggered [extra training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49125446605). A 24-hour cooldown prevents repeat requests.

For model drift, the agent compares recent +24-hour forecast RMSE with 1.5 times the issuing models’ validation reference. Each metric needs at least 24 matched forecast and observation hours. Insufficient coverage is displayed explicitly. Offline tests exercise excess error detection and model changes.

The deployed agents use deterministic alert and report templates. They made **zero hosted LLM calls** during the audit, so a production failure rate is unavailable. The optional report writer was tested with a simulated timeout. The wrapper logged the prompt, response field, latency and status, recorded the failure, and returned the template bulletin. Forecast, alert, drift and failure records are retained in Hopsworks.

[Agent design, thresholds and ledger](../docs/AGENTS.md) · [Public monitoring panel](https://huzaifarahman13.github.io/agentweather-islamabad/#monitor)

### Recovery and temperature validation on 16 December

A gap audit found 30 available input hours out of the most recent 72. The hourly pipeline now checks 96 completed hours and fills absent timestamps in each group. Recovery inserted 43 rows per group, including one new hour. Readback confirmed 672 feature timestamps over four weeks and all eight provider fields for the latest 96 hours. All eight data drift checks resumed. Temperature exceeded the distribution threshold. Four genuine +24h pairs per field were available at this check, below the required 24. Historical observations can repair feature gaps but cannot replace forecasts that were never issued.

The revised temperature estimator averages yesterday's same-hour reading with the fitted daily curve adjusted for the recent mean anomaly. The table compares forecasts on the same repaired validation window ending 16 December at 10:00 UTC. Each field had 3,480 overlapping pairs. This is a development comparison after investigating the earlier model's weakness. Independent future performance remains to be measured.

| Model | Temperature RMSE (°C) | MAE (°C) | R² | Average relative RMSE, all fields |
| --- | ---: | ---: | ---: | ---: |
| Yesterday | 1.855 | 1.255 | 0.353 | 1.000 |
| SARIMAX v5 | 2.379 | 1.894 | -0.064 | 0.782 |
| Revised SARIMAX candidate | 1.619 | 1.071 | 0.507 | 0.729 |

The original model and revised candidate both passed grouped attribution reconstruction across all 192 outputs. The [live drift request](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49789875598) promoted v6. A subsequent Hopsworks query timed out. After adding bounded read retries, the [next training run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49791244735) promoted **SARIMAX v7** with a ratio of 0.7288 against 0.7808 for v6, 0.8993 for Ridge, 0.9196 for LSTM and 1.0000 for persistence. See [v7 field scores](v7_validation.csv) and [scores by lead](v7_horizons.csv). Rainfall amount remained difficult with an R² of -0.019.

The [v7 alert replay](v7_alerts.csv) covered 145 distinct +24h targets. Air quality produced 117 hits, 6 misses and 18 false alarms (86.7% precision and 95.1% recall). UV produced 10 hits, 4 misses and 2 false alarms (83.3% precision and 71.4% recall). No other hazards occurred or were predicted. These validation periods differ from the pilot, so changes in alert scores do not establish an improvement in live performance.

The [follow-up hourly workflow](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49791475165) published v7 for the 16 December 16:00 PKT origin. It confirmed that an anonymous GitHub Pages request returned the exported snapshot. Temperature drift remained above threshold and the cooldown prevented duplicate training. These two manually dispatched hourly runs verify recovery, not consecutive scheduled starts. All 21 local tests passed.

## 5. Deployment, issues and verification

The GitHub Pages site is available without signing in. The **Forecast** view shows the hourly charts and bulletin. **Agent activity** shows alerts and decisions, **Insights** shows EDA and explanations, and **Monitoring** shows input drift, forecast error drift and failed calls. All four views were checked in a browser without signing in. The public export contains the summary data and static assets. Hopsworks credentials, raw observations and private call text stay outside the export.

| Operational issue | Response |
| --- | --- |
| Long air-pollution history requests failed. | Query the provider in seven-day batches and preserve actual gaps. |
| Hudi timestamp comparisons broke repeated writes. | Order upserts using numeric ingestion milliseconds and retain the source timestamps. |
| Daily training encountered stale features. | Refresh recent completed hours before training. Scheduled training passed after the fix. |
| Candidate comparisons shifted as the window rolled. | Score the incumbent and new candidates on the same validation window. |
| GitHub missed some hourly starts. | The site displays the saved forecast timestamp and flags older snapshots. The runbook covers recovery and freshness checks. |
| An intermittent Hudi column-index error stopped ledger publication. | The hourly job waits for a complete ledger write before publishing. Logs record the failed step for review and recovery. |

### Hourly recovery on December 17

The [backup-triggered run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50072311349) recovered six missing hours per group and retried one failed ledger write. The public forecast advanced from 12:00 to 18:00 PKT. All four agents succeeded. The temperature distribution distance of 0.675 exceeded 0.400, triggering training. SARIMAX v8 retained its place with an average relative RMSE of 0.668 on this rolling window. The drift monitor had 10 of 24 required matched +24h pairs per field. A repeat request skipped duplicate ingestion. All 22 local tests passed.

After the initial timer launch, a [repeat check](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50077984314) skipped duplicate work. The [next unattended run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50083712173) advanced the forecast to 19:00 PKT and published all 192 values. At 20:18 PKT, data drift checks had 72 readings per field and model drift still had 10 of 24 required pairs.

### Earlier submission audit

- **Forecasting pipeline.** [Scheduled hourly run #10](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49594423451) published a forecast unattended. [Scheduled training run #4](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49645031784) validated and registered the new champion. All 13 automated checks passed in the submission audit.
- **Dashboard recovery.** [Scheduled run #11](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49749599795) reached the ledger but failed to write it. The first retry failed writing raw weather. The [second retry](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49775139486) passed end to end. The public site then served **SARIMAX v5, 16 December 14:00 PKT origin**.
- **Live evaluation.** The verified snapshot had one matched forecast and observation hour per metric. This was below the 24-hour minimum for scoring live model drift. The dashboard displays that sample limit.
- **Free services.** The setup uses Hopsworks Free, public GitHub Pages, included GitHub Actions usage and no paid LLM. Account quotas still apply. The December account review showed Hopsworks Free active and GitHub metered usage covered by its included allowance.

To reproduce or operate the system, use the [README](../README.md) for installation, the [ingestion runbook](../docs/INGESTION_RUNBOOK.md) for scheduling and recovery, and the [delivery checklist](../docs/CHECKLIST.md) for submission. This report documents a student forecast. Official warnings should be obtained from the relevant authorities.
