"""v3-7: a planned run as a FIT workout file, checked by decoding it with Garmin's SDK."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from garmin_fit_sdk import Decoder, Stream
from starlette.testclient import TestClient

from coach.api import app as api
from coach.program import DaySession, Program
from coach.workout_file import Repeat, Step, parse, workout_file
from tests.api.test_api import LOCAL, TZ, _settings
from tests.api.test_api import db as db
from tests.test_program import PROGRAM, _week

DAY = date(2026, 11, 16)
HMP = {"type": "HMP (half-marathon pace)", "pace": "~5:13 /km", "rpe": "6/10", "purpose": "race"}


@pytest.fixture
def program() -> Program:
    return Program.model_validate({**PROGRAM, "paces": [*PROGRAM["paces"], HMP]})


def run(detail: str, kind: str = "quality") -> DaySession:
    return DaySession(DAY, kind, "Run", detail, None)  # type: ignore[arg-type]


def decode(data: bytes) -> dict[str, Any]:
    assert Decoder(Stream.from_byte_array(bytearray(data))).check_integrity()
    messages, errors = Decoder(Stream.from_byte_array(bytearray(data))).read()
    assert errors == []
    return messages


def test_intervals_become_warm_up_repeat_and_cool_down(program: Program) -> None:
    blocks = parse(
        run("7 km: 2 km warm-up, 6x400 m at 5:10-5:20 with 200 m jog, cool-down"), program
    )
    assert blocks is not None and len(blocks) == 3
    warm, reps, cool = blocks
    assert warm == Step("Warm-up", "warmup", "distance", 2000.0, (365, 400))
    assert isinstance(reps, Repeat) and reps.times == 6
    assert reps.steps[0] == Step("400 m", "active", "distance", 400.0, (310, 320))
    assert reps.steps[1] == Step("Recovery", "recovery", "distance", 200)
    assert cool == Step("Cool-down", "cooldown", "open", None, (365, 400))


def test_the_file_decodes_with_the_right_steps(program: Program) -> None:
    data = workout_file(
        run("8 km: 2 km warm-up, 3x1 km at 5:00-5:05 with 2 min jog, cool-down"), program
    )
    assert data is not None
    m = decode(data)
    assert m["file_id_mesgs"][0]["type"] == "workout"
    (wkt,) = m["workout_mesgs"]
    assert wkt["sport"] == "running" and wkt["num_valid_steps"] == 5
    steps = m["workout_step_mesgs"]
    assert [s["intensity"] for s in steps[:3]] == ["warmup", "active", "recovery"]
    assert steps[0]["duration_distance"] == 2000.0
    assert steps[1]["custom_target_speed_low"] == pytest.approx(1000 / 305, abs=0.001)
    assert steps[1]["custom_target_speed_high"] == pytest.approx(1000 / 300, abs=0.001)
    assert steps[2]["duration_time"] == 120.0
    assert steps[3]["duration_type"] == "repeat_until_steps_cmplt"
    assert (steps[3]["duration_step"], steps[3]["repeat_steps"]) == (1, 3)
    assert steps[4]["duration_type"] == "open"


@pytest.mark.parametrize(
    ("detail", "kind", "steps"),
    [
        ("8 km easy", "easy", 1),
        ("18 km easy; practise drinks and gels", "long", 1),
        ("12 km: 6 km easy + 4 km at HMP + 2 km easy", "long", 3),
        ("16 km: 5 km easy + 6 km at HMP (5:13-5:18) + 5 km easy", "long", 3),
        ("5 km easy + 6x20 s strides", "easy", 2),
        ("2 km easy + 12x30 s sprint / 30 s walk", "quality", 2),
        ("2 km warm-up + 5 km test + 1.5 km cool-down", "test", 3),
        ("2 km warm-up + 4x4 min at 5:00 /km with 3 min jog", "quality", 2),
        ("9 km: 2 km warm-up, 3x2 km at 5:20-5:25 with 2:30 min jog, cool-down", "quality", 3),
    ],
)
def test_plan_texts_that_become_files(program: Program, detail: str, kind: str, steps: int) -> None:
    blocks = parse(run(detail, kind), program)
    assert blocks is not None and len(blocks) == steps
    data = workout_file(run(detail, kind), program)
    assert data is not None and decode(data)["workout_mesgs"]


def test_the_plan_s_own_pace_zone_is_used(program: Program) -> None:
    blocks = parse(run("12 km: 6 km easy + 4 km at HMP + 2 km easy", "long"), program)
    assert blocks is not None and isinstance(blocks[1], Step)
    assert blocks[1].pace == (308, 318)  # "~5:13 /km" with 5 s either side


@pytest.mark.parametrize(
    ("detail", "kind"),
    [
        ("2 km warm-up + 10 uphill sprints, easy jog back down", "quality"),
        ("Friday 26 Feb: half marathon 21.1 km, goal 1:50:00", "race"),
        ("6 km at a nice pace", "quality"),
        ("7 km: 2 km warm-up, 6x400 m at TEMPOISH, cool-down", "quality"),  # unknown zone
        ("Upper body", "strength"),
        ("Injury: instead of 8 km easy. 30-40 min bike", "cross"),
        ("Return week 1: 4 km easy as walk-run (4 min run, 1 min walk)", "easy"),
        ("", "easy"),
    ],
)
def test_texts_that_cannot_be_read_exactly_get_no_file(
    program: Program, detail: str, kind: str
) -> None:
    assert parse(run(detail, kind), program) is None
    assert workout_file(run(detail, kind), program) is None


def test_names_are_cut_to_the_fit_limits(program: Program) -> None:
    s = DaySession(DAY, "easy", "A very long session title indeed", "8 km easy", 8)
    m = decode(workout_file(s, program) or b"")
    assert len(m["workout_mesgs"][0]["wkt_name"]) <= 30


# --- the API --------------------------------------------------------------------------------


def _program_now(tmp_path: Path) -> Path:
    today = datetime.now(TZ).date()
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    weeks = [_week(n + 1, sunday + timedelta(weeks=n - 1), 10, 23) for n in range(3)]
    weeks = [{**w, "wednesday": "6 km easy", "monday": "8 km easy"} for w in weeks]
    path = tmp_path / "program.json"
    data = {**PROGRAM, "start_date": weeks[0]["start"], "weeks": weeks}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_api_download(db: Path, tmp_path: Path) -> None:
    c = TestClient(api.create_app(_settings(db, _program_now(tmp_path), tmp_path)), **LOCAL)
    today = datetime.now(TZ).date()
    # The next run day (Monday, Wednesday or Saturday in the test plan) within the week.
    run_day = next(
        today + timedelta(days=i)
        for i in range(7)
        if (today + timedelta(days=i)).weekday() in (0, 2, 5)
    )
    r = c.get(f"/api/workout/{run_day.isoformat()}.fit")
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"] == f'attachment; filename="coach-{run_day}.fit"'
    assert r.headers["cache-control"] == "no-store"
    assert decode(r.content)["workout_mesgs"][0]["sport"] == "running"
    assert c.get("/api/workout/not-a-date.fit").status_code == 422
    far = today + timedelta(days=30)
    assert c.get(f"/api/workout/{far.isoformat()}.fit").status_code == 404
    past = today - timedelta(days=1)
    assert c.get(f"/api/workout/{past.isoformat()}.fit").status_code == 404


def test_api_download_needs_a_signed_in_caller(db: Path, tmp_path: Path) -> None:
    app = api.create_app(_settings(db, _program_now(tmp_path), tmp_path))
    remote = TestClient(app, client=("203.0.113.5", 50000))
    assert remote.get(f"/api/workout/{datetime.now(TZ).date()}.fit").status_code == 403
