"""v3-7: what happened after a change: the same numbers in the days before and after it.

Descriptive only. Many things change at once (sleep, work, weather), so a difference is not
proof that the change caused it, and the app says so. Missing data stays missing: a number
needs at least MIN_DAYS days with data on that side, else it is None.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

WINDOW = 7  # days on each side
MIN_DAYS = 3  # days with data a mean needs on one side
EARLY_DAYS = 3  # fewer days than this since the change: too early to say anything


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    unit: str
    before: float | None
    after: float | None
    better: str  # "lower" | "higher" | "neutral": which direction is good, for the wording


@dataclass(frozen=True)
class BeforeAfter:
    day: date
    days_after: int  # days of "after" so far (at most WINDOW)
    status: str  # "too_early" | "partial" | "complete"
    metrics: list[Metric]


def _between(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    if df.empty or "date" not in df:
        return df
    return df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))]


def _mean(df: pd.DataFrame, col: str) -> float | None:
    if df.empty or col not in df:
        return None
    by_day = df.groupby("date")[col].mean().dropna()
    return round(float(by_day.mean()), 1) if len(by_day) >= MIN_DAYS else None


def compare(
    day: date,
    today: date,
    activities: pd.DataFrame,
    wellness: pd.DataFrame,
    feedback: pd.DataFrame,
) -> BeforeAfter:
    """The WINDOW days before `day` against the days from `day` up to yesterday."""
    days_after = max(0, min(WINDOW, (today - day).days))
    status = (
        "too_early" if days_after < EARLY_DAYS else "partial" if days_after < WINDOW else "complete"
    )
    b0, b1 = day - timedelta(days=WINDOW), day - timedelta(days=1)
    a0, a1 = day, day + timedelta(days=days_after - 1)
    metrics: list[Metric] = []
    if status != "too_early":
        runs = activities[activities["family"] == "run"] if "family" in activities else activities

        def weekly_km(start: date, end: date, n: int) -> float:
            km = float(_between(runs, start, end)["distance_m"].fillna(0).sum()) / 1000
            return round(km * 7 / n, 1)

        metrics.append(
            Metric(
                "run_km",
                "Running per week",
                "km",
                weekly_km(b0, b1, WINDOW),
                weekly_km(a0, a1, days_after),
                "neutral",
            )
        )
        before_w, after_w = _between(wellness, b0, b1), _between(wellness, a0, a1)
        metrics.append(
            Metric(
                "hrv",
                "HRV",
                "ms",
                _mean(before_w, "hrv_rmssd_ms"),
                _mean(after_w, "hrv_rmssd_ms"),
                "higher",
            )
        )
        metrics.append(
            Metric(
                "rhr",
                "Resting heart rate",
                "bpm",
                _mean(before_w, "resting_hr"),
                _mean(after_w, "resting_hr"),
                "lower",
            )
        )
        before_f, after_f = _between(feedback, b0, b1), _between(feedback, a0, a1)
        for col, label in (("soreness", "Soreness"), ("fatigue", "Tiredness")):
            metrics.append(
                Metric(col, label, "/10", _mean(before_f, col), _mean(after_f, col), "lower")
            )
        metrics.append(
            Metric(
                "pain_days",
                "Days with pain",
                "days",
                _pain_days(before_f),
                _pain_days(after_f),
                "lower",
            )
        )
    return BeforeAfter(day, days_after, status, metrics)


def _pain_days(df: pd.DataFrame) -> float | None:
    if df.empty or "pain_flag" not in df or df["date"].nunique() < MIN_DAYS:
        return None  # too few check-ins to count days with pain
    return float(df[df["pain_flag"].astype(bool)]["date"].nunique())
