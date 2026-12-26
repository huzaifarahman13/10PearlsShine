"""Read the project's trusted champion and its validation reference."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from agentweather.dataset import METRICS
from agentweather.storage.hopsworks import HopsworksStore, INGESTION_GROUP_VERSION


@dataclass
class Champion:
    version: int
    model: Any
    manifest: dict
    monitoring: dict | None

    @property
    def family(self) -> str:
        return self.manifest["family"]

    def check_holdout(self, start: pd.Timestamp) -> None:
        if pd.Timestamp(self.manifest["training_end_utc"]) >= start:
            raise ValueError("The incumbent trained on part of this holdout. Use a later window.")


def load_champion(store: HopsworksStore, version: int | None = None) -> Champion | None:
    registry = store.project.get_model_registry()
    versions = registry.get_models("agentweather_champion")
    if version is not None:
        versions = [m for m in versions if int(m.version) == version]
    if not versions:
        return None
    chosen = max(versions, key=lambda item: item.version)
    folder = Path(chosen.download())
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["metric_fields"] != list(METRICS)
            or manifest["feature_group_version"] not in (INGESTION_GROUP_VERSION, 3)):
        raise ValueError("The champion needs a different feature or target schema.")
    reference = folder / "monitoring.json"
    monitoring = json.loads(reference.read_text(encoding="utf-8")) if reference.exists() else None
    if (folder / "validation.csv").exists():
        manifest["validation"] = json.loads(pd.read_csv(folder / "validation.csv").to_json(orient="records"))
    if monitoring and (folder / "horizons.csv").exists():
        monitoring["lead_rmse"] = lead_errors(folder / "horizons.csv")
    # Only load artifacts from this project's controlled Model Registry.
    return Champion(int(chosen.version), joblib.load(folder / "model.joblib"), manifest, monitoring)


def lead_errors(path):
    scores = pd.read_csv(path)
    return {(int(row.horizon_hours), row.metric): float(row.rmse)
            for row in scores.itertuples() if pd.notna(row.rmse)}


def monitoring_reference(features: pd.DataFrame, scores: pd.DataFrame, family: str) -> dict:
    """Preserve the original feature distribution and +24h error of a promoted model."""
    by_metric = scores.loc[(scores.model == family) & (scores.horizon_hours == 24)]
    return {
        "features": {field: features[field].dropna().tolist() for field in METRICS},
        "rmse_24h": {
            row.metric: float(row.rmse) for row in by_metric.itertuples() if pd.notna(row.rmse)
        },
    }
