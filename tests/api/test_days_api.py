"""Change my days in the app (v3-3b step 1): view, preview, apply, Undo. Synthetic plans."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.config import Settings
from coach.db import connect, migrate
from coach.engine.plan_generator import Baseline, PlanRequest, generate
from coach.services import program_store

TODAY = date(2026, 12, 10)
LOCAL = {"base_url": "http://localhost", "client": ("127.0.0.1", 50000)}
CSRF = {"X-Coach-Request": "1", "Content-Type": "application/json"}
CUJ1 = {"sun": "run", "mon": "gym", "tue": "run", "wed": "gym", "thu": "gym"}


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    req = PlanRequest(
        race_name="Days Half",
        race_date=date(2027, 3, 5),
        distance="half",
        start=date(2026, 11, 29),
    )
    plan = generate(req, Baseline(30, 12, 42.0, "lower_bound", date(2026, 11, 28))).program
    file = tmp_path / "program.json"
    file.write_text(json.dumps(plan.model_dump(mode="json")), encoding="utf-8")
    monkeypatch.setattr(api, "_today", lambda s: TODAY)
    monkeypatch.setattr(api, "_days", api._Previews())
    conn = connect(tmp_path / "coach.sqlite")
    migrate(conn)
    conn.close()
    return Settings(db_path=tmp_path / "coach.sqlite", program_file=file, web_dist=tmp_path / "x")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(api.create_app(settings), **LOCAL)


def _post(c: TestClient, path: str, body: dict[str, Any], headers: dict[str, str] = CSRF) -> Any:
    return c.post(path, content=json.dumps(body), headers=headers)


def test_view_preview_apply_and_undo(client: TestClient, settings: Settings) -> None:
    view = client.get("/api/days").json()
    assert view["can_change"] is True and view["days"]["mon"] == "run"
    assert view["start_weeks"][0] == {"week": 3, "start": "2026-12-13"}
    assert client.get("/api/plan").json()["can_change_days"] is True

    r = _post(client, "/api/days/preview", {"days": CUJ1, "from_week": 5})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["from"] == {"week": 5, "start": "2026-12-27"}
    assert [d["title"] for d in p["strip"]][:3] == ["Easy run", "Upper body", "Quality run"]
    assert program_store.history(settings.db_target) == []  # nothing stored yet

    done = _post(client, "/api/days/apply", {"preview_id": p["id"]})
    assert done.status_code == 200, done.text
    out = done.json()
    assert out["calendar"] == {"start": "2026-12-27", "end": "2027-03-05"}
    labels = [
        w["labels"]
        for b in client.get("/api/plan").json()["program"]["blocks"]
        for w in b["weeks"]
        if w["week"] == 5
    ]
    assert labels == [["Quality · Tue", "Easy · Sun", "Long"]]
    assert _post(client, "/api/days/apply", {"preview_id": p["id"]}).status_code == 409  # once

    undo = client.get("/api/plan-updates").json()["undo"]
    assert undo["version"] == out["version"]
    assert _post(client, "/api/plan-updates/undo", {"version": out["version"]}).status_code == 200
    back = program_store.current(settings.db_target, settings.program_file)
    assert back is not None and all(w.layout is None for w in back.weeks)


@pytest.mark.parametrize(
    "body",
    [
        {"days": {**CUJ1, "thu": "run"}, "from_week": 5},  # three run days
        {"days": {**CUJ1, "fri": "run"}, "from_week": 5},
        {"days": {k: v for k, v in CUJ1.items() if k != "sun"}, "from_week": 5},
        {"days": {**CUJ1, "sun": "swim"}, "from_week": 5},
    ],
)
def test_bad_days_are_refused(client: TestClient, body: dict[str, Any]) -> None:
    r = _post(client, "/api/days/preview", body)
    assert r.status_code == 422 and r.json() == {"error": "invalid", "fields": ["days"]}


def test_a_bad_week_is_refused(client: TestClient) -> None:
    assert _post(client, "/api/days/preview", {"days": CUJ1, "from_week": 0}).status_code == 422
    r = _post(client, "/api/days/preview", {"days": CUJ1, "from_week": 2})
    assert r.status_code == 409 and "start week" in r.json()["error"]
    same = {"sun": "gym", "mon": "run", "tue": "gym", "wed": "run", "thu": "gym"}
    r = _post(client, "/api/days/preview", {"days": same, "from_week": 3})
    assert r.status_code == 409 and "already your days" in r.json()["error"]


def test_apply_is_refused_when_the_plan_changed(client: TestClient, settings: Settings) -> None:
    p = _post(client, "/api/days/preview", {"days": CUJ1, "from_week": 5}).json()
    plan = program_store.current(settings.db_target, settings.program_file)
    assert plan is not None
    program_store.activate(settings.db_target, plan.model_copy(update={"title": "x"}), "file", "x")
    r = _post(client, "/api/days/apply", {"preview_id": p["id"]})
    assert r.status_code == 409 and "changed since the preview" in r.json()["error"]


def test_previews_expire(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    p = _post(client, "/api/days/preview", {"days": CUJ1, "from_week": 5}).json()
    later = time.monotonic() + 11 * 60
    monkeypatch.setattr(api.time_, "monotonic", lambda: later)
    r = _post(client, "/api/days/apply", {"preview_id": p["id"]})
    assert r.status_code == 409 and "expired" in r.json()["error"]


def test_writes_need_the_app_header(client: TestClient) -> None:
    body = {"days": CUJ1, "from_week": 5}
    headers = {"Content-Type": "application/json"}
    assert _post(client, "/api/days/preview", body, headers).status_code == 403
    assert _post(client, "/api/days/apply", {"preview_id": "x" * 20}, headers).status_code == 403
