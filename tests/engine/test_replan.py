"""Re-planning (v3-2b): each rule on a made-up plan and made-up runs."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from coach.analytics import fitness as fit
from coach.engine.plan_generator import Baseline, PlanRequest, generate
from coach.engine.replan import replan
from coach.program import Program

START = date(2026, 10, 1)
TODAY = date(2026, 12, 10)  # a Thursday in week 10


def _plan() -> Program:
    req = PlanRequest(
        race_name="Demo Half",
        race_date=date(2027, 2, 26),
        distance="half",
        goal_time="1:50:00",
        start=START,
    )
    return generate(req, Baseline(24, 11, 40.0, "lower_bound", START)).program


def _acts(
    plan: Program, last_two: float | None = None, extra: list[tuple[date, float, float, str]] = ()
) -> pd.DataFrame:
    """Runs as planned (at an easy 6:40/km) for the completed weeks. `last_two` scales the
    last two completed weeks; `extra` adds (day, km, minutes, name) runs."""
    rows: list[tuple[date, float, float, str]] = []
    done = [w for w in plan.weeks if w.end < TODAY]
    for w in done:
        share = last_two if last_two is not None and w in done[-2:] else 1.0
        for offset, km in ((1, w.monday_km), (3, w.wednesday_km), (5, w.long_km)):
            if km:
                rows.append(
                    (w.start + timedelta(days=offset), km * share, km * share * 6.67, "Run")
                )
    rows += list(extra)
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(d),
                "family": "run",
                "distance_m": km * 1000,
                "duration_s": minutes * 60,
                "name": name,
            }
            for d, km, minutes, name in rows
        ]
    )


def _run(plan: Program, acts: pd.DataFrame):  # type: ignore[no-untyped-def]
    return replan(plan, TODAY, acts, fit.estimate(acts, TODAY))


TEST_DAY = TODAY - timedelta(days=2)


def test_on_track_and_no_new_test_changes_nothing() -> None:
    plan = _plan()
    assert _run(plan, _acts(plan)) is None


def test_a_hand_written_plan_is_never_rebuilt() -> None:
    plan = _plan().model_copy(update={"origin": None})
    assert _run(plan, _acts(plan, last_two=0.3)) is None


def test_a_faster_test_updates_the_paces_from_next_week() -> None:
    plan = _plan()
    acts = _acts(plan, extra=[(TEST_DAY, 5.0, 23.5, "5k test")])
    r = _run(plan, acts)
    assert r is not None and r.rules == ["new_fitness"] and r.program is not None
    assert r.pace_changes and all(z != "Strides" for z, _, _ in r.pace_changes)
    new_easy, old_easy = r.program.pace_range("Easy"), plan.pace_range("Easy")
    assert new_easy and old_easy and new_easy[0] < old_easy[0]
    assert r.program.origin is not None and r.program.origin.vdot > 40.0
    assert r.program.origin.as_of == TODAY
    assert r.program.race.goal_time == "1:50:00"  # the goal is never changed
    for old, new in zip(plan.weeks, r.program.weeks, strict=True):
        if old.start <= TODAY:
            assert old == new  # past weeks and this week stay
    assert r.program.notes[-1].startswith("Re-planned on 10 Dec 2026 from week 10")


def test_a_slower_test_slows_the_paces() -> None:
    plan = _plan()
    r = _run(plan, _acts(plan, extra=[(TEST_DAY, 5.0, 27.5, "5k race")]))
    assert r is not None and r.program is not None and r.rules == ["new_fitness"]
    assert r.program.origin is not None and r.program.origin.vdot < 40.0


def test_a_slow_training_run_never_lowers_the_paces() -> None:
    plan = _plan()
    assert _run(plan, _acts(plan, extra=[(TEST_DAY, 8.0, 60.0, "Run")])) is None


def test_a_clearly_faster_training_run_counts() -> None:
    plan = _plan()
    r = _run(plan, _acts(plan, extra=[(TEST_DAY, 8.0, 38.0, "Run")]))
    assert r is not None and r.rules == ["new_fitness"]
    assert "training run" in r.reasons[0]


def test_a_test_from_before_the_plan_is_ignored() -> None:
    plan = _plan()
    assert _run(plan, _acts(plan, extra=[(START - timedelta(days=3), 5.0, 23.5, "test")])) is None


def test_two_weeks_well_under_plan_rebuild_from_what_you_ran() -> None:
    plan = _plan()
    acts = _acts(plan, last_two=0.6)
    r = _run(plan, acts)
    assert r is not None and r.rules == ["off_track"] and r.program is not None
    first = next(w for w in r.program.weeks if w.start > TODAY)
    done = [w for w in plan.weeks if w.end < TODAY][-2:]
    ran = sum(round((w.total_km or 0) * 0.6, 1) for w in done) / 2
    assert abs((first.total_km or 0) - ran) <= 0.5
    assert r.changes and r.changes[0].after_km == first.total_km
    assert "builds up by the usual rules" in r.reasons[0]
    assert r.key == _run(plan, acts).key  # same situation, same key


def test_too_little_running_gives_advice_not_a_plan() -> None:
    plan = _plan()
    r = _run(plan, _acts(plan, last_two=0.3))
    assert r is not None and r.program is None
    assert "consider a later race" in r.reasons[-1]


def test_running_more_than_planned_never_adds_volume() -> None:
    plan = _plan()
    assert _run(plan, _acts(plan, last_two=1.4)) is None


def test_applying_the_update_settles_it() -> None:
    plan = _plan()
    acts = _acts(plan, extra=[(TEST_DAY, 5.0, 23.5, "5k test")])
    r = _run(plan, acts)
    assert r is not None and r.program is not None
    assert _run(r.program, acts) is None


@pytest.mark.parametrize("phase", ["Taper", "Race week"])
def test_the_taper_and_race_week_are_never_rebuilt(phase: str) -> None:
    plan = _plan()
    week = next(w for w in plan.weeks if w.phase == phase)
    today = week.start - timedelta(days=1)
    done = [w for w in plan.weeks if w.end < today]
    rows = [
        (w.start + timedelta(days=3), (w.total_km or 0) * 0.5, (w.total_km or 0) * 3.4, "Run")
        for w in done
    ]
    acts = pd.DataFrame(
        [
            {
                "date": pd.Timestamp(d),
                "family": "run",
                "distance_m": km * 1000,
                "duration_s": m * 60,
                "name": n,
            }
            for d, km, m, n in rows
        ]
    )
    assert replan(plan, today, acts, fit.estimate(acts, today)) is None


@pytest.mark.parametrize("share", [0.6, 0.67, 0.7])
def test_an_applied_rebuild_settles(share: float) -> None:
    """Right after applying, the same runs must not propose an update that changes nothing."""
    plan = _plan()
    acts = _acts(plan, last_two=share)
    r = _run(plan, acts)
    assert r is not None and r.program is not None and r.changes
    assert _run(r.program, acts) is None


# --- chosen days are kept (v3-3b) ---------------------------------------------------------

from coach.program import StructureDay, WeekLayout, is_test_week, text_days  # noqa: E402

CHOSEN = WeekLayout(quality=1, easy=6, upper=0, legs=2, full=3)
DAYS_NOTE_TEXT = "Your days from Sun 20 Dec: Sun run, Mon gym, Tue run, Wed gym, Thu gym."


def _with_days(plan: Program, from_week: int) -> Program:
    """A pending change of days: weeks from `from_week` (not race week) on chosen days."""
    weeks = [
        w.model_copy(update={"layout": CHOSEN})
        if w.week >= from_week and w.phase != "Race week"
        else w
        for w in plan.weeks
    ]
    structure = [StructureDay(day="From Sun 20 Dec", session="", kind="header")]
    return plan.model_copy(
        update={
            "weeks": weeks,
            "weekly_structure": structure,
            "notes": [*plan.notes, DAYS_NOTE_TEXT],
        }
    )


@pytest.mark.parametrize("trigger", ["new_fitness", "off_track"])
def test_a_replan_keeps_the_chosen_days(trigger: str) -> None:
    base = _plan()
    plan = _with_days(base, 12)  # week 11 has not started, and stays on the fixed days
    acts = (
        _acts(plan, extra=[(TEST_DAY, 5.0, 23.5, "5k test")])
        if trigger == "new_fitness"
        else _acts(plan, last_two=0.6)
    )
    r = _run(plan, acts)
    assert r is not None and trigger in r.rules and r.program is not None
    layouts = {w.week: w.layout for w in r.program.weeks}
    assert layouts[11] is None
    assert all(
        layouts[w.week] == CHOSEN
        for w in r.program.weeks
        if w.week >= 12 and w.phase != "Race week"
    )
    assert r.program.weekly_structure == plan.weekly_structure
    assert DAYS_NOTE_TEXT in r.program.notes
    assert r.program.notes[-1].startswith("Re-planned on")
    for w in r.program.weeks:  # a test week maps its test by the rule, whatever its text
        if w.layout is not None and is_test_week(w):
            assert text_days(w)[1] != 6
