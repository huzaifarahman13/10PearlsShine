# System architecture

AgentWeather stores hourly observations in UTC and displays forecasts in Pakistan time. The [data contract](DATA_CONTRACT.md) defines eight output fields for Islamabad.

```mermaid
flowchart TD
    Weather[Open-Meteo weather] --> Features[Hourly feature pipeline]
    Air[OpenWeather pollution] --> Features
    Backup[CAMS pollutant estimates] -->|Missing air hours| Features
    Features --> Store[(Hopsworks Feature Store)]
    Store --> Training[Daily model comparison]
    Training -->|Improvement| Registry[Model Registry]
    Registry --> Forecast
    Store --> Forecast
    subgraph LangGraph
      Forecast --> Alert --> Report --> Drift
    end
    Drift -->|Threshold exceeded and cooldown elapsed| Training
    Drift --> Ledger[(Forecast Ledger)]
    Ledger -->|Previous state| Forecast
    Ledger --> Export[Dashboard export]
    Registry --> Export
    Export --> Pages[GitHub Pages]
```

## Forecasting

The hourly workflow aligns both providers by location and timestamp. Historical backfill uses the same feature functions. Hopsworks retains the raw records and derived features separately.

When a backfill overlaps live data, each training label and the dashboard air-source attribution follow the source stored on that hour's feature row. If a matching raw record is unavailable, the loader selects the most recently ingested raw observation. Missing labels remain empty even when feature values can be imputed.

The [forecast agent](AGENTS.md) loads the registered model and the latest 120 hours of inputs. It keeps direct predictions at their original timestamps and extends the end of the window when processing delay consumes the first lead. The other agents evaluate hazards, prepare a bulletin and check for drift.

The ledger stores all four decisions and their shared state. The exporter checks that the issuing model reproduces the forecast before publishing the dashboard and grouped Shapley explanations. Raw records and private model prompts stay in Hopsworks.

## Training and recovery

[Training](TRAINING.md) compares SARIMAX, Ridge and LSTM against the same hour yesterday on a chronological holdout. A candidate must improve on both persistence and the incumbent. The incumbent wins ties.

Hopsworks external feature groups point to private Parquet files. A writer uploads a staging file and verifies its bytes before replacing the active file. The prior version remains available for interrupted-write recovery. The workflow credential cannot delete files, so older generations accumulate as archives. The 30 December inventory counted 391 archives totaling 82.6 MB. Review storage usage regularly and plan retention with the project owner before reaching the free quota. The live path needs Hopsworks filesystem and registry access even when Spark jobs are unavailable.

The [operations guide](INGESTION_RUNBOOK.md) covers scheduling, missing observations, retries and dashboard publication. A failed Groq request falls back to the verified bulletin text. Fixed rules determine hazard advice.
