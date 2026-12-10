"""Placing a week's sessions on chosen days (v3-3b): the rules R1-R3, P1-P3 and their order."""

from __future__ import annotations

from itertools import combinations, product

import pytest

from coach.engine.week_layout import _breaks, _rank, describe, place
from coach.program import DEFAULT_DAYS, TrainingDays, WeekLayout

KEYS = ("sun", "mon", "tue", "wed", "thu")


def _days(**marks: str) -> TrainingDays:
    return TrainingDays.model_validate({k: marks.get(k, "off") for k in KEYS})


def test_the_default_days_give_todays_week() -> None:
    p = place(DEFAULT_DAYS)
    assert p.layout == WeekLayout(quality=0, easy=2, upper=6, legs=1, full=3)
    assert p.warnings == () and p.left_out == ()
    assert len(p.reasons) == 7


def test_cuj1_runs_sunday_and_tuesday() -> None:
    p = place(_days(sun="run", mon="gym", tue="run", wed="gym", thu="gym"))
    assert p.layout == WeekLayout(quality=1, easy=6, upper=0, legs=2, full=3)
    assert p.warnings == ()
    assert p.reasons[2] == "Quality run: not the day after or before the long run."
    assert p.reasons[3] == "Leg day: the day after the quality run."


def test_cuj2_two_gym_days_leave_out_full_body() -> None:
    p = place(_days(sun="gym", mon="run", tue="gym", wed="run"))
    assert p.layout == WeekLayout(quality=0, easy=2, upper=6, legs=1)
    assert p.left_out == ("Full body left out: 2 gym days.",)
    assert p.reasons[4] == "Rest day."


@pytest.mark.parametrize("runs", list(combinations(KEYS, 2)))
def test_r1_always_holds(runs: tuple[str, str]) -> None:
    """For every pair of run days and every gym mark on the others, quality is never Sunday."""
    others = [k for k in KEYS if k not in runs]
    for marks in product(("gym", "off"), repeat=len(others)):
        p = place(_days(**dict.fromkeys(runs, "run"), **dict(zip(others, marks, strict=True))))
        assert p.layout.quality != 6


def test_r2_alone_moves_the_long_run_to_saturday() -> None:
    p = place(_days(sun="run", thu="run"))
    assert (p.layout.quality, p.layout.long_day) == (3, 5)
    assert p.warnings == (
        "Your run days are Sunday and Thursday, so the quality run is on Thursday. "
        "The calendar puts the long run on Saturday.",
    )
    assert p.left_out == ("Upper body, leg day and full body left out: no gym days.",)


def test_r3_leg_day_on_thursday() -> None:
    p = place(_days(sun="run", tue="gym", wed="run", thu="gym"))
    assert p.layout == WeekLayout(quality=2, easy=6, upper=1, legs=3, long_day=5)
    assert p.warnings == ("Leg day is on Thursday. The calendar puts the long run on Saturday.",)


def test_r3_leg_day_before_quality() -> None:
    # One gym day (Sunday) and runs Monday + Thursday: quality on Thursday would break R2,
    # so it stays Monday and leg day is the day before it.
    p = place(_days(sun="gym", mon="run", thu="run"))
    assert p.layout == WeekLayout(quality=0, easy=3, legs=6)
    assert "Leg day is the day before the quality run" in p.warnings[0]
    # With runs Monday + Wednesday the coach moves quality to Wednesday instead (R3 > P1).
    assert place(_days(sun="gym", mon="run", wed="run")).layout.quality == 2
    assert p.left_out == ("Upper body and full body left out: 1 gym day.",)


def test_rules_compare_in_order() -> None:
    """One R2 and one P1 break still beat a single R1 break."""
    gym = [6, 1, 3]
    r1 = WeekLayout(quality=6, easy=0, upper=1, legs=0 + 2, full=3)
    r2_p1 = WeekLayout(quality=3, easy=0, upper=6, legs=1)
    assert _breaks(r1, gym)[0] == 1 and _breaks(r2_p1, [6, 1])[1:4] == (1, 0, 1)
    assert _rank(r2_p1, [6, 1]) < _rank(r1, gym)


def test_a_rule_about_a_left_out_session_counts_as_met() -> None:
    layout = WeekLayout(quality=0, easy=2)  # no gym at all
    assert _breaks(layout, []) == (0, 0, 0, 0, 0, 0)


def test_one_gym_day_on_thursday_is_full_body() -> None:
    p = place(_days(mon="run", wed="run", thu="gym"))
    assert (p.layout.full, p.layout.legs, p.layout.long_day) == (3, None, None)
    assert place(_days(mon="run", wed="run", tue="gym")).layout.legs == 1


def test_the_same_days_always_give_the_same_placement() -> None:
    days = _days(sun="gym", mon="gym", tue="run", wed="gym", thu="run")
    assert place(days) == place(days)


def test_describe() -> None:
    rows = describe(WeekLayout(quality=1, easy=6, upper=0, legs=2, full=3))
    assert [(r.day, r.session) for r in rows][:3] == [
        ("Sunday", "Easy run"),
        ("Monday", "Strength: Upper body"),
        ("Tuesday", "Quality run"),
    ]
    assert rows[-1].day == "Friday / Saturday" and len(rows) == 6
    assert describe(None)[0].session == "Strength: Upper body"
