"""Fitness estimate, race predictions and pace zones (analytics.fitness). Synthetic runs only.

Reference values are from Daniels' Running Formula tables (VDOT 50: 5 km ~19:57, half
marathon ~1:31:35, marathon ~3:10:49).
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from coach.analytics.fitness import (
    HALF_M,
    MARATHON_M,
    clock,
    estimate,
    parse_time,
    race_seconds,
    vdot,
    weekly_trend,
    zones,
)

AS_OF = date(2026, 12, 1)


def _runs(rows: list[tuple[int, float, float, str]]) -> pd.DataFrame:
    """rows: (days ago, km, minutes, name)."""
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(AS_OF - timedelta(days=ago)),
                "family": "run",
                "distance_m": km * 1000,
                "duration_s": minutes * 60,
                "name": name,
            }
            for ago, km, minutes, name in rows
        ]
    )


def test_formula_matches_daniels_tables() -> None:
    v = vdot(5000, 19 * 60 + 57)
    assert v == pytest.approx(50.0, abs=0.3)
    assert race_seconds(50.0, HALF_M) == pytest.approx(91 * 60 + 35, abs=40)
    assert race_seconds(50.0, MARATHON_M) == pytest.approx(3 * 3600 + 10 * 60 + 49, abs=90)


def test_race_time_and_vdot_are_inverses() -> None:
    t = race_seconds(42.0, HALF_M)
    assert vdot(HALF_M, t) == pytest.approx(42.0, abs=0.01)


def test_zones_are_ordered_and_sensible() -> None:
    z = zones(40.4)  # the 1:50 half-marathon fitness
    names = [n for n, _, _ in z]
    assert names == ["Easy", "Marathon", "Threshold", "Interval"]
    fastest_easy, slowest_easy = z[0][1], z[0][2]
    assert 5 * 60 + 30 < fastest_easy < slowest_easy < 7 * 60 + 30
    assert z[3][1] < z[2][1] < z[1][1] < z[0][1]  # harder zones are faster


def test_training_runs_give_a_lower_bound() -> None:
    est = estimate(_runs([(3, 10, 55, "Easy run"), (10, 8, 40, "Tempo")]), AS_OF)
    assert est.status == "lower_bound" and est.runs_used == 2
    assert est.best is not None and est.best.distance_m == 8000  # the faster one
    assert "lower bound" in est.reasons[0]


def test_a_named_test_run_is_an_estimate() -> None:
    est = estimate(_runs([(5, 5, 21, "5 km test"), (2, 10, 60, "Easy")]), AS_OF)
    assert est.status == "estimate" and est.best is not None and est.best.test_like
    assert est.reasons == []


@pytest.mark.parametrize(
    ("name", "test_like"),
    [
        ("5 km test", True),
        ("טסט 5 קמ", True),
        ("מרוץ", True),
        ("parkrun", True),
        ("Easy run", False),
    ],
)
def test_test_and_race_names(name: str, test_like: bool) -> None:
    est = estimate(_runs([(4, 5, 23, name)]), AS_OF)
    assert est.best is not None and est.best.test_like is test_like


def test_short_old_and_impossible_runs_are_ignored() -> None:
    rows = [
        (1, 2.0, 8, "short"),  # under 3 km
        (2, 5.0, 10, "GPS glitch"),  # 2:00/km for 5 km: implausible
        (60, 10.0, 45, "old"),  # outside the 6-week window
    ]
    est = estimate(_runs(rows), AS_OF)
    assert est.status == "insufficient" and est.vdot is None and est.runs_used == 0
    assert "no fitness estimate" in est.reasons[0]


def test_weekly_trend_and_helpers() -> None:
    trend = weekly_trend(_runs([(3, 10, 55, "Easy"), (20, 10, 58, "Easy")]), AS_OF, weeks=4)
    assert [d for d, _ in trend][-1] == AS_OF and len(trend) == 4
    assert trend[-1][1] is not None
    assert parse_time("1:50:00") == 6600 and parse_time("50:00") == 3000
    assert parse_time("fast") is None and parse_time(None) is None
    assert clock(6600) == "1:50:00" and clock(342) == "5:42"
