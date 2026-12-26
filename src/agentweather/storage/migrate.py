"""One-time migration from populated Hudi groups. Existing groups stay intact."""
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from agentweather.config import Settings
from agentweather.storage.hopsworks import HopsworksStore
from agentweather.storage.parquet import ParquetStore


def migrate(store):
    from hsfs.feature import Feature
    fs = store.feature_store
    api = store.project.get_dataset_api()
    dataset = store.project.name + "_Training_Datasets"
    connector = fs.get_data_source(dataset).storage_connector
    root = dataset + "/agentweather"
    if not api.exists(root):
        api.mkdir(root)
    for suffix in ("weather_raw", "air_raw", "hourly", "forecast_ledger"):
        name = "agentweather_" + suffix
        version = 2 if suffix == "forecast_ledger" else 3
        if any(g.version == version for g in fs.get_external_feature_groups(name)):
            print("Already registered", name, version)
            continue
        old = fs.get_feature_group(name, version=version - 1)
        rows = store.read_frame(name=name, version=version - 1)
        if rows.empty or rows.duplicated(old.primary_key).any():
            raise ValueError(f"Check original records in {name}.")
        with TemporaryDirectory() as folder:
            path = Path(folder) / (name + ".parquet")
            rows.to_parquet(path, index=False)
            remote = root + "/" + path.name
            if not api.exists(remote):
                api.upload(str(path), root)
            copy = api.download(remote, str(Path(folder) / "check.parquet"))
            keys = old.primary_key
            pd.testing.assert_frame_equal(
                rows.sort_values(keys).reset_index(drop=True),
                pd.read_parquet(copy).sort_values(keys).reset_index(drop=True),
            )
            group = fs.create_external_feature_group(
                name=name, version=version, storage_connector=connector, data_format="parquet",
                description=f"Islamabad hourly {suffix} in HopsFS Parquet",
                path="agentweather/" + path.name, primary_key=keys, event_time=old.event_time,
                features=[Feature(f.name, f.type) for f in old.columns], statistics_config=False,
            )
            group.save()
            print("Registered", name, version, len(rows))


if __name__ == "__main__":
    store = HopsworksStore.connect(Settings.from_env())
    migrate(store.connection if isinstance(store, ParquetStore) else store)
