"""Training-plan generator (v3-1, v3-2a): a race goal and your fitness -> a training Program.

Pure (no I/O). The output is the same `Program` model as the hand-written plan file, so the
Plan screen, calendar export, proposals, weekly review and morning brief use it unchanged.
v3-1 keeps the current weekly shape (Program/session_for): gym Sun/Tue/Thu, a quality run on
Monday, an easy run on Wednesday, the long run on Friday or Saturday.

Rules (docs/coaching-methodology.md -> "Plan generator"), all in `DISTANCES` / `GeneratorRules`:
- Start where you are: week 1 is your recent average weekly km (analytics.baseline), never a
  guess. Too little data -> the athlete enters the numbers, or no plan.
- Volume rises at most 10% a week over the highest week so far, up to a peak inside the
  distance's range (3 runs a week); every 4th week is a down week (80%).
- The long run starts from your longest recent run and grows by a fixed step, never above the
  week's volume minus the two other runs; once at its peak it alternates with a shorter one.
- Blocks: base (~35%), build (~35%), race-specific (rest), then taper and race week. A 5 km test
  ends the base when the base has 3+ weeks.
- Training paces come from current fitness (VDOT zones, analytics.fitness), race pace from the
  goal. The goal check never assumes improvement: the suggested goal is today's prediction.
- v3-2a: 10K, half and marathon; the gym sessions are generated (A/B/C) unless the athlete
  keeps their own; the plan records its `origin`, and `restart` rebuilds it from a given week
  with a new starting volume (engine.replan).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from coach.analytics import fitness as fit
from coach.program import (
    Block,
    GymExercise,
    PaceZone,
    PlanOrigin,
    Program,
    ProgramWeek,
    Race,
    RaceDay,
    StrategyRow,
    StrengthVolume,
    StrengthWorkout,
    StructureDay,
)

Distance = Literal["10k", "half", "marathon"]
GENERATOR_VERSION = "v3-2a"
Verdict = Literal["no_goal", "within", "realistic", "ambitious", "very_ambitious"]
Phase = Literal["base", "build", "specific", "taper", "race"]


@dataclass(frozen=True)
class DistanceRules:
    kind: Distance
    label: str
    km: float  # the distance as shown (21.1 / 42.2)
    meters: float
    min_weeks: int  # including race week
    max_weeks: int
    taper: tuple[float, ...]  # weekly volume as a share of the peak, one per taper week
    taper_long: tuple[float, ...]  # long run as a share of the peak long run, per taper week
    peak_km: tuple[float, float]  # usual weekly volume at the peak with 3 runs a week
    peak_long_km: float
    long_step_km: float
    min_weekly_km: float  # below this, build a base before starting a plan
    min_long_km: float
    long_share: float  # the long run is at most this share of the week's volume
    pace_zone: str
    pace_short: str


DISTANCES: dict[str, DistanceRules] = {
    "10k": DistanceRules(
        kind="10k",
        label="10K",
        km=10.0,
        meters=fit.TEN_K_M,
        min_weeks=6,
        max_weeks=14,
        taper=(0.8,),
        taper_long=(0.7,),
        peak_km=(25.0, 40.0),
        peak_long_km=14.0,
        long_step_km=1.0,
        min_weekly_km=15.0,
        min_long_km=5.0,
        long_share=0.45,
        pace_zone="10KP (10K race pace)",
        pace_short="10KP",
    ),
    "half": DistanceRules(
        kind="half",
        label="Half marathon",
        km=21.1,
        meters=fit.HALF_M,
        min_weeks=8,
        max_weeks=20,
        taper=(0.75,),
        taper_long=(0.65,),
        peak_km=(30.0, 42.0),
        peak_long_km=18.0,
        long_step_km=1.5,
        min_weekly_km=15.0,
        min_long_km=5.0,
        long_share=0.5,
        pace_zone="HMP (half-marathon pace)",
        pace_short="HMP",
    ),
    "marathon": DistanceRules(
        kind="marathon",
        label="Marathon",
        km=42.2,
        meters=fit.MARATHON_M,
        min_weeks=12,
        max_weeks=24,
        taper=(0.75, 0.6),
        taper_long=(0.75, 0.5),
        peak_km=(50.0, 60.0),
        peak_long_km=32.0,
        long_step_km=2.0,
        min_weekly_km=25.0,
        min_long_km=8.0,
        long_share=0.6,
        pace_zone="MP (marathon pace)",
        pace_short="MP",
    ),
}


@dataclass(frozen=True)
class GeneratorRules:
    weekly_growth: float = 0.10
    cutback_every: int = 4
    cutback_factor: float = 0.8
    peak_factor: float = 1.5  # peak target = current volume x this, inside the distance's range
    quality_share: float = 0.55  # of the volume outside the long run
    min_easy_km: float = 5.0
    min_quality_km: float = 5.0
    peak_hold_factor: float = 0.85  # long run at its peak -> the next week's is shorter
    realistic_vdot_per_week: float = 1 / 8  # a rough guide for the goal check, not a prediction
    ambitious_vdot_per_week: float = 1 / 4
    test_km: float = 8.5  # 2 km warm-up + 5 km test + 1.5 km cool-down
    test_easy_km: float = 4.0  # the easy run in a test week


RULES = GeneratorRules()


class PlanRequest(BaseModel):
    """What the athlete asks for. Typed by the athlete: validated here, at the boundary."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    race_name: str = Field(min_length=1, max_length=80)
    race_date: date
    distance: Distance
    goal_time: str | None = None
    start: date

    @field_validator("race_name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = " ".join("".join(c for c in value if c.isprintable()).split())
        if not cleaned:
            raise ValueError("race name is empty")
        return cleaned

    @field_validator("goal_time")
    @classmethod
    def _goal(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        seconds = fit.parse_time(value)
        if seconds is None or seconds <= 0:
            raise ValueError("goal time must look like 1:50:00")
        return fit.clock(seconds)


@dataclass(frozen=True)
class Baseline:
    """Where the athlete is now. Every number comes from data or from the athlete."""

    weekly_km: float
    long_km: float
    vdot: float
    vdot_source: Literal["estimate", "lower_bound", "entered"]
    as_of: date


@dataclass(frozen=True)
class GoalCheck:
    verdict: Verdict
    current_vdot: float
    predicted: str  # the race time on current fitness
    suggested_goal: str  # the prediction rounded up to the minute: assumes no improvement
    text: str
    goal: str | None = None
    goal_vdot: float | None = None


@dataclass(frozen=True)
class GeneratedPlan:
    program: Program
    goal: GoalCheck
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Restart:
    """Rebuild the plan from program week `week` (1-based) at a new starting volume."""

    week: int
    weekly_km: float
    long_km: float


class PlanError(ValueError):
    """The plan can't be made from these inputs; `reasons` says why, in plain words."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


# --- small helpers --------------------------------------------------------------------------


def _half(x: float) -> float:
    """Round to the nearest 0.5 km."""
    return math.floor(x * 2 + 0.5) / 2


def _mmss(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _sunday_on_or_before(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _sunday_on_or_after(day: date) -> date:
    return day + timedelta(days=(6 - day.weekday()) % 7)


def _phases(train_weeks: int) -> list[Phase]:
    base = max(2, round(train_weeks * 0.35))
    build = max(1, round(train_weeks * 0.35))
    while train_weeks - base - build < 2 and (build > 1 or base > 2):
        if build > 1:
            build -= 1
        else:
            base -= 1
    spec = train_weeks - base - build
    bases: list[Phase] = ["base"] * base
    builds: list[Phase] = ["build"] * build
    specifics: list[Phase] = ["specific"] * spec
    return bases + builds + specifics


# --- goal check -----------------------------------------------------------------------------


def check_goal(
    req: PlanRequest, base: Baseline, train_weeks: int, rules: GeneratorRules = RULES
) -> GoalCheck:
    dist = DISTANCES[req.distance]
    predicted_s = fit.race_seconds(base.vdot, dist.meters)
    predicted = fit.clock(predicted_s)
    suggested = fit.clock(math.ceil(predicted_s / 60) * 60)
    caveat = (
        " Your fitness comes from training runs, so it's a lower bound: you may be fitter."
        if base.vdot_source == "lower_bound"
        else ""
    )
    if req.goal_time is None:
        return GoalCheck(
            "no_goal",
            base.vdot,
            predicted,
            suggested,
            f"No goal time set. On current fitness (VDOT {base.vdot:g}) you'd run about "
            f"{predicted}; {suggested} is a goal that assumes no improvement.{caveat}",
        )
    goal_s = fit.parse_time(req.goal_time) or 0.0
    goal_vdot = round(fit.vdot(dist.meters, goal_s), 1)
    gap = goal_vdot - base.vdot
    need = f"Your goal {req.goal_time} needs VDOT {goal_vdot:g}; you're at {base.vdot:g} now"
    verdict: Verdict
    if gap <= 0:
        verdict, text = "within", f"{need}, so it's within reach on current fitness."
    elif gap <= train_weeks * rules.realistic_vdot_per_week:
        verdict, text = "realistic", f"{need}: a realistic gain over {train_weeks} weeks."
    elif gap <= train_weeks * rules.ambitious_vdot_per_week:
        verdict = "ambitious"
        text = (
            f"{need}: an ambitious gain over {train_weeks} weeks. "
            f"{suggested} is the goal on current fitness."
        )
    else:
        verdict = "very_ambitious"
        text = (
            f"{need}: more than {train_weeks} weeks of training usually brings. Consider "
            f"{suggested} (current fitness), or a later race."
        )
    return GoalCheck(
        verdict, base.vdot, predicted, suggested, text + caveat, req.goal_time, goal_vdot
    )


# --- session texts (the same style as the hand-written plan) --------------------------------


def _wu(km: float, main: str) -> str:
    return f"{km:g} km: 2 km warm-up, {main}, cool-down"


def _strides(km: float) -> str:
    return f"{km:g} km easy + 6x20 s strides"


def _threshold(km: float, pace: str) -> str:
    work = km - 3.5
    if work < 2.5:
        return f"{km:g} km: 1.5 km warm-up, 6x1 min at {pace} with 1 min easy, cool-down"
    if work < 5:
        return _wu(km, f"{max(2, int(work / 1.3))}x1 km at {pace} with 2 min jog")
    if work < 8:
        return _wu(km, f"{max(2, int(work / 2.4))}x2 km at {pace} with 3 min jog")
    return _wu(km, f"2x{min(5, int((work - 0.6) / 2))} km at {pace} with 3 min jog")


def _intervals(km: float, pace: str) -> str:
    work = km - 3.5
    if work < 2.5:
        return _strides(km)
    return _wu(km, f"{min(8, max(3, int(work / 1.2)))}x800 m at {pace} with 400 m jog")


def _race_pace(km: float, pace: str, short: str, continuous: bool) -> str:
    work = km - 3.5
    if work < 2.5:
        return _wu(km, f"3x1 km at {pace} ({short}) with 2 min jog")
    if continuous:
        return _wu(km, f"{min(14, int(work))} km at {pace} ({short})")
    if work < 4:
        return _wu(km, f"{max(2, int(work / 1.3))}x1 km at {pace} ({short}) with 2 min jog")
    if work < 7:
        return _wu(km, f"{max(2, int(work / 2.4))}x2 km at {pace} ({short}) with 3 min jog")
    return _wu(km, f"2x{min(5, int((work - 0.8) / 2))} km at {pace} ({short}) with 4 min jog")


@dataclass(frozen=True)
class _Paces:
    easy: str
    steady: str
    threshold: str
    interval: str
    race: str  # m:ss-m:ss around the goal (or predicted) pace
    race_s: float


def _paces(base: Baseline, race_pace_s: float) -> _Paces:
    z = {name: (fast, slow) for name, fast, slow in fit.zones(base.vdot)}

    def rng(name: str) -> str:
        fast, slow = z[name]
        return f"{_mmss(fast)}-{_mmss(slow)}"

    m_fast, m_slow = z["Marathon"]
    return _Paces(
        rng("Easy"),
        f"{_mmss((m_fast + m_slow) / 2)}-{_mmss(m_slow)}",
        rng("Threshold"),
        rng("Interval"),
        f"{_mmss(race_pace_s - 2)}-{_mmss(race_pace_s + 3)}",
        race_pace_s,
    )


def _pace_zones(dist: DistanceRules, p: _Paces, from_goal: bool) -> list[PaceZone]:
    source = "your goal" if from_goal else "current fitness"
    zones = [
        PaceZone(
            type="Easy / Recovery",
            pace=f"{p.easy} /km",
            rpe="2-3/10",
            purpose="Easy conversation; recovery and building volume",
        )
    ]
    if dist.kind != "marathon":
        zones.append(
            PaceZone(
                type="Steady", pace=f"{p.steady} /km", rpe="4-5/10", purpose="Controlled moderate"
            )
        )
    zones += [
        PaceZone(
            type="Threshold",
            pace=f"{p.threshold} /km",
            rpe="7/10",
            purpose="Comfortably hard; raises the pace you can hold",
        ),
        PaceZone(
            type=dist.pace_zone,
            pace=f"{p.race} /km",
            rpe={"10k": "8/10", "half": "6-7/10", "marathon": "5-6/10"}[dist.kind],
            purpose=f"Race pace, from {source}",
        ),
        PaceZone(
            type="Intervals", pace=f"{p.interval} /km", rpe="8/10", purpose="Speed and economy"
        ),
        PaceZone(
            type="Strides",
            pace="15-20 s fast but relaxed",
            rpe="7/10",
            purpose="Technique, leg turnover and efficiency",
        ),
    ]
    return zones


# --- the plan -------------------------------------------------------------------------------


@dataclass
class _Week:
    phase: Phase
    cutback: bool = False
    test: bool = False
    total: float = 0.0
    long: float = 0.0
    quality: float = 0.0
    easy: float = 0.0


def _volumes(
    weeks: list[_Week],
    base: Baseline,
    dist: DistanceRules,
    rules: GeneratorRules,
    restart: Restart | None = None,
) -> None:
    """Fill total / long / quality / easy for the training weeks (base, build, specific).

    With `restart`, from that week on the volume starts again from `restart.weekly_km` and
    grows by the same rules (the earlier weeks are filled as before and kept by the caller).
    """
    start_km = _half(base.weekly_km)
    peak_target = min(max(start_km * rules.peak_factor, dist.peak_km[0]), dist.peak_km[1])
    peak_target = max(peak_target, start_km)
    level = start_km
    long_level = min(dist.peak_long_km, max(dist.min_long_km, base.long_km))
    last = len(weeks) - 1
    prev_long, prev_full = 0.0, False
    most = 0.0  # the most any week so far held: growth is measured from it (v3-7)
    again = restart.week - 1 if restart is not None else -1
    for i, w in enumerate(weeks):
        if i == again and restart is not None:
            level = _half(restart.weekly_km)
            long_level = min(dist.peak_long_km, max(dist.min_long_km, restart.long_km))
            prev_long, prev_full = 0.0, False
            most = 0.0
            w.cutback = False  # the new start is already the lighter week
        elif i > 0 and not w.cutback:
            # +10% at most over the biggest week so far: after a lighter test week the level
            # must not take two steps at once (found by the season simulation, v3-7).
            level = min(peak_target, level * (1 + rules.weekly_growth))
            if most:
                level = min(level, most * (1 + rules.weekly_growth))
            if not w.test:
                long_level = min(dist.peak_long_km, long_level + dist.long_step_km)
        total = _half(level * rules.cutback_factor if w.cutback else level)
        if w.test and total - rules.test_km - rules.test_easy_km < dist.min_long_km:
            w.test = False  # too little volume for a test week: a normal week instead
        others = (
            rules.test_km + rules.test_easy_km
            if w.test
            else rules.min_easy_km + rules.min_quality_km
        )
        cap = min(total * dist.long_share, total - others)
        full = not w.cutback
        if w.cutback:
            long = long_level * rules.cutback_factor
        else:
            long = min(long_level, cap)
            if i != last and prev_full and prev_long >= _half(long):
                # No growth since last week (at the peak, or held by the volume): this week's
                # long run is shorter, so the longest ones come every other week.
                long *= rules.peak_hold_factor
                full = False
        long = _half(min(long, cap))
        rest = total - long
        if w.test:
            # Wednesday is the test; Monday an easy run no longer than a normal week's. The
            # rest of the volume is dropped: a test week is lighter, never heavier.
            w.easy = rules.test_km
            w.quality = max(
                rules.test_easy_km,
                min(rest - rules.test_km, _half(rest * (1 - rules.quality_share))),
            )
            total = long + w.easy + w.quality
        else:
            w.quality = _half(rest * rules.quality_share)
            w.easy = rest - w.quality
            if w.easy < rules.min_easy_km:
                w.easy = rules.min_easy_km
                w.quality = rest - w.easy
        w.total, w.long = total, long
        most = max(most, total)
        prev_long, prev_full = long, full


def _session_texts(
    w: _Week, k: int, peak_week: bool, dist: DistanceRules, p: _Paces
) -> tuple[str, str, str]:
    """(monday, wednesday, long) for a training week; k is the week's index in its phase."""
    marathon = dist.kind == "marathon"
    rp = f"{p.race}"
    if w.test:
        return (
            f"{w.quality:g} km easy",
            "2 km warm-up + 5 km test + 1.5 km cool-down",
            f"{w.long:g} km easy",
        )
    easy = f"{w.easy:g} km easy"
    if w.cutback:
        return _strides(w.quality), easy, f"{w.long:g} km easy"
    if w.phase == "base":
        if k % 2 == 0:
            monday = _strides(w.quality)
        else:
            reps = min(10, 6 + k // 2)
            monday = (
                f"{w.quality:g} km: 1.5 km warm-up, {reps}x1 min at {p.threshold} "
                "with 2 min easy, cool-down"
            )
        return monday, easy, f"{w.long:g} km easy"
    if w.phase == "build":
        monday = (
            _threshold(w.quality, p.threshold) if k % 2 == 0 else _intervals(w.quality, p.interval)
        )
        return monday, easy, f"{w.long:g} km easy"
    # race-specific
    if peak_week or k % 2 == 0:
        monday = _race_pace(w.quality, rp, dist.pace_short, marathon)
    else:
        monday = _threshold(w.quality, p.threshold)
    L = w.long
    if marathon:
        finish = min(10.0, max(4.0, float(round(L * 0.25))))
        long = (
            f"{L:g} km: last {finish:g} km at {rp} ({dist.pace_short})"
            if (peak_week or k % 2 == 0) and finish + 4 < L
            else f"{L:g} km easy; practise fuelling every 30-40 min"
        )
    elif peak_week and dist.kind == "half":
        fast = min(6.0, max(3.0, float(round(L * 0.3))))
        long = (
            f"{L:g} km: {L - fast - 2:g} km easy + {fast:g} km at {rp} ({dist.pace_short}) "
            "+ 2 km easy"
            if L - fast - 2 >= 4
            else f"{L:g} km easy"
        )
    elif k % 2 == 0 or peak_week:
        steady = 4.0 if L >= 15 else 3.0
        long = (
            f"{L:g} km: {L - steady:g} km easy + {steady:g} km at {p.steady}"
            if L - steady >= 4
            else f"{L:g} km easy"
        )
    elif dist.kind == "half":
        long = f"{L:g} km easy; practise drinks and gels"
    else:
        long = f"{L:g} km easy, relaxed"
    return monday, easy, long


def _race_week(req: PlanRequest, dist: DistanceRules, p: _Paces, sunday: date) -> list[RaceDay]:
    goal = f", goal {req.goal_time}" if req.goal_time else ""
    sharpener = {
        "marathon": f"8 km: 3 km easy, 3 km at {p.race} ({dist.pace_short}), 2 km easy.",
        "half": f"6 km: 2 km easy, 3x1 km at {p.race} ({dist.pace_short}) with 2 min easy, "
        "cool-down.",
        "10k": f"5 km: 2 km easy, 4x400 m at {p.race} ({dist.pace_short}) with 200 m jog, "
        "cool-down.",
    }[dist.kind]
    by_days_out = {
        6: "Strength, shortened: about 60% of normal volume, no sets to failure.",
        5: "5 km easy.",
        4: sharpener,
        3: "Leg activation only: light squats, calf raises and core, about 20 min, no failure.",
        2: "4 km easy + 4x20 s strides.",
        1: "Very easy: 20 min jog + 3x15 s strides, or full rest.",
        0: f"{req.race_name}: {dist.km:g} km{goal}.",
    }
    days = (req.race_date - sunday).days
    return [
        RaceDay(date=sunday + timedelta(days=i), plan=by_days_out[days - i])
        for i in range(days + 1)
    ]


def _race_week_km(race_days: list[RaceDay], dist: DistanceRules) -> float:
    km = dist.km
    for r in race_days[:-1]:
        head = r.plan.split(" km", 1)[0]
        try:
            km += float(head)
        except ValueError:
            continue
    return round(km, 1)


def generate(
    req: PlanRequest,
    base: Baseline,
    *,
    strength_workouts: list[StrengthWorkout] | None = None,
    rules: GeneratorRules = RULES,
    restart: Restart | None = None,
) -> GeneratedPlan:
    """A full training program for `req`, starting from `base`. Raises PlanError if it can't.

    `strength_workouts`: keep the athlete's own gym workouts; None generates them.
    `restart`: rebuild from that week at a new volume (engine.replan); weeks before it are
    generated as usual, and the caller keeps its own copies of them.
    """
    dist = DISTANCES[req.distance]
    errors: list[str] = []
    warnings: list[str] = []
    if req.race_date <= req.start:
        raise PlanError(["The race date must be after the plan's start."])
    if not fit.PLAUSIBLE[0] <= base.vdot <= fit.PLAUSIBLE[1]:
        errors.append(f"A fitness of VDOT {base.vdot:g} isn't plausible; check the input.")
    if base.weekly_km < dist.min_weekly_km:
        errors.append(
            f"You run about {base.weekly_km:g} km a week now; a {dist.label.lower()} plan starts "
            f"from at least {dist.min_weekly_km:g} km. Build up to that first, gently."
        )
    race_sunday = _sunday_on_or_before(req.race_date)
    first = _sunday_on_or_after(req.start)
    n_weeks = (race_sunday - first).days // 7 + 1
    if n_weeks < dist.min_weeks:
        errors.append(
            f"Only {max(n_weeks, 0)} weeks until the race; a {dist.label.lower()} plan needs at "
            f"least {dist.min_weeks}. Choose a later race."
        )
    if errors:
        raise PlanError(errors)
    if n_weeks > dist.max_weeks:
        first = race_sunday - timedelta(weeks=dist.max_weeks - 1)
        warnings.append(
            f"The race is {n_weeks} weeks away, so the plan starts on {first:%a %d %b %Y} "
            f"({dist.max_weeks} weeks out). Until then, keep running about "
            f"{base.weekly_km:g} km a week."
        )
        n_weeks = dist.max_weeks

    train = n_weeks - 1 - len(dist.taper)
    phases = _phases(train)
    weeks = [_Week(ph) for ph in phases]
    for i, w in enumerate(weeks):
        w.cutback = (i + 1) % rules.cutback_every == 0 and i < train - 1
    n_base = phases.count("base")
    if n_base >= 3:
        weeks[n_base - 1].test = True
    if restart is not None and not 1 <= restart.week <= train:
        restart = None  # the taper and race week are never rebuilt
    _volumes(weeks, base, dist, rules, restart)

    goal = check_goal(req, base, train, rules)
    goal_s = fit.parse_time(req.goal_time) if req.goal_time else None
    race_pace_s = (goal_s or fit.race_seconds(base.vdot, dist.meters)) / (dist.meters / 1000)
    p = _paces(base, race_pace_s)

    # After a restart the taper follows the rebuilt weeks' peak, not the original one.
    peak_weeks = weeks[restart.week - 1 :] if restart is not None else weeks
    peak_km = max(w.total for w in peak_weeks)
    peak_long = max(w.long for w in peak_weeks)
    if peak_km < dist.peak_km[0] - 0.5:
        warnings.append(
            f"With {train} training weeks and at most 10% more a week, volume peaks at "
            f"{peak_km:g} km, below the usual {dist.peak_km[0]:g}+ km for a "
            f"{dist.label.lower()}. A later race gives more time."
        )
    if peak_long < dist.peak_long_km:
        warnings.append(
            f"The longest run reaches {peak_long:g} km; a full build reaches "
            f"{dist.peak_long_km:g} km."
        )

    out: list[ProgramWeek] = []
    phase_index: dict[str, int] = {}
    last_spec = max(i for i, w in enumerate(weeks) if w.phase == "specific")
    for i, w in enumerate(weeks):
        k = phase_index.get(w.phase, 0)
        phase_index[w.phase] = k + 1
        monday, wednesday, long = _session_texts(w, k, i == last_spec, dist, p)
        label = {"base": "Base", "build": "Build", "specific": "Specific"}[w.phase]
        if i == last_spec:
            label = "Peak"
        if w.test:
            label = "Calibration: 5 km test"
        elif w.cutback:
            label += " (down week)"
        start = first + timedelta(weeks=i)
        out.append(
            ProgramWeek(
                week=i + 1,
                start=start,
                end=start + timedelta(days=6),
                phase=label,
                monday=monday,
                monday_km=w.quality,
                wednesday=wednesday,
                wednesday_km=w.easy,
                long=long,
                long_km=w.long,
                total_km=w.total,
            )
        )
    for j, (share, long_share) in enumerate(zip(dist.taper, dist.taper_long, strict=True)):
        total = _half(peak_km * share)
        long_km = _half(
            min(
                peak_long * long_share,
                total * dist.long_share,
                total - rules.min_easy_km - rules.min_quality_km,
            )
        )
        rest = total - long_km
        quality = _half(rest * rules.quality_share)
        easy = rest - quality
        if easy < rules.min_easy_km:
            easy = rules.min_easy_km
            quality = rest - easy
        fast = 4.0 if dist.kind == "half" or j > 0 else 6.0
        long_text = (
            f"{long_km:g} km: {long_km - fast - 2:g} km easy + {fast:g} km at {p.race} "
            f"({dist.pace_short}) + 2 km easy"
            if long_km - fast - 2 >= 4 and dist.kind != "10k"
            else f"{long_km:g} km easy"
        )
        start = first + timedelta(weeks=train + j)
        out.append(
            ProgramWeek(
                week=train + j + 1,
                start=start,
                end=start + timedelta(days=6),
                phase="Taper",
                monday=_wu(quality, f"3x1 km at {p.race} ({dist.pace_short}) with 2 min jog"),
                monday_km=quality,
                wednesday=f"{easy:g} km easy",
                wednesday_km=easy,
                long=long_text,
                long_km=long_km,
                total_km=total,
            )
        )
    race_days = _race_week(req, dist, p, race_sunday)
    goal_text = f", goal {req.goal_time}" if req.goal_time else ""
    out.append(
        ProgramWeek(
            week=n_weeks,
            start=race_sunday,
            end=req.race_date,  # the plan ends on race day
            phase="Race week",
            monday="See the race-week plan",
            monday_km=None,
            wednesday="See the race-week plan",
            wednesday_km=None,
            long=f"{req.race_date:%A %d %b}: {dist.label} race, {dist.km:g} km{goal_text}",
            long_km=dist.km,
            total_km=_race_week_km(race_days, dist),
        )
    )

    n_build = phases.count("build")
    test_note = (
        " The 5 km test at the end sets your paces for the next blocks."
        if any(w.test for w in weeks)
        else ""
    )
    blocks = [
        Block(
            number=1,
            name="Base",
            weeks=(1, n_base),
            goal="Build easy volume gradually (at most 10% a week), with strides and short "
            f"pickups.{test_note}",
        ),
        Block(
            number=2,
            name="Build",
            weeks=(n_base + 1, n_base + n_build),
            goal="Threshold and interval sessions at paces from your current fitness; volume "
            "keeps rising, with a down week every fourth week.",
        ),
        Block(
            number=3,
            name="Race-specific",
            weeks=(n_base + n_build + 1, train),
            goal=f"Long runs reach {peak_long:g} km and sessions move to {dist.pace_short} "
            f"({p.race} /km)."
            + (" Practise drinks and gels on the long runs." if dist.kind != "10k" else ""),
        ),
        Block(
            number=4,
            name="Taper and race",
            weeks=(train + 1, n_weeks),
            goal="Volume drops while some race-pace work stays, so you arrive fresh.",
        ),
    ]
    volume_rows = [
        ((1, n_base), "Full volume", "Almost full volume; avoid unusual soreness"),
        ((n_base + 1, n_base + n_build), "Full volume", "About 80-90% of normal volume"),
        ((n_base + n_build + 1, train), "Full volume", "Keep the weights; do not add sets"),
        ((train + 1, n_weeks - 1), "About 80% of volume", "About 40-50% less"),
        ((n_weeks, n_weeks), "Short and easy only", "Activation only; no real leg workout"),
    ]
    program = Program(
        title=f"{dist.label} plan: {req.race_name}",
        race=Race(
            name=req.race_name,
            date=req.race_date,
            distance_km=dist.km,
            goal_time=req.goal_time,
            goal_pace=f"{_mmss(race_pace_s)} /km" if req.goal_time else None,
        ),
        start_date=first,
        notes=[
            "Every quality session includes the warm-up and cool-down shown in the table.",
            "The long run and the rest day can swap between Friday and Saturday as needed.",
            f"Generated from your goal and current fitness (VDOT {base.vdot:g}, "
            f"{_source_label(base.vdot_source)}) on {base.as_of:%d %b %Y}. Rule-based, no AI.",
        ],
        weekly_structure=[
            StructureDay(day="Sunday", session="Strength: Upper body", kind="strength"),
            StructureDay(day="Monday", session="Quality run", kind="quality"),
            StructureDay(day="Tuesday", session="Strength: Lower body", kind="strength"),
            StructureDay(day="Wednesday", session="Easy run", kind="easy"),
            StructureDay(day="Thursday", session="Strength: Upper + legs", kind="strength"),
            StructureDay(
                day="Friday / Saturday",
                session="Long run on one day, full rest on the other",
                kind="long",
            ),
        ],
        paces=_pace_zones(dist, p, from_goal=req.goal_time is not None),
        blocks=blocks,
        weeks=out,
        race_week=race_days,
        race_strategy=_strategy(dist, race_pace_s),
        race_note="Pacing from "
        + ("your goal" if req.goal_time else "current fitness")
        + "; adjust to heat and hills on the day.",
        success_signs=_success_signs(dist, p, peak_long),
        strength_workouts=(
            list(strength_workouts) if strength_workouts is not None else gym_workouts()
        ),
        strength_volume=[
            StrengthVolume(weeks=w, upper=u, lower=lo) for w, u, lo in volume_rows if w[0] <= w[1]
        ],
        strength_notes=[
            "Main lifts around RIR 2; no need to reach failure.",
            "Double progression: when every set reaches the top of the rep range at RIR 1-2, "
            "add about 2.5 kg (upper body) or 5 kg (lower body) next time.",
            "If leg fatigue builds up, cut accessory leg sets before the main lifts or key runs.",
            "No heavy leg work the day before the long run or a quality session.",
        ],
        origin=PlanOrigin(
            version=GENERATOR_VERSION,
            distance=req.distance,
            goal_time=req.goal_time,
            weekly_km=base.weekly_km,
            long_km=base.long_km,
            vdot=base.vdot,
            vdot_source=base.vdot_source,
            as_of=base.as_of,
            gym="kept" if strength_workouts is not None else "generated",
        ),
    )
    return GeneratedPlan(program, goal, warnings)


def gym_workouts() -> list[StrengthWorkout]:
    """Three gym sessions for a runner (Sun/Tue/Thu, the weekly shape's gym days).

    A keeps upper-body strength, B builds the legs and hips runners need (heavy, low reps,
    never to failure), C adds upper-body volume and single-leg and calf work. The volume per
    block comes from `strength_volume` (less leg work as the race nears).
    """

    def ex(name: str, sets: str, focus: str) -> GymExercise:
        return GymExercise(name=name, sets=sets, focus=focus)

    return [
        StrengthWorkout(
            key="A",
            name="Workout A: upper-body strength",
            weekday=6,
            exercises=[
                ex("Bench press", "4x5-6", "RIR 2"),
                ex("Pull-ups (weighted when easy)", "4x5-8", "RIR 1-2"),
                ex("Overhead press", "3x6-8", "RIR 2"),
                ex("One-arm dumbbell row", "3x8-10", "RIR 1-2"),
                ex("Face pull", "2x12-15", "controlled"),
                ex("Plank", "3x40 s", "core"),
            ],
        ),
        StrengthWorkout(
            key="B",
            name="Workout B: legs and hips for runners",
            weekday=1,
            exercises=[
                ex("Back squat", "3x5-6", "RIR 2, no failure"),
                ex("Romanian deadlift", "3x6-8", "RIR 2"),
                ex("Bulgarian split squat", "3x8 each leg", "RIR 2"),
                ex("Calf raise (straight and bent knee)", "3x12-15", "slow down"),
                ex("Hip thrust", "2x10", "RIR 2"),
                ex("Pallof press", "2x10 each side", "core"),
            ],
        ),
        StrengthWorkout(
            key="C",
            name="Workout C: upper-body volume + single-leg work",
            weekday=3,
            exercises=[
                ex("Incline dumbbell press", "3x8-10", "RIR 1-2"),
                ex("Lat pulldown", "3x8-12", "RIR 1-2"),
                ex("Seated cable row", "3x10-12", "RIR 1-2"),
                ex("Lateral raise", "3x12-15", "RIR 1"),
                ex("Step-up", "2x10 each leg", "light"),
                ex("Single-leg calf raise", "2x15 each leg", "controlled"),
                ex("Dead bug", "2x10 each side", "core"),
            ],
        ),
    ]


def _source_label(source: str) -> str:
    return {
        "estimate": "from a test or race",
        "lower_bound": "from training runs, a lower bound",
        "entered": "from the result you entered",
    }.get(source, source)


def _strategy(dist: DistanceRules, rp: float) -> list[StrategyRow]:
    def r(lo: float, hi: float) -> str:
        return f"{_mmss(rp + lo)}-{_mmss(rp + hi)}"

    if dist.kind == "10k":
        rows = [
            ("km 1-2", r(3, 5), "Controlled start: the first km always feels easy"),
            ("km 3-7", r(-2, 2), "Settle into race pace"),
            ("km 8-9", r(-4, 0), "Push if you feel good"),
            ("km 9-10", "Whatever is left", "Strong finish"),
        ]
    elif dist.kind == "marathon":
        rows = [
            ("km 1-5", r(5, 10), "Start slower than you want to"),
            ("km 6-30", r(-2, 2), "Lock into race pace; fuel every 30-40 min"),
            ("km 31-38", r(-2, 3), "Hold your form; it gets hard here, that's normal"),
            ("km 39-42.2", "Whatever is left", "Finish"),
        ]
    else:
        rows = [
            ("km 1-3", r(5, 7), "Calm, controlled start"),
            ("km 4-10", r(-1, 2), "Settle around race pace"),
            ("km 11-16", r(-3, 0), "Tighten only if you feel good"),
            ("km 17-20", r(-8, -1), "Work; keep your form and rhythm"),
            ("km 20-21.1", "Whatever is left", "Strong finish"),
        ]
    return [StrategyRow(segment=s, pace=pace, guidance=g) for s, pace, g in rows]


def _success_signs(dist: DistanceRules, p: _Paces, peak_long: float) -> list[str]:
    easy_slow = p.easy.split("-")[-1]
    race = _mmss(p.race_s)
    if dist.kind == "10k":
        return [
            f"{max(peak_long - 2, 8):g}-{peak_long:g} km easy runs feel comfortable.",
            f"{easy_slow} /km feels relaxed and relatively slow.",
            f"{race} /km feels hard but controlled over 2 km repeats.",
            "You can run 5x1 km at 10K pace with short recoveries and hold the pace.",
        ]
    if dist.kind == "marathon":
        return [
            f"{max(peak_long - 4, 20):g}-{peak_long:g} km long runs feel steady, and you finish "
            "them able to run more.",
            f"You can run 10-14 km at {race} /km inside a long run.",
            "Fuelling every 30-40 min sits well in your stomach.",
            f"{easy_slow} /km feels relaxed and relatively slow.",
        ]
    return [
        f"{max(peak_long - 3, 12):g}-{peak_long:g} km no longer feel like an unusual event.",
        f"{easy_slow} /km feels relaxed and relatively slow.",
        f"{race} /km feels like a controlled working pace, not a struggle.",
        "You can run 6-8 km at half-marathon pace within a session without falling apart.",
    ]
