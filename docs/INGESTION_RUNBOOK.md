# Hourly GitHub Actions ingestion and agents

The primary check runs at minute 07 and a recovery check runs at minute 37. Both compare the public forecast origin with the last completed UTC hour. A current site skips the heavy job. A missing or unreachable snapshot triggers a run. Manual and timer requests use the same check. GitHub can delay or miss scheduled starts.

## GitHub backup timer

The [backup workflow](../.github/workflows/hourly-backup.yml) requests the ingestion workflow using the built-in token. Its second job waits on the public repository environment named `agentweather-hourly-backup` for 27 minutes, then requests the next cycle and independently checks that the public forecast reached the input hour due at the previous request. Waiting is expected. Only one cycle runs at a time. A six-hour cron restarts an interrupted cycle. The timer jobs have Actions write permission and never check out project code. The timer stops if the wait is shorter than 25 minutes.

For a new public deployment, create this environment in Settings > Environments, set its wait timer to 27 minutes and enable AGENTWEATHER_HOURLY_ENABLED. Run Hourly forecast backup on main once. To pause, set the variable to false and cancel the waiting backup run. See [GitHub wait timers](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#wait-timer).

The ingestion step records its completed UTC hour in GITHUB_ENV. Forecast and dashboard steps use that same hour for the rest of the run. Crossing an hour boundary is allowed, while an expired or future cutoff causes the run to fail. The next check picks up the next completed hour.

## Production storage

The workflows set `AGENTWEATHER_STORAGE=parquet`. The Hopsworks Feature Store catalog resolves three v3 groups and the v2 Forecast Ledger to private HopsFS files. The project SDK downloads the registered files directly. This keeps Spark and the Arrow query service out of the hourly path. Model versions still come from the Hopsworks Model Registry.

For a **new installation** with populated v2 Hudi groups and a v1 ledger, pause concurrent writers and run `python -m agentweather.storage.migrate` once. This registers the copies and leaves the originals in place. Set `AGENTWEATHER_STORAGE=parquet` in your local `.env` before running the commands in the README. The production project has already completed this migration.

Hourly updates reuse existing readings, fetch gaps newest first and recompute five days with 26 hours of rolling context. Daily training checks 28 days. The latest completed hour requires both temperature and AQI. Failed OpenWeather batches fall back to [CAMS via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) where all six input pollutants are available. See the [source rules](DATA_CONTRACT.md#storage).

The workflows serialize writers. Each changed file is staged, downloaded and compared byte for byte before replacing its predecessor. On interruption, the next reader can restore the previous file. Older generations are archived because the deployment key has no delete scope. Check HopsFS storage as the history grows. A future retention policy should preserve the current and previous files and the historical ledger. The runner retries ingestion, agent execution, export and training once on failure.

The job checks out the repository, installs Python dependencies, fetches Islamabad weather and air quality data, and waits for Hopsworks to store raw and derived rows. The four [LangGraph agents](AGENTS.md) then run with the registered champion and commit their outputs to the Forecast Ledger. A concurrency group serializes hourly runs. GitHub stores the API keys as repository secrets. After adding the optional Groq key, enable Verify editor when manually running Hourly ingestion and agents. It can refresh a completed hour once and preserves earlier ledger records. The Hopsworks host and project name are repository variables.

The schedule is controlled by the repository Actions variable AGENTWEATHER_HOURLY_ENABLED. Set it to true to enable scheduled jobs and false to pause them. The Actions page also offers a manual run. No generated data or models are uploaded as GitHub Actions artifacts.

## Dashboard publishing

The hourly workflow on `main` can build the seven public dashboard files from the completed Forecast Ledger and push them to the separate `agentweather-islamabad` repository. The existing GitHub Pages build serves that repository's `main` branch. The export uses the Hopsworks secret, and the separate publish step uses the dashboard credential.

1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) for resource owner `huzaifarahman13`. Select only `agentweather-islamabad` under **Only select repositories**, and set **Contents** to **Read and write**.
2. Store the token as `DASHBOARD_PUBLISH_TOKEN` in the [10PearlsShine Actions secrets](https://github.com/huzaifarahman13/10PearlsShine/settings/secrets/actions).
3. In [Hourly ingestion and agents](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml), run the workflow on `main` once. Check **Publish the dashboard snapshot** and the [public Pages build](https://github.com/huzaifarahman13/agentweather-islamabad/actions). The displayed forecast timestamp comes from the Forecast Ledger. Pages may take a few minutes to serve the update.

The publisher retries temporary Git transport errors from a fresh checkout after 20 and 45 seconds. Each Git command has a 35-second timeout, shortened near the first forecast hour. It stops on authentication errors and preserves newer issues for the same input hour. After publishing, a separate step checks the anonymous Pages response against the exact exported forecast up to 12 times, with 15 seconds between attempts. Git skips identical files. If a newer forecast is already published, the exporter leaves it in place. The [local publish command](../README.md#dashboard) is available for manual updates.

## Cost controls

The public repository uses standard GitHub-hosted Linux runners. The freshness check has a two-minute timeout. Ingestion and training each have a twenty-minute limit and share a concurrency group to avoid overlapping store writes. Drift requests have a 24-hour cooldown. Both jobs reuse the CPU environment cache. Recheck [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) if switching to a private repository or larger runners. Hopsworks Free quotas apply.

## Monitoring and release

| Check | What to look for | If it needs attention |
| --- | --- | --- |
| [Hourly ingestion and agents](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/ingestion.yml) | A scheduled run writes raw observations and features, saves forecasts, then passes **Publish the dashboard snapshot**. | If the public origin is over three hours old and no current run is active, inspect the latest run. Use one manual run to restore freshness while investigating a missed schedule. |
| [Daily and drift training](https://github.com/huzaifarahman13/10PearlsShine/actions/workflows/training.yml) | A scheduled run refreshes input features, compares candidates on the same holdout and records the champion decision. Keeping the incumbent is valid. | Filter the run history by scheduled events and inspect the feature refresh and validation steps. |
| [Public dashboard](https://huzaifarahman13.github.io/agentweather-islamabad/) | The forecast origin advances in PKT, all four views load, and Monitoring shows the current drift checks. | Fewer than 24 matched forecast and observation hours per metric show as insufficient. Record that limitation until enough real pairs arrive. |

## Troubleshooting

**Legacy Hudi jobs report a frozen project quota.** The live Parquet workflow requires filesystem access and a readable registry. A Spark driver rejected with `exceeded quota: frozen` and zero CPU and memory is blocked by provider compute access. Confirm the account state with Hopsworks. Do not re-enable Hudi ingestion on an old snapshot without reconciling newer observations and the ledger.

**Check the app while cloud writes are blocked.** Run `python -m agentweather.demo` for a credential-free reproduction. Use `--live --output reports/generated/live-preview` to test current providers and the readable registry, if configured. Both commands export a local snapshot without publishing or writing to Hopsworks. The live preview has no access to recent ledger history, so forecast-error drift remains unscored. A UI-only deployment can update the archive notice without replacing the production snapshot.

**OpenWeather history times out.** Hourly runs, historical backfills and dry runs share one collector. It requests the newest missing hours first in batches of up to 12, then tries CAMS estimates for remaining gaps. The raw source field distinguishes these estimates from OpenWeather values. If a new completed hour is unavailable, the workflow keeps the previous dashboard snapshot and retries through the next freshness check.

**A legacy Hudi write never finishes.** Open the project’s Jobs view and inspect the affected group's latest offline materialization. A job stuck in `INITIALIZING` with `WAITING_FOR_POD` can prevent a new materialization from starting. Confirm its submission time and worker status. Stop the specific abandoned execution once you have confirmed that it has no active worker, then rerun ingestion. The repair skips timestamps already committed. Confirm that both raw groups and the derived feature group have advanced before relying on the dashboard.


Inspect the failing job step and the Actions summary. A successful ingestion can precede a failed agent run. Rerunning the job refreshes the same provider keys and skips a forecast already committed at that origin. For a missed date, use the ingestion backfill command in the README. Pause the hourly schedule or scheduled training using the corresponding Actions variable if provider capacity runs low. Manually triggered jobs still work when their schedules are paused.

[GitHub runner billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [GitHub scheduling notes](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#scheduled-workflow-delays)

## Delayed training and archive growth

The normal daily trigger is 06:43 PKT. From 06:58 until 12:43 PKT the existing GitHub backup timer checks for a successful or active training run. It can request up to two manual runs in that window. A late scheduled run skips duplicate work after success. Explicit requests and drift training remain independent. Both triggers rely on GitHub Actions, so a platform outage can delay both.

The daily summary lists the total size of completed backup archives and the portion older than seven days. Review storage when this portion is nonzero or total archives reach 100 MB. This is an early warning threshold, not a provider quota. The inventory excludes live tables and recovery copies and never deletes data.
