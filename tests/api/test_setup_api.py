"""A new plan from the app (v3-3a): what the data says, preview, use it, undo.

Synthetic database (70 days to TODAY) and made-up races; the plan file is a temp path.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.config import Settings
from coach.db import connect, migrate
from coach.program import Program
from coach.services import program_store
from coach.synthetic import generate as synth
from coach.synthetic import seed_database
from tests.test_program import PROGRAM

TZ = ZoneInfo("Asia/Jerusalem")
TODAY = date(2026, 12, 10)
LOCAL = {"base_url": "http://localhost", "client": ("127.0.0.1", 50000)}
CSRF = {"X-Coach-Request": "1", "Content-Type": "application/json"}
HALF = {"race_name": "Demo City Half", "race_date": "2027-03-05", "distance": "half"}


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    db = tmp_path / "demo.sqlite"
    conn = connect(db)
    migrate(conn)
    seed_database(conn, synth(70, end_date=TODAY, seed=3, tz=TZ))
    conn.close()
    plan_file = tmp_path / "program.json"
    plan_file.write_text(json.dumps(PROGRAM), encoding="utf-8")
    monkeypatch.setattr(api, "_today", lambda s: TODAY)
    monkeypatch.setattr(api, "_plans", api._Previews())
    return Settings(
        db_path=db, program_file=plan_file, web_dist=tmp_path / "x", timezone="Asia/Jerusalem"
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(api.create_app(settings), **LOCAL)


def _post(c: TestClient, path: str, body: dict[str, Any]) -> Any:
    return c.post(path, content=json.dumps(body), headers=CSRF)


def test_setup_shows_what_the_data_says(client: TestClient) -> None:
    out = client.get("/api/setup").json()
    assert out["today"] == "2026-12-10"
    assert out["running"]["status"] == "ok" and out["running"]["weekly_km"] > 0
    assert out["fitness"]["vdot"] is not None and out["fitness"]["best"]["km"] >= 3
    assert [d["id"] for d in out["distances"]] == ["10k", "half", "marathon"]
    assert out["current"] == {"race": "Test Half", "date": "2027-02-26"}
    assert out["can_keep_gym"] is False  # the test plan has no gym workouts


def test_preview_stores_nothing_and_create_uses_exactly_that_plan(
    client: TestClient, settings: Settings
) -> None:
    r = _post(client, "/api/setup/preview", {**HALF, "goal_time": "1:55:00"})
    assert r.status_code == 200, r.text
    out = r.json()
    plan = out["plan"]
    assert plan["race"]["goal_time"] == "1:55:00" and plan["start"]["date"] >= "2026-12-10"
    assert plan["goal"]["verdict"] in {"within", "realistic", "ambitious", "very_ambitious"}
    assert plan["weeks"][-1]["phase"] == "Race week"
    assert [g["name"][:9] for g in plan["gym"]] == ["Workout A", "Workout B", "Workout C"]
    assert program_store.history(settings.db_target) == []  # nothing stored yet

    made = _post(client, "/api/setup/create", {"preview_id": out["id"]})
    assert made.status_code == 200
    active = program_store.active(settings.db_target, settings.program_file)
    assert active is not None and active.version == made.json()["version"]
    assert active.program.race.name == "Demo City Half"
    assert active.program.origin is not None and active.program.origin.gym == "generated"
    sources = [r["source"] for r in program_store.history(settings.db_target)]
    assert sources == ["generated", "file"]  # the file's plan kept, so undo can go back
    again = _post(client, "/api/setup/create", {"preview_id": out["id"]})
    assert again.status_code == 409  # one-time id


def test_a_new_plan_can_be_undone(client: TestClient, settings: Settings) -> None:
    pid = _post(client, "/api/setup/preview", HALF).json()["id"]
    version = _post(client, "/api/setup/create", {"preview_id": pid}).json()["version"]
    undo = client.get("/api/plan-updates").json()["undo"]
    assert undo["version"] == version and undo["source"] == "generated"
    assert _post(client, "/api/plan-updates/undo", {"version": version}).status_code == 200
    back = program_store.current(settings.db_target, settings.program_file)
    assert back == Program.model_validate(PROGRAM)


def test_keep_gym_keeps_your_workouts(client: TestClient, settings: Settings) -> None:
    plan = _post(client, "/api/setup/preview", {**HALF, "keep_gym": True}).json()["plan"]
    assert len(plan["gym"]) == 3  # nothing to keep: the coach makes them
    own = [{"key": "A", "name": "My gym", "weekday": 6, "exercises": []}]
    settings.program_file.write_text(
        json.dumps({**PROGRAM, "strength_workouts": own}), encoding="utf-8"
    )
    assert client.get("/api/setup").json()["can_keep_gym"] is True
    plan = _post(client, "/api/setup/preview", {**HALF, "keep_gym": True}).json()["plan"]
    assert [g["name"] for g in plan["gym"]] == ["My gym"]


def test_what_you_enter_wins(client: TestClient) -> None:
    body = {**HALF, "weekly_km": 20, "long_km": 9, "result_distance": "10k"}
    plan = _post(client, "/api/setup/preview", {**body, "result_time": "50:00"}).json()["plan"]
    assert plan["start"]["weekly_km"] == 20 and plan["start"]["long_km"] == 9
    assert plan["start"]["vdot_source"] == "entered"


@pytest.mark.parametrize(
    ("body", "status", "text"),
    [
        ({**HALF, "race_date": "2027-01-01"}, 422, "at least 8"),
        ({**HALF, "goal_time": "abc"}, 422, None),
        ({**HALF, "goal_time": "99"}, 422, "goal time"),
        ({**HALF, "result_distance": "5k", "result_time": "5:00"}, 422, "plausible"),
        ({**HALF, "distance": "ultra"}, 422, None),
        ({**HALF, "weekly_km": 0}, 422, None),
        ({**HALF, "extra": 1}, 422, None),
        ({**HALF, "race_name": "   "}, 422, None),
    ],
)
def test_bad_input_is_refused_with_a_reason(
    client: TestClient, body: dict[str, Any], status: int, text: str | None
) -> None:
    r = _post(client, "/api/setup/preview", body)
    assert r.status_code == status
    if text:
        assert text in r.json()["error"]


def test_no_data_asks_instead_of_guessing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "_today", lambda s: TODAY)
    s = Settings(db_path=tmp_path / "none.sqlite", program_file=tmp_path / "none.json")
    c = TestClient(api.create_app(s), **LOCAL)
    info = c.get("/api/setup").json()
    assert info["running"]["status"] == "insufficient" and info["current"] is None
    r = _post(c, "/api/setup/preview", HALF)
    assert r.status_code == 422 and "Enter your usual weekly km" in r.json()["error"]


def test_writes_need_the_app_header(client: TestClient) -> None:
    r = client.post(
        "/api/setup/preview",
        content=json.dumps(HALF),
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 403
