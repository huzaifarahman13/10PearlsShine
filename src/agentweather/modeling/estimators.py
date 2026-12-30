"""Statistical, regularized linear, and recurrent 24-hour forecast models."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from statsmodels.tsa.statespace.sarimax import SARIMAX
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from agentweather.dataset import HourlyData
from agentweather.modeling.common import (
    ENCODED_WIDTH, HORIZON, LEADS, LOOKBACK, InputTransform, decode, encode, target_hours,
)


def _daily_design(hours: pd.DatetimeIndex, timezone: str) -> np.ndarray:
    local_hour = hours.tz_convert(timezone).hour.to_numpy()
    angle = 2 * np.pi * local_hour / 24
    return np.column_stack((np.ones(len(hours)), np.sin(angle), np.cos(angle),
                            np.sin(2 * angle), np.cos(2 * angle)))


def _sarimax(values: np.ndarray, calendar: np.ndarray) -> SARIMAX:
    return SARIMAX(values, exog=calendar, order=(1, 0, 0), trend="n")


@dataclass
class SarimaxForecast:
    """Fit calendar regression with an AR(1) state separately for each channel."""
    parameters: list[np.ndarray]
    timezone: str
    # Older registry bundles retain their original AR-only prediction path.
    adapt_temperature: bool = False
    rain_centers: tuple | None = None
    recent_profile: bool = False
    correction: Ridge | None = None

    def adjust_temperature(self, history, origins, design, residual):
        """Blend yesterday with a calendar curve shifted by the past day's mean anomaly."""
        if not self.adapt_temperature:
            return residual
        index = history.columns.get_loc("temperature_c")
        calendar = design[:len(history)] @ self.parameters[index][:5]
        anomaly = history["temperature_c"].to_numpy() - calendar
        offset = pd.Series(anomaly).rolling(24, min_periods=12).mean().to_numpy()[origins, None]
        yesterday = anomaly[target_hours(origins) - 24]
        adjustment = (offset + yesterday) / 2
        return np.where(np.isfinite(adjustment), adjustment, residual)

    def profile(self, values, origins, channel, fallback):
        """Use the last five matching hours only. Compass channels are unit-vector components."""
        if not self.recent_profile or channel not in (5, 7, 8):
            return fallback
        indices = target_hours(origins)[..., None] - 24 * np.arange(1, 6)
        past = np.where(indices >= 0, values[np.maximum(indices, 0)], np.nan)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            estimate = (np.nanmedian if channel == 5 else np.nanmean)(past, axis=-1)
        if channel != 5:
            estimate = (estimate + fallback) / 2
        return np.where(np.isfinite(past).sum(axis=-1) >= 3, estimate, fallback)

    def rain_curve(self, history, origins, field):
        """Shrink recent wet spells toward training climate, without fitting a daily storm cycle."""
        amount = field == "precipitation_mm"
        center = self.rain_centers[0 if amount else 1]
        probability = history.rain_probability_pct.ffill(limit=2).to_numpy()[origins, None]
        current = np.where(np.isfinite(probability), probability, self.rain_centers[1])
        # Use occurrence probability times a conservative event depth. A single
        # extreme shower should not propagate across the next day's forecast.
        if amount:
            current = current * self.rain_centers[2] / 100
            # Retain intensity information for storms above the training upper quartile.
            last = history.precipitation_mm.to_numpy()[origins, None]
            excess = np.maximum(np.nan_to_num(last) - self.rain_centers[3], 0)
            return center + (current - center) * np.exp(-LEADS / 4.0) + excess * np.exp(-LEADS)
        return center + (current - center) * np.exp(-LEADS / 4.0)

    @classmethod
    def fit(cls, data: HourlyData, split: int, timezone: str) -> SarimaxForecast:
        train = data.observed.iloc[:split]
        design = _daily_design(train.index, timezone)
        params = []
        for column in encode(train.to_numpy()).T:
            fit = _sarimax(column, design).fit(disp=False, maxiter=150)
            params.append(np.asarray(fit.params))
        wet = train.precipitation_mm.where(train.precipitation_mm > 0).dropna()
        depth = float(wet.quantile(0.25)) if len(wet) else 0.
        probability = float(train.rain_probability_pct.mean())
        centers = (depth * probability / 100, probability, depth, float(wet.quantile(0.75)) if len(wet) else 0.)
        from agentweather.modeling.guidance import fit as fit_guidance
        return cls(params, timezone, adapt_temperature=True, rain_centers=centers,
                   recent_profile=True, correction=fit_guidance(data.guidance, train))

    def predict(self, data: HourlyData, origins: np.ndarray) -> np.ndarray:
        # With an AR(1) residual the h-step forecast is the calendar mean plus
        # the filtered residual at the origin decayed by the AR coefficient.
        history = data.observed
        hours = pd.date_range(history.index[0], periods=len(history) + HORIZON, freq="h")
        design = _daily_design(hours, self.timezone)
        targets = design[target_hours(origins)]
        output = []
        for values, params in zip(encode(history.to_numpy()).T, self.parameters, strict=True):
            if self.rain_centers is not None and len(output) in (2, 3):
                output.append(self.rain_curve(history, origins, history.columns[len(output)]))
                continue
            model = _sarimax(values, design[:len(history)])
            state = model.filter(params).filtered_state[0, origins]
            future_mean = targets @ params[:design.shape[1]]
            phi = params[design.shape[1]]
            residual = state[:, None] * (phi ** LEADS)
            if len(output) == history.columns.get_loc("temperature_c"):
                residual = self.adjust_temperature(history, origins, design, residual)
            output.append(self.profile(values, origins, len(output), future_mean + residual))
        from agentweather.modeling.guidance import adjust
        valid_times = hours[target_hours(origins).ravel()]
        return adjust(self.correction, data.guidance, valid_times, decode(np.stack(output, axis=-1)))


@dataclass
class RidgeForecast:
    """Fit one regularized regression per target channel and forecast horizon."""
    transform: InputTransform
    weights: np.ndarray
    intercepts: np.ndarray

    @classmethod
    def fit(cls, data: HourlyData, train: np.ndarray, split: int) -> RidgeForecast:
        transform = InputTransform.fit(data.features.iloc[:split])
        X = transform.apply(data.features.iloc[train])
        labels = encode(data.observed.to_numpy())[target_hours(train)]
        coefficients = np.empty((HORIZON, ENCODED_WIDTH, X.shape[-1]))
        offsets = np.empty((HORIZON, ENCODED_WIDTH))
        for step in range(HORIZON):
            for index in range(ENCODED_WIDTH):
                target = labels[:, step, index]
                valid = np.isfinite(target)
                if valid.sum() < 2:
                    raise ValueError("Ridge needs two observed labels per metric and horizon.")
                model = Ridge(alpha=10).fit(X[valid], target[valid])
                coefficients[step, index] = model.coef_
                offsets[step, index] = model.intercept_
        return cls(transform, coefficients, offsets)

    def predict(self, data: HourlyData, origins: np.ndarray) -> np.ndarray:
        inputs = self.transform.apply(data.features.iloc[origins])
        return decode(np.einsum("nf,hmf->nhm", inputs, self.weights) + self.intercepts)


class RecurrentNetwork(nn.Module):
    def __init__(self, width: int) -> None:
        super().__init__()
        self.recurrent = nn.LSTM(width, 32, batch_first=True)
        self.head = nn.Linear(32, HORIZON * ENCODED_WIDTH)

    def forward(self, sequence: torch.Tensor) -> torch.Tensor:
        output, _ = self.recurrent(sequence)
        return self.head(output[:, -1]).reshape(-1, HORIZON, ENCODED_WIDTH)


def _sequences(features: np.ndarray, origins: np.ndarray) -> torch.Tensor:
    start = origins[:, None] - LOOKBACK + 1
    return torch.from_numpy(features[start + np.arange(LOOKBACK)].astype(np.float32))


@dataclass
class LstmForecast:
    """Predict 24 hours from the preceding 24 feature rows."""
    transform: InputTransform
    mean: np.ndarray
    scale: np.ndarray
    net: RecurrentNetwork

    @classmethod
    def fit(cls, data: HourlyData, train: np.ndarray, split: int) -> LstmForecast:
        torch.manual_seed(42)
        torch.set_num_threads(2)
        transform = InputTransform.fit(data.features.iloc[:split])
        features = transform.apply(data.features.iloc[:split])
        all_labels = encode(data.observed.iloc[:split].to_numpy())
        mean = np.nanmean(all_labels, axis=0)
        scale = np.nanstd(all_labels, axis=0)
        if not np.isfinite(mean).all():
            raise ValueError("Every target channel needs observed training labels.")
        scale = np.where(scale > 1e-6, scale, 1)
        labels = (all_labels[target_hours(train)] - mean) / scale
        valid = np.isfinite(labels)
        targets = torch.from_numpy(np.where(valid, labels, 0).astype(np.float32))
        batches = DataLoader(
            TensorDataset(_sequences(features, train), targets, torch.from_numpy(valid)),
            batch_size=32, shuffle=True, generator=torch.Generator().manual_seed(42),
        )
        net = RecurrentNetwork(features.shape[-1])
        optimizer = torch.optim.AdamW(net.parameters(), lr=0.002)
        for _ in range(20):
            for X, y, mask in batches:
                optimizer.zero_grad()
                error = (net(X) - y).square()
                loss = (error * mask).sum() / mask.sum().clamp_min(1)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 1)
                optimizer.step()
        return cls(transform, mean, scale, net.eval())

    def predict(self, data: HourlyData, origins: np.ndarray) -> np.ndarray:
        features = self.transform.apply(data.features)
        with torch.inference_mode():
            output = self.net(_sequences(features, origins)).numpy()
        return decode(output * self.scale + self.mean)
