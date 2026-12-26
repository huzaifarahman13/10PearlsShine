"""Optional Hopsworks Feature Store connection and pandas writer."""
from __future__ import annotations

from dataclasses import dataclass, field
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from typing import Any

import pandas as pd

from agentweather.config import Settings


INGESTION_GROUP_VERSION = 2


def read_query(query):
    """Retry transient Arrow Flight deadlines, including wrapped SDK exceptions."""
    for attempt, timeout in enumerate((30, 60, 90)):
        try:
            return query.read(read_options={"arrow_flight_config": {"timeout": timeout}})
        except Exception as exc:
            cause = exc
            while cause is not None:
                if (isinstance(cause, TimeoutError)
                        or type(cause).__name__ == "FlightTimedOutError"
                        or "deadline exceeded" in str(cause).lower()):
                    break
                cause = cause.__cause__
            if cause is None or attempt == 2:
                raise
            print("Hopsworks read timed out. Retrying with a longer deadline.", flush=True)
            sleep(5 * (attempt + 1))


@dataclass
class PendingWrite:
    job: Any
    retry: Any


class FeatureStoreConfigurationError(RuntimeError):
    """Raised when Hopsworks configuration or SDK is unavailable."""


@dataclass
class HopsworksStore:
    """Small Python-engine wrapper; credentials are read from local env only."""

    project: Any
    feature_store: Any
    _cert_dir: TemporaryDirectory[str] = field(repr=False)

    @classmethod
    def connect(cls, settings: Settings) -> "HopsworksStore":
        if not settings.hopsworks_api_key or not settings.hopsworks_project_name:
            raise FeatureStoreConfigurationError(
                "Set HOPSWORKS_API_KEY and HOPSWORKS_PROJECT_NAME in .env."
            )
        try:
            import hopsworks
        except ImportError as exc:
            raise FeatureStoreConfigurationError(
                "Install the feature-store extra with: pip install -e .[feature-store]"
            ) from exc

        # SDK clients on the same machine share the default certificate path.
        # Give each process its own files so concurrent reads and writes can finish.
        cert_dir = TemporaryDirectory(prefix="agentweather-hopsworks-")
        try:
            project = hopsworks.login(
                host=settings.hopsworks_host,
                project=settings.hopsworks_project_name,
                api_key_value=settings.hopsworks_api_key,
                engine="python",
                hostname_verification=True,
                cert_folder=cert_dir.name,
            )
            feature_store = project.get_feature_store()
        except Exception:
            cert_dir.cleanup()
            raise
        store = cls(project=project, feature_store=feature_store, _cert_dir=cert_dir)
        import os
        if os.getenv("AGENTWEATHER_STORAGE") == "parquet":
            from agentweather.storage.parquet import ParquetStore
            return ParquetStore(store)
        return store

    def write_frame(
        self,
        frame: pd.DataFrame,
        *,
        name: str,
        primary_key: list[str],
        event_time: str = "timestamp_utc",
        description: str,
        version: int = 1,
        online_enabled: bool = False,
        precombine_key: str | None = None,
        wait: bool = True,
    ) -> Any:
        """Create a versioned Hudi group and idempotently upsert a pandas frame."""
        if frame.empty:
            return
        prepared = _prepare_frame(frame)
        missing = set(primary_key).difference(prepared.columns)
        if missing:
            raise ValueError(f"Feature group key columns are missing: {sorted(missing)}")
        if event_time not in prepared.columns:
            raise ValueError(f"Event-time column {event_time!r} is missing.")
        if prepared[primary_key + [event_time]].isna().any().any():
            raise ValueError("Feature group keys and event times must be present.")
        if prepared.duplicated(primary_key).any():
            raise ValueError("Feature group primary keys must be unique within a batch.")
        if precombine_key and precombine_key not in prepared.columns:
            raise ValueError(f"Precombine column {precombine_key!r} is missing.")

        group = self.feature_store.get_or_create_feature_group(
            name=name,
            version=version,
            description=description,
            primary_key=primary_key,
            event_time=event_time,
            time_travel_format="HUDI",
            hudi_precombine_key=precombine_key,
            statistics_config=False,
            online_enabled=online_enabled,
        )
        def submit():
            job, _ = group.insert(prepared, operation="upsert", wait=wait)
            return job

        return submit() if wait else PendingWrite(submit(), submit)

    @staticmethod
    def wait_for_writes(jobs: dict[str, Any], timeout_seconds: int = 300) -> None:
        """Check each submitted Hudi materialization job before returning."""
        pending = jobs.copy()
        deadline = monotonic() + timeout_seconds
        while pending:
            for name, job in list(pending.items()):
                if job is None:
                    raise RuntimeError(f"Hopsworks did not return a write job for {name}.")
                attempt = job if isinstance(job, PendingWrite) else PendingWrite(job, None)
                status = attempt.job.get_final_state()
                if status == "SUCCEEDED":
                    print(f"Hopsworks stored {name}.", flush=True)
                    del pending[name]
                elif status not in {"UNDEFINED", None}:
                    if status == "FAILED" and attempt.retry is not None:
                        print(f"::warning::Retrying failed Hopsworks upsert for {name}.", flush=True)
                        sleep(5)
                        pending[name] = PendingWrite(attempt.retry(), None)
                    else:
                        raise RuntimeError(f"Hopsworks write failed for {name}: {status}.")
            if pending:
                if monotonic() >= deadline:
                    raise TimeoutError("Waiting for Hopsworks writes: " + ", ".join(pending))
                sleep(5)

    def read_frame(self, *, name: str, version: int = 1) -> pd.DataFrame:
        group = self.feature_store.get_feature_group(name=name, version=version)
        return read_query(group)


def _prepare_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Convert pandas extension values to predictable Feature Store columns."""
    result = frame.copy()
    for column in result.columns:
        series = result[column]
        if isinstance(series.dtype, pd.DatetimeTZDtype):
            result[column] = series.dt.tz_convert("UTC").dt.tz_localize(None)
        elif pd.api.types.is_object_dtype(series.dtype):
            non_null = series.dropna()
            if not non_null.empty and all(isinstance(item, (dict, list)) for item in non_null):
                result[column] = series.map(
                    lambda value: str(value) if value is not None else None
                )
            elif not non_null.empty and all(
                isinstance(item, (str, int, float, bool)) for item in non_null
            ):
                result[column] = series
            else:
                result[column] = series.map(
                    lambda value: str(value) if value is not None else None
                )
        elif pd.api.types.is_float_dtype(series.dtype):
            result[column] = series.replace([float("inf"), float("-inf")], float("nan"))
    return result
