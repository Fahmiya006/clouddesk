"""Alert clustering: decide which alerts belong to the same underlying problem.

Pure functions (no database), so they are easy to test with simulated alert storms.

Two alerts are grouped when BOTH are true:

1. They are close in time: each alert fired within 5 minutes of a related alert already
   in the group (a "rolling" window, so a 12-minute storm with steady alerts stays together).
   DBSCAN from scikit-learn first splits the timeline into bursts: it joins start times
   within `eps` (5 minutes) of a neighbour, and chains neighbours of neighbours.

2. They are related. Related means any of:
   - same target (the same server or the same application),
   - servers that share a tag (e.g. both tagged "payments"),
   - an application whose URL host is a server's hostname or name,
   - servers whose CPU or memory moved together (correlation of 0.8 or more).

Inside each time group, related alerts are linked like a chain (A~B and B~C puts A, B and
C together). The earliest alert of a group is the "trigger alert": the probable root cause,
because everything else started after it.
"""

from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

WINDOW = timedelta(minutes=5)
MIN_CORRELATION = 0.8
MIN_POINTS = 5  # fewer common data points than this can't show a real correlation


@dataclass(frozen=True)
class Target:
    """What an alert is about. kind is 'server' or 'monitor'."""

    kind: str
    id: Hashable
    tags: frozenset[str] = field(default_factory=frozenset)
    hosts: frozenset[str] = field(default_factory=frozenset)  # hostnames, lower-case

    @property
    def key(self) -> tuple[str, Hashable]:
        return (self.kind, self.id)


def host_of(url: str) -> str | None:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    return host.lower() if host else None


def structural_reason(a: Target, b: Target) -> str | None:
    """Why two targets are related, from their setup alone (or None)."""
    if a.key == b.key:
        return "same target"
    if a.kind == b.kind == "server":
        shared = sorted(a.tags & b.tags)
        if shared:
            return f"shared tag '{shared[0]}'"
    elif a.hosts & b.hosts:
        return f"application runs on host '{sorted(a.hosts & b.hosts)[0]}'"
    return None


def metric_correlation(a: pd.Series, b: pd.Series) -> float | None:
    """Pearson correlation of two time-indexed series over the times they share.

    1.0 = they rise and fall together exactly, 0 = unrelated, -1 = opposite.
    """
    both = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(both) < MIN_POINTS:
        return None
    if (both.std(ddof=0) == 0).any():  # a flat line correlates with nothing
        return None
    return float(np.corrcoef(both.iloc[:, 0], both.iloc[:, 1])[0, 1])


def time_groups(times: pd.Series, window: timedelta = WINDOW) -> np.ndarray:
    """Label each alert with a time group: alerts chained within `window` share a label."""
    if times.empty:
        return np.array([], dtype=int)
    seconds = (times - times.min()).dt.total_seconds().to_numpy().reshape(-1, 1)
    # min_samples=1: a lone alert is its own group (nothing is thrown away as "noise").
    return DBSCAN(eps=window.total_seconds(), min_samples=1).fit_predict(seconds)


def cluster_alerts(
    alerts: pd.DataFrame,
    related: Callable[[Target, Target], str | None] = structural_reason,
    window: timedelta = WINDOW,
) -> pd.DataFrame:
    """Group alerts into clusters.

    `alerts` needs columns: id, started_at (datetime), target (Target).
    Returns a copy with: cluster (int), is_trigger (bool), trigger_id.
    """
    out = alerts.sort_values(["started_at", "id"]).reset_index(drop=True).copy()
    if out.empty:
        return out.assign(cluster=[], is_trigger=[], trigger_id=[])
    out["time_group"] = time_groups(out["started_at"], window)

    parent = list(range(len(out)))  # union-find: which alerts are linked

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # DBSCAN narrows the search to alerts in the same burst. Inside a burst we link two
    # alerts only if they are related AND within the window of each other, so a chain of
    # related alerts can stretch a group, but an unrelated alert in between can't.
    times = out["started_at"]
    for _, rows in out.groupby("time_group"):
        idx = list(rows.index)
        for x, i in enumerate(idx):
            for j in idx[x + 1 :]:
                if times[j] - times[i] > window:
                    break
                if related(out.at[i, "target"], out.at[j, "target"]):
                    parent[root(j)] = root(i)

    roots = [root(i) for i in range(len(out))]
    # Number clusters in order of their first alert, so the result is stable.
    numbering: dict[int, int] = {}
    for r in roots:
        numbering.setdefault(r, len(numbering))
    out["cluster"] = [numbering[r] for r in roots]
    first = out.groupby("cluster")["id"].transform("first")  # rows are time-sorted
    out["trigger_id"] = first
    out["is_trigger"] = out["id"] == first
    return out.drop(columns="time_group")


def compression_ratio(raw_alerts: int, groups: int) -> float | None:
    """How many raw alerts each group stands for, e.g. 40 alerts -> 4 incidents = 10.0."""
    return round(raw_alerts / groups, 2) if groups else None
