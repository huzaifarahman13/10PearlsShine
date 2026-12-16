# Hourly GitHub Actions ingestion and agents

The workflow runs at minute 17 of each hour, in UTC and Islamabad local time. GitHub may delay scheduled starts. Ingestion refreshes three completed hours to recover an occasional missed run. For longer gaps, use the local backfill command.

The job checks out the private repository, installs Python dependencies, fetches Islamabad weather and air quality data, and waits for Hopsworks to store raw and derived rows. The four [LangGraph agents](AGENTS.md) then run with the registered champion and commit their outputs to the Forecast Ledger. A concurrency group serializes hourly runs. GitHub stores the two API keys as repository secrets. The Hopsworks host and project name are repository variables.

The schedule is controlled by the repository Actions variable AGENTWEATHER_HOURLY_ENABLED. Set it to true to enable scheduled jobs and false to pause them. The Actions page also offers a manual run. No generated data or models are uploaded as GitHub Actions artifacts.

## Dashboard publishing

The hourly workflow on `main` can build the seven public dashboard files from the completed Forecast Ledger and push them to the separate `agentweather-islamabad` repository. The existing GitHub Pages build serves that repository's `main` branch. The export uses the Hopsworks secret, and the separate publish step uses the dashboard credential.

1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) for resource owner `huzaifarahman13`. Select only `agentweather-islamabad` under **Only select repositories**, and set **Contents** to **Read and write**.
2. Store the token as `DASHBOARD_PUBLISH_TOKEN` in the private [10PearlsShine Actions secrets](https://github.com/huzaifarahman13/10PearlsShine/settings/secrets/actions).
3. In [Hourly ingestion and agents](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml), run the workflow on `main` once. Check **Publish the dashboard snapshot** and the [public Pages build](https://github.com/huzaifarahman13/agentweather-islamabad/actions). The displayed forecast timestamp comes from the Forecast Ledger. Pages may take a few minutes to serve the update.

A missing token produces a warning and skips publication. Git skips identical files. If a newer forecast is already published, the exporter leaves it in place. The [local publish command](../README.md#dashboard) is available for manual updates.

## Cost controls

All jobs use the one-core ubuntu-slim runner. Scheduled ingestion plus agents has a seven-minute timeout. A manual run allows ten minutes for setup with an empty cache. Daily training and any extra drift training each have a ten-minute timeout. Drift training has a 24-hour cooldown. Both workflows reuse a cached CPU environment keyed by Python version, OS, architecture and package definitions. The cache is saved before credentials are supplied. An editable installation picks up changes to source files on checkout.

| Monthly planning example | Minutes at the configured timeouts |
| --- | ---: |
| 744 hourly runs × 7 minutes | 5,208 |
| 31 daily and 31 extra training runs × 10 minutes | 620 |
| Total | 5,828 |

At $0.002 per minute this models $11.66 of $12 included on GitHub Free. It is an estimate for a 31-day month. Manual runs, retries, other repositories, cache limits and platform overhead can affect remaining capacity. Without a valid payment method GitHub blocks usage after the account allowance runs out. Keep paid upgrades disabled. Hopsworks Free has [capped capacity](https://run.hopsworks.ai/). No paid runner, LLM or Hopsworks upgrade is required.

## Monitoring and release

| Check | What to look for | If it needs attention |
| --- | --- | --- |
| [Hourly ingestion and agents](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml) | A scheduled run writes raw observations and features, saves forecasts, then passes **Publish the dashboard snapshot**. | If the public origin is over three hours old and no current run is active, inspect the latest run. Use one manual run to restore freshness while investigating a missed schedule. |
| [Daily and drift training](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/training.yml) | A scheduled run refreshes input features, compares candidates on the same holdout and records the champion decision. Keeping the incumbent is valid. | A manual or drift run shows that training works. Keep scheduled verification open until a run triggered by the daily schedule completes successfully. |
| [Public dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) | The forecast origin advances in PKT, all four views load, and Monitoring shows the current drift checks. | Fewer than 24 matched forecast and observation hours per metric show as insufficient. Record that limitation until enough real pairs arrive. |

An operator can check the run history and dashboard without changing project settings. Before submission, the account owner should review [GitHub Actions usage and budgets](https://github.com/settings/billing) and the Hopsworks account's **Current Usage**. Then confirm how evaluators will access the repository and submit the repository URL. The README links to the public dashboard and report.

## Troubleshooting

Inspect the failing job step and the Actions summary. A successful ingestion can precede a failed agent run. Rerunning the job refreshes the same provider keys and skips a forecast already committed at that origin. For a missed date, use the ingestion backfill command in the README. Pause the hourly schedule or scheduled training using the corresponding Actions variable if provider capacity runs low. Manually triggered jobs still work when their schedules are paused.

[GitHub runner billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [GitHub scheduling notes](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#scheduled-workflow-delays)
