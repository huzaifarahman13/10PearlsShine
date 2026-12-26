# Islamabad agents and monitoring

The [hourly workflow](../.github/workflows/ingestion.yml) first waits for all ingestion writes to succeed. The command then reads Hopsworks, loads the most recent registered champion, restores the previous state, and invokes one [LangGraph state graph](https://docs.langchain.com/oss/python/langgraph/graph-api). All four nodes run in order. Their outputs are committed together in the same Hopsworks write so the next job sees a complete run.

```mermaid
flowchart LR
    A[Hourly ingestion] --> B[Forecast]
    B --> C[Alert]
    C --> D[Weather report]
    D --> E[Drift]
    E --> F[(Forecast Ledger)]
    F -->|Previous state| B
    E -->|Above threshold and eligible| G[Training workflow]
    G -->|Validation improvement| H[(Champion)]
    H --> B
```

## Run locally

Use Python 3.12 and the ignored .env described in the README. Run from the repository root.

    python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
    python -m pip install -e ".[feature-store,training,agents]"
    python -m unittest discover -s tests -v
    agentweather-agents --dry-run
    python -m agentweather.agents.evaluate --version 10 --issuance reports/generated/issuance_replay.csv

Dry run reads live inputs and prints a preview without writing. Omit the flag to persist the current hour once. Local runs have no GitHub training output, so they record drift with training paused. The final command replays v10’s future-only issuance and +24h rules in its own validation period and writes aggregate scores under reports/generated.

## 1. Forecast

The runner reads the latest 120-hour grid, keeping missing hours and cutting off future date padding. The forecast origin is the last completed feature timestamp. The run refuses data more than three hours behind the current hour and skips origins already present in completed ledger state. Publication time can be later than the origin, so display both. The first public target is the next whole UTC hour after a five-minute publication buffer. Direct forecasts keep their original timestamps. For each additional hour at the end, extend a temporary history with one model estimate and recompute time and rolling features. Projected rows never enter the raw observations, training labels or drift truth. The dashboard reconstructs explanations with the same procedure and stores the actual first target separately from the input cutoff.

The node applies the registered model to generate eight numeric values for each of the 24 target hours. Precipitation and wind each have two fields. The node checks the shape and finite values before adding 192 forecast records to the ledger. Only the project's trusted Model Registry supplies Python artifacts. The schema must match the [data contract](DATA_CONTRACT.md).

## 2. Alert

The alert node evaluates every target hour. One alert per rule records all affected timestamps, the peak value and time, and separate guidance for the public, sensitive groups and outdoor workers. A new alert is a rule that was inactive in the previous complete run. Each active rule remains visible even if a new bulletin is unnecessary.

| Category | Experimental screening rule | Rationale |
| --- | --- | --- |
| Air quality | Predicted OpenWeather index ≥ 4 | [OpenWeather](https://openweathermap.org/api/air-pollution) labels 4 poor and 5 very poor. Use the unrounded estimate on its own scale. |
| Temperature | ≥ 40 °C or ≤ 0 °C | Local project cutoffs. See [PMD heat precautions](https://pmd.gov.pk/en/assets/advisories/pmd-heatwave-english.pdf). |
| Precipitation | ≥ 10 mm in one hour | Project intensity screen. A high rain probability alone gives no measure of severity. [Flood precautions](https://www.weather.gov/spotterguide/safetyfirst). |
| Humidity | ≥ 70% with temperature ≥ 30 °C in the same hour | Project screen for combined heat and moisture. [Heat and humidity guidance](https://www.weather.gov/ctp/heat). |
| UV | ≥ 3 | [WHO sun protection guidance](https://www.who.int/News-Room/Questions-and-Answers/Item/Radiation-the-Ultraviolet-%28Uv%29-Index). |
| Wind | Speed ≥ 50 km/h | Project speed screen. Direction supplies context. [Wind guidance](https://www.weather.gov/box/criteria) illustrates how duration and gusts affect actual warnings. |

These experimental thresholds support the Islamabad forecast. They do not represent official Pakistan Meteorological Department warnings, flood predictions, workplace limits or individualized medical advice. Check [PMD](https://www.pmd.gov.pk/) and local authorities. The air guidance follows the general exposure-reduction principle in [EPA guidance](https://www.epa.gov/ozone-pollution-and-your-patients-health/patient-exposure-and-air-quality-index) without importing US AQI thresholds. See [alert validation](../reports/PROJECT_REPORT.md#alerts-at-a-24-hour-lead) for limitations.

## 3. Weather report

The node rebuilds the bulletin from each new forecast. It can reuse the order of the five verified sentences between calls to Groq. A new local day, changed hazards, a different model version or a gap of at least 12 hours triggers another editorial review. Each state records the previous origin for replay checks. The report includes the alert titles, temperature range, precipitation total, peak rain probability, humidity range, peak UV, strongest wind with direction and peak AQI. The forecasts and current alerts still refresh hourly.

The template always supplies verified facts, fixed alert language and the disclaimer. With the optional Actions secret GROQ_API_KEY, the Groq chat API orders five factual sentences by relevance to active hazards. The wrapper accepts only a permutation of the five indices. It logs prompt, reply, latency, status and error type privately in Hopsworks. An invalid reply, timeout or API error adds a failure record and uses the original bulletin. Without the key, the template runs directly. Local dry runs never contact Groq.

## 4. Drift and training

- **Input changes.** Compare the last 72 feature hours to the champion's original training features. For each of the eight inputs, at least 48 available values in each sample are required. The two-sample Kolmogorov–Smirnov distance measures the largest gap between cumulative distributions. Wind uses the larger of the sine and cosine distances. A distance above 0.40 is a project drift flag. Seasonal changes and source changes can contribute.
- **Mixed direct leads.** For each observed target in the last 72 hours, use the most recent eligible forecast logged strictly before that hour. Require an RMSE reference matching both the model version and lead. Each target contributes at most once. At least 24 unique pairs are needed per field. The limit is 1.5 times the root mean square of those references. Recursive tail hours have no matching direct validation reference and are excluded.
- **Forecast error.** Match only +24-hour forecasts to their target timestamps in the last 72 hours of raw provider data. Use shortest-angle wind errors. Require 24 matched hours per field. Compare live RMSE with 1.5 times the root mean square of the issuing models' +24h validation RMSEs, weighted by their matched hours. With one model this is simply 1.5 times its usual RMSE. Older forecasts without an embedded reference count only when their version matches the current champion. A zero validation RMSE triggers on any positive live RMSE. The first useful reading normally takes about 48 hours.
- **Response.** A threshold crossing produces a team record in Hopsworks, a GitHub Actions warning and a job summary. When enabled, any active drift requests the same [training workflow](../.github/workflows/training.yml) after the ledger write. At most one extra request is allowed per 24 forecast hours across all metrics. Persistent drift can therefore request training again after a day. The cooldown tracks requests, including requests followed by failed training. Inspect the linked job before rerunning it manually. Daily training is independent.
- **Limitations.** The thresholds, lookback and sample sizes are starting choices. A data flag alone is insufficient to conclude the model is inaccurate. Values marked insufficient have too few pairs or no usable reference. The team channel is the public Actions run and private ledger. There is no email or chat integration.

## Forecast Ledger

Hopsworks feature group `agentweather_forecast_ledger` version 2 holds all record types. The key combines location and an event ID built from origin, model version, record kind and event detail. The UTC origin is the event time. Integer `written_at_ms` orders updates. The runner reads the last five days for operational context. Older records stay in the store.

| kind | Meaning |
| --- | --- |
| forecast | One numeric value with metric, target UTC, lead, origin and model version. New direct leads carry the relevant validation error. |
| agent | Node status, runtime, decision details and number of LLM calls. Drift includes eight input, eight mixed-lead and eight +24-hour checks for current bundles. |
| alert, report | Active audience alerts and newly published bulletins. |
| drift, team_alert | Each breached score, threshold, type, metric, time and action, plus a summary for the team. |
| llm_call, failure | Actual optional writer calls, failed calls and graph node failures. Empty when no such event occurred. |
| state | Active rule IDs, dated report, current model version and last training request. Only completed graphs emit state. |

A node failure records the exception class without copying secrets or arbitrary exception text. A storage or login outage can prevent Hopsworks logging itself. In that case the workflow failure remains visible in GitHub Actions. No successful state is synthesized on failure.
