# Decision 0005: Initial source contract

- Weather source is Open-Meteo's Forecast API for recent hours and Historical Forecast API for backfill. Both supply UV and precipitation probability. Their past values come from weather models. Normalize temperature to °C, precipitation to mm/hour, humidity and rain probability to percent, UV to index, wind speed to km/h, and wind direction to degrees.
- Air-quality source: OpenWeather Free Air Pollution API. Preserve its AQI on the provider's 1–5 scale and retain pollutant concentrations as separate fields in µg/m³. Do not relabel this as US EPA AQI.
- Store source and fetch timestamps with observations. Align source data by location and UTC hour using an outer join. Keep source-specific values separate; do not average differently scaled or semantically distinct measurements.
- Carry forward the last available value of temperature, humidity, UV, and wind speed for up to two hours. Longer gaps remain missing after the second hour. Leave precipitation, rain probability, wind direction, and AQI gaps visible with missingness flags. This rule uses only readings at or before the feature timestamp.
- Derive calendar features in Asia/Karachi; keep stored timestamps in UTC. Rolling and change features use only values at or before each timestamp.
- AQICN remains disabled for archival storage unless the internship mentor confirms the permitted data use.
- Free service terms and quotas can change. Recheck provider terms before deployment; this project will not add paid services or a payment method.

This decision records the initial implementation contract. Any changed unit, provider, or fill rule must be updated here and in the data contract.
