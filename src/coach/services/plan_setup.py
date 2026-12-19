"""Plan setup (v3-1): your recent data -> a starting point -> a generated training plan.

Reads the database read-only. It never writes or replaces the athlete's program file: the CLI
(`python -m coach.plan_generate`) previews the plan, and writes a *new* file only when asked.

Numbers come from data (analytics.baseline, analytics.fitness) or from the athlete; nothing is
invented. When the data is too thin and the athlete entered nothing, the answer is a PlanError
that says what to enter (docs/coaching-methodology.md -> "Never invent missing data").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from zoneinfo import ZoneInfo

from coach.analytics import fitness as fit
from coach.analytics.baseline import RunningBaseline, running_baseline
from coach.db.connection import DbTarget, db_exists
from coach.engine.plan_generator import (
    DISTANCES,
    Baseline,
    GeneratedPlan,
    PlanError,
    PlanRequest,
    generate,
)
from coach.engine.replan import Replan, replan
from coach.program import Program, StrengthWorkout
from coach.services.dashboard import load_dashboard_data
from coach.services.plan import week_labels

RESULT_DISTANCES: dict[str, float] = {
    "5k": 5000.0,
    "10k": fit.TEN_K_M,
    "half": fit.HALF_M,
    "marathon": fit.MARATHON_M,
}


@dataclass(frozen=True)
class DataBaseline:
    """What the data says, before the athlete adds anything."""

    running: RunningBaseline
    fitness: fit.FitnessEstimate
    as_of: date


def read_baseline(db_target: DbTarget, tz: ZoneInfo, today: date) -> DataBaseline:
    data = load_dashboard_data(db_target, tz, today)
    return DataBaseline(
        running_baseline(data.activities, data.as_of),
        fit.estimate(data.activities, data.as_of),
        data.as_of,
    )


def empty_baseline(as_of: date) -> DataBaseline:
    """No data at all (no database yet): every number must come from the athlete."""
    reason = "No running data yet."
    return DataBaseline(
        RunningBaseline("insufficient", reasons=[reason]),
        fit.FitnessEstimate("insufficient", reasons=[reason]),
        as_of,
    )


def parse_result(text: str) -> tuple[float, float]:
    """'10k=50:00' or '5.5=31:10' (km) -> (metres, seconds). Raises ValueError."""
    match = re.fullmatch(r"\s*([0-9.]+|5k|10k|half|marathon)\s*=\s*([0-9:]+)\s*", text, re.I)
    if not match:
        raise ValueError("a result looks like 5k=27:30, 10k=55:00, half=1:58:00 or 7.5=40:00")
    key, clock = match.group(1).lower(), match.group(2)
    if key in RESULT_DISTANCES:
        metres = RESULT_DISTANCES[key]
    else:
        try:
            metres = float(key) * 1000
        except ValueError as exc:
            raise ValueError(f"unknown distance {key!r}") from exc
    seconds = fit.parse_time(clock)
    if seconds is None or seconds <= 0 or metres < fit.MIN_RUN_M:
        raise ValueError("a result needs a time like 27:30 over at least 3 km")
    value = fit.vdot(metres, seconds)
    if not fit.PLAUSIBLE[0] <= value <= fit.PLAUSIBLE[1]:
        raise ValueError(f"{text.strip()} gives VDOT {value:.1f}, which isn't plausible")
    return metres, seconds


def make_baseline(
    found: DataBaseline,
    *,
    weekly_km: float | None = None,
    long_km: float | None = None,
    result: tuple[float, float] | None = None,
) -> Baseline:
    """Combine the data with what the athlete entered; what the athlete entered wins."""
    errors: list[str] = []
    weekly = weekly_km if weekly_km is not None else found.running.weekly_km
    longest = long_km if long_km is not None else found.running.long_km
    if weekly is None or longest is None:
        errors += found.running.reasons or ["No recent running volume."]
        errors.append("Enter your usual weekly km and your longest recent run.")
    source: Literal["estimate", "lower_bound", "entered"]
    if result is not None:
        vdot, source = round(fit.vdot(*result), 1), "entered"
    elif found.fitness.vdot is not None and found.fitness.status != "insufficient":
        vdot = found.fitness.vdot
        source = "estimate" if found.fitness.status == "estimate" else "lower_bound"
    else:
        vdot, source = 0.0, "entered"
        errors += found.fitness.reasons or ["No fitness estimate."]
        errors.append("Enter a recent race or test result, e.g. 5 km in 27:30.")
    if errors or weekly is None or longest is None:
        raise PlanError(errors)
    return Baseline(round(weekly, 1), round(longest, 1), vdot, source, found.as_of)


def build(
    db_target: DbTarget,
    tz: ZoneInfo,
    request: PlanRequest,
    *,
    weekly_km: float | None = None,
    long_km: float | None = None,
    result: tuple[float, float] | None = None,
    workouts: list[StrengthWorkout] | None = None,
) -> tuple[GeneratedPlan, Baseline]:
    """Your data plus what you entered -> a generated plan. Raises PlanError (with reasons)."""
    if db_exists(db_target):
        found = read_baseline(db_target, tz, request.start)
    elif None in (weekly_km, long_km, result):
        raise PlanError(
            [
                "No running data yet. Enter your usual weekly km, your longest recent run "
                "and a recent race or test result."
            ]
        )
    else:
        found = empty_baseline(request.start)
    base = make_baseline(found, weekly_km=weekly_km, long_km=long_km, result=result)
    return generate(request, base, strength_workouts=workouts), base


# --- the app's setup screen (v3-3a) ----------------------------------------------------------


def setup_view(db_target: DbTarget, tz: ZoneInfo, today: date) -> dict[str, Any]:
    """What the data says about you now, for the setup form (reads only)."""
    found = read_baseline(db_target, tz, today) if db_exists(db_target) else empty_baseline(today)
    run, fitness = found.running, found.fitness
    best = fitness.best
    return {
        "today": today.isoformat(),
        "running": {
            "status": run.status,
            "weekly_km": run.weekly_km,
            "long_km": run.long_km,
            "weeks": run.weeks,
            "reasons": list(run.reasons),
        },
        "fitness": {
            "status": fitness.status,
            "vdot": fitness.vdot,
            "best": (
                {
                    "date": best.day.isoformat(),
                    "km": round(best.distance_m / 1000, 1),
                    "time": fit.clock(best.seconds),
                }
                if best is not None
                else None
            ),
            "reasons": list(fitness.reasons),
        },
        "distances": [
            {"id": key, "label": d.label, "min_weeks": d.min_weeks, "max_weeks": d.max_weeks}
            for key, d in DISTANCES.items()
        ],
    }


def plan_view(plan: GeneratedPlan, base: Baseline) -> dict[str, Any]:
    """A generated plan as JSON for the preview: everything the athlete decides on."""
    prog, goal = plan.program, plan.goal
    return {
        "title": prog.title,
        "race": {
            "name": prog.race.name,
            "date": prog.race.date.isoformat(),
            "distance_km": prog.race.distance_km,
            "goal_time": prog.race.goal_time,
            "goal_pace": prog.race.goal_pace,
        },
        "start": {
            "date": prog.start_date.isoformat(),
            "weekly_km": base.weekly_km,
            "long_km": base.long_km,
            "vdot": base.vdot,
            "vdot_source": base.vdot_source,
        },
        "goal": {
            "verdict": goal.verdict,
            "text": goal.text,
            "predicted": goal.predicted,
            "suggested_goal": goal.suggested_goal,
        },
        "warnings": list(plan.warnings),
        "paces": [{"type": z.type, "pace": z.pace} for z in prog.paces],
        "weeks": [
            {
                "week": w.week,
                "start": w.start.isoformat(),
                "phase": w.phase,
                "total_km": w.total_km,
                "long_km": w.long_km,
                "sessions": [
                    {"label": label, "text": text}
                    for label, text in zip(
                        week_labels(w, style="short"), (w.monday, w.wednesday, w.long), strict=True
                    )
                ],
            }
            for w in prog.weeks
        ],
        "gym": [
            {"name": s.name, "exercises": [f"{e.name} {e.sets}" for e in s.exercises]}
            for s in prog.strength_workouts
        ],
    }


def summary(plan: GeneratedPlan, base: Baseline) -> str:
    """The plan as plain text for the terminal: goal check, warnings and the weekly table."""
    prog = plan.program
    race = prog.race
    lines = [
        prog.title,
        f"Race: {race.name}, {race.date:%a %d %b %Y}, {race.distance_km:g} km"
        + (f", goal {race.goal_time} ({race.goal_pace})" if race.goal_time else ""),
        f"Starting point: {base.weekly_km:g} km a week, longest run {base.long_km:g} km, "
        f"VDOT {base.vdot:g} ({base.vdot_source.replace('_', ' ')}), as of {base.as_of}",
        "",
        f"Goal check ({plan.goal.verdict.replace('_', ' ')}): {plan.goal.text}",
    ]
    lines += [f"Note: {w}" for w in plan.warnings]
    lines += ["", "Paces:"] + [f"  {z.type}: {z.pace}" for z in prog.paces]
    lines += ["", "Wk  Starts      Phase                      Km  Mon / Wed / Long"]
    for w in prog.weeks:
        lines.append(
            f"{w.week:>2}  {w.start:%a %d %b}  {w.phase:<24} {w.total_km or 0:>5g}  "
            f"{w.monday} / {w.wednesday} / {w.long}"
        )
    lines += ["", "Race week:"] + [f"  {r.date:%a %d %b}: {r.plan}" for r in prog.race_week]
    return "\n".join(lines)


# --- re-planning (v3-2b) -------------------------------------------------------------------


def replan_from_data(
    db_target: DbTarget, tz: ZoneInfo, today: date, program: Program
) -> Replan | None:
    """Re-check a generated plan against your recent runs and fitness (read-only)."""
    data = load_dashboard_data(db_target, tz, today)
    paused = data.injury.return_end if data.injury is not None else None
    return replan(
        program, today, data.activities, fit.estimate(data.activities, data.as_of), paused
    )


def replan_view(result: Replan) -> dict[str, Any]:
    """A proposed re-plan as plain JSON (stored with the update; the app shows it)."""
    weeks = {w.week: w for w in result.program.weeks} if result.program is not None else {}

    def labels(week: int) -> tuple[str, str, str]:
        w = weeks.get(week)
        return week_labels(w, style="short") if w is not None else ("Mon", "Wed", "Long")

    return {
        "rules": list(result.rules),
        "reasons": list(result.reasons),
        "from_week": result.from_week,
        "advice_only": result.program is None,
        "pace_changes": [{"zone": z, "before": a, "after": b} for z, a, b in result.pace_changes],
        "changes": [
            {
                "week": c.week,
                "start": c.start.isoformat(),
                "phase": c.phase,
                "before_km": c.before_km,
                "after_km": c.after_km,
                "before_long_km": c.before_long_km,
                "after_long_km": c.after_long_km,
                "sessions": [
                    {"label": label, "before": before, "after": after}
                    for label, before, after in zip(labels(c.week), c.before, c.after, strict=True)
                    if before != after
                ],
            }
            for c in result.changes
        ],
        "goal": (
            {"verdict": result.goal.verdict, "text": result.goal.text}
            if result.goal is not None
            else None
        ),
        "warnings": list(result.warnings),
    }


def replan_summary(view: dict[str, Any]) -> str:
    """A proposed re-plan (`replan_view`) as plain text: why, what changes, the goal check."""
    lines = ["Proposed plan update:"] + [f"- {r}" for r in view["reasons"]]
    if view["advice_only"]:
        lines += ["", "No new plan: the advice above comes first."]
        return "\n".join(lines)
    if view["pace_changes"]:
        lines += ["", "Paces:"] + [
            f"  {z['zone']}: {z['before']} -> {z['after']}" for z in view["pace_changes"]
        ]
    if view["changes"]:
        lines += ["", f"Weeks from week {view['from_week']}:"]
        for c in view["changes"]:
            before, after = c["before_km"], c["after_km"]
            km = f"{before:g} -> {after:g} km" if before != after else f"{after or 0:g} km"
            start = date.fromisoformat(c["start"])
            lines.append(f"  {c['week']:>2}  {start:%a %d %b}  {c['phase']:<22} {km}")
            for s in c["sessions"]:
                lines.append(f"        {s['label']}: {s['after']}  (was: {s['before']})")
    if view["goal"] is not None:
        verdict = view["goal"]["verdict"].replace("_", " ")
        lines += ["", f"Goal check ({verdict}): {view['goal']['text']}"]
    lines += [f"Note: {w}" for w in view["warnings"]]
    return "\n".join(lines)
