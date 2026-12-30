"""Preserve direct leads and extend only the tail lost to publication latency."""
import numpy as np
import pandas as pd

from agentweather.dataset import HourlyData, METRICS
from agentweather.ingestion.features import add_rolling_features, add_time_features


def window_start(origin, now):
    # Leave time for the ledger commit and Pages deployment near the hour.
    return max(origin, (now + pd.Timedelta(minutes=5)).floor("h")) + pd.Timedelta(hours=1)


def segments(model, data, start, timezone):
    hour = pd.Timedelta(hours=1)
    skip = (start - data.features.index[-1]) // hour - 1
    if not 0 <= skip <= 4:
        raise ValueError("Stale data. Refresh ingestion before forecasting.")
    for step in range(skip + 1):
        y = model.predict(data, np.array([len(data.features) - 1]))
        if y.shape != (1, 24, len(METRICS)) or not np.isfinite(y).all():
            raise ValueError("Incomplete forecast from the registered model.")
        times = pd.date_range(data.features.index[-1] + hour, periods=24, freq="h")
        frame = pd.DataFrame(y[0], index=times, columns=list(METRICS))
        if not step or step == skip:
            yield data, frame, (slice(skip, None) if not step else slice(-skip, None))
        if step < skip:
            # Only the temporary inference copy gets projected readings.
            observed = pd.concat([data.observed, frame.iloc[:1]])
            features = data.features.reindex(observed.index)
            features.loc[times[0], list(METRICS)] = y[0, 0]
            inputs = features.rename_axis("timestamp").reset_index()
            derived = add_rolling_features(add_time_features(inputs, timezone)).set_index("timestamp")
            features.loc[times[0]] = derived.loc[times[0], features.columns]
            data = HourlyData(features, observed, guidance=data.guidance)
