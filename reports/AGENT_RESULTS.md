# First agent evaluation

## Forecast alerts

The [replay](alert_replay.csv) uses SARIMAX champion version 2 at a fixed 24-hour lead. There were 145 different target hours from December 7 at 13:00 UTC through December 13 at 13:00 UTC, 2026. Each forecast was checked against the corresponding raw provider value using the same [alert rules](../docs/AGENTS.md). Missing inputs are excluded. This is a replay on the model-selection week, so it cannot establish independent live accuracy. Provider weather values include model estimates.

| Rule | Correct alerts | Missed hours | False alarms | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Poor air | 81 | 29 | 25 | 76.4% | 73.6% |
| Elevated UV | 10 | 6 | 2 | 83.3% | 62.5% |

Precision describes how often a flagged hour met the rule in provider data. Recall describes how often a provider event was flagged. Counts refer to hours, so a single prolonged episode can contribute several hits or misses. No heat, freezing, heavy rain, combined heat and humidity, or strong wind events occurred or were flagged. Their precision and recall are undefined. Collect other seasons before relying on those screens.

## Live graph verification

On December 13, 2026, the [hosted hourly job](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49125446605) ingested completed hours and ran all four agents in 6 minutes 15 seconds, including the first environment cache build. It was started manually to exercise the same steps as the schedule. The 14:00 UTC forecast origin used champion v2. Hopsworks returned 384 unique forecast values across this origin and the preceding 13:00 UTC origin. The second run reused the dated news report because the same UV rule was still active. Both origins had four agent logs and a completed state record.

| Input | 72-hour distribution distance | Threshold |
| --- | ---: | ---: |
| AQI | 0.438 | 0.400 |
| Temperature | 0.645 | 0.400 |
| Humidity | 0.530 | 0.400 |

The hourly job wrote three warnings and one shared training request. GitHub started the training job three seconds after the hourly job finished. A read-only replay verified that all three flags stayed in cooldown and no additional request was emitted.

## Registry decisions

The [first hosted training verification](https://github.com/huzaifarahman13/10PearlsShine/actions/runs/49124625069) and the subsequent automatic training used 28-day windows. The baseline ratio is 1. Compare scores only within a row, since the second window shifted forward one hour.

| Run | Best challenger | Challenger ratio | Incumbent ratio | Decision |
| --- | --- | ---: | ---: | --- |
| Daily workflow, manual verification | SARIMAX | 0.805232 | 0.823643 | Promote v2 |
| Drift request from the hosted hourly run | SARIMAX | 0.805035 | 0.805423 | Promote v3 |

The second improvement is very small. It satisfies the configured promotion rule but does not establish a material change in real-world performance. The alert replay above is explicitly for v2. The automatic run completed and reused the cached environment.

## Drift and fallback tests

The first stored forecast used the original pilot champion and generated a UV alert. Input drift was flagged for AQI, temperature and humidity. No +24h forecasts had matured at that point. Error drift needs at least 24 matched forecasts per field. The [offline tests](../tests/test_agents.py) inject a known feature shift, excess prediction errors, a wind-direction wraparound, a version change and a writer timeout. They check the training cooldown and template fallback without sending a message or writing synthetic events to the live ledger.

The deployed graph uses fixed rules and templates. No external LLM was called in this evaluation. There is no empirical LLM failure rate. The timeout case is a simulated test only.
