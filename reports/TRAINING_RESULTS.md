# Islamabad forecast benchmark

The pilot uses hourly data from November 15 through December 12, 2026. Fitting uses observations through December 5. Validation covers December 6–12 UTC. There are 145 validation issue hours, with up to 24 targets per issue hour. Multiple forecasts share an observed hour, so the score counts are larger than the number of independent observations.

| Model | Average RMSE relative to yesterday's value | Result |
| --- | ---: | --- |
| SARIMAX | 0.785 | First champion |
| 24-hour baseline | 1.000 | Reference |
| LSTM | 1.089 | Candidate |
| Ridge | 1.232 | Candidate |

SARIMAX lowered average normalized RMSE by about 21.5% on this split and improved RMSE for seven of eight fields. The baseline was stronger for temperature, with RMSE of 1.99 °C against 2.76 °C for SARIMAX. AQI RMSE fell from 1.13 to 0.89 index units, while AQI R² remained negative. The pilot period is short and mostly dry, so it does not establish performance across seasons or validate rare rain forecasts.

The three candidates are version 1 under their respective model names in Hopsworks. The pilot promoted SARIMAX as version 1 of agentweather_champion. An identical rerun reused the three candidate versions and kept champion version 1. The [training guide](../docs/TRAINING.md) describes the comparison and the promotion requirements.

- [RMSE, MAE, R², and pair counts by field](training/scores_by_metric.csv)
- [Metrics by field and forecast horizon](training/scores_by_horizon.csv)
- [Benchmark dates, score ratios, and library versions](training/summary.json)
- [Hopsworks registration result](training/registry.json)
