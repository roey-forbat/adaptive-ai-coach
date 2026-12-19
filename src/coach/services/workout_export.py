"""v3-7: a planned run as a file for the watch (services/today shows whether there is one).

The safety rules win here too: while recovery is low a quality session gets no file (the app
says to run it easy instead), and in an injury period the run is already replaced."""

from __future__ import annotations

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from coach.db.connection import DbTarget
from coach.engine.safety import SafetyAssessment
from coach.program import DaySession, Program
from coach.week_plan import scheduled_session
from coach.workout_file import parse, workout_file

DAYS_AHEAD = 7


def available(s: DaySession | None, program: Program | None, safety: SafetyAssessment) -> bool:
    if s is None or program is None:
        return False
    if not safety.intensity_allowed and s.kind in ("quality", "test"):
        return False
    return parse(s, program) is not None


def build(
    target: DbTarget, tz: ZoneInfo, program: Program | None, day: date, today: date
) -> tuple[str, bytes] | None:
    """(file name, FIT bytes) for the session planned on `day`, or None."""
    from coach.services.today import load_state  # the same data and safety as Today

    if program is None or not today <= day <= today + timedelta(days=DAYS_AHEAD):
        return None
    state = load_state(target, tz, today)
    s = scheduled_session(program, state.data.planned, day, state.data.injury)
    if not available(s, program, state.safety) or s is None:
        return None
    data = workout_file(s, program)
    return (f"coach-{day.isoformat()}.fit", data) if data else None
