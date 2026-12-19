"""v3-7: race-morning form if the plan is followed (pure; a description, not a prediction).

Future days get the athlete's own typical Garmin load: the median load per km of their recent
runs (quality runs separately when there are enough), and the median load of a gym session.
The load averages (analytics.load) then run on to race morning. It answers "if I train as
planned, how fresh will I be?". It is not a race-time prediction, not a target, and never a
reason to change the plan. Days whose load can't be estimated are left out, not guessed, and
the forecast says how many.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from coach.analytics.load import LoadDay, load_series
from coach.analytics.workout import run_kind_hint
from coach.program import DaySession

RATE_DAYS = 42  # the runs and gym sessions the typical loads come from
MIN_RUNS = 5
MIN_QUALITY = 3
MIN_GYM = 3
MAX_DAYS_AHEAD = 26 * 7


@dataclass(frozen=True)
class Rates:
    run_per_km: float | None
    quality_per_km: float | None
    gym: float | None
    cross: float | None
    runs_used: int


@dataclass(frozen=True)
class Forecast:
    race_day: date
    now: LoadDay
    race_morning: LoadDay
    unknown_days: int
    notes: list[str] = field(default_factory=list)


def _median(values: pd.Series, n: int) -> float | None:
    v = values.dropna()
    return float(v.median()) if len(v) >= n else None


def rates(activities: pd.DataFrame, as_of: date) -> Rates:
    start = pd.Timestamp(as_of - timedelta(days=RATE_DAYS))
    recent = activities[(activities["date"] >= start) & (activities["date"] < pd.Timestamp(as_of))]
    recent = recent[recent["training_load"].notna()] if "training_load" in recent else recent[:0]
    runs = recent[(recent["family"] == "run") & (recent["distance_m"].fillna(0) > 500)]
    per_km = runs["training_load"] / (runs["distance_m"] / 1000)
    quality = (
        runs["name"].map(run_kind_hint).eq("quality")
        if "name" in runs
        else per_km.astype(bool) & False
    )
    return Rates(
        run_per_km=_median(per_km[~quality], MIN_RUNS),
        quality_per_km=_median(per_km[quality], MIN_QUALITY),
        gym=_median(recent[recent["family"] == "strength"]["training_load"], MIN_GYM),
        cross=_median(recent[recent["family"] == "other"]["training_load"], MIN_GYM),
        runs_used=len(runs),
    )


def planned_load(s: DaySession, r: Rates) -> float | None:
    """The typical load of a planned session, or None when it can't be estimated."""
    if s.kind in ("rest", "none", "race"):
        return 0.0  # race day: only the morning counts
    if s.kind == "strength":
        return r.gym
    if s.kind == "cross":
        return r.cross
    rate = r.quality_per_km if s.kind in ("quality", "test") and r.quality_per_km else r.run_per_km
    return s.km * rate if s.km and rate is not None else None


def forecast(
    history: list[tuple[date, float | None]],
    today: date,
    race_day: date,
    session_on: Callable[[date], DaySession],
    r: Rates,
) -> Forecast | None:
    """`history`: daily loads up to yesterday (analytics.load.daily_loads). None when the race
    is past, too far, or there are too few runs to know a typical load."""
    if not history or race_day <= today or (race_day - today).days > MAX_DAYS_AHEAD:
        return None
    if r.run_per_km is None:
        return None
    future: list[tuple[date, float | None]] = []
    day = today
    while day <= race_day:
        future.append((day, planned_load(session_on(day), r)))
        day += timedelta(days=1)
    series = load_series(history + future)
    now = series[len(history) - 1]
    unknown = sum(load is None for _, load in future[:-1])
    notes = []
    if r.quality_per_km is None:
        notes.append("Quality sessions are counted like easy runs (too few named ones to tell).")
    if unknown:
        notes.append(f"{unknown} planned days have no typical load yet and are left out.")
    return Forecast(race_day, now, series[-1], unknown, notes)
