# AgentWeather
**Islamabad weather and air quality forecasting**<br />
10Pearls Shine Data Science Internship | Syed Huzaifa Rahman | December 2026

[Public dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) · [Source repository](https://github.com/huzaifarahman13/10PearlsShine) · [Testing & Evaluation](evaluation/README.md)

## 1. Forecasting system

AgentWeather forecasts the next 24 hourly values for Islamabad. The six categories are air quality, temperature, rain, humidity, UV index and wind. Rain includes amount and probability. Wind includes speed and direction. Each forecast origin produces 192 numeric predictions across eight fields.

GitHub Actions checks hourly collection at minutes 07 and 37 and daily training at 06:43 PKT. On 17 December, three successful scheduled runs started several hours apart. A separate GitHub environment timer now requests an additional freshness check approximately every 27 minutes. Each run uses its original ingestion cutoff through publication, even across an hour boundary. GitHub can still delay starts. Hopsworks stores raw provider readings and derived features, and its Model Registry holds candidates and the selected model. After ingestion writes finish, one LangGraph runs Forecast, Alert, Weather Report and Drift. The forecast ledger stores their results and state in Hopsworks. The hourly workflow then exports the latest completed forecast and publishes the static dashboard to GitHub Pages.

### Release findings

| Question | Result on 17 December 2026 |
| --- | --- |
| How did the model compare? | The registered v10 model reduced average relative RMSE by 38.3% versus repeating yesterday on the development window. |
| Which alerts worked best? | Air quality achieved 92.3% precision and recall. UV recall reached 76.9% with seven false alarms. Other hazards lacked positive examples. |
| What was verified live? | All four agents completed. Each of eight fields had 33 matched hours across direct leads. The separate 24-hour lead test was still accumulating pairs. |
| What needs more data? | Dry weather limited rainfall evaluation. The model should be tested again during sustained rain and summer heat. |

### Reading the dashboard

Use the forecast slider to compare hours in Pakistan time. Agent activity shows the latest decisions and audience guidance. Insights separates the registered model from the pilot benchmark. Monitoring lets readers switch between input drift, live forecast errors and the +24-hour check. Alerts are experimental and link to official advisories.

## 2. Data sources, alignment and imputation

| Input | Source and role |
| --- | --- |
| Weather | Open-Meteo Forecast API for recent weather and the Historical Forecast API for backfill. Data include temperature, rain, humidity, UV and wind. |
| Air quality | OpenWeather Air Pollution API for pollutant concentrations and the provider’s 1–5 air quality index. |

Both sources are sampled for Islamabad (33.72148° N, 73.04329° E). Records are normalized to UTC and aligned by location and hour. Raw source records are retained separately. The combined hourly grid preserves missing hours. Local time in Asia/Karachi supplies calendar and cyclic features. Trailing means and standard deviations use 3, 6 and 24 hours of past data, alongside one-hour changes.

Temperature, humidity, UV and wind speed can carry forward for up to two hours, with flags showing where this happened. AQI, pollutants, precipitation, rain probability and wind direction preserve their gaps. Unfilled inputs use medians fitted on training data in Ridge and LSTM. SARIMAX uses its state-space treatment of missing observations. Validation uses raw provider values with no imputation.

The same feature logic backfilled 672 hours from 15 November to 12 December 2026. Open-Meteo values include weather model estimates, and its rain probability is a provider estimate. OpenWeather’s AQI uses its own scale. AQICN was evaluated as a source and is omitted from storage and publication because its API terms limit redistribution of cached or archived data.

[Data contract](../docs/DATA_CONTRACT.md) · [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-forecast-api) · [OpenWeather air pollution](https://openweathermap.org/api/air-pollution) · [AQICN terms](https://aqicn.org/api/)

### Forecast timing

The last completed input hour and the first displayed hour are separate timestamps. An earlier audit found 152 of 3,456 field values had reached their target by logging time. The new window starts at the next whole hour after a five-minute publication buffer. For a typical run at 23:22 PKT with data through 22:00, the dashboard shows midnight through 23:00 the following day.

Direct predictions keep their original targets. To cover the end of the public window, the agent advances a temporary history with its own one-hour estimate, rebuilds the calendar and rolling features, and predicts the extra hour. Those projected inputs never enter raw storage, training labels or observed drift data. If publication falls behind, the dashboard labels the snapshot as older.

| Example in Pakistan time | Role |
| --- | --- |
| 17 Dec, 22:00 | Last completed provider hour and model origin |
| 17 Dec, 23:22 | Forecast issued and recorded in the ledger |
| 18 Dec, 00:00–22:00 | 23 future direct estimates at leads 2–24 |
| 18 Dec, 23:00 | Final estimate using the projected input hour |

## 3. Model selection and validation

The [EDA](EDA.md) found 96 missing AQI hours and 24 hours with measurable precipitation out of 672. Temperature and UV showed a strong daily pattern. This motivated the persistence baseline and a statistical model with a daily cycle. Low rainfall frequency and winter-only coverage limit conclusions for rare events and other seasons.

### Validation design

Each origin uses input data available at issue time and targets hours +1 through +24. The +24 target implements the required 24-hour shift. The newest 24 origins lack complete targets and are used for inference. The baseline predicts the same hour on the previous day for each target. The pilot used 21 days for fitting and a later seven-day validation window with 145 rolling origins. Models are compared on the same available targets. Wind direction uses shortest-angle errors.

The benchmark compares previous-day persistence, statsmodels SARIMAX, scikit-learn Ridge and a PyTorch LSTM. Ridge fits separate regularized regressions for each lead. The LSTM learns from sequences of 24 input hours. SARIMAX captures the daily cycle and persistence of recent deviations. Its temperature correction blends yesterday’s same hour with the daily curve adjusted for the last day’s average anomaly.

### Registered model

The [training job](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50125205619) compared candidates on a validation week ending 17 December 2026 at 17:00 UTC. Each field has 145 rolling origins × 24 leads, or 3,480 overlapping pairs. Mean relative RMSE weights fields equally after dividing each error by its previous-day baseline. Lower is better. The registry promotes a candidate only if it beats both the baseline and the incumbent on the same window.

| Model | Previous day | Ridge | LSTM | SARIMAX v9 | SARIMAX v10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Relative RMSE | 1.000 | 1.030 | 0.960 | 0.647 | **0.617** |

| Field | RMSE | MAE | R² |
| --- | ---: | ---: | ---: |
| Air quality (1–5) | 0.600 | 0.460 | 0.208 |
| Temperature (°C) | 1.235 | 0.892 | 0.759 |
| Precipitation (mm) | 0.067 | 0.021 | 0.005 |
| Rain probability (pp) | 18.001 | 9.986 | 0.126 |
| Humidity (pp) | 10.089 | 8.081 | 0.474 |
| UV index | 0.226 | 0.064 | 0.963 |
| Wind speed (km/h) | 2.714 | 2.201 | 0.188 |
| Wind direction (°) | 41.663 | 26.633 | 0.067 |

Errors for percentages are in percentage points (pp). Wind uses shortest-angle differences. These are development results. We investigated errors on this rolling window, so future observations are needed to estimate generalization. Overlapping forecast hours are correlated.

[Registered scores](v10_validation.csv) · [Scores by lead](v10_horizons.csv) · [Pilot benchmark](TRAINING_RESULTS.md) · [Registry rules](../docs/TRAINING.md)

## 4. Forecast quality and alert performance

### Rainfall, UV and wind

A daily storm cycle fitted poorly to rare rain. The [rain revision](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50123930669) lets the latest probability decay toward its training average on a four-hour timescale. It estimates depth using the lower quartile of wet-hour amounts, with a short-lived correction above the upper quartile. This conservative estimate can miss sudden heavy showers. Rain probability is the provider’s estimate. The small positive rainfall R² indicates little explanatory power in this dry sample.

The [v9 replay](archive/v9_alerts.csv) missed all 13 UV events. The revised model uses the median UV at the same hour over the previous five days with at least three readings. It blends the circular wind vector for those hours with the statistical forecast. Missing history falls back to the original model. UV RMSE fell from 0.320 to 0.226 and wind direction RMSE from 44.14° to 41.66°.

### Alerts at a 24-hour lead

The [v10 replay](v10_alerts.csv) compares 145 distinct predicted hours with identical rules applied to raw provider values. Fixed screening rules cover all six categories, including both heat and cold. Each alert has separate guidance for the public, sensitive groups and outdoor workers.

| Rule | Hits | Misses | False alarms | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Poor air | 120 | 10 | 10 | 92.3% | 92.3% |
| Elevated UV | 10 | 3 | 7 | 58.8% | 76.9% |

The validation week had no positive examples for heat, freezing, heavy rain, combined heat and humidity, or strong wind. The replay therefore gives no accuracy estimate for those rules. The dashboard labels the alerts as experimental and links to official advisories.

### Public forecast replay and explanations

A [separate timing replay](issuance_replay.csv) evaluated 144 rolling origins with one projected input hour. The 24 displayed slots corresponded to leads 2–25 from the last observation. Temperature RMSE was 1.24 °C over the window and 1.32 °C at the extended lead. This replay measures the publication adjustment separately from direct validation.

The dashboard uses grouped Shapley values to show what contributed to an issued forecast. For SARIMAX, the two groups are the daily cycle and recent readings. The exporter checks that the explanation inputs reconstruct the issued prediction. The contributions describe model behavior and carry no causal interpretation.

## 5. Agent decisions and live monitoring

| Agent | Job and output |
| --- | --- |
| Forecast | Loads the selected model and inputs, then writes 24 forecast hours, target times and model identifiers to Hopsworks. |
| Alert | Applies fixed rules to all six categories and writes advice for the public, sensitive groups and outdoor workers. |
| Weather Report | Writes an Islamabad briefing once a day and when a new alert appears. |
| Drift | Checks changes in inputs and forecast error, writes warnings to the ledger and Actions, and can request extra training. |

The agents run in a single LangGraph. The Forecast Ledger persists prior alerts, reports, model versions and retraining decisions. A bulletin also refreshes on clearance, a model change or after 12 hours. Earlier forecasts remain available for audit.

### Live drift evidence

For data drift, the agent compares recent inputs from a 72-hour window to the training distribution. Its KS distance threshold is 0.40, with at least 48 available values required in each sample. Live drift flags for AQI, temperature and humidity triggered [extra training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49125446605). A 24-hour cooldown prevents repeat requests.

The [17 December hourly run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50124629909) recorded 33 unique matched target hours for each field. For each target, the monitor uses the latest eligible prediction logged strictly before the observation hour. It pairs the error with the validation RMSE for that exact model version and direct lead. The threshold is 1.5 times the root mean square of the matched references. At least 24 distinct hours in the last 72 are required. Recursive tail estimates are excluded.

All eight mixed-lead checks were within range. Temperature RMSE was 1.803 °C against a 2.768 °C threshold. Input temperature shifted (KS 0.653), so input drift and error drift gave different signals. The 18 December public check had 35 mixed-lead pairs per field, all within range. The additional +24-hour-only check had 10 of 24 pairs per field. Archived observations cannot supply forecasts never issued. The monitor keeps collecting genuine pairs automatically.

### Language model calls and failures

The optional Groq editor ranks five verified factual sentences. It cannot alter figures, alert rules or the disclaimer. The ledger stores the prompt, response, latency and status for every call. Errors and invalid orderings also create failure entries. The template runs directly without a key and takes over if the editor fails.

The [live editor verification](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50130051495) made one successful Groq call in 341 ms. Hopsworks recorded the prompt, response, latency and success status. The public dashboard displayed the edited bulletin. One successful call is too small a sample to estimate a production failure rate. Automated tests verified valid ordering, malformed text rejection, timeout recovery and authenticated request construction. The public export omits prompts, raw replies and secrets.

[Agent rules and logging](../docs/AGENTS.md) · [Public monitoring](https://huzaifarahman13.github.io/agentweather-islamabad/#monitor)

## 6. Deployment and recovery

The GitHub Pages site is available without signing in. The **Forecast** view shows the hourly charts and bulletin. **Agent activity** shows alerts and decisions, **Insights** shows EDA and explanations, and **Monitoring** shows input drift, forecast error drift and failed calls. All four views were checked in a browser without signing in. The public export contains the summary data and static assets. Hopsworks credentials, raw observations and private call text stay outside the export.

| Operational issue | Response |
| --- | --- |
| Long air-pollution history requests failed. | Use short requests and recover missing pollutant hours as detailed in section 7. |
| Hudi timestamp comparisons broke repeated writes. | Order upserts using numeric ingestion milliseconds and retain the source timestamps. |
| Daily training encountered stale features. | Refresh recent completed hours before training. Scheduled training passed after the fix. |
| Candidate comparisons shifted as the window rolled. | Score the incumbent and new candidates on the same validation window. |
| GitHub missed some hourly starts. | The site displays the saved forecast timestamp and flags older snapshots. The runbook covers recovery and freshness checks. |
| An intermittent Hudi column-index error stopped ledger publication. | The hourly job waits for a complete ledger write before publishing. Logs record the failed step for review and recovery. |

### Operational evidence

The [scheduled training recovery](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49645031784) verified that training refreshes inputs first. A later audit found 30 of 72 expected hours. Scanning the most recent 96 completed hours restored missing raw records and features. Bounded read retries allowed [training to recover](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49791244735) after a temporary query timeout.

The [GitHub backup timer](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50072311349) restored six hours per group after a scheduling gap. The [next unattended publication](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50083712173) advanced the dashboard by one hour. Duplicate checks skip completed work. Free hosting and scheduled starts remain subject to provider quotas and delays.

The release passed 30 automated tests, including the once-per-hour check for manual editor verification. Anonymous Chrome sessions at 390 and 1,366 pixels verified all four dashboard views, the forecast controls, eight live error rows and deployed validation results. The 23:22 PKT ledger issue on 17 December showed 192 values with matching explanations starting at midnight, 18 December.

[Runbook](../docs/INGESTION_RUNBOOK.md) · [Hourly workflow](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml) · [Daily and drift training](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/training.yml)

## 7. Production recovery and model update · 26 December 2026

The public site stopped advancing on 22 December. The backup timer continued dispatching runs while Hopsworks rejected Spark jobs with a frozen quota. OpenWeather history requests then timed out on part of the backlog. A successful timer dispatch alone did not establish freshness.

The recovery copied the original tables into Hopsworks external feature groups. The hourly workflow now writes private Parquet files through HopsFS and verifies a staged copy before switching versions. The original Hudi tables are preserved. The backup checks the age of the public response after its wait. Open dashboard tabs check for new data every two minutes.

### Input recovery

The repair restored 106 missing hours. OpenWeather supplied 60 air hours. For 46 missing hours the pipeline used [CAMS via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) and took the highest of six [OpenWeather pollutant bands](https://openweathermap.org/api/air-pollution). A fresh read confirmed 672 unique hours with all eight outputs populated. The validation set includes modeled estimates. Air-quality scores reflect a mixture of sources.

### Release evidence

The first recovery run issued 192 distinct future values. Its four agent decisions, two alerts, successful 350 ms Groq call and rain-probability drift event were present in the ledger. A drift score of 0.423 exceeded 0.400 and requested training. The storage credential could not delete an existing backup. Unique archive names resolved that failure without broader permissions. The [daily workflow](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/51950336567) was then run manually and [publication of v13](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/51950752947) passed anonymous verification.

### Model and hazard performance

On the week ending 26 December at 11:00 UTC, v13 SARIMAX scored **0.849** on mean relative RMSE. The incumbent scored 0.853, persistence 1.000, LSTM 1.121 and Ridge 1.170. Temperature MAE was 0.87 °C. Rainfall amount and probability had R² of -0.022 and -0.010 respectively. The overall improvement does not establish reliable rainfall prediction.

Across 145 distinct +24-hour targets, air-quality alerts had 107 hits, 3 misses and 33 false alarms. UV alerts had 9 hits, 1 miss and 3 false alarms. No positive heat, cold, hazardous rain, humidity or wind cases occurred. The separate replay evaluated 144 overlapping 24-hour windows with the usual publication delay.

[Field validation](evaluation/v13_validation.csv) · [Alert replay](evaluation/v13_alerts.csv) · [Future-hour replay](evaluation/v13_issuance.csv)
