"""Horizon: a planned session (or a finished one) as the top of Today. Synthetic plans only."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from coach.program import DaySession, Program
from coach.services.today import _or_rest, week_strip
from coach.session_face import EASY_CUE, done_face, face, hills, target_text
from coach.week_plan import DayPlan, WeekPlanView
from tests.test_program import PROGRAM

DAY = date(2026, 11, 17)  # a Tuesday
LEGS = {
    "key": "B",
    "name": "Workout B: Lower Body",
    "weekday": 1,
    "exercises": [
        {"name": "Back squat", "sets": "4×5–6", "focus": "heavy"},
        {"name": "Plank", "sets": "to failure"},
    ],
}


@pytest.fixture
def program() -> Program:
    return Program.model_validate({**PROGRAM, "strength_workouts": [LEGS]})


def s(detail: str, kind: str = "quality", km: float | None = None, **kw: Any) -> DaySession:
    return DaySession(DAY, kind, kw.pop("title", "Run"), detail, km, **kw)  # type: ignore[arg-type]


INTERVALS = "7 km: 2 km warm-up, 6x400 m at 5:10-5:20 with 200 m jog, cool-down"


def efforts(f: list[dict[str, Any]] | None) -> str:
    return "".join(h["effort"][0] for h in f or [])


def test_intervals_have_one_hill_per_rep(program: Program) -> None:
    f = face(s(INTERVALS, km=7), program)
    assert f["title"] == "6 × 400 m"
    assert f["sub"] == "at 5:10-5:20 per km, 7 km in all"
    assert f["note"] == INTERVALS.replace("6x400", "6 × 400")  # the plan's own words stay
    assert efforts(f["hills"]) == "e" + "hr" * 6 + "e"
    assert f["hills"][1]["weight"] == round(0.4 * 315)  # 400 m at 5:15


@pytest.mark.parametrize(
    ("detail", "kind", "km", "title", "sub", "shape"),
    [
        ("8 km easy", "easy", 8, "8 km easy", "6:05 to 6:40 per km", "e"),
        ("5 km easy + 2x20 s strides", "easy", 5, "5 km easy", "6:05 to 6:40 per km", "ehrhr"),
        ("15 km: 12 km easy + 3 km at 5:35-5:45", "long", 15, "15 km long",
         "12 km easy, then 3 km at 5:35-5:45", "es"),
        ("10 km: 2 km easy, 6 km at 5:20-5:25, cool-down", "quality", 10, "6 km at pace",
         "at 5:20-5:25 per km, 10 km in all", "ese"),
        ("2 km warm-up + 5 km test + 1.5 km cool-down", "test", 8.5, "5 km test",
         "8.5 km in all", "ehe"),
        ("2 km easy + 3x30 s sprint / 30 s walk", "quality", None, "3 × 30 s",
         "sprints", "ehrhrhr"),
        ("9 km: 2 km warm-up, 3x1 km at 4:50-4:55 (10KP) with 2 min jog, cool-down", "quality", 9,
         "3 × 1 km", "at 4:50-4:55 (10KP), 9 km in all", "ehrhrhre"),
    ],
)  # fmt: skip
def test_titles_and_shapes(
    program: Program, detail: str, kind: str, km: float | None, title: str, sub: str, shape: str
) -> None:
    f = face(s(detail, kind, km), program)
    assert (f["title"], f["sub"], efforts(f["hills"])) == (title, sub, shape)


def test_a_text_it_cannot_read_gets_no_hills_and_keeps_every_word(program: Program) -> None:
    text = "2 km warm-up + 10 uphill sprints, easy jog back down"
    f = face(s(text), program)
    assert f["title"] == "Quality run" and f["hills"] is None and f["note"] == text


def test_extra_words_are_never_dropped(program: Program) -> None:
    assert "drinks" in face(s("18 km easy; practise drinks", "long", 18), program)["note"]
    assert face(s("8 km very easy", "easy", 8), program)["note"] == "8 km very easy"
    assert face(s("8 km easy", "easy", 8), program)["note"] is None  # said by the title
    two = face(s("8 km easy", "easy", 8, title="Easy run + 1 more"), program)
    assert two["note"] == "(+ 1 more in your calendar)"


def test_low_recovery_turns_quality_into_an_easy_run(program: Program) -> None:
    f = face(s(INTERVALS, km=7), program, ease=True)
    assert f["title"] == "Run easy" and f["sub"] == "instead of the 6 × 400 m"
    assert efforts(f["hills"]) == "e" and efforts(f["planned_hills"]).count("h") == 6
    assert f["eased"] and f["cue"] == EASY_CUE and f["note"].startswith("Planned: ")
    # Only quality and tests change; an easy run stays what it is.
    assert face(s("8 km easy", "easy", 8), program, ease=True)["title"] == "8 km easy"


def test_gym_layers_are_the_sets(program: Program) -> None:
    f = face(s("", "strength", title="Gym: Leg day"), program)
    assert f["title"] == "Gym, leg day" and f["sub"] == "2 exercises" and f["hills"] is None
    assert [x["layers"] for x in f["lifts"]] == [4, None]  # "to failure" has no set count
    # The calendar says another workout than this weekday's: don't show the wrong exercises.
    other = s("", "strength", title="Gym: Upper", from_calendar=True)
    assert face(other, program)["lifts"] is None


def test_rest_race_and_cross(program: Program) -> None:
    assert face(s("", "rest"), program)["title"] == "Rest day"
    race = face(s("Race.", "race"), program)
    assert race["title"] == "Race day" and race["sub"] == "Test Half, 21.1 km"
    cross = face(s("40 min easy bike", "cross", title="Cross-training"), program)
    assert cross["sub"] == "40 min easy bike" and efforts(cross["hills"]) == "e"


def test_target_text() -> None:
    assert target_text("2 km warm-up + 4x4 min at 5:00 /km with 3 min jog") == "at 5:00 per km"
    assert target_text("6 km easy + 4 km at HMP + 2 km easy") == "at HMP"
    assert target_text("meet at the park") is None


def test_the_width_of_an_easy_run_follows_its_distance(program: Program) -> None:
    a, b = hills(s("", "easy", 5), program), hills(s("", "easy", 10), program)
    assert a and b and b[0]["weight"] == pytest.approx(2 * a[0]["weight"], abs=2)


def test_after_a_run_the_reps_are_the_recorded_ones() -> None:
    iv = {"reps": [{"time_s": 121.0, "pace_s": 302.0}, {"time_s": 119.0, "pace_s": 298.0}]}
    facts = {"family": "run", "duration_min": 40.0, "distance_km": 7.02, "pace_s_per_km": 342.0}
    f = done_face(facts, iv, s(INTERVALS))
    assert f["title"] == "5:00"
    assert f["sub"] == "per km across 2 reps. The target was 5:10-5:20."
    assert [r["label"] for r in f["reps"]] == ["2:01", "1:59"]
    plain = done_face(facts, None, s(INTERVALS))
    assert plain["title"] == "7.0 km" and plain["sub"] == "in 40 min, 5:42 per km"
    assert plain["reps"] is None  # no recorded reps: none are drawn


def test_after_other_workouts_and_with_missing_numbers() -> None:
    assert done_face({"family": "strength", "duration_min": 47.0}, None, None)["title"] == "47 min"
    empty = done_face({"family": "run"}, None, None)
    assert empty["title"] == "Run done" and empty["sub"] is None


def _long(day: int, status: str) -> DayPlan:
    run = DaySession(date(2026, 11, day), "long", "Long run (Fri or Sat)", "11 km easy", 11, True)
    return DayPlan(run, status, "")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("friday", "saturday", "drawn"),
    [
        ("upcoming", "upcoming", 0),
        ("done", "rest", 0),
        ("rest", "today", 1),
        ("today", "upcoming", 0),
    ],
)
def test_the_friday_or_saturday_long_run_is_drawn_once(
    friday: str, saturday: str, drawn: int
) -> None:
    out = week_strip([_long(20, friday), _long(21, saturday)])
    assert [d["family"] for d in out] == (["run", None] if drawn == 0 else [None, "run"])


def test_saturday_is_a_rest_day_once_the_long_run_is_done(program: Program) -> None:
    week = program.week_for(DAY)
    assert week is not None
    sat = _long(21, "rest")
    view = WeekPlanView(week, [_long(20, "done"), sat], 11, 24)
    rested = _or_rest(sat.session, view)
    assert rested is not None and rested.kind == "rest"
    still = WeekPlanView(week, [_long(20, "rest"), _long(21, "today")], 0, 24)
    assert _or_rest(sat.session, still) is sat.session
