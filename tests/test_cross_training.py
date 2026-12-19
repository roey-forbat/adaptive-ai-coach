"""v3-6: cross-training sessions from the calendar (bike, swim, elliptical...).

Written by the coach chat (docs/coach-chat.md) when a run is replaced while injured, or by
the athlete. Synthetic data only.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from coach.analytics.dashboard import plan_status
from coach.calendar_plan import ExistingEvent
from coach.domain import Sport, WorkoutType
from coach.engine.safety import SafetyAssessment
from coach.integrations.gcal.classify import classify, is_cross
from coach.integrations.gcal.translate import translate_title
from coach.program import Program
from coach.week_plan import build_week_plan
from coach.workout_analysis import session_family
from tests.test_calendar_driven import BASE_WEEK, WEEK2, _kinds, _planned
from tests.test_program import PROGRAM

BIKE = "אופניים 40 דק' קל"


@pytest.fixture
def program() -> Program:
    return Program.model_validate(PROGRAM)


@pytest.mark.parametrize(
    ("title", "sport"),
    [
        (BIKE, Sport.BIKE),
        ("Bike 40 min easy", Sport.BIKE),
        ("ספינינג 45 דק'", Sport.BIKE),
        ("שחייה 30 דק'", Sport.OTHER),
        ("אליפטיקל 30 דק' קל", Sport.OTHER),
        ("Swim 1.5 km", Sport.OTHER),
    ],
)
def test_cross_training_titles(title: str, sport: Sport) -> None:
    assert classify(title) == (sport, WorkoutType.RECOVERY)
    assert is_cross(sport) and is_cross(sport.value)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("לתקן אופניים", None),  # no number: an errand, not a session
        ("Swimming lesson", None),
        ("ריצה- 3 קל (הליכה-ריצה)", (Sport.RUN, WorkoutType.EASY)),  # run words win
        ("Gym – Upper", (Sport.STRENGTH, WorkoutType.STRENGTH_UPPER)),
        ("מנוחה – פציעה", None),
    ],
)
def test_other_titles_are_unchanged(title: str, expected: object) -> None:
    assert classify(title) == expected


def test_translation() -> None:
    assert translate_title(BIKE) == "Bike 40 min easy"
    assert translate_title("שחייה 30 דק'") == "Swim 30 min"


def test_a_run_replaced_by_the_bike_is_a_cross_session(program: Program) -> None:
    week = [r for r in BASE_WEEK if r[0] != "2026-11-18"] + [("2026-11-18", "recovery", BIKE)]
    kinds = _kinds(program, _planned(week))
    assert kinds[3] == ("Wed", "cross", "Bike 40 min easy")
    assert kinds[5] == ("Fri", "long", "11 km easy")  # the long run is still the long run


def test_cross_is_not_running_volume_and_a_ride_completes_it(program: Program) -> None:
    week = [r for r in BASE_WEEK if r[0] != "2026-11-18"] + [("2026-11-18", "recovery", BIKE)]
    acts = pd.DataFrame(
        [
            {
                "id": 1,
                "date": pd.Timestamp("2026-11-18"),
                "family": "other",
                "sport": "bike",
                "distance_m": 15000.0,
                "duration_s": 2400,
                "name": "Ride",
                "start_utc": pd.Timestamp("2026-11-18T04:00:00Z"),
            }
        ]
    )
    view = build_week_plan(program, acts, SafetyAssessment("green", []), WEEK2, _planned(week))
    assert view is not None
    wed = view.days[3]
    assert wed.session.kind == "cross" and wed.status == "done"
    assert view.target_km == 7 + 11  # quality km from the program + the long run; no bike km
    assert session_family("cross") == "other"


def test_the_app_never_matches_or_rewrites_a_cross_event() -> None:
    start = datetime(2026, 11, 18, 4, tzinfo=UTC)
    e = ExistingEvent("e1", None, date(2026, 11, 18), BIKE, "", start, start)
    assert e.category is None


def test_dashboard_plan_status_counts_a_ride_only_against_a_cross_plan() -> None:
    planned = _planned([("2026-11-18", "recovery", BIKE)]).assign(sport="bike")
    ride = {
        "id": 7,
        "family": "other",
        "duration_s": 2400,
        "distance_m": 15000.0,
        "start_utc": pd.Timestamp("2026-11-18T04:00:00Z"),
    }
    acts = pd.DataFrame(
        [
            {**ride, "date": pd.Timestamp("2026-11-18")},
            {**ride, "id": 8, "date": pd.Timestamp("2026-11-19")},  # a walk the next day
        ]
    )
    out = plan_status(planned, acts, date(2026, 11, 15), date(2026, 11, 21), date(2026, 11, 20))
    assert list(out["status"]) == ["completed"]  # the unplanned "other" activity is not listed
