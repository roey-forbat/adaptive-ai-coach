"""v3-7: season simulations. Made-up athletes run whole plans with re-planning each week.

Unit tests check each rule once; this runs the generator and the re-planner together over a
whole season, the way the nightly job does, and checks that no rule is ever broken along the
way: under-training, over-training, a block of missed weeks and a faster test. Synthetic data
only; deterministic (no random numbers).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
import pytest

from coach.analytics import fitness as fit
from coach.engine.plan_generator import DISTANCES, Baseline, PlanError, PlanRequest, generate
from coach.engine.replan import replan
from coach.program import Program

START = date(2026, 9, 3)  # a Thursday
FIXED = ("Taper", "Race week")


@dataclass(frozen=True)
class Athlete:
    name: str
    distance: str
    weeks: int  # from START to the race
    weekly_km: float
    long_km: float
    vdot: float
    goal: str | None
    # the share of each week's planned km actually run, by program week number
    compliance: Callable[[int], float]


def steady(_: int) -> float:
    return 1.0


def keen(_: int) -> float:
    return 1.35  # runs more than planned: the plan must never grow because of it


def busy_block(week: int) -> float:
    return 0.55 if 5 <= week <= 7 else 1.0  # three weeks well under, then back


def fading(week: int) -> float:
    return max(0.4, 1.0 - 0.06 * week)  # slowly drifts off the plan


def on_off(week: int) -> float:
    return 0.6 if week % 3 == 0 else 1.0  # an off week now and then


PATTERNS = {"steady": steady, "keen": keen, "busy": busy_block, "fading": fading, "on_off": on_off}
PROFILES = [
    ("10k", 10, 18, 8, 38.0, None),
    ("10k", 12, 30, 12, 47.0, "42:00"),
    ("half", 12, 20, 9, 40.0, "1:55:00"),
    ("half", 16, 28, 12, 44.0, None),
    ("half", 18, 40, 16, 52.0, "1:30:00"),
    ("marathon", 18, 35, 16, 43.0, "3:50:00"),
    ("marathon", 22, 50, 22, 50.0, None),
]
ATHLETES = [
    Athlete(f"{d}-{w}w-{km:g}km-{p}", d, w, km, long, vdot, goal, fn)
    for d, w, km, long, vdot, goal in PROFILES
    for p, fn in PATTERNS.items()
]


def _runs(week_start: date, kms: list[float], vdot_pace_s: float) -> list[dict[str, object]]:
    return [
        {
            "date": pd.Timestamp(week_start + timedelta(days=1 + 2 * i)),
            "family": "run",
            "distance_m": km * 1000,
            "duration_s": km * vdot_pace_s,
            "name": "Run",
        }
        for i, km in enumerate(kms)
        if km > 0
    ]


@dataclass
class Season:
    athlete: Athlete
    original: Program
    versions: list[tuple[date, Program]]  # (day applied, plan) after each applied update


def simulate(a: Athlete) -> Season:
    """Run the season: each Thursday the nightly check runs and its update is applied."""
    race = START + timedelta(weeks=a.weeks) + timedelta(days=1)  # a Friday
    req = PlanRequest(
        race_name="Sim Race", race_date=race, distance=a.distance, goal_time=a.goal, start=START
    )
    plan = generate(req, Baseline(a.weekly_km, a.long_km, a.vdot, "lower_bound", START)).program
    original = plan
    versions: list[tuple[date, Program]] = []
    rows: list[dict[str, object]] = []
    easy_pace_s = 400.0  # 6:40/km, slower than any profile's easy pace: never a fitness jump
    for w in original.weeks:
        if w.phase == "Race week":
            break
        planned = next(x for x in plan.weeks if x.week == w.week)
        share = a.compliance(w.week)
        kms = [round((k or 0) * share, 1) for k in (planned.monday_km, planned.wednesday_km)]
        kms.append(round((planned.long_km or 0) * share, 1))
        rows += _runs(planned.start, kms, easy_pace_s)
        today = planned.start + timedelta(days=11)  # the Thursday after the week
        acts = pd.DataFrame(rows)
        r = replan(plan, today, acts, fit.estimate(acts, today))
        if r is not None and r.program is not None:
            plan = r.program
            versions.append((today, plan))
    return Season(a, original, versions)


@pytest.fixture(scope="module", params=ATHLETES, ids=lambda a: a.name)
def season(request: pytest.FixtureRequest) -> Season:
    try:
        return simulate(request.param)
    except PlanError as e:  # a profile the generator refuses is a finding, not a pass
        pytest.fail(f"{request.param.name}: {e.reasons}")


def _pairs(s: Season) -> list[tuple[date, Program, Program]]:
    out, before = [], s.original
    for day, after in s.versions:
        out.append((day, before, after))
        before = after
    return out


def test_every_version_keeps_the_growth_and_long_run_rules(season: Season) -> None:
    for _, plan in [(START, season.original), *season.versions]:
        rules = DISTANCES[season.athlete.distance]
        training = [w for w in plan.weeks if w.phase not in FIXED]
        totals = [w.total_km or 0 for w in training]
        for i in range(1, len(totals)):
            assert totals[i] <= max(totals[:i]) * 1.10 + 0.5, (season.athlete.name, i, totals)
        for w in plan.weeks[:-1]:
            assert (w.long_km or 0) <= (w.total_km or 0) * rules.long_share + 0.25
            assert (w.long_km or 0) <= rules.peak_long_km


def test_an_update_never_changes_the_race_the_goal_or_the_past(season: Season) -> None:
    for day, before, after in _pairs(season):
        assert after.race == before.race
        assert after.origin is not None and before.origin is not None
        assert after.origin.goal_time == before.origin.goal_time
        assert after.origin.distance == before.origin.distance
        for b, a in zip(before.weeks, after.weeks, strict=True):
            if b.start <= day or b.phase == "Race week":
                assert a == b, (season.athlete.name, day, b.week)
            elif b.phase == "Taper":  # the taper follows the rebuilt peak, never up
                assert (a.total_km or 0) <= (b.total_km or 0), (season.athlete.name, b.week)


def test_an_update_never_adds_volume(season: Season) -> None:
    for day, before, after in _pairs(season):
        for b, a in zip(before.weeks, after.weeks, strict=True):
            if b.start > day:
                assert (a.total_km or 0) <= (b.total_km or 0) + 0.5, (season.athlete.name, b.week)


def test_running_more_than_planned_never_changes_the_plan(season: Season) -> None:
    if season.athlete.compliance in (steady, keen):
        assert season.versions == [], season.athlete.name


def test_a_block_of_missed_weeks_is_noticed(season: Season) -> None:
    if season.athlete.compliance is busy_block:
        assert season.versions, season.athlete.name


def test_a_faster_test_mid_season_updates_only_the_paces() -> None:
    a = ATHLETES[PROFILES.index(("half", 16, 28, 12, 44.0, None)) * len(PATTERNS)]
    s = simulate(a)
    assert s.versions == []
    plan = s.original
    week6 = plan.weeks[5]
    test_day = week6.start + timedelta(days=4)
    rows = [  # weeks 1-5 run as planned
        r
        for w in plan.weeks[:5]
        for r in _runs(w.start, [w.monday_km or 0, w.wednesday_km or 0, w.long_km or 0], 400.0)
    ]
    rows.append(
        {
            "date": pd.Timestamp(test_day),
            "family": "run",
            "distance_m": 5000,
            "duration_s": 21 * 60,
            "name": "5k test",
        }
    )
    acts = pd.DataFrame(rows)
    today = test_day + timedelta(days=1)
    r = replan(plan, today, acts, fit.estimate(acts, today))
    assert r is not None and r.rules == ["new_fitness"] and r.program is not None
    for b, n in zip(plan.weeks, r.program.weeks, strict=True):
        assert n.total_km == b.total_km  # paces change; volume does not
