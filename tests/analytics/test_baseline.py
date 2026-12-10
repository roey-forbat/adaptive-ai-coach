"""Recent running volume for a generated plan (synthetic activities only)."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from coach.analytics.baseline import running_baseline

AS_OF = date(2026, 12, 10)


def _acts(rows: list[tuple[int, str, float | None]]) -> pd.DataFrame:
    """rows: (days before AS_OF, family, km)."""
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(AS_OF - timedelta(days=d)),
                "family": fam,
                "distance_m": km * 1000 if km is not None else None,
            }
            for d, fam, km in rows
        ]
    )


def test_average_over_four_weeks_and_longest_run() -> None:
    acts = _acts(
        [
            (0, "run", 6),
            (2, "run", 12),  # week 1: 18
            (8, "run", 8),
            (10, "run", 14),  # week 2: 22
            (15, "run", 20),  # week 3: 20
            (22, "run", 16),  # week 4: 16
            (23, "strength", None),
            (40, "run", 30),  # outside the window
        ]
    )
    b = running_baseline(acts, AS_OF)
    assert b.status == "ok"
    assert b.weekly_km == 19.0
    assert b.long_km == 20.0
    assert b.weeks_with_runs == 4


def test_a_week_without_runs_counts_as_zero_km() -> None:
    acts = _acts([(0, "run", 10), (8, "run", 10), (15, "run", 10)])
    b = running_baseline(acts, AS_OF)
    assert b.status == "ok" and b.weekly_km == 7.5 and b.weeks_with_runs == 3


def test_too_little_data_gives_no_numbers() -> None:
    acts = _acts([(0, "run", 10), (1, "run", 8), (3, "strength", None)])
    b = running_baseline(acts, AS_OF)
    assert b.status == "insufficient"
    assert b.weekly_km is None and b.long_km is None
    assert "Enter your usual weekly km" in b.reasons[0]


def test_missing_distance_is_not_invented() -> None:
    acts = _acts([(0, "run", None), (8, "run", 9), (15, "run", 9), (22, "run", 9)])
    b = running_baseline(acts, AS_OF)
    assert b.weekly_km == 6.8  # 27 km / 4 weeks, the run without a distance adds nothing
