# Forecast training and validation

The original pilot used v2 Hudi groups. Production uses the same schema in v3 Hopsworks external groups. The weather and air quality raw groups supply the targets. The aligned hourly group supplies the features. Target values retain gaps even when the corresponding input features have been filled.

## Models

| Candidate | How it forecasts the next 24 hours |
| --- | --- |
| Previous day | Looks up the raw reading exactly 24 hours before each target hour. |
| SARIMAX | Fits a daily calendar pattern with an autoregressive residual for each target. The residual incorporates readings available at the forecast origin. New temperature fits blend the previous day's same-hour temperature with the daily curve shifted by the last 24 hours' mean anomaly. When the matching reading or at least 12 recent readings are unavailable, the original autoregressive forecast applies. The v9 rain correction combines decaying probability and training wet-depth quartiles. v10 uses five prior matching hours for the UV median and a circular wind blend. Legacy bundles retain their original predictions. |
| Ridge | Uses the current engineered row and fits a separate regularized regression for each target and horizon. |
| LSTM | Reads the most recent 24 feature rows and predicts all targets for all 24 horizons together. A masked loss skips missing targets. Training runs on the CPU. |

Wind direction is modeled as sine and cosine. Scoring uses the shortest angular difference in degrees. Wind R² uses squared angular distances from the circular mean for its reference error. Other R² values use the arithmetic mean. If the evaluation targets are constant, R² is blank.

## Time split and scoring

The first 75% of the hours form the training period. An origin is eligible for training only when all its target timestamps finish inside that period. The final 25% supplies the validation target hours. Previous validation readings can become available to later rolling forecast origins. No future reading enters any prediction. The final 24 issue hours have no complete target window, so they are reserved for inference.

Imputation values and scaling for Ridge and LSTM are fitted using only the training period. Every candidate and the baseline use the same observed and previous-day pairs for scoring. The CSV files cover RMSE, MAE, R², and the pair count for each numeric field and each horizon. Wind and precipitation each have two numeric fields, so the six headline categories produce eight score rows per model.

Models are ranked by their average per-field RMSE divided by the baseline RMSE for that field. Ratios below 1 improve on the baseline. Zero baseline RMSE is reported but omitted from the ratio. The overlap between 24-hour forecasts means that the count of scored pairs exceeds the count of independent observed hours.

## Model Registry

The optional register flag saves candidate versions and records their score. It saves a champion version only when a model beats the baseline and improves on the incumbent on the identical validation benchmark. Every registration run downloads the incumbent and scores it on exactly the same validation pairs as the challengers. A tie within 0.000001 preserves the current champion. If the incumbent trained on any holdout hour, registration stops. Models are stored as trusted Python bundles alongside a JSON manifest. Load bundles only from the registry or artifacts you control.

## Scheduled training

[GitHub Actions](../.github/workflows/training.yml) refreshes the latest hourly features before calling `agentweather-train --rolling --register` daily at 01:43 UTC (06:43 PKT). Scheduled starts can be delayed. The same job can be run manually or called from the hourly workflow after drift. Only one training job can run at a time. Set the Actions variable `AGENTWEATHER_TRAINING_ENABLED` to true for scheduled training, or false to pause it.

The window ends at the latest completed feature hour, with a three-hour freshness limit. It includes 21 days of training and seven days of rolling validation. Candidates retain their original training input distributions, validation scores by metric and lead, and the +24 hour RMSE reference for drift monitoring. GitHub displays the comparison and registration decision in the run summary. No model files are uploaded as Actions artifacts.

## Reproduce the pilot

Install CPU PyTorch from its official package index before the project extras to avoid downloading GPU dependencies.

    python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
    python -m pip install -e ".[feature-store,eda,training]"
    agentweather-eda --start 2026-11-15 --end 2026-12-12
    agentweather-train --start 2026-11-15 --end 2026-12-12

Add the register flag to the last command to write to the project's Hopsworks Model Registry. The measured pilot results are kept in the reports directory.

## Archived weather forecasts

New SARIMAX fits can use [Open-Meteo previous runs](https://open-meteo.com/en/docs/previous-runs-api). The `_previous_day2` fields describe forecasts made 48 hours before each target. The furthest recursive lead is 28 hours, so even the two-hour smoothing lookahead stays at least 18 hours behind the input cutoff.

Ridge learns rain probability and an AQI correction on training rows alone. The model blends 80% calibrated probability, 20% predicted depth and 80% wind bearing from guidance with their local estimates. Bearing follows the shorter arc. During predicted wet spells the AQI estimate receives a 25% correction. Alert thresholds stay fixed. The ledger retains the inputs for replay and explanations.

If the archive is incomplete or unavailable, forecasting continues with the local model. Training scores the local fallbacks and cannot replace a guided champion during that outage.
