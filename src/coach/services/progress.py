"""The Progress screen as plain data: weekly running, pace trend, training time, gym work,
recovery against your own baseline, and the race goal's long-run progress.

Descriptive numbers only (see docs/coaching-methodology.md). Missing values stay null.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from coach.analytics import fitness as fit
from coach.analytics.forecast import forecast, rates
from coach.analytics.load import daily_loads, load_series, summarize
from coach.analytics.strength_progress import from_sets
from coach.analytics.strength_progress import progress as strength_progress
from coach.analytics.year import year_view
from coach.db.connection import DbTarget
from coach.insights import goal_progress
from coach.program import Program
from coach.services.dashboard import DashboardData, build_view
from coach.services.today import load_state, longest_recent_km, primary_goal
from coach.week_plan import scheduled_session

RANGES = (4, 8, 12, 26)  # weeks the app may ask for


def _num(value: Any, digits: int = 2) -> float | None:
    """A plain float, or None for missing/NaN values (never invent data)."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, digits)


def _day(value: Any) -> str:
    return str(pd.Timestamp(value).date().isoformat())


def _fitness(data: Any, program: Program | None, start: date, weeks: int) -> dict[str, Any]:
    """Fitness estimate, race prediction against the goal, paces and the weekly trend."""
    est = fit.estimate(data.activities, data.as_of)
    race_m = program.race.distance_km * 1000 if program else fit.HALF_M
    goal_s = fit.parse_time(program.race.goal_time) if program else None
    out: dict[str, Any] = {
        "status": est.status,
        "vdot": est.vdot,
        "reasons": est.reasons,
        "runs_used": est.runs_used,
        "basis": None,
        "race": {
            "name": program.race.name if program else "Half marathon",
            "distance_km": round(race_m / 1000, 1),
            "goal": fit.clock(goal_s) if goal_s else None,
            "goal_s": goal_s,
            "goal_vdot": round(fit.vdot(race_m, goal_s), 1) if goal_s else None,
            "predicted": None,
            "predicted_s": None,
        },
        "equivalents": [],
        "zones": [],
        "trend": [],
    }
    if est.vdot is not None and est.best is not None:
        b = est.best
        predicted = fit.race_seconds(est.vdot, race_m)
        out["basis"] = {
            "date": b.day.isoformat(),
            "km": round(b.distance_m / 1000, 1),
            "time": fit.clock(b.seconds),
            "pace": fit.clock(b.seconds / (b.distance_m / 1000)),
            "test_like": b.test_like,
        }
        out["race"]["predicted"] = fit.clock(predicted)
        out["race"]["predicted_s"] = round(predicted)
        out["equivalents"] = [
            {"name": name, "time": fit.clock(fit.race_seconds(est.vdot, metres))}
            for name, metres in (
                ("10 km", fit.TEN_K_M),
                ("Half marathon", fit.HALF_M),
                ("Marathon", fit.MARATHON_M),
            )
        ]
        out["zones"] = [
            {"name": name, "fast": fit.clock(fast), "slow": fit.clock(slow)}
            for name, fast, slow in fit.zones(est.vdot)
        ]
    for day, value in fit.weekly_trend(data.activities, data.as_of, weeks):
        if day < start - timedelta(days=6):
            continue
        out["trend"].append(
            {
                "date": day.isoformat(),
                "vdot": value,
                "predicted_s": round(fit.race_seconds(value, race_m)) if value else None,
            }
        )
    return out


def _race_forecast(
    program: Program, data: DashboardData, days: list[Any], status: str
) -> dict[str, Any] | None:
    """v3-7: form on race morning if the plan is followed (analytics.forecast)."""
    if status == "insufficient_baseline":
        return None
    f = forecast(
        days,
        data.as_of,
        program.race.date,
        lambda d: scheduled_session(program, data.planned, d, data.injury),
        rates(data.activities, data.as_of),
    )
    if f is None:
        return None

    def point(d: Any) -> dict[str, float | None]:
        return {"ctl": _num(d.ctl, 1), "atl": _num(d.atl, 1), "tsb": _num(d.tsb, 1)}

    return {
        "race": program.race.name,
        "date": f.race_day.isoformat(),
        "days": (f.race_day - data.as_of).days,
        "now": point(f.now),
        "race_morning": point(f.race_morning),
        "notes": f.notes,
    }


def build_progress(
    db_path: DbTarget, tz: ZoneInfo, program: Program | None, today: date, weeks: int = 8
) -> dict[str, Any]:
    if weeks not in RANGES:
        raise ValueError(f"weeks must be one of {RANGES}")
    state = load_state(db_path, tz, today)
    data = state.data
    view = build_view(data, weeks)
    o = view.overview

    weekly_km = [
        {
            "week": _day(r.week_start),
            "km": _num(r.distance_km, 1),
            "runs": int(r.runs),
            "pace_s": _num(r.pace_s_per_km, 0),
        }
        for r in view.weekly_running.itertuples()
    ]
    pace = [
        {
            "date": _day(r.date),
            "pace_s": _num(r.pace_s_per_km, 0),
            "median_s": _num(r.rolling_median_s_per_km, 0),
            "km": _num(r.distance_km, 1),
        }
        for r in view.pace_trend.itertuples()
    ]
    by_week: dict[str, dict[str, float]] = {}
    for r in view.training_time.itertuples():
        by_week.setdefault(_day(r.week_start), {})[str(r.family)] = _num(r.hours, 2) or 0.0
    training = [
        {
            "week": wk,
            "run_h": v.get("run", 0.0),
            "strength_h": v.get("strength", 0.0),
            "other_h": v.get("other", 0.0),
        }
        for wk, v in sorted(by_week.items())
    ]
    strength = [
        {"week": _day(r.week_start), "sessions": int(r.sessions), "sets": int(r.working_sets)}
        for r in view.strength_weekly.itertuples()
    ]
    # v3-8b: up to today, so this morning's gym session is there. Logged sets are demo data.
    lifted = [f for f in (data.exercises, from_sets(data.sets)) if not f.empty]
    exercises = (
        strength_progress(pd.concat(lifted, ignore_index=True), view.start, data.as_of)
        if lifted
        else []
    )
    recovery = [
        {
            "date": _day(r.date),
            "hrv": _num(r.hrv, 1),
            "hrv_7d": _num(r.hrv_7d, 1),
            "hrv_low": _num(r.hrv_low, 1),
            "hrv_high": _num(r.hrv_high, 1),
            "rhr_7d": _num(r.rhr_7d, 1),
            "rhr_base": _num(r.rhr_base, 1),
            "sleep_h": _num(r.sleep_h, 2),
            "sleep_7d": _num(r.sleep_7d, 2),
        }
        for r in view.recovery.itertuples()
    ]

    goal = None
    longest = longest_recent_km(data, today)
    progress = [
        goal_progress(
            g,
            today,
            longest,
            program.peak_long_run if program and g.target_date == program.race.date else None,
        )
        for g in state.goals
    ]
    if (p := primary_goal(progress)) is not None and p.goal.target_date is not None:
        goal = {
            "name": p.goal.description,
            "date": p.goal.target_date.isoformat(),
            "days_to_go": p.days_to_go,
            "longest_km": p.current_long_km,
            "peak_km": p.peak_long_km,
            "peak_by": p.peak_by.isoformat() if p.peak_by else None,
            "status": p.status,
            "insights": [{"tone": i.tone, "text": i.text} for i in p.insights],
        }

    # Training load over the whole history (so the averages are as settled as they can be),
    # then shown for the chosen range. Completed days only (up to yesterday).
    load_out = None
    if data.data_start is not None and data.data_start < data.as_of:
        days = daily_loads(
            data.activities, data.wellness, data.data_start, data.as_of - timedelta(days=1)
        )
        series = load_series(days)
        s = summarize(series)
        race_out = _race_forecast(program, data, days, s.status) if program else None
        load_out = {
            "summary": {
                "status": s.status,
                "reasons": s.reasons,
                "atl": s.atl,
                "ctl": s.ctl,
                "tsb": s.tsb,
                "acwr": s.acwr,
                "ctl_change_7d": s.ctl_change_7d,
                "history_days": s.history_days,
            },
            "series": [
                {
                    "date": d.day.isoformat(),
                    "load": _num(d.load, 0),
                    "atl": _num(d.atl, 1),
                    "ctl": _num(d.ctl, 1),
                    "tsb": _num(d.tsb, 1),
                }
                for d in series
                if d.day >= view.start
            ],
            "race_forecast": race_out,
        }

    fitness_out = _fitness(data, program, view.start, weeks)

    def cmp(c: Any, digits: int = 1) -> dict[str, float | None]:
        return {"last_7d": _num(c.last_7d, digits), "prior_avg": _num(c.prior_weekly_avg, digits)}

    return {
        "weeks": weeks,
        "ranges": list(RANGES),
        "start": view.start.isoformat(),
        "end": view.end.isoformat(),
        "demo": "synthetic" in data.sources,
        "overview": {
            "run_km": cmp(o.run_km),
            "runs": cmp(o.runs),
            "strength_sessions": cmp(o.strength_sessions),
            "training_hours": cmp(o.training_hours),
            "adherence_pct_7d": _num(o.adherence_pct_7d, 0),
            "sleep_h_7d": _num(o.sleep_h_7d, 1),
            "hrv_7d": _num(o.hrv_7d, 0),
            "hrv_status": o.hrv_status,
            "rhr_7d": _num(o.rhr_7d, 0),
        },
        "weekly_km": weekly_km,
        "pace": pace,
        "training": training,
        "strength": strength,
        "exercises": exercises,
        "year": year_view(data.activities, data.data_start, data.as_of),
        "recovery": recovery,
        "load": load_out,
        "fitness": fitness_out,
        "goal": goal,
    }
