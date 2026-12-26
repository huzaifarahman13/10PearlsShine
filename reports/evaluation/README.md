# Testing & Evaluation

[Model scores](scores_by_metric.csv) · [Dataset window](summary.json) · [Full report](../PROJECT_REPORT.md) · [Automated tests](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/checks.yml)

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
