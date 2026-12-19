"""The Plan screen as plain data, for the phone app's JSON API: this week (from your
calendar or the program) with each day's status, the week's suggestions, and the full
program. Reads only; the calendar write lives in `services.calendar_write`.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from coach.db.connection import DbTarget
from coach.program import Program, ProgramWeek, is_test_week, text_days
from coach.services import calendar_write
from coach.services.today import load_state
from coach.week_plan import build_week_plan
from coach.workout_analysis import session_short

KIND_LABEL = {
    "quality": "Quality",
    "easy": "Easy",
    "test": "Test",
    "long": "Long",
    "strength": "Gym",
    "race": "Race",
    "rest": "Rest",
    "cross": "Cross",
    "none": "",
}


SHORT_DAY = {6: "Sun", 0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu"}


def week_labels(
    week: ProgramWeek, *, style: Literal["plan", "short"] = "plan"
) -> tuple[str, str, str]:
    """Labels for a week's `monday` / `wednesday` / `long` texts.

    Fixed weeks keep today's labels; a week on chosen days (v3-3b) names the kind and day.
    """
    if week.layout is None:
        return ("Quality", "Easy", "Long") if style == "plan" else ("Mon", "Wed", "Long")
    first, second = text_days(week)
    kinds = ("Easy", "Test") if is_test_week(week) else ("Quality", "Easy")
    return f"{kinds[0]} · {SHORT_DAY[first]}", f"{kinds[1]} · {SHORT_DAY[second]}", "Long"


def next_sunday(today: date) -> date:
    """The start of next program week (the program's weeks run Sunday to Saturday)."""
    return today + timedelta(days=(6 - today.weekday()) % 7 or 7)


def _week(program: Program, db_path: DbTarget, tz: ZoneInfo, today: date) -> Any:
    state = load_state(db_path, tz, today)
    view = build_week_plan(
        program, state.data.activities, state.safety, today, state.data.planned, state.data.injury
    )
    if view is None:
        return None
    w = view.week
    block = program.block_for(w)
    days = []
    for d in view.days:
        s = d.session
        days.append(
            {
                "date": s.date.isoformat(),
                "status": d.status,
                "kind": s.kind,
                "kind_label": KIND_LABEL.get(s.kind, s.kind),
                "title": "Rest day" if s.kind == "rest" else session_short(s).split(" · ")[0],
                "km": s.km,
                "detail": (s.detail or None) if s.kind != "strength" else None,
                "actual": d.actual or None,
                "flexible": s.flexible,
            }
        )
    return {
        "number": w.week,
        "of": len(program.weeks),
        "phase": w.phase,
        "start": w.start.isoformat(),
        "end": w.end.isoformat(),
        "block": {"number": block.number, "name": block.name} if block else None,
        "target_km": view.target_km,
        "done_km": round(view.done_km, 1),
        "from_calendar": view.from_calendar,
        "days": days,
        "suggestions": [{"tone": i.tone, "text": i.text} for i in view.suggestions],
    }


def _program(program: Program, today: date) -> dict[str, Any]:
    current = program.week_for(today)

    def state(week_no: int, end: date) -> str:
        if current is not None and week_no == current.week:
            return "current"
        return "past" if end < today else "future"

    return {
        "title": program.title,
        "notes": list(program.notes),
        "weekly_structure": [
            {"day": d.day, "session": d.session, "kind": d.kind} for d in program.weekly_structure
        ],
        "paces": [
            {"type": p.type, "pace": p.pace, "rpe": p.rpe, "purpose": p.purpose}
            for p in program.paces
        ],
        "blocks": [
            {
                "number": b.number,
                "name": b.name,
                "goal": b.goal,
                "weeks": [
                    {
                        "week": w.week,
                        "start": w.start.isoformat(),
                        "end": w.end.isoformat(),
                        "phase": w.phase,
                        "quality": w.monday,
                        "easy": w.wednesday,
                        "long": w.long,
                        "total_km": w.total_km,
                        "labels": list(week_labels(w)),
                        "state": state(w.week, w.end),
                    }
                    for w in program.weeks
                    if b.weeks[0] <= w.week <= b.weeks[1]
                ],
            }
            for b in program.blocks
        ],
        "race_week": [{"date": r.date.isoformat(), "plan": r.plan} for r in program.race_week],
        "race_strategy": [
            {"segment": r.segment, "pace": r.pace, "guidance": r.guidance}
            for r in program.race_strategy
        ],
        "race_note": program.race_note,
        "success_signs": list(program.success_signs),
    }


def build_plan(
    db_path: DbTarget, tz: ZoneInfo, program: Program | None, today: date
) -> dict[str, Any]:
    """Everything the Plan screen needs, as JSON-ready data."""
    if program is None:
        return {"available": False}
    race = program.race
    return {
        "available": True,
        "today": today.isoformat(),
        "race": {
            "name": race.name,
            "date": race.date.isoformat(),
            "distance_km": race.distance_km,
            "goal_time": race.goal_time,
            "goal_pace": race.goal_pace,
            "start_date": program.start_date.isoformat(),
        },
        "week": _week(program, db_path, tz, today),
        "can_change_days": program.origin is not None
        and any(w.start >= next_sunday(today) and w.phase != "Race week" for w in program.weeks),
        "program": _program(program, today),
        "calendar": {
            "read": calendar_write.read_connected(),
            "write": calendar_write.write_connected(),
            "default_from": min(next_sunday(today), race.date).isoformat(),
            "default_to": race.date.isoformat(),
            "min": today.isoformat(),
            "max": race.date.isoformat(),
        },
    }
