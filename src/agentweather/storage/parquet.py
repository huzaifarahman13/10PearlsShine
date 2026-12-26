"""Single-writer Hopsworks external groups backed by private Parquet files."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pandas as pd


class ParquetStore:
    """Resolve locations from the Feature Store. Keep one verified previous file."""

    group_version = 3

    def __init__(self, store):
        self.connection = store
        self.project = store.project
        self.api = self.project.get_dataset_api()
        self.cache = {}
        self.paths = {}

    def _path(self, name):
        if name not in self.paths:
            version = 2 if name == "agentweather_forecast_ledger" else 3
            groups = self.connection.feature_store.get_external_feature_groups(name)
            group = next((g for g in groups if g.name == name and g.version == version), None)
            if group is None:
                raise RuntimeError(f"Missing external group {name} v{version}. Run migration first.")
            dataset = self.project.name + "_Training_Datasets"
            path = f"{dataset}/agentweather/{name}.parquet"
            if group.location != f"/Projects/{self.project.name}/{path}":
                raise RuntimeError(f"Unexpected feature group location for {name}.")
            self.paths[name] = path
        return self.paths[name]

    def read_frame(self, *, name, version=1):
        if name not in self.cache:
            path = self._path(name)
            with TemporaryDirectory() as folder:
                if not self.api.exists(path):
                    if not self.api.exists(path + ".previous"):
                        raise RuntimeError(f"Missing {name} and its recovery copy.")
                    print(f"::warning::Recovering interrupted replacement of {name}.")
                    self.api.copy(path + ".previous", path)
                local = self.api.download(path, folder)
                self.cache[name] = pd.read_parquet(local)
        return self.cache[name].copy()

    def write_frame(self, frame, *, name, primary_key, **kwargs):
        old = self.read_frame(name=name)
        if set(frame) != set(old) or frame.empty:
            raise ValueError(f"Invalid schema or empty input for {name}.")
        if frame[primary_key].isna().any().any() or frame.duplicated(primary_key).any():
            raise ValueError(f"Invalid keys for {name}.")
        rows = pd.concat([old, frame[old.columns]], ignore_index=True)
        rows = rows.drop_duplicates(primary_key, keep="last").reset_index(drop=True)
        path = self._path(name)
        # The Actions store concurrency group serializes writers. Stage and
        # read back the upload before retiring the prior committed generation.
        with TemporaryDirectory() as folder:
            run_id = uuid4().hex
            staged = Path(folder) / f"{name}.{run_id}.next"
            rows.to_parquet(staged, compression="zstd", index=False,
                            coerce_timestamps="us", allow_truncated_timestamps=True)
            parent = path.rsplit("/", 1)[0]
            remote = parent + "/" + staged.name
            self.api.upload(str(staged), parent)
            check = self.api.download(remote, str(Path(folder) / "check.parquet"))
            if Path(check).read_bytes() != staged.read_bytes():
                raise IOError(f"Incomplete upload of {name}.")
            previous = path + ".previous"
            if self.api.exists(previous):
                # The CI credential needs no permission to delete project files.
                self.api.move(previous, f"{path}.{run_id}.archive")
            self.api.move(path, previous)
            self.api.move(remote, path)
            self.cache[name] = pd.read_parquet(check)
        print(f"Hopsworks verified {name} ({len(rows)} rows).", flush=True)
        return name

    @staticmethod
    def wait_for_writes(jobs):
        # Unlike the asynchronous Hudi writer, each write above is synchronous.
        if any(name != result for name, result in jobs.items()):
            raise RuntimeError("Unconfirmed HopsFS commit.")
