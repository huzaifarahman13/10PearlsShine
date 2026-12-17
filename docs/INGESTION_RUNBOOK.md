# Hourly GitHub Actions ingestion and agents

The primary check runs at minute 07 and a recovery check runs at minute 37. Both compare the public forecast origin with the last completed UTC hour. A current site skips the heavy job. A missing or unreachable snapshot triggers a run. Manual and timer requests use the same check. GitHub can delay or miss scheduled starts.

## GitHub backup timer

The [backup workflow](../.github/workflows/hourly-backup.yml) requests the ingestion workflow using the built-in token. Its second job waits on the public repository environment named `agentweather-hourly-backup` for 27 minutes, then requests the next cycle. Waiting is expected. Only one cycle runs at a time. A six-hour cron restarts an interrupted cycle. The timer jobs have Actions write permission and never check out project code. The timer stops if the wait is shorter than 25 minutes.

For a new public deployment, create this environment in Settings > Environments, set its wait timer to 27 minutes and enable AGENTWEATHER_HOURLY_ENABLED. Run Hourly forecast backup on main once. To pause, set the variable to false and cancel the waiting backup run. See [GitHub wait timers](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#wait-timer).

The ingestion step records its completed UTC hour in GITHUB_ENV. Forecast and dashboard steps use that same hour for the rest of the run. Crossing an hour boundary is allowed, while an expired or future cutoff causes the run to fail. The next check picks up the next completed hour.

Hourly ingestion checks the last 96 completed hours and inserts only missing timestamps in each raw and feature group. It uses 26 earlier hours for rolling context. Use explicit backfill for older gaps. Recovered observations are eligible for validation, but the system never backdates forecasts. A failed materialization gets one targeted retry. Read deadlines increase from 30 to 60 and then 90 seconds on timeout. Other query errors propagate immediately. The hourly workflow also retries ingestion, agent execution and export once after a delay. The ledger guards against duplicate forecasts. A missing publish credential or stale export fails the run.

The job checks out the repository, installs Python dependencies, fetches Islamabad weather and air quality data, and waits for Hopsworks to store raw and derived rows. The four [LangGraph agents](AGENTS.md) then run with the registered champion and commit their outputs to the Forecast Ledger. A concurrency group serializes hourly runs. GitHub stores the API keys as repository secrets. After adding the optional Groq key, enable Verify editor when manually running Hourly ingestion and agents. It can refresh a completed hour once and preserves earlier ledger records. The Hopsworks host and project name are repository variables.

The schedule is controlled by the repository Actions variable AGENTWEATHER_HOURLY_ENABLED. Set it to true to enable scheduled jobs and false to pause them. The Actions page also offers a manual run. No generated data or models are uploaded as GitHub Actions artifacts.

## Dashboard publishing

The hourly workflow on `main` can build the seven public dashboard files from the completed Forecast Ledger and push them to the separate `agentweather-islamabad` repository. The existing GitHub Pages build serves that repository's `main` branch. The export uses the Hopsworks secret, and the separate publish step uses the dashboard credential.

1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) for resource owner `huzaifarahman13`. Select only `agentweather-islamabad` under **Only select repositories**, and set **Contents** to **Read and write**.
2. Store the token as `DASHBOARD_PUBLISH_TOKEN` in the [10PearlsShine Actions secrets](https://github.com/huzaifarahman13/10PearlsShine/settings/secrets/actions).
3. In [Hourly ingestion and agents](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml), run the workflow on `main` once. Check **Publish the dashboard snapshot** and the [public Pages build](https://github.com/huzaifarahman13/agentweather-islamabad/actions). The displayed forecast timestamp comes from the Forecast Ledger. Pages may take a few minutes to serve the update.

After publishing, a separate step checks the anonymous Pages response against the exact exported forecast up to 12 times, with 15 seconds between attempts. Git skips identical files. If a newer forecast is already published, the exporter leaves it in place. The [local publish command](../README.md#dashboard) is available for manual updates.

## Cost controls

The public repository uses standard GitHub-hosted Linux runners. The freshness check has a two-minute timeout. Ingestion and training each have a twenty-minute limit and share a concurrency group to avoid overlapping store writes. Drift requests have a 24-hour cooldown. Both jobs reuse the CPU environment cache. Recheck [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) if switching to a private repository or larger runners. Hopsworks Free quotas apply.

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
