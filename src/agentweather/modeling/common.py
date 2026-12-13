"""Shared model inputs, multi-hour targets, and validation scoring."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from agentweather.dataset import METRICS


HORIZON = 24
LOOKBACK = 24
LEADS = np.arange(1, HORIZON + 1)
DIRECTION = list(METRICS).index("wind_direction_deg")
ENCODED_WIDTH = len(METRICS) + 1


def encode(values: np.ndarray) -> np.ndarray:
    """Represent compass headings as sine and cosine for modeling."""
    angle = np.deg2rad(values[..., DIRECTION])
    return np.concatenate((
        values[..., :DIRECTION], np.sin(angle)[..., None], np.cos(angle)[..., None],
        values[..., DIRECTION + 1:],
    ), axis=-1)


def decode(values: np.ndarray) -> np.ndarray:
    angle = np.rad2deg(np.arctan2(values[..., DIRECTION], values[..., DIRECTION + 1])) % 360
    decoded = np.concatenate((values[..., :DIRECTION], angle[..., None], values[..., DIRECTION + 2:]), axis=-1)
    bounds = {
        "aqi_openweather_1_5": (1, 5),
        "humidity_pct": (0, 100),
        "rain_probability_pct": (0, 100),
        "precipitation_mm": (0, np.inf),
        "uv_index": (0, np.inf),
        "wind_speed_kmh": (0, np.inf),
    }
    for index, field in enumerate(METRICS):
        if field in bounds:
            decoded[..., index] = np.clip(decoded[..., index], *bounds[field])
    return decoded


def target_hours(origins: np.ndarray) -> np.ndarray:
    return origins[:, None] + LEADS


def previous_day(observed: np.ndarray, origins: np.ndarray) -> np.ndarray:
    """Read the value at the same target hour on the previous day."""
    return observed[target_hours(origins) - HORIZON]


def _numeric_inputs(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    angle = np.deg2rad(data.pop("wind_direction_deg"))
    data["wind_direction_sin"] = np.sin(angle)
    data["wind_direction_cos"] = np.cos(angle)
    return data


@dataclass
class InputTransform:
    columns: list[str]
    imputer: SimpleImputer
    scaler: StandardScaler

    @classmethod
    def fit(cls, frame: pd.DataFrame) -> InputTransform:
        inputs = _numeric_inputs(frame)
        imputer = SimpleImputer(strategy="median", keep_empty_features=True)
        values = imputer.fit_transform(inputs)
        return cls(inputs.columns.to_list(), imputer, StandardScaler().fit(values))

    def apply(self, frame: pd.DataFrame) -> np.ndarray:
        inputs = _numeric_inputs(frame)
        return self.scaler.transform(self.imputer.transform(inputs[self.columns]))


def score(
    observed: np.ndarray,
    predictions: dict[str, np.ndarray],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Compare each model on the same observed/baseline pairs."""
    baseline = predictions["previous_day"]
    common = np.isfinite(observed) & np.isfinite(baseline)
    overall = []
    by_lead = []
    for model, predicted in predictions.items():
        if predicted.shape != observed.shape or not np.isfinite(predicted[common]).all():
            raise ValueError(f"{model} did not return a prediction for every comparable label.")
        for index, field in enumerate(METRICS):
            true = observed[..., index]
            estimate = predicted[..., index]
            valid = common[..., index]
            direction = index == DIRECTION
            overall.append({
                "model": model, "metric": field,
                **_metrics(true[valid], estimate[valid], direction),
            })
            for step, lead in enumerate(LEADS):
                mask = valid[:, step]
                by_lead.append({
                    "model": model, "metric": field, "horizon_hours": int(lead),
                    **_metrics(true[mask, step], estimate[mask, step], direction),
                })
    summary = pd.DataFrame(overall)
    rmse = summary.pivot(index="metric", columns="model", values="rmse")
    reference = rmse.loc[rmse["previous_day"].gt(0), "previous_day"]
    if reference.empty:
        raise ValueError("At least one baseline RMSE must be positive to rank candidates.")
    ratios = rmse.loc[reference.index].div(reference, axis=0).mean()
    return summary, pd.DataFrame(by_lead), {name: float(value) for name, value in ratios.items()}


def _metrics(actual: np.ndarray, predicted: np.ndarray, angular: bool) -> dict[str, float | int]:
    if actual.size == 0:
        return {"n": 0, "rmse": np.nan, "mae": np.nan, "r2": np.nan}
    residual = predicted - actual
    if angular:
        residual = (residual + 180) % 360 - 180
        center = np.rad2deg(np.angle(np.exp(1j * np.deg2rad(actual)).mean()))
        spread = (actual - center + 180) % 360 - 180
    else:
        spread = actual - actual.mean()
    squared = float(np.dot(residual, residual))
    variance = float(np.dot(spread, spread))
    return {
        "n": actual.size, "rmse": np.sqrt(squared / actual.size), "mae": np.abs(residual).mean(),
        "r2": 1 - squared / variance if actual.size >= 2 and variance > 0 else np.nan,
    }
