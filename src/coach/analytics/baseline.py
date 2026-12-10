"""Your recent running volume: the starting point for a generated plan (v3-1). Pure (no I/O).

A plan starts from what you actually run now, never from a guess:
- `weekly_km` is the average over the last `weeks` rolling 7-day windows ending on `as_of`
  (a window with no runs counts as 0 km: it is real data, and it keeps the start conservative);
- `long_km` is the longest single run in the same period.

Too little data (fewer than `min_weeks_with_runs` windows with any run) gives no numbers
and says why, so the caller must ask the athlete instead of inventing a baseline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import pandas as pd

WEEKS = 4
MIN_WEEKS_WITH_RUNS = 3


@dataclass(frozen=True)
class RunningBaseline:
    status: Literal["ok", "insufficient"]
    weekly_km: float | None = None
    long_km: float | None = None
    weeks: int = WEEKS
    weeks_with_runs: int = 0
    reasons: list[str] = field(default_factory=list)


def running_baseline(
    activities: pd.DataFrame,
    as_of: date,
    weeks: int = WEEKS,
    min_weeks_with_runs: int = MIN_WEEKS_WITH_RUNS,
) -> RunningBaseline:
    """Average weekly running km and the longest run over the last `weeks` weeks."""
    runs = activities[activities["family"] == "run"]
    window_km: list[float] = []
    longest = 0.0
    for k in range(weeks):
        end = as_of - timedelta(days=7 * k)
        start = end - timedelta(days=6)
        inside = runs[(runs["date"] >= pd.Timestamp(start)) & (runs["date"] <= pd.Timestamp(end))]
        dist = inside["distance_m"].dropna()
        window_km.append(float(dist.sum()) / 1000)
        if not dist.empty:
            longest = max(longest, float(dist.max()) / 1000)
    with_runs = sum(1 for km in window_km if km > 0)
    if with_runs < min_weeks_with_runs:
        return RunningBaseline(
            "insufficient",
            weeks=weeks,
            weeks_with_runs=with_runs,
            reasons=[
                f"Runs in only {with_runs} of the last {weeks} weeks, so there is no reliable "
                "starting volume. Enter your usual weekly km and longest recent run instead."
            ],
        )
    return RunningBaseline(
        "ok",
        weekly_km=round(sum(window_km) / weeks, 1),
        long_km=round(longest, 1),
        weeks=weeks,
        weeks_with_runs=with_runs,
    )
