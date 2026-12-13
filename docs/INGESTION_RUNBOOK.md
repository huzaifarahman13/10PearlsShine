# Hourly GitHub Actions ingestion

The workflow runs at minute 17 of each hour, in UTC and Islamabad local time. GitHub may delay scheduled starts. Ingestion refreshes three completed hours to recover an occasional missed run. For longer gaps, use the local backfill command.

The job checks out the private repository, installs Python dependencies, fetches Islamabad weather and air quality data, and waits for Hopsworks to store raw and derived rows. A concurrency group serializes workflow runs. GitHub stores the two API keys as repository secrets. The Hopsworks host and project name are repository variables.

The schedule is controlled by the repository Actions variable AGENTWEATHER_HOURLY_ENABLED. Set it to true to enable scheduled jobs and false to pause them. The Actions page also offers a manual run. No generated data or models are uploaded as GitHub Actions artifacts.

The job uses the one core ubuntu-slim runner with a seven minute timeout. At the published rate of $0.002/minute, 744 seven minute jobs use about $10.42 of the GitHub Free account's $12 included monthly compute allowance. Other workflows and manual runs draw from the same account balance. Verify there is no payment method or that a hard budget blocks overages before enabling a schedule.

[GitHub runner billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [GitHub scheduling notes](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#scheduled-workflow-delays)
