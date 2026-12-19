"""Re-planning (v3-2b): rebuild the remaining weeks of a generated plan from new data. Pure.

The engine only *proposes* a new plan; the athlete approves it (later: a preview in the app,
v3-2c/d; for now `python -m coach.replan --out`). Rules (docs/coaching-methodology.md ->
"Re-planning"):

- new_fitness: a test or race run (an estimate) newer than the plan's fitness moves VDOT by
  at least 0.5 either way, or a training run shows at least 1.0 more (a lower bound is
  still proof you're at least that fit) -> the remaining weeks get paces from the new VDOT.
  A slow *training* run never lowers the paces: you weren't racing.
- off_track: the last 2 completed training weeks averaged under 75% of the planned km ->
  the remaining training weeks start again from what you actually ran, and grow by the
  usual rules (+10% a week at most). Running *more* than planned never adds volume.
- Only weeks that start after today change. Past weeks and the current week stay as they
  were; the taper and race week keep their shape (their paces can change). The goal is
  never changed: the goal check is re-run and reported.
- Too little running to rebuild a safe plan for this race -> advice only, no new plan.
- Only generated plans (with `origin`) can be rebuilt; a hand-written plan returns None.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import pandas as pd

from coach.analytics import fitness as fit
from coach.engine.plan_generator import (
    DISTANCES,
    Baseline,
    GoalCheck,
    PlanError,
    PlanRequest,
    Restart,
    check_goal,
    generate,
)
from coach.program import DAYS_NOTE, Program, ProgramWeek

Rule = Literal["new_fitness", "off_track"]

MIN_TEST_CHANGE = 0.5  # VDOT points a test or race must move the fitness by
MIN_TRAINING_GAIN = 1.0  # VDOT points a training run must show above the plan's
OFF_TRACK_RATIO = 0.75  # the last 2 weeks under this share of the plan -> rebuild
OFF_TRACK_WEEKS = 2
LONG_WINDOW_DAYS = 28
FIXED_PHASES = ("Taper", "Race week")


@dataclass(frozen=True)
class WeekChange:
    week: int
    start: date
    phase: str
    before_km: float | None
    after_km: float | None
    before_long_km: float | None
    after_long_km: float | None
    before: tuple[str, str, str]  # monday, wednesday, long
    after: tuple[str, str, str]


@dataclass(frozen=True)
class Replan:
    rules: list[Rule]
    reasons: list[str]
    from_week: int
    program: Program | None  # None: advice only, no safe rebuild
    changes: list[WeekChange] = field(default_factory=list)
    pace_changes: list[tuple[str, str, str]] = field(default_factory=list)  # zone, before, after
    goal: GoalCheck | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        """Same situation -> same key (for proposals: dismissed ones never return)."""
        origin = self.program.origin if self.program else None
        vdot = f"{origin.vdot:g}" if origin else "-"
        first = self.changes[0] if self.changes else None
        km = f"{first.after_km:g}" if first and first.after_km is not None else "-"
        return f"replan:{'+'.join(self.rules)}:w{self.from_week}:v{vdot}:{km}"


def _runs(activities: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    acts = activities[activities["family"] == "run"]
    return acts[(acts["date"] >= pd.Timestamp(start)) & (acts["date"] <= pd.Timestamp(end))]


def _run_km(activities: pd.DataFrame, start: date, end: date) -> float:
    return float(_runs(activities, start, end)["distance_m"].dropna().sum()) / 1000


def _new_fitness(
    program: Program, estimate: fit.FitnessEstimate
) -> tuple[float, Literal["estimate", "lower_bound"], str] | None:
    origin = program.origin
    if origin is None or estimate.vdot is None or estimate.best is None:
        return None
    best = estimate.best
    if best.day < origin.as_of:
        return None  # nothing newer than what the plan already used
    change = estimate.vdot - origin.vdot
    what = f"{best.distance_m / 1000:.1f} km in {fit.clock(best.seconds)} on {best.day:%a %d %b}"
    if estimate.status == "estimate" and abs(change) >= MIN_TEST_CHANGE:
        direction = "faster" if change > 0 else "slower"
        return (
            estimate.vdot,
            "estimate",
            f"Your test or race ({what}) puts your fitness at VDOT {estimate.vdot:g}, "
            f"{direction} than the plan's {origin.vdot:g}: the paces follow your new fitness.",
        )
    if estimate.status == "lower_bound" and change >= MIN_TRAINING_GAIN:
        return (
            estimate.vdot,
            "lower_bound",
            f"A training run ({what}) shows at least VDOT {estimate.vdot:g}, above the plan's "
            f"{origin.vdot:g}: the paces follow your new fitness.",
        )
    return None


def _off_track(
    program: Program, activities: pd.DataFrame, today: date
) -> tuple[float, float, str] | None:
    """(actual weekly km, longest recent run, reason) when the last weeks fell well short."""
    done = [
        w for w in program.weeks if w.end < today and w.phase not in FIXED_PHASES and w.total_km
    ][-OFF_TRACK_WEEKS:]
    if len(done) < OFF_TRACK_WEEKS:
        return None
    planned = sum(w.total_km or 0 for w in done)
    actual = [round(_run_km(activities, w.start, w.end), 1) for w in done]
    if sum(actual) >= OFF_TRACK_RATIO * planned:
        return None
    longest = _runs(activities, today - timedelta(days=LONG_WINDOW_DAYS), today)["distance_m"]
    long_km = float(longest.max()) / 1000 if longest.notna().any() else 0.0
    weeks = " and ".join(f"{a:g} of {w.total_km:g} km" for a, w in zip(actual, done, strict=True))
    return (
        round(sum(actual) / len(actual), 1),
        round(long_km, 1),
        f"The last {len(done)} weeks you ran {weeks}. The rest of the plan starts again from "
        "what you actually ran, and builds up by the usual rules.",
    )


def _texts(w: ProgramWeek) -> tuple[str, str, str]:
    return (w.monday, w.wednesday, w.long)


def replan(
    program: Program,
    today: date,
    activities: pd.DataFrame,
    estimate: fit.FitnessEstimate,
    paused_until: date | None = None,
) -> Replan | None:
    """A proposed new plan from new data, or None when the plan still fits.

    `paused_until` (v3-7): the last day of an injury period's return weeks. Missed volume
    then is expected, so the "off track" rebuild waits until two full weeks after it."""
    origin = program.origin
    if origin is None:
        return None
    upcoming = [w for w in program.weeks if w.start > today]
    if not upcoming:
        return None
    from_week = upcoming[0].week
    dist = DISTANCES[origin.distance]

    rules: list[Rule] = []
    reasons: list[str] = []
    fitness = _new_fitness(program, estimate)
    if fitness is not None:
        rules.append("new_fitness")
        reasons.append(fitness[2])
    restart: Restart | None = None
    paused = (
        paused_until is not None and today - timedelta(days=7 * OFF_TRACK_WEEKS) <= paused_until
    )
    track = None if paused else _off_track(program, activities, today)
    rebuildable = upcoming[0].phase not in FIXED_PHASES
    if track is not None and rebuildable and track[0] < (upcoming[0].total_km or 0):
        rules.append("off_track")
        reasons.append(track[2])
        if track[0] < dist.min_weekly_km:
            return Replan(
                rules,
                [
                    *reasons,
                    f"You've been running about {track[0]:g} km a week, below the "
                    f"{dist.min_weekly_km:g} km a {dist.label.lower()} plan starts from. Build "
                    "back up gently with easy runs, and consider a later race or a shorter one.",
                ],
                from_week,
                None,
            )
        restart = Restart(from_week, track[0], track[1])
    if not rules:
        return None

    vdot = fitness[0] if fitness else origin.vdot
    source: Literal["estimate", "lower_bound", "entered"] = (
        fitness[1]
        if fitness
        else "estimate"
        if origin.vdot_source == "estimate"
        else "entered"
        if origin.vdot_source == "entered"
        else "lower_bound"
    )
    request = PlanRequest(
        race_name=program.race.name,
        race_date=program.race.date,
        distance=dist.kind,
        goal_time=origin.goal_time,
        start=program.start_date,
    )
    base = Baseline(
        origin.weekly_km,
        origin.long_km,
        vdot,
        source,
        today if fitness else origin.as_of,
    )
    try:
        new = generate(
            request,
            base,
            strength_workouts=program.strength_workouts if origin.gym == "kept" else None,
            restart=restart,
        )
    except PlanError as exc:
        return Replan(rules, [*reasons, *exc.reasons], from_week, None)

    # Keep the athlete's chosen days (v3-3b): each rebuilt week takes the stored week's layout.
    stored_layout = {w.week: w.layout for w in program.weeks}
    by_week = {
        w.week: w.model_copy(update={"layout": stored_layout.get(w.week)})
        for w in new.program.weeks
    }
    weeks = [w if w.start <= today else by_week.get(w.week, w) for w in program.weeks]
    changes = [
        WeekChange(
            w.week,
            w.start,
            n.phase,
            w.total_km,
            n.total_km,
            w.long_km,
            n.long_km,
            _texts(w),
            _texts(n),
        )
        for w in program.weeks
        if w.start > today
        and (n := by_week.get(w.week)) is not None
        and (_texts(w), w.total_km, w.long_km) != (_texts(n), n.total_km, n.long_km)
    ]
    old_paces = {z.type: z.pace for z in program.paces}
    pace_changes = [
        (z.type, old_paces[z.type], z.pace)
        for z in new.program.paces
        if z.type in old_paces and old_paces[z.type] != z.pace
    ]
    if not changes and not pace_changes:
        return None  # the rebuild lands on the same plan (e.g. right after applying one)
    remaining = sum(1 for w in weeks if w.start > today and w.phase not in FIXED_PHASES)
    note = f"Re-planned on {today:%d %b %Y} from week {from_week}: " + " ".join(reasons)
    days_notes = [n for n in program.notes if n.startswith(DAYS_NOTE)]
    updated = new.program.model_copy(
        update={
            "weeks": weeks,
            "weekly_structure": program.weekly_structure or new.program.weekly_structure,
            "notes": [*new.program.notes, *days_notes, note],
        }
    )
    return Replan(
        rules,
        reasons,
        from_week,
        updated,
        changes,
        pace_changes,
        check_goal(request, base, max(remaining, 1)),
        [w for w in new.warnings if "the plan starts on" not in w],
    )
