"""Change my days (v3-3b step 1): preview and apply on a made-up generated plan."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from coach.engine.plan_generator import Baseline, PlanRequest, generate
from coach.program import DEFAULT_DAYS, Program, StrengthWorkout, TrainingDays, WeekLayout
from coach.services import plan_days, plan_updates, program_store
from coach.services.plan_days import DaysError

TODAY = date(2026, 12, 10)  # Thursday of week 2
CUJ1 = TrainingDays(sun="run", mon="gym", tue="run", wed="gym", thu="gym")


def _plan(*, keep: list[StrengthWorkout] | None = None) -> Program:
    req = PlanRequest(
        race_name="Days Half",
        race_date=date(2027, 3, 5),
        distance="half",
        goal_time="1:55:00",
        start=date(2026, 11, 29),
    )
    base = Baseline(30, 12, 42.0, "lower_bound", date(2026, 11, 28))
    return generate(req, base, strength_workouts=keep).program


def test_the_view_offers_next_week_to_the_taper() -> None:
    view = plan_days.days_view(_plan(), TODAY)
    assert view["can_change"] is True and view["days"] == DEFAULT_DAYS.as_dict()
    weeks = view["start_weeks"]
    assert weeks[0] == {"week": 3, "start": "2026-12-13"}
    assert weeks[-1]["week"] == _plan().weeks[-2].week  # the last taper week, never race week


def test_a_hand_written_plan_cannot_change_its_days() -> None:
    plan = _plan().model_copy(update={"origin": None})
    assert plan_days.days_view(plan, TODAY)["can_change"] is False
    with pytest.raises(DaysError, match="Only a plan the coach made"):
        plan_days.preview(plan, CUJ1, 3, TODAY)


@pytest.mark.parametrize("week", [1, 2, 99])
def test_the_start_week_must_be_offered(week: int) -> None:
    with pytest.raises(DaysError, match="Choose a start week"):
        plan_days.preview(_plan(), CUJ1, week, TODAY)


def test_nothing_to_change_is_refused() -> None:
    with pytest.raises(DaysError, match="already your days"):
        plan_days.preview(_plan(), DEFAULT_DAYS, 3, TODAY)


def test_only_weeks_from_the_start_week_change() -> None:
    plan = _plan()
    p = plan_days.preview(plan, CUJ1, 5, TODAY)
    layout = WeekLayout(quality=1, easy=6, upper=0, legs=2, full=3)
    by_week = {w.week: w for w in p.program.weeks}
    assert all(by_week[n].layout is None for n in range(1, 5))
    race = p.program.weeks[-1]
    assert race.phase == "Race week" and race.layout is None
    assert set(p.changed_weeks) == {w.week for w in p.program.weeks if 5 <= w.week < race.week}
    assert all(by_week[n].layout == layout for n in p.changed_weeks)
    assert p.base_hash == program_store.fingerprint(plan)
    # the texts and volume are untouched
    assert [(w.monday, w.total_km) for w in p.program.weeks] == [
        (w.monday, w.total_km) for w in plan.weeks
    ]


def test_the_default_days_store_no_layout() -> None:
    changed = plan_days.preview(_plan(), CUJ1, 3, TODAY).program
    back = plan_days.preview(changed, DEFAULT_DAYS, 6, TODAY)
    weeks = {w.week: w for w in back.program.weeks}
    assert weeks[5].layout is not None and weeks[6].layout is None
    assert back.changed_weeks[0] == 6


def test_the_week_summary_and_days_note() -> None:
    p = plan_days.preview(_plan(), CUJ1, 5, TODAY)
    rows = [(r.day, r.session, r.kind) for r in p.program.weekly_structure]
    assert rows[0] == ("Until Sat 26 Dec", "", "header")
    assert rows[7] == ("From Sun 27 Dec", "", "header")
    assert rows[8] == ("Sunday", "Easy run", "easy")
    assert len(rows) == 14
    days_notes = [n for n in p.program.notes if n.startswith("Your days")]
    assert days_notes == ["Your days from Sun 27 Dec: Sun run, Mon gym, Tue run, Wed gym, Thu gym."]
    again = plan_days.preview(p.program, DEFAULT_DAYS, 8, TODAY).program
    assert [n for n in again.notes if n.startswith("Your days")] == [
        "Your days from Sun 17 Jan: Sun gym, Mon run, Tue gym, Wed run, Thu gym."
    ]


def test_a_missing_kept_workout_is_filled_and_an_odd_one_warned() -> None:
    keep = [
        StrengthWorkout(key="A", name="My upper", weekday=6),
        StrengthWorkout(key="M", name="Monday pump", weekday=0),
    ]
    p = plan_days.preview(_plan(keep=keep), CUJ1, 3, TODAY)
    names = {w.weekday: w.name for w in p.program.strength_workouts}
    assert names[6] == "My upper" and names[0] == "Monday pump"
    assert names[1].startswith("Workout B") and names[3].startswith("Workout C")
    assert any("Monday pump" in w and "not" in w for w in p.warnings)


def _store(tmp_path: Path, plan: Program) -> tuple[Path, Path]:
    file = tmp_path / "program.json"
    file.write_text(json.dumps(plan.model_dump(mode="json")), encoding="utf-8")
    return tmp_path / "coach.sqlite", file


def test_apply_stores_the_version_and_undo_goes_back(tmp_path: Path) -> None:
    plan = _plan()
    db, file = _store(tmp_path, plan)
    p = plan_days.preview(plan, CUJ1, 5, TODAY)
    version, calendar = plan_days.apply(db, file, p, TODAY)
    assert calendar == {"start": "2026-12-27", "end": "2027-03-05"}
    active = program_store.active(db, file)
    assert active is not None and active.version == version and active.program == p.program
    assert [r["source"] for r in program_store.history(db)] == ["replan", "file"]
    assert plan_updates.last_applied(db)["version"] == version  # type: ignore[index]
    plan_updates.undo(db, version)
    back = program_store.current(db, file)
    assert back is not None and program_store.fingerprint(back) == program_store.fingerprint(plan)


def test_apply_is_refused_after_the_plan_changed(tmp_path: Path) -> None:
    plan = _plan()
    db, file = _store(tmp_path, plan)
    p = plan_days.preview(plan, CUJ1, 5, TODAY)
    program_store.activate(db, plan.model_copy(update={"title": "Edited"}), "file", "x")
    with pytest.raises(DaysError, match="changed since the preview"):
        plan_days.apply(db, file, p, TODAY)


def test_apply_is_refused_once_the_start_week_began(tmp_path: Path) -> None:
    plan = _plan()
    db, file = _store(tmp_path, plan)
    p = plan_days.preview(plan, CUJ1, 3, TODAY)
    with pytest.raises(DaysError, match="This week has started"):
        plan_days.apply(db, file, p, date(2026, 12, 13))


def test_preview_view() -> None:
    out = plan_days.preview_view(plan_days.preview(_plan(), CUJ1, 5, TODAY))
    assert out["from"] == {"week": 5, "start": "2026-12-27"}
    assert [(d["day"], d["kind"], d["title"]) for d in out["strip"]] == [
        ("Sun", "easy", "Easy run"),
        ("Mon", "strength", "Upper body"),
        ("Tue", "quality", "Quality run"),
        ("Wed", "strength", "Leg day"),
        ("Thu", "strength", "Full body"),
        ("Fri", "long", "Long run or rest"),
        ("Sat", "long", "Long run or rest"),
    ]
    assert out["warnings"] == [] and out["notes"] == []
    assert out["weeks"][0] == {"week": 5, "start": "2026-12-27"}
