# AgentWeather · Islamabad

**10Pearls Shine data science internship**

[Public dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) · [Implementation checklist](../docs/CHECKLIST.md) · Evaluation through 13 December 2026

## Objective and findings

AgentWeather forecasts air quality, temperature, precipitation, humidity, UV and wind for Islamabad. Each forecast covers the next 24 hourly timestamps from the last completed input hour. Precipitation includes amount and probability, and wind includes speed and direction. The resulting 192 predictions feed three audience advisories, a weather bulletin and a drift monitor.

SARIMAX had the lowest average error relative to yesterday across the pilot's eight fields. Its relative RMSE of 0.785 represents a 21.5% improvement on that measure. Yesterday's temperature alone outperformed SARIMAX for that field. The validation week contained few rain events. This short winter study gives limited evidence about other seasons and rare hazards.

## Data and features

The hourly collector samples Islamabad at 33.72148° N, 73.04329° E. [Open-Meteo](https://open-meteo.com/en/docs) supplies recent weather and its [Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api) supplies the backfill. Past weather values are modeled estimates. Rain probability is a provider estimate, so matching that value does not demonstrate calibration against rain events. [OpenWeather](https://openweathermap.org/api/air-pollution) supplies pollutant concentrations and its own 1–5 air quality scale. The [AQICN API terms](https://aqicn.org/api/) restrict redistribution of cached or archived data. The project uses OpenWeather for stored AQI pending mentor confirmation. This student demonstration assumes [non-commercial use](https://open-meteo.com/en/terms).

Provider timestamps are normalized to UTC and joined by location and hour. A complete hourly grid preserves outages. Temperature, humidity, UV and wind speed carry forward for at most two hours. Flags retain the original gaps. Precipitation, rain probability, wind direction and pollution gaps remain missing. Raw labels receive no imputation. Ridge and LSTM use medians learned on the training window for remaining input gaps. SARIMAX filters missing readings through its fitted state model.

Local time in Asia/Karachi supplies calendar and cyclic hour features. Changes over one hour and trailing means and standard deviations over 3, 6 and 24 hours use only available history. Live ingestion refreshes the last three completed hours with 26 hours of context. The same transformations run on historical batches. Three versioned Hopsworks groups retain raw weather, raw air readings and fused features. See the [data contract](../docs/DATA_CONTRACT.md).

## Exploration and validation

The [exploratory analysis](EDA.md) covers 672 hours from November 15 to December 12. Of those, 96 lacked AQI. Measurable precipitation occurred in 24 hours. UV and temperature correlated strongly with their values a day earlier, motivating the persistence baseline. The wind speed and AQI correlation of −0.46 is descriptive.

Each issue time t maps to raw values at t+1 through t+24. The latest 24 origins remain inference only. For a target T, the baseline uses T−24 hours. The pilot trained on 21 days and evaluated a subsequent seven days using 145 rolling origins. Forecasts from overlapping origins share some target hours. Each comparison uses the same available labels and baseline pairs. Wind direction is encoded by sine and cosine and evaluated by shortest angular difference.

| Model | Design | Pilot mean relative RMSE |
| --- | --- | ---: |
| SARIMAX | Daily harmonics plus an autoregressive residual | 0.785 |
| Previous day | Same hour one day earlier | 1.000 |
| LSTM | A 24-hour sequence with masked loss for missing targets | 1.089 |
| Ridge | Regularized regression per horizon and target channel | 1.232 |

The [per-field scores](training/scores_by_metric.csv) and [lead-specific scores](training/scores_by_horizon.csv) include RMSE, MAE, R² and pair counts. The ranking averages each field's RMSE divided by baseline RMSE, omitting zero denominators. Temperature RMSE was 2.76 °C for SARIMAX versus 1.99 °C for persistence. AQI RMSE improved to 0.89 from 1.13, although R² remained negative.

Daily and drift-triggered jobs refit on a rolling 28 days. The incumbent is rescored on the same holdout. Registration rejects overlapping training and validation periods. A candidate must beat persistence and improve on the incumbent by more than 0.000001. SARIMAX v3 achieved 0.805035 versus 0.805423 for v2 on the same later window. This is a small numerical improvement. Repeated selection on overlapping validation windows warrants a separate prospective evaluation.

## Explaining a forecast

The [Insights view](https://huzaifarahman13.github.io/agentweather-islamabad/#insights) calculates exact grouped Shapley contributions for two model components. For SARIMAX the reference is the decoded intercept. One group adds the target hour's fitted daily cycle. The other adds the forecast residual estimated from recent data. The calculation evaluates all four combinations and averages each group's marginal effect over both possible orders. Bounds and angular decoding are applied before attribution. Wind differences use the shortest arc relative to the reference.

At the December 13 15:00 UTC origin, SARIMAX v3 gave these temperature contributions in °C.

| Lead | Reference | Daily cycle | Recent readings | Prediction |
| --- | ---: | ---: | ---: | ---: |
| +1 | 15.916 | −1.385 | −4.699 | 9.832 |
| +12 | 15.916 | −1.199 | −2.485 | 12.232 |
| +24 | 15.916 | −1.337 | −1.240 | 13.339 |

The effect of recent cool readings weakens over time. The displayed contributions reconstructed all 192 exported predictions to within 0.000002 units after rounding. If Ridge or LSTM wins, the explanation instead groups calendar and weather inputs using the fitted training medians as the reference. These are model contributions, with no causal interpretation.

## Agents and monitoring

One LangGraph shares data across Forecast, Alert, Weather Report and Drift nodes. The Hopsworks Forecast Ledger persists forecasts, agent decisions, warnings, failures and the state for the next run. Alert rules check six categories and generate separate advice for the public, sensitive groups and outdoor workers. The bulletin refreshes daily or on a new alert. The scheduled system uses templates, with zero hosted LLM calls and no observed LLM failure rate. A simulated timeout verified that the optional writer records failure, latency, prompt and response and returns the template.

In a [145-hour validation replay](AGENT_RESULTS.md), v2 caught 81 of 110 poor-air hours and issued 25 false alarms. UV alerts caught 10 of 16 elevated hours with two false alarms. Precision was 76.4% and 83.3% respectively. Other rules had no positive examples. The rules are experimental. A longer evaluation should include summer heat and monsoon conditions.

The input monitor compares 72 recent hours against training distributions. A distance over 0.40 flagged AQI, temperature and humidity. The hosted job recorded team warnings and triggered one extra successful training run. A repeat check confirmed the 24-hour cooldown. The error monitor compares recent +24h RMSE to 1.5 times validation RMSE using the issuing model's reference. It requires 24 matched hours per metric. No forecasts had matured in the initial release. This check has simulated coverage. The December 15 live review found only one matched forecast and observation hour per field. A live model-error score remains unavailable until there are at least 24 matches.

## Engineering issues and operating limits

| Issue | Response |
| --- | --- |
| Long pollution requests failed | Query in seven-day batches and preserve genuine gaps. |
| Repeated Hudi writes failed on a timestamp comparison | Use numeric ingestion milliseconds in version 2 and retain original timestamps. |
| Changing validation windows made previous rankings incomparable | Download the incumbent and score the same targets again. |
| Daily model changes could invalidate recent error comparisons | Save the issuing model's expected error with +24h predictions. |
| Training started before fresh feature rows were available | Refresh the latest completed hours at the start of training. The next manual run succeeded. |
| Private repository and a public website | Publish seven site files to a separate GitHub Pages repository. The hourly workflow supports a credential scoped to the public repository. |

A fresh clone with an isolated Python 3.12 environment installed the CPU dependencies and rebuilt the v3 dashboard from Hopsworks. The public Pages build returned HTTP 200 without login. All four views rendered at 390 and 1280 pixels. A scan found no matches for the configured API keys in the tracked project files or public export.

The [hourly and daily schedules](../docs/INGESTION_RUNBOOK.md) are enabled. Scheduled hourly ingestion, manual training and drift-triggered training succeeded. Scheduled hourly run #8 also published to the public dashboard, although several subsequent hourly starts were absent from Actions history. [Scheduled daily training run #4](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49645031784) passed on December 16 PKT. It refreshed features and promoted SARIMAX as champion v5 after scoring 0.755739 against the incumbent's 0.764561 on the same validation window. The baseline ratio was 1.0. GitHub may [delay scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). The public site is a timestamped snapshot and flags older forecasts. Both the [manual refresh](../README.md#dashboard) and [publishing from GitHub Actions](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49345725962) have been verified. The first verification attempt hit a Hopsworks Hudi column index error during ingestion. One retry recovered and GitHub Pages served the 14 December 21:00 PKT forecast origin. Private credentials, raw records and LLM text stay outside the public export. The dashboard uses static HTML, CSS and JavaScript on GitHub Pages, an alternative to the portal's listed Streamlit and Gradio interfaces.
