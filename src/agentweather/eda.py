"""Explore coverage, distributions, and daily patterns in the raw targets."""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from agentweather.config import Settings
from agentweather.dataset import METRICS, load_hourly


def _mean_angle(degrees: pd.Series) -> float:
    angles = np.deg2rad(degrees.dropna().to_numpy())
    if not angles.size:
        return np.nan
    vector = np.exp(1j * angles).mean()
    return float(np.rad2deg(np.angle(vector)) % 360) if abs(vector) > 1e-6 else np.nan


def coverage_summary(raw: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for metric, (label, unit) in METRICS.items():
        series = raw[metric]
        pairs = series.notna() & series.shift(24).notna()
        angular = metric == "wind_direction_deg"
        lag = np.cos(np.deg2rad(series - series.shift(24))).mean() if angular else series.autocorr(24)
        rows.append({
            "field": metric, "metric": label, "unit": unit,
            "observed": series.count(), "missing": series.isna().sum(),
            "missing_pct": 100 * series.isna().mean(), "lag_24_pairs": pairs.sum(),
            "mean": _mean_angle(series) if angular else series.mean(),
            "min": None if angular else series.min(), "median": None if angular else series.median(),
            "p95": None if angular else series.quantile(0.95), "max": None if angular else series.max(),
            "zero_pct": None if angular else 100 * series.dropna().eq(0).mean(),
            "lag_24_similarity": lag,
        })
    return pd.DataFrame(rows)


def make_plots(raw: pd.DataFrame, timezone: str, output: Path) -> None:
    local = raw.tz_convert(timezone)
    summaries = (("timeseries", "Hourly Islamabad readings"),
                 ("distributions", "Distribution of available readings"),
                 ("daily_patterns", "Typical daily pattern in Islamabad"))
    for mode, title in summaries:
        fig, axes = plt.subplots(4, 2, figsize=(11, 10), constrained_layout=True)
        for index, (field, (label, unit)) in enumerate(METRICS.items()):
            ax = axes.flat[index]
            series = local[field]
            angular = field == "wind_direction_deg"
            ax.set_title(f"{label} ({unit})", loc="left", fontsize=11)
            if mode == "timeseries":
                if angular:
                    ax.scatter(series.index, series, s=4, color="#354e7f", alpha=0.65)
                else:
                    ax.plot(series.index, series, color="#24686b", linewidth=0.85)
                ax.xaxis.set_major_locator(mdates.AutoDateLocator(tz=local.index.tz, maxticks=6))
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d", tz=local.index.tz))
            elif mode == "distributions":
                if angular:
                    ax.hist(series.dropna() % 360, bins=np.linspace(0, 360, 17), color="#354e7f")
                    ax.set_xticks([0, 90, 180, 270, 360])
                elif field == "aqi_openweather_1_5":
                    ax.hist(series.dropna(), bins=np.arange(0.5, 6.5), color="#24686b")
                    ax.set_xticks(range(1, 6))
                else:
                    ax.hist(series.dropna(), bins=18, color="#24686b")
                ax.set_ylabel("Hours")
            else:
                groups = series.groupby(series.index.hour)
                if angular:
                    mean = groups.apply(_mean_angle)
                    ax.scatter(mean.index, mean, s=14, color="#354e7f")
                else:
                    median = groups.median()
                    ax.plot(median.index, median, color="#24686b", marker=".", linewidth=1.2)
                    ax.fill_between(median.index, groups.quantile(0.25), groups.quantile(0.75),
                                    color="#8cb7b0", alpha=0.4)
                if field in {"precipitation_mm", "rain_probability_pct"}:
                    mean = groups.mean()
                    ax.plot(mean.index, mean, color="#a64d38", linestyle="--", label="Mean")
                    ax.legend(frameon=False, fontsize=8)
                    ax.set_ylim(bottom=0)
                ax.set_xticks([0, 4, 8, 12, 16, 20, 23])
                ax.set_xlabel("Islamabad hour")
            if angular and mode != "distributions":
                ax.set_ylim(0, 360)
                ax.set_yticks([0, 90, 180, 270, 360])
            ax.grid(axis="y", alpha=0.18)
        fig.suptitle(title, fontsize=17)
        fig.savefig(output / f"{mode}.png", dpi=140)
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path("reports/generated/eda"))
    args = parser.parse_args()
    settings = Settings.from_env()
    data = load_hourly(args.start, args.end, settings=settings)
    args.output.mkdir(parents=True, exist_ok=True)
    summary = coverage_summary(data.observed)
    summary.to_csv(args.output / "coverage.csv", index=False, float_format="%.4f")
    data.observed.drop(columns="wind_direction_deg").corr(min_periods=24).to_csv(
        args.output / "correlations.csv", float_format="%.4f"
    )
    make_plots(data.observed, settings.city_timezone, args.output)
    print(f"EDA covered {len(data.observed)} UTC hours. Output: {args.output}")
    print(summary[["metric", "observed", "missing", "lag_24_similarity"]].to_string(index=False))


if __name__ == "__main__":
    main()
