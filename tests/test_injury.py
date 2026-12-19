"""v3-7: the injury period: runs become cross-training, then two easier return weeks."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.engine.injury import InjuryPeriod, adjust
from coach.program import DaySession, Program, load_program
from coach.services import injury as injury_service
from coach.services.today import build_today
from tests.api.test_api import CSRF, LOCAL, TZ, _settings
from tests.api.test_api import db as db
from tests.api.test_api import program_file as program_file

START = date(2026, 12, 14)
END = date(2026, 12, 27)
P = InjuryPeriod(START, END, "left shin")


def s(day: date, kind: str, km: float | None = None, detail: str = "") -> DaySession:
    return DaySession(day, kind, kind.title(), detail or f"{km} km {kind}", km)  # type: ignore[arg-type]


# --- the rules ----------------------------------------------------------------------------


def test_phases() -> None:
    assert P.phase(START - timedelta(days=1)) is None
    assert P.phase(START) == ("injured", 0) and P.phase(END) == ("injured", 0)
    assert P.phase(END + timedelta(days=1)) == ("return", 1)
    assert P.phase(END + timedelta(days=8)) == ("return", 2)
    assert P.phase(END + timedelta(days=14)) == ("return", 2)
    assert P.phase(END + timedelta(days=15)) is None
    assert P.relevant(END + timedelta(days=14)) and not P.relevant(END + timedelta(days=15))


@pytest.mark.parametrize("kind", ["easy", "long", "quality", "test"])
def test_while_injured_every_run_becomes_cross_training(kind: str) -> None:
    out = adjust(s(START, kind, 8), P)
    assert out.kind == "cross" and out.km is None
    assert out.detail.startswith("Injury: instead of 8 km")


def test_gym_rest_and_race_stay() -> None:
    gym = adjust(DaySession(START, "strength", "Gym", "Upper body", None), P)
    assert gym.kind == "strength" and "pain-free" in gym.detail
    for kind in ("rest", "race", "cross"):
        assert adjust(s(START, kind), P) == s(START, kind)


def test_return_weeks_are_smaller_and_easy() -> None:
    w1 = adjust(s(END + timedelta(days=3), "long", 12), P)
    assert (w1.kind, w1.km) == ("easy", 6.0) and "walk-run" in w1.detail
    w2 = adjust(s(END + timedelta(days=10), "long", 12), P)
    assert (w2.kind, w2.km) == ("easy", 8.5)
    q = adjust(s(END + timedelta(days=2), "quality", None, "6x400"), P)
    assert q.kind == "easy" and q.km is None and "instead of 6x400" in q.detail


def test_never_adds_anything() -> None:
    for offset in range(-3, 30):
        day = START + timedelta(days=offset)
        for kind in ("easy", "long", "quality"):
            before = s(day, kind, 10)
            after = adjust(before, P)
            assert (after.km or 0) <= (before.km or 0)
            assert after.kind in ("easy", "cross", kind)


def test_outside_the_period_nothing_changes() -> None:
    day = START - timedelta(days=1)
    assert adjust(s(day, "long", 12), P) == s(day, "long", 12)
    assert adjust(s(day, "long", 12), None) == s(day, "long", 12)


# --- the service --------------------------------------------------------------------------


def test_save_change_back_and_cancel(db: Path) -> None:
    today = date(2026, 12, 19)
    saved = injury_service.save(db, START, END, "  left\x07 shin ", today)
    assert saved.note == "left shin"
    assert injury_service.current(db, today) == saved
    longer = injury_service.save(db, START, END + timedelta(days=7), "", today)
    assert longer.id == saved.id  # changing the dates updates the same period
    back = injury_service.back(db, today)
    assert back.end == today - timedelta(days=1) and back.phase(today) == ("return", 1)
    assert injury_service.cancel(db, today)
    assert injury_service.current(db, today) is None


@pytest.mark.parametrize(
    ("start", "end", "why"),
    [
        (END, START, "on or after"),
        (date(2026, 9, 1), END, "days back"),
        (START, date(2026, 12, 18), "already past"),
        (date(2026, 12, 19), date(2027, 6, 1), "more than"),
    ],
)
def test_bad_dates_are_refused(db: Path, start: date, end: date, why: str) -> None:
    with pytest.raises(injury_service.InjuryError, match=why):
        injury_service.save(db, start, end, "", date(2026, 12, 19))


def test_today_shows_cross_training_while_injured(db: Path, program_file: Path) -> None:
    program = load_program(program_file)
    assert isinstance(program, Program)
    day = date(2026, 11, 18)  # a 6 km easy day in the synthetic program
    injury_service.save(db, day - timedelta(days=2), day + timedelta(days=5), "", day)
    out = build_today(db, TZ, program, day)
    assert out["session"]["kind"] == "cross" and out["session"]["km"] is None
    assert out["session"]["family"] == "other"
    assert out["session"]["if_tired"] == "If it hurts or you're tired: rest today."


# --- the API --------------------------------------------------------------------------------


def test_api_round_trip(db: Path, program_file: Path, tmp_path: Path) -> None:
    c = TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)
    assert c.get("/api/injury").json()["period"] is None
    today = datetime.now(TZ).date()
    body = {"start": today.isoformat(), "end": (today + timedelta(days=10)).isoformat()}
    assert c.post("/api/injury/save", content=json.dumps(body)).status_code == 403  # no header
    r = c.post("/api/injury/save", content=json.dumps({**body, "note": "shin"}), headers=CSRF)
    assert r.status_code == 200 and r.json()["period"]["phase"] == "injured"
    assert r.json()["period"]["can_end_today"] is False  # it started today: Remove instead
    back = c.post("/api/injury/back", content="{}", headers=CSRF)
    assert back.status_code == 409  # it started today: cancel instead
    bad = {"start": body["end"], "end": body["start"]}
    r = c.post("/api/injury/save", content=json.dumps(bad), headers=CSRF)
    assert r.status_code == 409 and "on or after" in r.json()["error"]
    r = c.post("/api/injury/save", content=json.dumps({**body, "extra": 1}), headers=CSRF)
    assert r.status_code == 422
    assert c.post("/api/injury/cancel", content="{}", headers=CSRF).json()["period"] is None
    assert c.post("/api/injury/cancel", content="{}", headers=CSRF).status_code == 409


def test_the_off_track_rebuild_waits_until_after_the_return_weeks() -> None:
    from coach.analytics import fitness as fit
    from coach.engine.replan import replan
    from tests.engine.test_replan import TODAY, _acts, _plan

    plan = _plan()
    acts = _acts(plan, last_two=0.4)
    est = fit.estimate(acts, TODAY)
    assert replan(plan, TODAY, acts, est) is not None
    assert replan(plan, TODAY, acts, est, paused_until=TODAY + timedelta(days=5)) is None
    gone = TODAY - timedelta(days=15)  # the return weeks ended more than 2 weeks ago
    assert replan(plan, TODAY, acts, est, paused_until=gone) is not None


def test_the_week_view_gives_injury_advice_not_long_run_advice() -> None:
    import pandas as pd

    from coach.engine.safety import SafetyAssessment
    from coach.week_plan import build_week_plan
    from tests.test_program import PROGRAM

    program = Program.model_validate(PROGRAM)
    day = date(2026, 11, 18)
    acts = pd.DataFrame(
        columns=["id", "date", "family", "distance_m", "duration_s", "name", "start_utc"]
    )
    period = InjuryPeriod(day - timedelta(days=3), day + timedelta(days=4))
    view = build_week_plan(program, acts, SafetyAssessment("green", []), day, None, period)
    assert view is not None
    assert all(d.session.kind not in ("easy", "long", "quality") for d in view.days)
    texts = " ".join(t.text for t in view.suggestions)
    assert "Injured until" in texts and "long run" not in texts.lower()
    assert view.target_km == 0
