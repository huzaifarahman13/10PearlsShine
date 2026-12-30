"""Read-only inventory. Never grant the training workflow delete privileges."""
import datetime as dt
import os
import re

from agentweather.config import Settings
from agentweather.storage.hopsworks import HopsworksStore

ARCHIVE = re.compile(
    r"agentweather_(?:air_raw|weather_raw|hourly|forecast_ledger)\.parquet\.[a-f0-9]{32}\.archive"
)


class Listing:
    @classmethod
    def from_response_json(cls, data):
        return [item["attributes"] for item in data["items"]]


def inventory(store):
    path = store.project.name + "_Training_Datasets/agentweather"
    offset = 0
    while True:
        count, entries = store.api._list_dataset_path(path, Listing, offset=offset, limit=500)
        yield from entries
        offset += len(entries)
        if offset >= count:
            break
        if not entries:
            raise RuntimeError("Incomplete storage listing")


def summarize(rows, now):
    cutoff = now - dt.timedelta(days=7)
    archives = [r for r in rows if not r["dir"] and not r["underConstruction"]
                and ARCHIVE.fullmatch(r["name"])]
    old = [r for r in archives if dt.datetime.fromisoformat(
        r["modificationTime"].replace("Z", "+00:00")) < cutoff]
    return len(archives), sum(r["size"] for r in archives), len(old), sum(r["size"] for r in old)


def main():
    store = HopsworksStore.connect(Settings.from_env())
    totals = summarize(list(inventory(store)), dt.datetime.now(dt.timezone.utc))
    count, size, old, reclaim = totals
    message = (f"Hopsworks archives: {count} files, {size / 1e6:.1f} MB. "
               f"Over seven days old: {old} files, {reclaim / 1e6:.1f} MB. "
               "Read-only preview. Current and recovery files excluded.")
    print(message)
    if old or size >= 100_000_000:
        print("::warning title=Review Hopsworks archive storage::" + message)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as file:
            print(message, file=file)


if __name__ == "__main__":
    main()
