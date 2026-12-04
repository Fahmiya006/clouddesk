"""Spike detection for CPU / memory. Pure functions: numbers in, spikes out (no database).

Two methods:

* Z-score: how many "standard deviations" a value is above the server's normal level.
  A value 3+ deviations above the average is very unusual, so we call it a spike.
* Isolation Forest (scikit-learn): builds many random decision trees. Unusual points
  are easy to separate from the rest, so they end up near the top of the trees.
  It looks at CPU and memory TOGETHER, so it also catches odd combinations.

Both only report spikes UP (a quiet server is not a problem), and ignore tiny wiggles
on idle servers (the peak must be at least MIN_DELTA points above normal).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

Method = Literal["zscore", "isolation_forest"]

Z_THRESHOLD = 3.0
MIN_POINTS = 12  # below this there's not enough history to know what "normal" is
MIN_DELTA = 10.0  # percentage points above normal before a spike is worth reporting
CONTAMINATION = 0.02  # Isolation Forest: expect about 2% of points to be unusual
RANDOM_STATE = 42  # fixed seed: same data -> same answer, every time


@dataclass
class Spike:
    metric: str
    start: datetime
    end: datetime
    peak: float
    baseline: float  # the server's normal level (median) for this metric
    score: float  # Z-score of the peak (how unusual it was)


def zscore_mask(values: pd.Series, threshold: float = Z_THRESHOLD) -> pd.Series:
    """True where a value is `threshold` standard deviations ABOVE the mean."""
    values = values.astype(float)
    std = values.std(ddof=0)
    if len(values.dropna()) < MIN_POINTS or not std or np.isnan(std):
        return pd.Series(False, index=values.index)
    z = (values - values.mean()) / std
    return (z >= threshold).fillna(False)


def isolation_forest_mask(frame: pd.DataFrame, contamination: float = CONTAMINATION) -> pd.Series:
    """True for rows the forest finds unusual. `frame` has one column per metric."""
    clean = frame.dropna()
    mask = pd.Series(False, index=frame.index)
    if len(clean) < MIN_POINTS or (clean.std(ddof=0) == 0).all():
        return mask
    model = IsolationForest(contamination=contamination, random_state=RANDOM_STATE)
    labels = model.fit_predict(clean.to_numpy())  # -1 = unusual, 1 = normal
    mask.loc[clean.index] = labels == -1
    return mask


def _group(times: pd.Series, mask: pd.Series) -> list[tuple[int, int]]:
    """Turn a True/False mask into (first, last) positions of each run of Trues."""
    runs, start = [], None
    flags = mask.to_numpy()
    for i, flag in enumerate(flags):
        if flag and start is None:
            start = i
        if not flag and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(flags) - 1))
    return runs


def detect_spikes(
    frame: pd.DataFrame,
    metrics: tuple[str, ...] = ("cpu_percent", "memory_percent"),
    method: Method = "zscore",
) -> list[Spike]:
    """Find spikes in a time-ordered frame with a 't' column plus one column per metric."""
    if frame.empty:
        return []
    frame = frame.sort_values("t").reset_index(drop=True)
    present = [m for m in metrics if m in frame and frame[m].notna().any()]
    forest = isolation_forest_mask(frame[present]) if method == "isolation_forest" else None

    spikes: list[Spike] = []
    for metric in present:
        values = frame[metric].astype(float)
        if forest is not None:
            mask = forest & (values > values.median())  # only the "too high" side
        else:
            mask = zscore_mask(values)
        if not mask.any():
            continue
        baseline = float(values.median())
        mean, std = values.mean(), values.std(ddof=0) or 1.0
        for first, last in _group(frame["t"], mask):
            window = values.iloc[first : last + 1]
            peak = float(window.max())
            if peak - baseline < MIN_DELTA:
                continue
            spikes.append(
                Spike(
                    metric=metric,
                    start=frame["t"].iloc[first].to_pydatetime(),
                    end=frame["t"].iloc[last].to_pydatetime(),
                    peak=round(peak, 1),
                    baseline=round(baseline, 1),
                    score=round(float((peak - mean) / std), 2),
                )
            )
    return spikes
