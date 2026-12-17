# End-to-end verification

18 December 2026 · Islamabad · [Project overview](../../README.md) · [Acceptance checklist](../../docs/CHECKLIST.md)

## Reproduction results

| Stage | Observed result | Evidence |
| --- | --- | --- |
| Live API collection | Dry run prepared 96 weather, 96 air and 96 feature rows. | [Pipeline](../../src/agentweather/ingestion/pipeline.py) |
| Historical collection | 10 December produced 24 rows per group through the same pipeline. | [Ingestion guide](../../docs/INGESTION_RUNBOOK.md) |
| EDA | Read 672 UTC hours from Hopsworks and rebuilt three figures. | [Analysis](../EDA.md) |
| Rolling training | 457 training origins, 145 validation origins, 24 forecast-only origins. All three candidates trained locally. | [Window and library versions](summary.json) · [32 field scores](scores_by_metric.csv) |
| Model selection | SARIMAX 0.620, LSTM 0.965, persistence 1.000 and Ridge 1.055 by mean relative RMSE. | [Training logic](../../src/agentweather/modeling/train.py) |
| Graph | Registered v10 produced 192 values, two alerts and one drift event in a dry run. | [Agent decisions](../../docs/AGENTS.md) |
| Replay | Recomputed 145 alert targets and 144 future-only windows with the registered model. | [Alerts](../v10_alerts.csv) · [Forecast errors](../issuance_replay.csv) |
| Export | Rebuilt the 17 December 19:00 UTC origin locally with matching explanations. | [Exporter](../../src/agentweather/dashboard.py) |
| Browser | Checked 1,366 px and 390 px widths, all four views, eight field selections, hour slider, chart selection, 24 table rows, three audiences, EDA images and all three drift filters. | [Open the dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) |

The rolling comparison ends at 19:00 UTC on 17 December. The [registered v10 scores](../v10_validation.csv) use a window ending two hours earlier. The local run wrote generated files only. Hosted runs below provide evidence of production writes and publication.

## Hosted evidence

- [Hourly ingestion, agent decisions and Pages verification](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50145929121)
- [Scheduled training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50003590439) · [Drift-triggered training](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49789875598) · [v10 registration](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50125205619)
- [Groq verification](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/50130051495) recorded a successful 341 ms call. Timeout and invalid-response tests cover recovery.
- [Automated tests and repository links](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/checks.yml)

## Repeat the audit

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
