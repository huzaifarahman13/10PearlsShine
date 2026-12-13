# Islamabad exploratory data analysis

The pilot covers 672 UTC hours from November 15 through December 12, 2026. Charts show Asia/Karachi time. Weather values are Open-Meteo historical model estimates. OpenWeather reports AQI on its own 1–5 scale. The analysis uses raw provider values and leaves all 96 missing AQI readings blank.

| Field | Observed hours | Range or typical value | Similarity to 24 hours ago |
| --- | ---: | --- | ---: |
| AQI | 576 | 2–5, median 5 | 0.42 |
| Temperature | 672 | 7.6–23.2 °C | 0.91 |
| Precipitation | 672 | 0–4.4 mm, zero in 96.4% of hours | -0.01 |
| Rain probability | 672 | 0–100%, zero in 83.5% of hours | 0.32 |
| Humidity | 672 | 27–97%, median 58% | 0.62 |
| UV index | 672 | 0–4.25, zero in 58.5% of hours | 0.94 |
| Wind speed | 672 | 0.2–14.8 km/h | 0.27 |
| Wind direction | 672 | Circular mean about 334° | 0.63 |

The lag score is Pearson correlation over pairs of available hours for the numerical fields. Wind direction uses the mean cosine of the angular difference. A high score indicates that yesterday's value may be a strong baseline. Day and night explain much of the repeatability of temperature and UV.

Only 24 of the 672 records had measurable precipitation. The first validation scores may therefore be dominated by dry hours. Weather source output supplies historical rain probability as a target. A future event calibration study would compare that probability with observed rain occurrence.

AQI has 14.3% missing data, including multi-hour gaps. The 24 hour comparison has 503 valid input pairs for AQI. Wind speed and AQI have a correlation of about -0.46 over available pairs. The sample is too short to infer a causal effect or validate seasonal performance.

- [Hourly time series](figures/timeseries.png)
- [Distributions](figures/distributions.png)
- [Daily patterns and interquartile bands](figures/daily_patterns.png)
- [Coverage and statistics](eda_coverage.csv) and [correlations](eda_correlations.csv)

To regenerate these outputs from Hopsworks, run the project EDA command with the same dates.

    agentweather-eda --start 2026-11-15 --end 2026-12-12

Provider documentation: [Open-Meteo Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api) and [OpenWeather Air Pollution API](https://openweathermap.org/api/air-pollution).
