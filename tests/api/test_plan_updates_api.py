"""Plan updates in the app (v3-2d): list, apply, dismiss, undo, and the nightly check.

Made-up plans and runs (the engine tests' helpers); the re-plan check is faked so the API
tests don't depend on dates. The calendar is never touched here.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach import jobs
from coach.api import app as api
from coach.config import Settings
from coach.db import connect, migrate
from coach.engine.replan import Replan
from coach.program import Program
from coach.services import plan_setup, plan_updates, program_store
from tests.engine.test_replan import _acts, _plan, _run

LOCAL = {"base_url": "http://localhost", "client": ("127.0.0.1", 50000)}
CSRF = {"X-Coach-Request": "1", "Content-Type": "application/json"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    db = tmp_path / "coach.sqlite"
    conn = connect(db)
    migrate(conn)
    conn.close()
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(_plan().model_dump(mode="json")), encoding="utf-8")
    return Settings(
        db_path=db, program_file=plan_file, web_dist=tmp_path / "x", timezone="Asia/Jerusalem"
    )


@pytest.fixture
def found(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"share": 0.6}

    def fake(target: Any, tz: Any, today: date, program: Program) -> Replan | None:
        if state["share"] is None:
            return None
        return _run(program, _acts(program, last_two=state["share"]))

    monkeypatch.setattr(plan_setup, "replan_from_data", fake)
    monkeypatch.setattr(api, "_today", lambda s: date(2026, 12, 10))
    return state


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(api.create_app(settings), **LOCAL)


def _post(c: TestClient, path: str, body: dict[str, Any]) -> Any:
    return c.post(path, content=json.dumps(body), headers=CSRF)


def test_list_shows_the_update_with_its_week_changes(client: TestClient, found: Any) -> None:
    out = client.get("/api/plan-updates").json()
    assert out["undo"] is None
    [u] = out["updates"]
    assert u["rules"] == ["off_track"] and u["advice_only"] is False
    assert u["changes"][0]["week"] == u["from_week"] == 10
    assert {"label", "before", "after"} <= set(u["changes"][0]["sessions"][0])
    assert u["goal"]["text"]


def test_apply_updates_the_plan_and_gives_the_calendar_range(
    client: TestClient, settings: Settings, found: Any
) -> None:
    [u] = client.get("/api/plan-updates").json()["updates"]
    r = _post(client, "/api/plan-updates/apply", {"id": u["id"]})
    assert r.status_code == 200
    out = r.json()
    assert out["calendar"] == {"start": "2026-12-13", "end": out["calendar"]["end"]}
    assert out["calendar"]["end"] >= "2027-02-01"
    active = program_store.active(settings.db_target, settings.program_file)
    assert active is not None and active.version == out["version"]
    assert _post(client, "/api/plan-updates/apply", {"id": u["id"]}).status_code == 409
    listed = client.get("/api/plan-updates").json()
    assert listed["undo"]["version"] == out["version"]


def test_undo_goes_back_and_only_once(client: TestClient, settings: Settings, found: Any) -> None:
    before = program_store.current(settings.db_target, settings.program_file)
    [u] = client.get("/api/plan-updates").json()["updates"]
    version = _post(client, "/api/plan-updates/apply", {"id": u["id"]}).json()["version"]
    assert _post(client, "/api/plan-updates/undo", {"version": version + 5}).status_code == 409
    assert _post(client, "/api/plan-updates/undo", {"version": version}).status_code == 200
    assert program_store.current(settings.db_target, settings.program_file) == before
    assert _post(client, "/api/plan-updates/undo", {"version": version}).status_code == 409
    found["share"] = None
    assert client.get("/api/plan-updates").json() == {"updates": [], "undo": None}


def test_dismiss_hides_it_for_good(client: TestClient, found: Any) -> None:
    [u] = client.get("/api/plan-updates").json()["updates"]
    assert _post(client, "/api/plan-updates/dismiss", {"id": u["id"]}).json() == {"ok": True}
    assert client.get("/api/plan-updates").json()["updates"] == []
    assert _post(client, "/api/plan-updates/dismiss", {"id": u["id"]}).status_code == 409


def test_writes_need_the_app_header_and_valid_bodies(client: TestClient, found: Any) -> None:
    body = json.dumps({"id": 1})
    no_header = client.post(
        "/api/plan-updates/apply", content=body, headers={"Content-Type": "application/json"}
    )
    assert no_header.status_code == 403
    assert _post(client, "/api/plan-updates/apply", {"id": "1"}).status_code == 422
    assert _post(client, "/api/plan-updates/undo", {"version": 1, "x": 2}).status_code == 422


def test_a_hand_written_plan_has_no_updates(tmp_path: Path, found: Any) -> None:
    from tests.test_program import PROGRAM

    plan_file = tmp_path / "hand.json"
    plan_file.write_text(json.dumps(PROGRAM), encoding="utf-8")
    s = Settings(db_path=tmp_path / "c.sqlite", program_file=plan_file, web_dist=tmp_path / "x")
    connect(s.db_target).close()
    c = TestClient(api.create_app(s), **LOCAL)
    assert c.get("/api/plan-updates").json() == {"updates": [], "undo": None}


def test_calendar_range_starts_tomorrow_at_the_earliest() -> None:
    u = {"changes": [{"start": "2026-12-06"}, {"start": "2026-12-20"}]}
    assert plan_updates.calendar_range(u, date(2026, 12, 10)) == (
        date(2026, 12, 11),
        date(2026, 12, 26),
    )
    assert plan_updates.calendar_range({"changes": []}, date(2026, 12, 10)) is None


def test_nightly_runs_the_plan_check(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    import coach.config
    from coach import backup
    from coach.services import daily_messages
    from coach.services import sync as live_sync

    class Ok:
        source, message, ok = "x", "not connected", True

    seen: list[date] = []
    monkeypatch.setattr(coach.config, "get_settings", lambda: settings)
    monkeypatch.setattr(live_sync, "sync_garmin", lambda *a, **k: Ok())
    monkeypatch.setattr(live_sync, "sync_calendar", lambda *a, **k: Ok())
    monkeypatch.setattr(daily_messages, "ensure_checkin_reminder", lambda *a, **k: None)
    monkeypatch.setattr(backup, "backup_if_due", lambda s: None)
    monkeypatch.setattr(
        plan_updates, "refresh", lambda target, tz, today, file: seen.append(today) or [{}]
    )
    assert jobs.main(["nightly"]) == 0
    assert seen and "plan updates: 1 open" in capsys.readouterr().out

    def boom(*a: Any) -> Any:
        raise RuntimeError("db down")

    monkeypatch.setattr(plan_updates, "refresh", boom)
    assert jobs.main(["nightly"]) == 1
    assert "plan updates: check failed (RuntimeError)" in capsys.readouterr().out
