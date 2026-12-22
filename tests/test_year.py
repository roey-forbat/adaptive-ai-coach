"""v3-8c: the 12-month view."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

from coach.analytics.year import WEEKS, year_view

TODAY = date(2026, 12, 23)  # a Wednesday


def acts(rows: list[tuple[date, str, int, float | None]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["date", "family", "duration_s", "distance_m"])
    frame["date"] = pd.to_datetime(frame["date"])
    return frame


def view(rows: list[Any], since: date | None = date(2026, 9, 1)) -> dict[str, Any]:
    return year_view(acts(rows), since, TODAY)


def test_a_day_adds_up_every_sport() -> None:
    out = view(
        [
            (TODAY, "run", 3000, 9040.0),
            (TODAY, "strength", 2400, None),
            (date(2026, 11, 30), "other", 1800, 12_000.0),
        ]
    )
    assert out["days"][1] == {
        "date": "2026-12-23",
        "minutes": 90,
        "run_min": 50,
        "strength_min": 40,
        "other_min": 0,
        "run_km": 9.0,
    }
    assert out["days"][0]["run_km"] is None  # a bike ride is never running km
    assert out["training_days"] == 2 and out["hours"] == 2
    assert out["months"] == [
        {"month": "2026-11", "days": 1, "minutes": 30},
        {"month": "2026-12", "days": 1, "minutes": 90},
    ]


def test_the_window_is_whole_weeks_and_includes_today() -> None:
    first = date.fromisoformat(view([])["start"])
    assert first.weekday() == 0
    assert first + timedelta(weeks=WEEKS - 1) == date(2026, 12, 21)
    assert first <= date(2025, 12, 23)
    old = view([(first - timedelta(days=1), "run", 3000, 9000.0)])
    assert old["days"] == []


def test_time_before_the_first_data_is_marked() -> None:
    assert view([])["data_from"] == "2026-09-01"
    assert view([], since=None)["data_from"] is None
    long_ago = view([], since=date(2020, 1, 1))
    assert long_ago["data_from"] == long_ago["start"]
