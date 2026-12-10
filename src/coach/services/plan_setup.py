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
from typing import Literal
from zoneinfo import ZoneInfo

from coach.analytics import fitness as fit
from coach.analytics.baseline import RunningBaseline, running_baseline
from coach.db.connection import DbTarget
from coach.engine.plan_generator import Baseline, GeneratedPlan, PlanError
from coach.engine.replan import Replan, replan
from coach.program import Program
from coach.services.dashboard import load_dashboard_data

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
        errors.append("Enter --weekly-km and --long-km (your usual week and longest recent run).")
    source: Literal["estimate", "lower_bound", "entered"]
    if result is not None:
        vdot, source = round(fit.vdot(*result), 1), "entered"
    elif found.fitness.vdot is not None and found.fitness.status != "insufficient":
        vdot = found.fitness.vdot
        source = "estimate" if found.fitness.status == "estimate" else "lower_bound"
    else:
        vdot, source = 0.0, "entered"
        errors += found.fitness.reasons or ["No fitness estimate."]
        errors.append("Enter a recent result, e.g. --recent-result 5k=27:30.")
    if errors or weekly is None or longest is None:
        raise PlanError(errors)
    return Baseline(round(weekly, 1), round(longest, 1), vdot, source, found.as_of)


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
    return replan(program, today, data.activities, fit.estimate(data.activities, data.as_of))


def replan_summary(result: Replan) -> str:
    """A proposed re-plan as plain text: why, what changes, and the goal check."""
    lines = ["Proposed plan update:"] + [f"- {r}" for r in result.reasons]
    if result.program is None:
        lines += ["", "No new plan: the advice above comes first."]
        return "\n".join(lines)
    if result.pace_changes:
        lines += ["", "Paces:"] + [f"  {z}: {a} -> {b}" for z, a, b in result.pace_changes]
    if result.changes:
        lines += ["", f"Weeks from week {result.from_week}:"]
        for c in result.changes:
            km = (
                f"{c.before_km:g} -> {c.after_km:g} km"
                if c.before_km != c.after_km
                else f"{c.after_km or 0:g} km"
            )
            lines.append(f"  {c.week:>2}  {c.start:%a %d %b}  {c.phase:<22} {km}")
            for label, before, after in zip(("Mon", "Wed", "Long"), c.before, c.after, strict=True):
                if before != after:
                    lines.append(f"        {label}: {after}  (was: {before})")
    if result.goal is not None:
        lines += ["", f"Goal check ({result.goal.verdict.replace('_', ' ')}): {result.goal.text}"]
    lines += [f"Note: {w}" for w in result.warnings]
    return "\n".join(lines)
