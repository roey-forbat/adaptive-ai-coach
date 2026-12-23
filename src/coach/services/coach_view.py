"""The Coach screen as plain data: this week so far, last week's review (the one posted to
your calendar on Saturdays), and a numbers-only summary you can paste into your own Claude
chat (no API call, no cost). Rule-based; no AI import.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from coach.ai.context import build_context, summary_for_chat
from coach.db.connection import DbTarget
from coach.program import Program
from coach.services import weekly_review as weekly_review_service
from coach.services.changes import build_changes
from coach.services.today import State, load_state, week_strip
from coach.week_plan import build_week_plan
from coach.weekly_review import WeeklyReview, build_weekly_review, session_text


def _saturday_on_or_after(day: date) -> date:
    return day + timedelta(days=(5 - day.weekday()) % 7)


def _review(r: WeeklyReview | None) -> dict[str, Any] | None:
    if r is None:
        return None
    w = r.week
    return {
        "week": w.week,
        "of": r.total_weeks,
        "phase": w.phase,
        "start": w.start.isoformat(),
        "end": w.end.isoformat(),
        "headline": r.headline,
        "tone": r.tone,
        "stats": [{"label": lbl, "value": v, "sub": s or None} for lbl, v, s in r.stats],
        "went_well": [{"tone": i.tone, "text": i.text} for i in r.went_well],
        "watch": [{"tone": i.tone, "text": i.text} for i in r.watch],
        "next": (
            {
                "week": r.next_week.week,
                "phase": r.next_week.phase,
                "target_km": r.next_target_km,
                "sessions": [
                    {"date": s.date.isoformat(), "text": session_text(s)}
                    for s in r.next_sessions
                    if s.kind not in ("rest", "none")
                ],
            }
            if r.next_week
            else None
        ),
        "suggestions": [{"tone": i.tone, "text": i.text} for i in r.suggestions],
    }


def _build(program: Program, state: State, saturday: date, as_of: date) -> WeeklyReview | None:
    return build_weekly_review(
        program,
        state.data.activities,
        state.data.planned,
        state.view.recovery,
        state.safety,
        saturday,
        as_of=as_of,
        feedback=state.data.feedback,
        injury=state.data.injury,
    )


def build_coach(
    db_path: DbTarget, tz: ZoneInfo, program: Program | None, today: date
) -> dict[str, Any]:
    state = load_state(db_path, tz, today)
    context = build_context(state.data, state.view, state.goals, state.safety)
    out: dict[str, Any] = {
        "today": today.isoformat(),
        "available": program is not None,
        "this_week": None,
        "last_week": None,
        "posted": None,
        "summary": summary_for_chat(context),
        "changes": build_changes(db_path, tz, state.data, today),
        "days": [],
    }
    if program is None:
        return out
    # The week as hills at the top of the Coach screen (the same strip as Today's).
    view = build_week_plan(
        program, state.data.activities, state.safety, today, state.data.planned, state.data.injury
    )
    out["days"] = week_strip(view.days) if view is not None else []
    this_saturday = _saturday_on_or_after(today)
    last_saturday = this_saturday - timedelta(days=7)
    out["this_week"] = _review(_build(program, state, this_saturday, min(today, this_saturday)))
    out["last_week"] = _review(_build(program, state, last_saturday, last_saturday))
    posted = weekly_review_service.last_posted(db_path)
    out["posted"] = posted.isoformat() if posted else None
    return out
