"""Catch a late daily trigger without suppressing explicit or drift requests."""
import datetime as dt
import json
import os
import subprocess
import sys

UTC = dt.timezone.utc


def decision(now, runs, *, timer, current_id=0):
    today = now.replace(hour=1, minute=43, second=0, microsecond=0)
    if timer and not today + dt.timedelta(minutes=15) <= now < today + dt.timedelta(hours=6):
        return "outside window"
    relevant = [r for r in runs if r["id"] != current_id and r["head_branch"] == "main"
                and r["event"] in ("workflow_dispatch", "schedule")
                and dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= today]
    if any(r["conclusion"] == "success" for r in relevant):
        return "already trained"
    if timer and any(r["status"] != "completed" for r in relevant):
        return "already running"
    if timer and sum(r["event"] == "workflow_dispatch" for r in relevant) >= 2:
        return "retry budget reached"
    return "run"


def main(mode):
    timer = mode == "timer"
    now = dt.datetime.now(UTC)
    repo = os.environ["GITHUB_REPOSITORY"]
    action = decision(now, [], timer=timer)
    if action == "run":
        try:
            query = f"repos/{repo}/actions/workflows/training.yml/runs?branch=main&per_page=30"
            runs = json.loads(subprocess.check_output(["gh", "api", query], timeout=15))["workflow_runs"]
            action = decision(now, runs, timer=timer, current_id=int(os.environ["GITHUB_RUN_ID"]))
        except (subprocess.SubprocessError, ValueError, KeyError, OSError):
            if timer:
                raise
            print("::warning::Could not inspect earlier runs. Keeping the normal daily training.")
    print("Daily training decision", action)
    if timer and action == "run":
        subprocess.run(["gh", "workflow", "run", "training.yml", "--repo", repo, "--ref", "main"],
                       check=True, timeout=20)
    if not timer:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("skip=" + str(action != "run").lower(), file=out)


if __name__ == "__main__":
    main(sys.argv[1])
