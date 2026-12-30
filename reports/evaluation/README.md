# Testing & Evaluation

[17 December model scores](scores_by_metric.csv) · [17 December window](summary.json) · [Full report](../PROJECT_REPORT.md) · [Automated tests](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/checks.yml)

## SARIMAX v20, 30 December 2026

On the validation week ending 18:00 UTC, [training run 25](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52823145557) promoted [SARIMAX v20](v20_validation.csv) with a relative RMSE of 0.740 versus 0.815 for v19 on the same targets (persistence = 1). These are development comparisons, separate from prospective monitoring.

| RMSE | v19 | v20 |
| --- | ---: | ---: |
| Wind direction (degrees) | 78.61 | 57.74 |
| Rain probability (percentage points) | 37.79 | 27.20 |
| Precipitation (mm) | 1.224 | 1.158 |
| OpenWeather AQI (1-5) | 0.730 | 0.702 |

Across three rolling validation weeks ending 16, 23 and 30 December at 18:00 UTC, the same SARIMAX refit with [weather guidance](../../docs/TRAINING.md) reduced +24-hour AQI false alarms from 66 to 64 and misses from 21 to 18 across 435 origins. The first week had two additional misses. Wind direction and rain probability improved in each week. Rain depth worsened slightly in week two (0.245 to 0.246 mm RMSE) and remained difficult in the final week (R-squared 0.043).

The registered model's [alert replay](v20_alerts.csv) covered 145 single-hour targets at +24 hours in the last week. It caught 95 of 102 poor-air hours and 8 of 9 high-UV hours, with 32 and 4 false alarms respectively. No other hazard occurred. The [issuance replay](v20_issuance.csv) separately tested 144 complete forecasts at leads +2 to +25, including the recursive last hour. Each field has 3,456 comparisons. These overlapping forecasts are not independent samples.

## Live operation from 26 to 30 December 2026

The audit covered **91 consecutive input hours** from 26 December at 18:00 UTC through 30 December at 12:00 UTC. Each [published snapshot](https://github.com/huzaifarahman13/agentweather-islamabad/commits/main/outlook.js) contained 24 future hours, eight fields, four completed agent decisions and a briefing for the same forecast. All 91 Pages builds succeeded. The longest interval between pushes was 1 hour 50 minutes 25 seconds, so delivery times varied.

Of 212 hourly workflow checks (#551–762), 211 passed. [Run #582](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52074839061) hit an HTTP 403. [Run #583](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52077680451) recovered before the first target hour. Checks include retries and skips when data was already current. The ledger recorded nine successful Groq calls with a median latency of 301 ms and no failed calls in this window. Other bulletins reused the approved sentence order with fresh numbers.

### Daily and drift training

All eight jobs completed. The drift agent requested one additional run each day. Each comparison scored the incumbent and candidates on the same rolling holdout. Six jobs promoted a new version and two kept the incumbent.

| December | Daily workflow | Drift-triggered training |
| --- | --- | --- |
| 27 | [Promoted v14](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52077034861) | [Promoted v15](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52105259000) |
| 28 | [Promoted v16](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52260312970) | [Kept v16](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52293094943) |
| 29 | [Promoted v17](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52485075925) | [Promoted v18](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52519363886) |
| 30 | [Promoted v19](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52713615171) | [Kept v19](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/52746885643) |

On the validation week ending 30 December at 07:00 UTC, [SARIMAX v19](v19_validation.csv) achieved a mean relative RMSE of **0.8175**. The incumbent scored 0.8190, persistence 1.0000, Ridge 1.0179 and LSTM 1.0329. Rain amount and probability had negative R² (−0.069 and −0.023). Wind direction had a mean angular error of 62.3°. These remain weaknesses despite the overall improvement.

### How the issued forecasts performed

By the cutoff, 67 of the 91 input hours had a matching observation 24 hours later. We used the latest complete issue for each input hour, checked that it preceded the target and compared it with the stored provider values. The targets span 27 December at 18:00 UTC through 30 December at 12:00 UTC. These results cover **live versions 13–18**. Version 19 had no elapsed +24-hour targets yet.

| Hazard | Hits | Misses | False alarms | Correct negatives | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Poor air quality | 32 | 2 | 26 | 7 | 55.2% | 94.1% |
| Elevated UV | 5 | 1 | 1 | 60 | 83.3% | 83.3% |

All 67 AQI labels came from OpenWeather. The air alert caught 32 of 34 hazardous hours but also raised 26 false alarms. The other five rules recorded no positive cases or false alarms, leaving their recall unknown.

The +24-hour forecasts beat the previous-day RMSE on six of eight fields. Temperature (1.59 versus 1.42 °C) and UV (0.183 versus 0.159) trailed persistence. Rain totaled 0.78 mm in the forecasts versus 1.70 mm in provider data. Mean angular error was 38.4°. Weather labels include modeled estimates, and this short sample cannot establish severe-weather performance.

## Production validation on 26 December 2026

The [training run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/51950336567) promoted SARIMAX v13 with a mean RMSE ratio of 0.849 against 0.853 for v12, 1.000 for persistence, 1.121 for LSTM and 1.170 for Ridge. The holdout included 46 hours of CAMS pollutant estimates. Air-quality recall was 97.3% with 33 false alarms. Rain amount and rain probability both had negative R².

[All eight fields](v13_validation.csv) · [Hazard outcomes](v13_alerts.csv) · [Future-only replay](v13_issuance.csv)

## Earlier rolling validation

The 28-day window ended on 17 December 2026 at 19:00 UTC. The first 21 days supplied 457 training origins. The following week supplied 145 rolling validation origins. The last 24 incomplete origins were reserved for forecasting.

| Model | Mean relative RMSE |
| --- | ---: |
| SARIMAX | **0.620** |
| LSTM | 0.965 |
| Previous day | 1.000 |
| Ridge | 1.055 |

For each field, divide its RMSE by the previous-day baseline RMSE, then average the ratios across fields. Lower values indicate smaller errors. The [registered v10 results](../v10_validation.csv) cover a window ending two hours earlier.

## Forecast and alert replay

The [forecast replay](../issuance_replay.csv) covers 144 rolling windows of 24 future hours each. The [alert replay](../v10_alerts.csv) evaluates 145 distinct hours at a 24-hour lead. Weather targets include provider estimates.

| Hazard | Hits | Misses | False alarms | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Poor air quality | 120 | 10 | 10 | 92.3% | 92.3% |
| Elevated UV | 10 | 3 | 7 | 58.8% | 76.9% |

The sample contained no positive cases for the other hazard rules. Rainfall amount had an R² of 0.005 on the registered model’s validation window. Both findings limit conclusions about performance during severe weather.

## Integration tests

- **Collection and analysis.** Live and historical dry runs produced 96 and 24 aligned hours respectively. The [EDA](../EDA.md) used 672 hours.
- **Forecasting.** Each [hourly run](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50145929121) exports 192 predictions with matching explanations after the ledger write.
- **Reporting.** The [Groq call](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50130051495) took 341 ms. Automated tests cover timeouts, invalid replies and repeated requests.
- **Automation.** [Scheduled training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50003590439) and [drift-triggered training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49789875598) use the same promotion criteria.
- **Dashboard.** Browser tests exercised all four views at 390 and 1,366 pixels, including all field selectors, three audience choices, the hourly chart and drift filters.

## Reproduce the results

Use the Python 3.12 setup in the [README](../../README.md). Live commands require provider credentials and access to the populated project. Run from the repository root.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\agentweather-ingest.exe --dry-run hourly
.\.venv\Scripts\agentweather-ingest.exe --dry-run backfill --start 2026-12-10 --end 2026-12-10
.\.venv\Scripts\agentweather-eda.exe --start 2026-11-15 --end 2026-12-12
.\.venv\Scripts\agentweather-train.exe --rolling
.\.venv\Scripts\agentweather-agents.exe --dry-run
.\.venv\Scripts\python.exe -m agentweather.agents.evaluate --version 10 --issuance reports/generated/issuance.csv
.\.venv\Scripts\python.exe -m agentweather.dashboard
```

The alert replay matched the published CSV exactly. Comparing the two forecast replays at six decimal places, UV mean absolute error differed by 0.000001. All other entries matched.

Rolling results change as new observations arrive. A missing hazard class cannot support an estimate of its recall.
