"""The Plan screen's API: GET /api/plan and the calendar preview -> apply flow.

Synthetic data only. The calendar is faked at the service boundary (calendar_write.preview /
apply), so nothing here can reach Google.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.calendar_plan import Change, Leftovers, PlannedEvent, SeriesLine
from coach.config import Settings
from coach.integrations.gcal.writer import WriteResult
from coach.services import calendar_write
from coach.services import sync as live_sync
from tests.api.test_api import CSRF, LOCAL, TZ, _settings

pytest_plugins = ["tests.api.test_api"]


def _event(day: date, title: str) -> PlannedEvent:
    start = datetime.combine(day, datetime.min.time(), TZ).replace(hour=6)
    return PlannedEvent(
        day,
        "run",
        title,
        f"{title}\n\nFull workout.",
        title,
        8.0,
        start,
        start + timedelta(hours=1),
    )


@pytest.fixture
def plan_client(db: Path, program_file: Path, tmp_path: Path) -> TestClient:
    return TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)


@pytest.fixture
def fake_calendar(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """preview/apply/sync replaced; records what the API passed on."""
    seen: dict[str, Any] = {"applied": [], "synced": 0}

    def preview(settings: Settings, program: Any, first: date, last: date, **kw: Any) -> Any:
        seen["preview_args"] = (first, last, kw)
        changes = [
            Change("create", _event(first, "Quality run · 8 km")),
            Change("unchanged", _event(first + timedelta(days=2), "Easy run · 6 km")),
        ]
        left = Leftovers((), (SeriesLine("Gym", 6, 3),)) if kw.get("with_leftovers") else None
        return calendar_write.Preview("primary", first, last, changes, left)

    def apply(db_path: Any, settings: Settings, approved: Any, **kw: Any) -> WriteResult:
        seen["applied"].append(approved)
        return WriteResult(created=len(approved.pending))

    def sync(db_path: Any, settings: Settings, **kw: Any) -> Any:
        seen["synced"] += 1

    monkeypatch.setattr(calendar_write, "preview", preview)
    monkeypatch.setattr(calendar_write, "apply", apply)
    monkeypatch.setattr(calendar_write, "write_connected", lambda: True)
    monkeypatch.setattr(live_sync, "sync_calendar", sync)
    monkeypatch.setattr(api, "_previews", api._Previews())
    return seen


def _future(days: int) -> str:
    return (datetime.now(TZ).date() + timedelta(days=days)).isoformat()


# --- GET /api/plan -------------------------------------------------------------------------


def test_plan_lists_the_week_and_the_program(plan_client: TestClient) -> None:
    r = plan_client.get("/api/plan")
    assert r.status_code == 200
    out = r.json()
    assert out["available"] is True
    assert out["race"]["name"] == "Test Half"
    assert [b["name"] for b in out["program"]["blocks"]] == ["Build"]
    assert out["calendar"]["read"] is False  # no credentials in tests
    assert out["calendar"]["max"] == "2027-02-26"


def test_fixed_weeks_keep_their_labels_and_a_hand_written_plan_keeps_its_days(
    plan_client: TestClient,
) -> None:
    out = plan_client.get("/api/plan").json()
    weeks = [w for b in out["program"]["blocks"] for w in b["weeks"]]
    assert {tuple(w["labels"]) for w in weeks} == {("Quality", "Easy", "Long")}
    assert out["can_change_days"] is False
    assert plan_client.get("/api/days").json()["can_change"] is False


def test_leftovers_are_listed_only_when_asked(
    plan_client: TestClient, fake_calendar: dict[str, Any]
) -> None:
    body = {"start": _future(1), "end": _future(20)}
    plain = plan_client.post("/api/calendar/preview", json=body, headers=CSRF).json()
    assert "leftovers" not in plain and fake_calendar["preview_args"][2]["with_leftovers"] is False
    asked = plan_client.post(
        "/api/calendar/preview", json={**body, "leftovers": True}, headers=CSRF
    ).json()
    assert asked["leftovers"] == {
        "count": 0,
        "series": [{"title": "Gym", "weekday": 6, "count": 3}],
    }


def test_plan_without_a_program(db: Path, tmp_path: Path) -> None:
    s = Settings(db_path=db, program_file=tmp_path / "none.json", web_dist=tmp_path / "x")
    c = TestClient(api.create_app(s), **LOCAL)
    assert c.get("/api/plan").json() == {"available": False}


# --- preview -------------------------------------------------------------------------------


def test_preview_then_apply_writes_exactly_that_preview_once(
    plan_client: TestClient, fake_calendar: dict[str, Any]
) -> None:
    body = {"start": _future(1), "end": _future(20), "time": "06:30", "minutes": 45}
    r = plan_client.post("/api/calendar/preview", json=body, headers=CSRF)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["counts"] == {"create": 1, "update": 0, "unchanged": 1}
    assert p["pending"] == 1 and p["can_write"] is True
    assert (
        p["changes"][0]["time"] == "06:00–07:00"
        and "Full workout" in p["changes"][0]["description"]
    )
    _first, _last, kw = fake_calendar["preview_args"]
    assert kw["minutes"] == 45 and kw["start_time"].strftime("%H:%M") == "06:30"

    done = plan_client.post("/api/calendar/apply", json={"preview_id": p["id"]}, headers=CSRF)
    assert done.status_code == 200, done.text
    assert done.json()["created"] == 1
    assert len(fake_calendar["applied"]) == 1 and fake_calendar["synced"] == 1
    assert fake_calendar["applied"][0].first.isoformat() == p["start"]

    again = plan_client.post("/api/calendar/apply", json={"preview_id": p["id"]}, headers=CSRF)
    assert again.status_code == 409  # one use only
    assert len(fake_calendar["applied"]) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"start": _future(-3), "end": _future(5)},  # starts in the past
        {"start": _future(10), "end": _future(5)},  # end before start
        {"start": _future(1), "end": "2027-12-31"},  # after race day
        {"start": _future(1), "end": _future(5), "minutes": 20},  # not a 15-min step
        {"start": _future(1), "end": _future(5), "time": "25:00"},
        {"start": "tomorrow", "end": _future(5)},
        {"start": _future(1), "end": _future(5), "calendar": "other"},  # unknown field
    ],
)
def test_preview_validation(
    plan_client: TestClient, fake_calendar: dict[str, Any], body: dict[str, Any]
) -> None:
    r = plan_client.post("/api/calendar/preview", json=body, headers=CSRF)
    assert r.status_code == 422
    assert "preview_args" not in fake_calendar


def test_preview_and_apply_refuse_cross_site_requests(
    plan_client: TestClient, fake_calendar: dict[str, Any]
) -> None:
    body = {"start": _future(1), "end": _future(5)}
    assert plan_client.post("/api/calendar/preview", json=body).status_code == 403
    assert plan_client.post("/api/calendar/apply", json={"preview_id": "x" * 20}).status_code == 403
    assert "preview_args" not in fake_calendar and fake_calendar["applied"] == []


def test_preview_reports_setup_problems(
    plan_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def not_connected(*a: Any, **k: Any) -> Any:
        raise calendar_write.CalendarWriteError("Google Calendar is not connected.")

    monkeypatch.setattr(calendar_write, "preview", not_connected)
    body = {"start": _future(1), "end": _future(5)}
    r = plan_client.post("/api/calendar/preview", json=body, headers=CSRF)
    assert r.status_code == 409 and r.json()["error"] == "Google Calendar is not connected."


def test_apply_with_an_unknown_preview_writes_nothing(
    plan_client: TestClient, fake_calendar: dict[str, Any]
) -> None:
    r = plan_client.post("/api/calendar/apply", json={"preview_id": "A" * 24}, headers=CSRF)
    assert r.status_code == 409 and fake_calendar["applied"] == []


def test_previews_belong_to_their_caller_and_expire() -> None:
    store = api._Previews()
    p = calendar_write.Preview("primary", date(2026, 12, 6), date(2026, 12, 12), [])
    key = store.put("runner@example.com", p, now=100.0)
    assert store.take(key, "someone@else.com", now=101.0) is None
    assert store.take(key, "runner@example.com", now=101.0) is None  # taken (and refused) above
    key = store.put("runner@example.com", p, now=100.0)
    assert store.take(key, "runner@example.com", now=100.0 + api.PREVIEW_TTL_S + 1) is None
    key = store.put("runner@example.com", p, now=100.0)
    assert store.take(key, "runner@example.com", now=150.0) is p
