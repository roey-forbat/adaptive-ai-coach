"""Today's screen as plain data, for the phone app's JSON API.

The same rules as the Streamlit Today tab (session, morning brief, Coach's take, check-in,
readiness), returned as JSON-ready dicts. No Streamlit, no HTML, and no AI SDK import:
`coach.ai.context` is plain Python. Reads the database read-only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from coach.ai.context import build_context
from coach.analytics.intervals import summary as interval_summary
from coach.analytics.workout import pace_str, workout_facts
from coach.checkins import for_day
from coach.db import connect
from coach.db.connection import DbTarget
from coach.db.repositories import GoalRepository
from coach.domain import Goal
from coach.engine.safety import SafetyAssessment, assess
from coach.if_tired import if_tired
from coach.insights import GoalProgress, Insight, goal_progress
from coach.morning_brief import build_morning_brief
from coach.program import DaySession, Program
from coach.services import checkin as checkin_service
from coach.services import workout_export
from coach.services.dashboard import (
    DashboardData,
    DashboardView,
    build_view,
    load_dashboard_data,
)
from coach.services.sync import GARMIN, GCAL, last_success
from coach.session_face import done_face, face
from coach.timeutil import to_db
from coach.week_plan import DayPlan, WeekPlanView, build_week_plan, scheduled_session
from coach.workout_analysis import analyze_workout, session_family, session_short

ANALYSIS_DAYS = 3  # the Coach's take looks at the latest workout of the last 3 days
READINESS_LABEL = {"green": "Ready to train", "amber": "Take it easier", "red": "Recover today"}
RECOVERY_TITLE = {
    "within normal range": "Recovered",
    "above normal range": "Fresh",
    "below normal range": "Under-recovered",
}


# --- small pure helpers (shared with the Streamlit Today tab) ------------------------------


def pace_hint(program: Program | None, s: DaySession) -> str:
    if s.kind in ("easy", "long") and program and (rng := program.pace_range("Easy")):
        return (
            f"Easy pace {pace_str(rng[0])} to {pace_str(rng[1])}, RPE 2-3: "
            "you can talk in full sentences."
        )
    if s.kind == "quality":
        return "Warm up well, hit the paces in the session, keep the recoveries easy."
    if s.kind == "test":
        return "Warm up fully, then run the test evenly: start controlled, finish strong."
    if s.kind == "strength":
        return "Follow your gym program; keep 1-2 reps in reserve on the big lifts."
    if s.kind == "cross":
        return "Easy and pain-free: you can talk in full sentences. Stop if anything hurts."
    if s.kind == "race":
        return "Race day: start calm (5:18-5:20 for km 1-3) and settle at goal pace."
    return ""


def plan_progress_pct(program: Program | None, today: date) -> float | None:
    """How far through the training program we are, by days."""
    if program is None:
        return None
    total = (program.race.date - program.start_date).days + 1
    done = (today - program.start_date).days + 1
    return max(0.0, min(100.0, 100 * done / total)) if total > 0 else None


def longest_recent_km(data: DashboardData, today: date, days: int = 28) -> float | None:
    acts = data.activities
    runs = acts[
        (acts["family"] == "run") & (acts["date"] > pd.Timestamp(today) - pd.Timedelta(days=days))
    ]
    longest = runs["distance_m"].max()
    return None if pd.isna(longest) else round(float(longest) / 1000, 1)


def primary_goal(progress: list[GoalProgress]) -> GoalProgress | None:
    dated = [p for p in progress if p.days_to_go is not None and p.days_to_go >= 0]
    return min(dated, key=lambda p: (p.goal.priority, p.days_to_go or 0)) if dated else None


def _insight(i: Insight | None) -> dict[str, str] | None:
    return {"tone": i.tone, "text": i.text} if i is not None else None


def _insights(items: list[Insight]) -> list[dict[str, str]]:
    return [{"tone": i.tone, "text": i.text} for i in items]


# --- the blocks --------------------------------------------------------------------------


def _session(
    s: DaySession | None,
    program: Program | None,
    safety: SafetyAssessment,
    done_families: set[str] | None = None,
) -> Any:
    """`done_families`: the workout families recorded that day (today only), so the app can
    say whether the planned session is done, or was swapped for something else."""
    if s is None or s.kind == "none":
        return None
    family = session_family(s.kind)
    done = None if done_families is None or family is None else family in done_families
    notes: list[dict[str, str]] = []
    if not safety.intensity_allowed and s.kind in ("quality", "test"):
        notes.append(
            {"tone": "warn", "text": "Recovery is low: run it easy instead of the quality session."}
        )
    return {
        "kind": s.kind,
        "family": family,
        "done": done,
        "title": "Rest day" if s.kind == "rest" else session_short(s).split(" · ")[0],
        "short": "Rest day" if s.kind == "rest" else session_short(s),
        "detail": s.detail or None,
        "km": s.km,
        "flexible": s.flexible,
        "hint": pace_hint(program, s) or None,
        "watch_file": workout_export.available(s, program, safety),  # v3-7
        "if_tired": if_tired(s),
        "notes": notes,
    }


def _readiness(safety: SafetyAssessment) -> dict[str, Any]:
    return {
        "level": safety.readiness,
        "label": READINESS_LABEL.get(safety.readiness, safety.readiness),
        "intensity_allowed": safety.intensity_allowed,
        "reasons": [
            {"tone": "note" if g.severity == "info" else "warn", "text": g.reason}
            for g in safety.guardrails
        ],
    }


def _recovery(context: dict[str, Any]) -> dict[str, Any]:
    r = context.get("recovery_now") or {}
    low, high = (r.get("hrv_normal_range_ms") or [None, None])[:2]
    status = r.get("hrv_status") or "insufficient data"
    return {
        "title": RECOVERY_TITLE.get(status, "Building baseline"),
        "status": status,
        "hrv_7d_ms": r.get("hrv_7d_ms"),
        "hrv_range_ms": [low, high] if low and high else None,
        "resting_hr_7d": r.get("resting_hr_7d"),
        "resting_hr_baseline": r.get("resting_hr_baseline"),
        "sleep_7d_h": r.get("sleep_7d_h"),
    }


def _take(
    data: DashboardData,
    view: Any,
    program: Program | None,
    safety: SafetyAssessment,
    today: date,
) -> dict[str, Any] | None:
    acts = data.activities
    recent = acts[acts["date"] >= pd.Timestamp(today - timedelta(days=ANALYSIS_DAYS - 1))]
    if recent.empty:
        return None
    latest = recent.sort_values("start_utc").iloc[-1]
    facts = workout_facts(int(latest["id"]), acts, view.plan_status, view.recovery)
    if facts is None:
        return None
    day = latest["date"].date()
    session = scheduled_session(program, data.planned, day, data.injury) if program else None
    nxt_day = today if day < today else today + timedelta(days=1)
    nxt = scheduled_session(program, data.planned, nxt_day, data.injury) if program else None
    a = analyze_workout(
        facts,
        session,
        program=program,
        safety=safety,
        next_session=nxt,
        checkin=for_day(data.feedback, day),
    )
    when = "today" if day == today else "yesterday" if day == today - timedelta(1) else "earlier"
    return {
        "day": day.isoformat(),
        "when": when,
        "family": a.family,
        "title": a.title,
        "tag": a.tag,
        "tone": a.tone,
        "headline": a.headline,
        "planned": a.planned,
        "stats": [{"label": lbl, "value": v, "sub": s or None} for lbl, v, s in a.stats],
        "points": _insights(a.points),
        "next": _insight(a.next_step),
        "intervals": _intervals(data.intervals.get(int(latest["id"]))),
        "run_id": int(latest["id"]) if int(latest["id"]) in data.details else None,
        "face": done_face(facts, data.intervals.get(int(latest["id"])), session)
        if day == today
        else None,
    }


def _hero(
    session: DaySession | None,
    program: Program | None,
    safety: SafetyAssessment,
    take: dict[str, Any] | None,
    trained: bool,
) -> dict[str, Any]:
    """Horizon: the top of the screen. After a workout, what was done; before, what is planned."""
    if trained and take is not None and take["face"] is not None:
        return dict(take["face"])
    if session is None or program is None or session.kind == "none":
        return {
            "title": "No plan today",
            **dict.fromkeys(
                ("sub", "note", "cue", "hills", "planned_hills", "lifts", "reps"), None
            ),
            "eased": False,
        }
    return face(
        session, program, ease=not safety.intensity_allowed, cue=pace_hint(program, session)
    )


def _intervals(iv: dict[str, Any] | None) -> dict[str, Any] | None:
    """v3-7: the reps of the latest workout, from its FIT file (stored by the Garmin sync)."""
    if not iv or not iv.get("reps"):
        return None
    return {
        "summary": interval_summary(iv),
        "source": iv["source"],
        "reps": [
            {
                "n": r["n"],
                "distance_m": r["distance_m"],
                "time_s": r["time_s"],
                "pace_s": r["pace_s"],
                "avg_hr": r["avg_hr"],
            }
            for r in iv["reps"]
        ],
        "rest_s": iv.get("rest_s"),
    }


def _goal(
    data: DashboardData, goals: list[Any], program: Program | None, today: date
) -> dict[str, Any] | None:
    longest = longest_recent_km(data, today)
    progress = [
        goal_progress(
            g,
            today,
            longest,
            program.peak_long_run if program and g.target_date == program.race.date else None,
        )
        for g in goals
    ]
    p = primary_goal(progress)
    if p is None or p.goal.target_date is None:
        return None
    is_race = program is not None and p.goal.target_date == program.race.date
    return {
        "name": program.race.name if program is not None and is_race else p.goal.description,
        "date": p.goal.target_date.isoformat(),
        "days_to_go": p.days_to_go,
        "goal_time": program.race.goal_time if program is not None and is_race else None,
    }


def week_strip(days: list[DayPlan]) -> list[dict[str, Any]]:
    """The week strip. The long run "Friday or Saturday" is one session, so it is drawn once:
    where it was done, else today, else on the first of the two days."""
    either = [d for d in days if d.session.flexible and d.status != "rest"]
    chosen = next(
        (d for d in either if d.status in ("done", "today")), either[0] if either else None
    )
    out = []
    for d in days:
        rest = d.session.flexible and d is not chosen
        out.append(
            {
                "date": d.session.date.isoformat(),
                "family": None if rest else session_family(d.session.kind),
                "km": None if rest else d.session.km,
                "status": "rest" if rest else d.status,
            }
        )
    return out


def _or_rest(s: DaySession | None, view: WeekPlanView | None) -> DaySession | None:
    """A Friday/Saturday long run already done on the other day: today is the rest day."""
    if s is None or not s.flexible or view is None:
        return s
    if any(d.session.date == s.date and d.status == "rest" for d in view.days):
        return DaySession(s.date, "rest", "Rest day", "", None)
    return s


def _week(program: Program | None, view: WeekPlanView | None, today: date) -> dict[str, Any] | None:
    if program is None or (week := program.week_for(today)) is None:
        return None
    return {
        "number": week.week,
        "of": max(w.week for w in program.weeks),
        "phase": week.phase,
        "done_km": view.done_km if view is not None else None,
        "target_km": view.target_km if view is not None else None,
        "plan_pct": plan_progress_pct(program, today),
        "days": week_strip(view.days) if view is not None else [],
    }


def _checkin(data: DashboardData, today: date, trained: bool) -> dict[str, Any]:
    current = for_day(data.feedback, today)
    return {
        "done": current is not None,
        "trained": trained,
        "values": (
            {k: current[k] for k in ("rpe", "soreness", "fatigue", "pain_location", "ill")}
            if current is not None
            else None
        ),
        "pain_areas": list(checkin_service.PAIN_AREAS),
    }


RECENT_DAYS = 7


def _recent(data: DashboardData, tz: ZoneInfo, today: date) -> list[dict[str, Any]]:
    """The last week's workouts, newest first (the old Today tab's "Recent workouts")."""
    acts = data.activities
    window = acts[acts["date"] >= pd.Timestamp(today - timedelta(days=RECENT_DAYS - 1))]
    out: list[dict[str, Any]] = []
    for r in window.sort_values("start_utc", ascending=False).itertuples():
        dist = float(r.distance_m) if pd.notna(r.distance_m) and r.distance_m > 0 else None
        secs = float(r.duration_s) if pd.notna(r.duration_s) and r.duration_s > 0 else None
        km = round(dist / 1000, 1) if dist else None
        start = pd.Timestamp(r.start_utc)
        out.append(
            {
                "id": int(r.id),
                "date": pd.Timestamp(r.date).date().isoformat(),
                "time": start.tz_convert(tz).strftime("%H:%M") if start.tzinfo else None,
                "family": str(r.family),
                "name": str(r.name)[:60] if isinstance(r.name, str) and r.name else None,
                "km": km,
                "minutes": round(secs / 60) if secs else None,
                "pace": pace_str(secs / (dist / 1000))
                if secs and dist and r.family == "run"
                else None,
                "avg_hr": int(r.avg_hr) if pd.notna(r.avg_hr) else None,
                "detail": int(r.id) in data.details,  # GET /api/run/{id} has it
            }
        )
    return out


def _iso(value: Any) -> str | None:
    return to_db(value) if value is not None else None


@dataclass(frozen=True)
class State:
    """Everything the screens are built from, loaded read-only once per request."""

    data: DashboardData
    view: DashboardView
    goals: list[Goal]
    safety: SafetyAssessment


def load_state(db_path: DbTarget, tz: ZoneInfo, today: date) -> State:
    data = load_dashboard_data(db_path, tz, today)
    view = build_view(data, 8)
    conn = connect(db_path, read_only=True)
    try:
        goals = GoalRepository(conn).list()
    finally:
        conn.close()
    return State(
        data, view, goals, assess(view.recovery, data.activities, data.feedback, data.as_of)
    )


def build_today(
    db_path: DbTarget, tz: ZoneInfo, program: Program | None, today: date
) -> dict[str, Any]:
    """Everything the Today screen needs, as JSON-ready data."""
    state = load_state(db_path, tz, today)
    data, view, goals, safety = state.data, state.view, state.goals, state.safety
    context = build_context(data, view, goals, safety)
    todays = data.activities[data.activities["date"] == pd.Timestamp(today)]
    trained = not todays.empty
    done_families = {str(f) for f in todays["family"]}
    week = (
        build_week_plan(program, data.activities, safety, today, data.planned, data.injury)
        if program
        else None
    )
    session = scheduled_session(program, data.planned, today, data.injury) if program else None
    session = _or_rest(session, week)

    brief = None
    if program is not None and session is not None and not trained:
        b = build_morning_brief(
            program, session, view.recovery, safety, data.feedback, data.activities
        )
        if b is not None:
            brief = {
                "headline": b.headline.removeprefix("Today: "),
                "plan": b.plan,
                "readiness": b.readiness,
                "adjustments": _insights(b.adjustments),
                "focus": _insight(b.focus),
            }
    tomorrow = (
        scheduled_session(program, data.planned, today + timedelta(days=1), data.injury)
        if program
        else None
    )
    tomorrow = _or_rest(tomorrow, week)
    take = _take(data, view, program, safety, today)
    return {
        "date": today.isoformat(),
        "demo": "synthetic" in data.sources,
        "phase": "after" if trained else "before",
        "hero": _hero(session, program, safety, take, trained),
        "session": _session(session, program, safety, done_families),
        "readiness": _readiness(safety),
        "brief": brief,
        "take": take,
        "checkin": _checkin(data, today, trained),
        "tomorrow": _session(tomorrow, program, safety),
        "recovery": _recovery(context),
        "goal": _goal(data, goals, program, today),
        "week": _week(program, week, today),
        "recent": _recent(data, tz, today),
        "sync": {
            "garmin": _iso(last_success(db_path, GARMIN)),
            "calendar": _iso(last_success(db_path, GCAL)),
        },
    }
