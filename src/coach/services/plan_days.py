"""Change my days (v3-3b step 1): the athlete chooses new training days for a running plan.

`days_view` says what can be chosen, `preview` builds the new plan version (every week from
the chosen start week to the taper gets the placed layout; race week keeps its fixed plan),
and `apply` stores exactly that version (source 'replan', Undo for 7 days) after checking
that the plan has not changed since the preview. Nothing here writes to the calendar: the
app opens the calendar card for the changed weeks afterwards, and that card deletes nothing.
The placement rules live in `engine.week_layout`. Only plans the coach generated (with an
`origin`) can change their days; the hand-written plan stays as it is.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from coach.db.connection import DbTarget
from coach.engine.plan_generator import gym_workouts
from coach.engine.week_layout import DAY_NAMES, ROLE_NAMES, Placement, describe, place
from coach.program import (
    DAYS_NOTE,
    DEFAULT_DAYS,
    ROLE_WEEKDAY,
    TRAINING_WEEKDAYS,
    Program,
    ProgramWeek,
    StructureDay,
    TrainingDays,
)
from coach.services import program_store
from coach.services.plan import next_sunday

FIXED_PHASES = ("Race week",)
SHORT = {6: "Sun", 0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat"}


class DaysError(Exception):
    """A change of days that can't be made; the message is for the athlete."""


@dataclass(frozen=True)
class DaysPreview:
    program: Program  # the new version
    base_hash: str  # the fingerprint of the plan it was built from
    from_week: int
    placement: Placement
    changed_weeks: tuple[int, ...]
    warnings: tuple[str, ...]


def _start_weeks(program: Program, today: date) -> list[ProgramWeek]:
    """From next week to the last taper week (never race week)."""
    earliest = next_sunday(today)
    return [w for w in program.weeks if w.start >= earliest and w.phase not in FIXED_PHASES]


def _label(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def days_view(program: Program | None, today: date) -> dict[str, Any]:
    """What the "Change my days" card offers: the days now and the weeks it can start."""
    weeks = _start_weeks(program, today) if program is not None else []
    can = program is not None and program.origin is not None and bool(weeks)
    days = TrainingDays.from_layout(weeks[0].layout) if weeks else DEFAULT_DAYS
    return {
        "can_change": can,
        "days": days.as_dict(),
        "start_weeks": [{"week": w.week, "start": w.start.isoformat()} for w in weeks]
        if can
        else [],
    }


def _summary(days: TrainingDays) -> str:
    marks = days.weekday_marks()
    return ", ".join(f"{SHORT[d]} {marks[d]}" for d in TRAINING_WEEKDAYS)


def _workouts(program: Program, placement: Placement) -> tuple[list[Any], list[str]]:
    """The plan's gym workouts for chosen days, and warnings about kept ones not scheduled.

    Roles use the workout set for that role's usual weekday (upper Sunday, legs Tuesday,
    full Thursday). A role with no workout there gets the generated one.
    """
    workouts = list(program.strength_workouts)
    warnings = [
        f"Your workout '{w.name}' is set for {DAY_NAMES.get(w.weekday, SHORT[w.weekday])}. "
        "With chosen days, only workouts set for Sunday, Tuesday or Thursday are scheduled, "
        "so this one is not."
        for w in workouts
        if w.weekday not in ROLE_WEEKDAY.values()
    ]
    layout = placement.layout
    generated = {w.weekday: w for w in gym_workouts()}
    for role, weekday in ROLE_WEEKDAY.items():
        used = getattr(layout, role) is not None
        if used and program.strength_workout(weekday) is None:
            workouts.append(generated[weekday])
    return workouts, warnings


def preview(
    program: Program | None, days: TrainingDays, from_week: int, today: date
) -> DaysPreview:
    if program is None or program.origin is None:
        raise DaysError("Only a plan the coach made can change its days.")
    starts = {w.week: w for w in _start_weeks(program, today)}
    if from_week not in starts:
        raise DaysError("Choose a start week from next week to the taper.")
    placement = place(days)
    new_layout = None if days == DEFAULT_DAYS else placement.layout
    weeks = [
        w.model_copy(update={"layout": new_layout})
        if w.week >= from_week and w.phase not in FIXED_PHASES
        else w
        for w in program.weeks
    ]
    changed = tuple(
        n.week for o, n in zip(program.weeks, weeks, strict=True) if o.layout != n.layout
    )
    if not changed:
        raise DaysError("These are already your days from that week.")

    start = starts[from_week].start
    workouts, workout_warnings = (
        _workouts(program, placement) if new_layout is not None else (program.strength_workouts, [])
    )
    warnings = (*placement.warnings, *workout_warnings)
    previous = next((w for w in program.weeks if w.week == from_week - 1), None)
    structure: list[StructureDay] = describe(new_layout)
    if previous is not None:
        structure = [
            StructureDay(day=f"Until {_label(previous.end)}", session="", kind="header"),
            *describe(previous.layout),
            StructureDay(day=f"From {_label(start)}", session="", kind="header"),
            *structure,
        ]
    note = " ".join(
        [f"{DAYS_NOTE} from {_label(start)}: {_summary(days)}.", *placement.left_out, *warnings]
    )
    notes = [n for n in program.notes if not n.startswith(DAYS_NOTE)]
    new = program.model_copy(
        update={
            "weeks": weeks,
            "weekly_structure": structure,
            "notes": [*notes, note],
            "strength_workouts": workouts,
        }
    )
    return DaysPreview(
        Program.model_validate(new.model_dump()),
        program_store.fingerprint(program),
        from_week,
        placement,
        changed,
        tuple(warnings),
    )


def _strip(placement: Placement) -> list[dict[str, str]]:
    layout = placement.layout
    out = []
    for i, wd in enumerate((6, 0, 1, 2, 3, 4, 5)):
        role = layout.role_on(wd)
        if wd in (4, 5):
            if layout.long_day == 5:
                kind, title = ("long", "Long run") if wd == 5 else ("rest", "Rest")
            else:
                kind, title = "long", "Long run or rest"
        elif wd == layout.quality:
            kind, title = "quality", "Quality run"
        elif wd == layout.easy:
            kind, title = "easy", "Easy run"
        elif role is not None:
            kind, title = "strength", ROLE_NAMES[role]
        else:
            kind, title = "rest", "Rest"
        out.append({"day": SHORT[wd], "kind": kind, "title": title, "reason": placement.reasons[i]})
    return out


def preview_view(p: DaysPreview) -> dict[str, Any]:
    by_week = {w.week: w for w in p.program.weeks}
    start = by_week[p.from_week].start
    return {
        "from": {"week": p.from_week, "start": start.isoformat()},
        "strip": _strip(p.placement),
        "warnings": list(p.warnings),
        "notes": list(p.placement.left_out),
        "weeks": [{"week": n, "start": by_week[n].start.isoformat()} for n in p.changed_weeks],
    }


def apply(target: DbTarget, file: Path, p: DaysPreview, today: date) -> tuple[int, dict[str, str]]:
    """Store the previewed version. Refused if the plan changed or the start week began."""
    plan = program_store.active(target, file)
    if plan is None or program_store.fingerprint(plan.program) != p.base_hash:
        raise DaysError("Your plan changed since the preview. Choose the days again.")
    start = next(w.start for w in p.program.weeks if w.week == p.from_week)
    if start <= today:
        raise DaysError("This week has started; choose the days again.")
    version = program_store.replace(
        target, file, p.program, "replan", f"Days changed from week {p.from_week}."
    )
    return version, {"start": start.isoformat(), "end": p.program.race.date.isoformat()}
