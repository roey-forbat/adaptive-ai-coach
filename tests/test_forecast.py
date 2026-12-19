"""v3-7: race-morning form if the plan is followed. Synthetic loads only."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from coach.analytics.forecast import Rates, forecast, planned_load, rates
from coach.program import DaySession

TODAY = date(2026, 12, 19)
RACE = TODAY + timedelta(days=28)


def _acts(n_runs: int = 8, quality: int = 0, gym: int = 0) -> pd.DataFrame:
    rows = []
    for i in range(n_runs):
        rows.append(("run", 8000, 80.0, "Easy run", i + 1))
    for i in range(quality):
        rows.append(("run", 8000, 160.0, "6x800 intervals", n_runs + i + 1))
    for i in range(gym):
        rows.append(("strength", None, 40.0, "Gym", 30 + i))
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(TODAY - timedelta(days=d)),
                "family": f,
                "distance_m": m,
                "training_load": load,
                "name": name,
            }
            for f, m, load, name, d in rows
        ]
    )


def s(day: date, kind: str, km: float | None = None) -> DaySession:
    return DaySession(day, kind, kind, "", km)  # type: ignore[arg-type]


def test_rates_come_from_the_athletes_own_runs() -> None:
    r = rates(_acts(quality=3, gym=3), TODAY)
    assert r.run_per_km == 10.0 and r.quality_per_km == 20.0 and r.gym == 40.0
    assert rates(_acts(n_runs=4), TODAY).run_per_km is None  # too few runs: no guess


def test_planned_load() -> None:
    r = Rates(10.0, None, None, None, 8)
    assert planned_load(s(TODAY, "long", 12), r) == 120.0
    assert planned_load(s(TODAY, "quality", 8), r) == 80.0  # like an easy run, and says so
    assert planned_load(s(TODAY, "strength"), r) is None  # unknown, not 0
    assert planned_load(s(TODAY, "rest"), r) == 0.0 and planned_load(s(TODAY, "easy"), r) is None


def test_a_taper_makes_race_morning_fresher() -> None:
    history = [(TODAY - timedelta(days=60 - i), 60.0) for i in range(60)]
    r = Rates(10.0, 15.0, 40.0, None, 8)

    def plan(day: date) -> DaySession:
        if day >= RACE - timedelta(days=7):
            return s(day, "rest") if day.weekday() % 2 else s(day, "easy", 3)
        return s(day, "easy", 6)

    f = forecast(history, TODAY, RACE, plan, r)
    assert f is not None and f.unknown_days == 0 and f.notes == []
    assert f.race_morning.tsb is not None and f.now.tsb is not None
    assert f.race_morning.tsb > f.now.tsb


def test_no_forecast_without_runs_or_for_a_past_or_far_race() -> None:
    history = [(TODAY - timedelta(days=1), 50.0)]
    r = Rates(10.0, None, None, None, 8)
    assert forecast(history, TODAY, TODAY, lambda d: s(d, "rest"), r) is None
    assert forecast(history, TODAY, TODAY + timedelta(days=400), lambda d: s(d, "rest"), r) is None
    nothing = Rates(None, None, None, None, 0)
    assert forecast(history, TODAY, RACE, lambda d: s(d, "rest"), nothing) is None


def test_unknown_days_are_counted_not_guessed() -> None:
    history = [(TODAY - timedelta(days=1), 50.0)]
    f = forecast(history, TODAY, RACE, lambda d: s(d, "strength"), Rates(10.0, None, None, None, 8))
    assert f is not None and f.unknown_days == 28
    assert "left out" in f.notes[-1] and "like easy runs" in f.notes[0]
