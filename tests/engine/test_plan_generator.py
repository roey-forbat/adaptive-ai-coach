"""The plan generator (v3-1): rules and safety properties, on made-up goals and baselines."""

from __future__ import annotations

import json
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from coach.analytics import fitness as fit
from coach.calendar_plan import plan_for_day
from coach.engine.plan_generator import (
    DISTANCES,
    Baseline,
    GeneratedPlan,
    PlanError,
    PlanRequest,
    Restart,
    check_goal,
    generate,
)
from coach.program import GymExercise, Program, ProgramWeek, StrengthWorkout, session_for

TZ = ZoneInfo("Asia/Jerusalem")
START = date(2026, 12, 10)  # a Thursday
HALF_RACE = date(2027, 3, 12)  # a Friday
MARATHON_RACE = date(2027, 5, 14)


def _req(
    distance: str = "half", race: date = HALF_RACE, goal: str | None = "1:50:00"
) -> PlanRequest:
    return PlanRequest(
        race_name="Demo City Race", race_date=race, distance=distance, goal_time=goal, start=START
    )


def _base(weekly: float = 22, long: float = 10, vdot: float = 41.4) -> Baseline:
    return Baseline(weekly, long, vdot, "lower_bound", START)


def _training(plan: GeneratedPlan) -> list[ProgramWeek]:
    return [w for w in plan.program.weeks if w.phase not in ("Taper", "Race week")]


CASES = [
    ("10k", date(2027, 3, 5), "48:00", _base(20, 9, 41.4)),
    ("half", HALF_RACE, "1:50:00", _base()),
    ("half", date(2027, 4, 23), None, _base(30, 14, 45)),
    ("half", date(2027, 2, 6), "1:45:00", _base(16, 7, 38)),  # 9 weeks, low volume
    ("marathon", MARATHON_RACE, "3:55:00", _base(32, 16, 42)),
    ("marathon", date(2027, 3, 7), None, _base(70, 30, 55)),  # already above the peak range
]


@pytest.fixture(params=CASES, ids=lambda c: f"{c[0]}-{c[1]}")
def plan_and_base(request: pytest.FixtureRequest) -> tuple[GeneratedPlan, Baseline]:
    distance, race, goal, base = request.param
    return generate(_req(distance, race, goal), base), base


# --- shape -------------------------------------------------------------------------------


def test_program_round_trips_as_json(plan_and_base: tuple[GeneratedPlan, Baseline]) -> None:
    program = plan_and_base[0].program
    again = Program.model_validate(json.loads(json.dumps(program.model_dump(mode="json"))))
    assert again == program


def test_weeks_are_consecutive_sundays_ending_on_race_day(
    plan_and_base: tuple[GeneratedPlan, Baseline],
) -> None:
    p = plan_and_base[0].program
    assert p.start_date == p.weeks[0].start and p.start_date.weekday() == 6
    for n, (a, b) in enumerate(zip(p.weeks, p.weeks[1:], strict=False), start=1):
        assert a.week == n and b.start == a.start + timedelta(days=7)
    last = p.weeks[-1]
    assert last.phase == "Race week" and last.end == p.race.date
    assert p.race_week[-1].date == p.race.date
    assert session_for(p, p.race.date).kind == "race"
    assert session_for(p, p.race.date + timedelta(days=1)).kind == "none"


def test_every_day_until_the_race_has_a_session(
    plan_and_base: tuple[GeneratedPlan, Baseline],
) -> None:
    p = plan_and_base[0].program
    day = p.start_date
    while day <= p.race.date:
        assert session_for(p, day).kind != "none", day
        day += timedelta(days=1)


def test_calendar_export_works_unchanged(plan_and_base: tuple[GeneratedPlan, Baseline]) -> None:
    p = plan_and_base[0].program
    events = [plan_for_day(p, p.start_date + timedelta(days=i), TZ) for i in range(14)]
    assert any(e is not None and e.category == "run" for e in events)
    race = plan_for_day(p, p.race.date, TZ)
    assert race is not None and race.title.startswith("Race") and race.km == p.race.distance_km


# --- the safety rules ----------------------------------------------------------------------


def test_starts_from_current_volume_and_grows_at_most_ten_percent(
    plan_and_base: tuple[GeneratedPlan, Baseline],
) -> None:
    plan, base = plan_and_base
    totals = [w.total_km or 0 for w in _training(plan)]
    assert abs(totals[0] - base.weekly_km) <= 0.5
    for i in range(1, len(totals)):
        assert totals[i] <= max(totals[:i]) * 1.10 + 0.5, (i, totals)


def test_every_fourth_week_is_lighter(plan_and_base: tuple[GeneratedPlan, Baseline]) -> None:
    weeks = _training(plan_and_base[0])
    for i in range(3, len(weeks) - 1, 4):
        w, prev = weeks[i], weeks[i - 1]
        assert "down week" in w.phase or "test" in w.phase
        assert (w.total_km or 0) < (prev.total_km or 0)


def test_runs_add_up_and_the_long_run_stays_in_proportion(
    plan_and_base: tuple[GeneratedPlan, Baseline],
) -> None:
    plan, _ = plan_and_base
    assert plan.program.origin is not None
    rules = DISTANCES[plan.program.origin.distance]
    for w in plan.program.weeks[:-1]:
        assert (w.monday_km or 0) + (w.wednesday_km or 0) + (w.long_km or 0) == w.total_km
        assert (w.long_km or 0) <= rules.peak_long_km
        assert (w.long_km or 0) <= (w.total_km or 0) * rules.long_share + 0.25
        assert (w.monday_km or 0) >= 4 and (w.wednesday_km or 0) >= 5


def test_taper_is_lighter_than_the_peak(plan_and_base: tuple[GeneratedPlan, Baseline]) -> None:
    weeks = plan_and_base[0].program.weeks
    peak = max(w.total_km or 0 for w in _training(plan_and_base[0]))
    taper = [w.total_km or 0 for w in weeks if w.phase == "Taper"]
    assert taper and all(t < peak for t in taper)
    assert taper == sorted(taper, reverse=True)


def test_a_5k_test_ends_a_long_enough_base() -> None:
    plan = generate(_req(), _base())
    p = plan.program
    test_weeks = [w for w in p.weeks if "test" in w.phase]
    assert len(test_weeks) == 1
    wednesday = test_weeks[0].start + timedelta(days=3)
    assert session_for(p, wednesday).kind == "test"
    assert p.blocks[0].weeks[1] == test_weeks[0].week  # the last base week


def test_paces_come_from_fitness_and_the_goal() -> None:
    p = generate(_req(goal="1:50:00"), _base(vdot=41.4)).program
    easy, threshold = p.pace_range("Easy"), p.pace_range("Threshold")
    race = p.pace_range("HMP")
    assert easy and threshold and race
    assert threshold[1] < easy[0]  # threshold is faster than any easy pace
    goal_pace = (fit.parse_time("1:50:00") or 0) / 21.0975
    assert race[0] <= goal_pace <= race[1]
    assert p.race.goal_pace == "5:13 /km"
    assert any("(HMP)" in w.monday for w in p.weeks)


def test_marathon_uses_marathon_pace_and_a_two_week_taper() -> None:
    p = generate(_req("marathon", MARATHON_RACE, "3:55:00"), _base(32, 16, 42)).program
    assert p.pace_range("MP") is not None and p.pace_range("Steady") is None
    assert [w.phase for w in p.weeks].count("Taper") == 2
    assert max(w.long_km or 0 for w in p.weeks[:-1]) >= 28


def test_gym_workouts_are_kept() -> None:
    gym = [
        StrengthWorkout(
            key="A", name="Upper", weekday=6, exercises=[GymExercise(name="Bench", sets="3x5")]
        )
    ]
    p = generate(_req(), _base(), strength_workouts=gym).program
    assert p.strength_workouts == gym
    assert p.strength_volume[-1].weeks == (p.weeks[-1].week, p.weeks[-1].week)


def test_same_inputs_same_plan() -> None:
    assert generate(_req(), _base()) == generate(_req(), _base())


# --- refusals and warnings -----------------------------------------------------------------


def test_too_close_a_race_is_refused() -> None:
    with pytest.raises(PlanError) as err:
        generate(_req(race=START + timedelta(weeks=5)), _base())
    assert "needs at least 8" in err.value.reasons[0]


def test_too_little_running_is_refused() -> None:
    with pytest.raises(PlanError) as err:
        generate(_req("marathon", MARATHON_RACE), _base(weekly=18))
    assert "Build up to that first" in err.value.reasons[0]


def test_race_before_the_start_and_implausible_fitness_are_refused() -> None:
    with pytest.raises(PlanError):
        generate(_req(race=START - timedelta(days=1)), _base())
    with pytest.raises(PlanError, match="plausible"):
        generate(_req(), _base(vdot=95))


def test_a_far_race_starts_the_plan_later() -> None:
    plan = generate(_req(race=date(2027, 9, 10)), _base())
    assert len(plan.program.weeks) == DISTANCES["half"].max_weeks
    assert plan.program.start_date > START + timedelta(days=7)
    assert any("the plan starts on" in w for w in plan.warnings)


def test_a_short_build_says_so() -> None:
    plan = generate(_req(race=date(2027, 2, 6)), _base(16, 7, 38))
    assert any("volume peaks at" in w for w in plan.warnings)
    assert any("longest run reaches" in w for w in plan.warnings)


# --- goal check ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("goal", "verdict"),
    [
        ("1:55:00", "within"),
        ("1:48:30", "realistic"),
        ("1:45:00", "ambitious"),
        ("1:35:00", "very_ambitious"),
    ],
)
def test_goal_check_verdicts(goal: str, verdict: str) -> None:
    check = check_goal(_req(goal=goal), _base(vdot=40.4), train_weeks=11)
    assert check.verdict == verdict
    assert check.goal == goal and check.goal_vdot is not None


def test_no_goal_suggests_todays_prediction_without_assuming_improvement() -> None:
    check = check_goal(_req(goal=None), _base(vdot=41.4), train_weeks=11)
    assert check.verdict == "no_goal"
    predicted = fit.race_seconds(41.4, fit.HALF_M)
    suggested = fit.parse_time(check.suggested_goal) or 0
    assert predicted <= suggested < predicted + 60
    assert "lower bound" in check.text


def test_without_a_goal_race_pace_comes_from_current_fitness() -> None:
    p = generate(_req(goal=None), _base()).program
    assert p.race.goal_time is None and p.race.goal_pace is None
    zone = next(z for z in p.paces if z.type.startswith("HMP"))
    assert "current fitness" in zone.purpose


# --- input validation ----------------------------------------------------------------------


def test_request_is_validated_at_the_boundary() -> None:
    with pytest.raises(ValidationError):
        PlanRequest(
            race_name="X", race_date=HALF_RACE, distance="half", goal_time="fast", start=START
        )
    with pytest.raises(ValidationError):
        PlanRequest(race_name="  ", race_date=HALF_RACE, distance="half", start=START)
    with pytest.raises(ValidationError):
        PlanRequest(race_name="X", race_date=HALF_RACE, distance="ultra", start=START)  # type: ignore[arg-type]
    req = PlanRequest(
        race_name="City\x00  Half\n",
        race_date=HALF_RACE,
        distance="half",
        goal_time="1:50:00",
        start=START,
    )
    assert req.race_name == "City Half" and req.goal_time == "1:50:00"


# --- v3-2a: 10K, generated gym sessions, origin, restart -----------------------------------


def test_10k_plan_uses_10k_pace_and_no_gels() -> None:
    p = generate(_req("10k", date(2027, 3, 5), "48:00"), _base(20, 9, 41.4)).program
    assert p.race.distance_km == 10 and p.pace_range("10KP") is not None
    assert any("(10KP)" in w.monday for w in p.weeks)
    assert not any("gels" in w.long for w in p.weeks)
    assert "4x400 m" in next(r.plan for r in p.race_week if "400" in r.plan)
    assert max(w.long_km or 0 for w in p.weeks[:-1]) <= DISTANCES["10k"].peak_long_km
    with pytest.raises(PlanError, match="at least 6"):
        generate(_req("10k", START + timedelta(weeks=4)), _base())


def test_gym_sessions_are_generated_by_default() -> None:
    p = generate(_req(), _base()).program
    assert [(w.key, w.weekday) for w in p.strength_workouts] == [("A", 6), ("B", 1), ("C", 3)]
    assert all(len(w.exercises) >= 5 for w in p.strength_workouts)
    assert p.origin is not None and p.origin.gym == "generated"
    assert session_for(p, p.start_date).kind == "strength"  # Sunday: workout A


def test_origin_records_how_the_plan_was_made() -> None:
    o = generate(_req(goal="1:50:00"), _base(22, 10, 41.4)).program.origin
    assert o is not None
    assert (o.distance, o.goal_time, o.weekly_km, o.long_km, o.vdot) == (
        "half",
        "1:50:00",
        22,
        10,
        41.4,
    )
    assert o.as_of == START and o.vdot_source == "lower_bound"


def test_restart_rebuilds_from_a_week_and_keeps_the_rules() -> None:
    req, base = _req("marathon", MARATHON_RACE, None), _base(32, 16, 42)
    first = generate(req, base).program
    again = generate(req, base, restart=Restart(9, 24, 14)).program
    assert again.weeks[:8] == first.weeks[:8]
    rebuilt = [w for w in again.weeks[8:] if w.phase not in ("Taper", "Race week")]
    assert rebuilt[0].total_km == 24
    totals = [w.total_km or 0 for w in rebuilt]
    for i in range(1, len(totals)):
        assert totals[i] <= max(totals[:i]) * 1.10 + 0.5
    taper = [w.total_km or 0 for w in again.weeks if w.phase == "Taper"]
    assert all(t < max(totals) for t in taper)


def test_restart_never_touches_the_taper() -> None:
    req, base = _req(), _base()
    first = generate(req, base).program
    taper_week = next(w.week for w in first.weeks if w.phase == "Taper")
    assert generate(req, base, restart=Restart(taper_week, 15, 8)).program == first
