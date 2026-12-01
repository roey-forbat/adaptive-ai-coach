"""Plan-change proposal rules (engine.proposals), on the synthetic test program.

Week 2 of the test program runs Sun 15 - Sat 21 Nov 2026: Monday quality (7 km), Wednesday
easy (6 km), long run Fri or Sat (11 km; 10 km the week before). Week 3 has a test on Wednesday.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import pytest

from coach.engine.proposals import Proposal, propose
from coach.engine.safety import NO_INTENSITY, REST_SUGGESTED, Guardrail, SafetyAssessment
from coach.program import Program
from coach.week_plan import build_week_plan
from tests.test_program import CLEAR, LOW, PROGRAM, _acts

LONG_DONE = [("2026-11-14", "run", 10.0, 62, "Long")]  # last week's 10 km long run, done
NO_RUNS = [("2026-10-01", "strength", 0.0, 45, "Gym")]  # no runs at all


@pytest.fixture
def program() -> Program:
    return Program.model_validate(PROGRAM)


def _feedback(day: str, *, pain: bool = True, where: str | None = "Left knee") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(day),
                "source_id": f"checkin-{day}",
                "pain_flag": int(pain),
                "pain_location": where,
                "illness_flag": 0,
            }
        ]
    )


def _run(
    program: Program,
    today: date,
    *,
    acts: list[tuple[str, str, float, float, str]] = LONG_DONE,
    safety: SafetyAssessment = CLEAR,
    feedback: pd.DataFrame | None = None,
) -> list[Proposal]:
    activities = _acts(acts)
    view = build_week_plan(program, activities, safety, today)
    assert view is not None
    return propose(program, view, safety, feedback, activities, today)


def _only(found: list[Proposal], rule: str) -> Proposal:
    hits = [p for p in found if p.rule == rule]
    assert len(hits) == 1, found
    return hits[0]


def test_nothing_to_propose_on_a_normal_week(program: Program) -> None:
    assert _run(program, date(2026, 11, 15)) == []


# --- ease_quality ------------------------------------------------------------------------


def test_low_recovery_turns_tomorrows_quality_run_easy(program: Program) -> None:
    p = _only(_run(program, date(2026, 11, 15), safety=LOW), "ease_quality")
    assert p.day == date(2026, 11, 16)
    assert p.title == "Run tomorrow's quality run easy"
    assert p.reason.startswith("HRV below range.")
    assert p.current["kind"] == "quality" and p.current["km"] == 7
    assert p.proposed == {
        "kind": "easy",
        "title": "Easy run",
        "km": 7,
        "detail": "7 km easy, no fast reps",
    }


def test_rest_suggested_also_eases_a_test_and_only_soon(program: Program) -> None:
    stop = SafetyAssessment("red", [Guardrail(REST_SUGGESTED, "stop", "You reported feeling ill.")])
    # Week 3: the Wednesday test is tomorrow.
    p = _only(_run(program, date(2026, 11, 24), acts=NO_RUNS, safety=stop), "ease_quality")
    assert p.day == date(2026, 11, 25) and p.current["kind"] == "test"
    # Sunday: Monday's quality run is tomorrow, Wednesday's test is not yet (recovery can
    # change by then).
    found = _run(program, date(2026, 11, 22), acts=NO_RUNS, safety=stop)
    assert [p.day for p in found if p.rule == "ease_quality"] == [date(2026, 11, 23)]


def test_quality_run_already_past_is_left_alone(program: Program) -> None:
    found = _run(program, date(2026, 11, 17), safety=LOW)  # Monday was yesterday
    assert [p.rule for p in found] == []


def test_info_only_guardrails_never_propose(program: Program) -> None:
    info = SafetyAssessment("green", [Guardrail("low_confidence", "info", "Not enough HRV.")])
    assert _run(program, date(2026, 11, 15), safety=info) == []


# --- cap_long_run ------------------------------------------------------------------------


def test_short_long_run_last_week_caps_this_weeks(program: Program) -> None:
    found = _run(program, date(2026, 11, 17), acts=[("2026-11-14", "run", 7.0, 45, "Long")])
    p = _only(found, "cap_long_run")
    assert p.day == date(2026, 11, 20)  # the first long-run day (Friday)
    assert p.proposed["km"] == 8.5 and p.current["km"] == 11
    assert p.title == "Long run: 8.5 km instead of 11 km"
    assert p.key == "cap_long_run:2026-11-20:long:8.5"


def test_missed_long_run_repeats_last_weeks_distance(program: Program) -> None:
    p = _only(_run(program, date(2026, 11, 17), acts=NO_RUNS), "cap_long_run")
    assert p.proposed["km"] == 10


def test_long_run_done_follows_the_plan(program: Program) -> None:
    assert not [p for p in _run(program, date(2026, 11, 17)) if p.rule == "cap_long_run"]


def test_cap_key_changes_when_the_situation_does(program: Program) -> None:
    def cap(day: date, km: float) -> Proposal:
        found = _run(program, day, acts=[("2026-11-14", "run", km, 45, "Long")])
        return _only(found, "cap_long_run")

    a, b, c = (
        cap(date(2026, 11, 17), 7.0),
        cap(date(2026, 11, 18), 7.0),
        cap(date(2026, 11, 17), 8.0),
    )
    assert a.key == b.key != c.key  # same proposal from day to day; new numbers, new key


# --- pain_long_run (check-ins feed the plan) ---------------------------------------------


def test_pain_yesterday_shortens_tomorrows_long_run(program: Program) -> None:
    found = _run(program, date(2026, 11, 19), feedback=_feedback("2026-11-18"))
    p = _only(found, "pain_long_run")
    assert p.day == date(2026, 11, 20)
    assert p.proposed["kind"] == "easy" and p.proposed["km"] == 5
    assert "left knee pain" in p.reason and "see a professional" in p.reason
    assert "or rest" in p.proposed["detail"]


def test_pain_without_location_reads_well(program: Program) -> None:
    found = _run(program, date(2026, 11, 20), feedback=_feedback("2026-11-20", where=None))
    p = _only(found, "pain_long_run")
    assert "You reported pain in your check-in" in p.reason
    assert "shortened for the pain" in p.proposed["detail"]


def test_pain_replaces_the_cap_and_old_pain_is_ignored(program: Program) -> None:
    short = [("2026-11-14", "run", 7.0, 45, "Long")]
    found = _run(program, date(2026, 11, 19), acts=short, feedback=_feedback("2026-11-18"))
    assert [p.rule for p in found] == ["pain_long_run"]
    stale = _run(program, date(2026, 11, 19), feedback=_feedback("2026-11-16"))
    assert not [p for p in stale if p.rule == "pain_long_run"]
    no_pain = _run(program, date(2026, 11, 19), feedback=_feedback("2026-11-18", pain=False))
    assert no_pain == []


def test_pain_with_a_distant_long_run_waits(program: Program) -> None:
    found = _run(program, date(2026, 11, 16), feedback=_feedback("2026-11-16"))
    assert not [p for p in found if p.rule == "pain_long_run"]


def test_proposals_never_add_intensity(program: Program) -> None:
    low = SafetyAssessment("red", [Guardrail(NO_INTENSITY, "stop", "You reported pain recently.")])
    cases: list[dict[str, Any]] = [
        {"today": date(2026, 11, 15), "safety": low},
        {"today": date(2026, 11, 19), "feedback": _feedback("2026-11-18")},
        {"today": date(2026, 11, 17), "acts": NO_RUNS},
    ]
    for case in cases:
        for p in _run(program, **case):
            assert p.proposed["kind"] in ("easy", "long")
            assert (p.proposed["km"] or 0) <= (p.current["km"] or 0)
