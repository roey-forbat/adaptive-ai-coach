"""Coach suggestions: the proposals table, the service, and the API flow
list -> dismiss, or list -> preview -> apply (through the normal calendar write).

Synthetic data only. The rules are replaced by a fixed proposal (they are tested in
tests/engine/test_proposals.py) and the calendar is faked, so nothing can reach Google.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.calendar_plan import ExistingEvent
from coach.config import Settings
from coach.db import connect, migrate
from coach.db.repositories import ProposalRepository
from coach.engine.proposals import Proposal
from coach.integrations.gcal.writer import WriteResult
from coach.services import calendar_write
from coach.services import proposals as proposals_service
from coach.services import sync as live_sync
from tests.api.test_api import CSRF, LOCAL, TZ, _settings

pytest_plugins = ["tests.api.test_api"]


def _tomorrow() -> date:
    return datetime.now(TZ).date() + timedelta(days=1)


def _proposal(km: float = 7.0) -> Proposal:
    return Proposal(
        "ease_quality",
        _tomorrow(),
        "Run tomorrow's quality run easy",
        "HRV below range. An easy run keeps the week moving.",
        {"kind": "quality", "title": "Quality run", "km": 7.0, "detail": "6x400 m"},
        {"kind": "easy", "title": "Easy run", "km": km, "detail": f"{km:g} km easy, no fast reps"},
    )


# --- the table ---------------------------------------------------------------------------


def test_repository_lifecycle(tmp_path: Path) -> None:
    conn = connect(tmp_path / "p.sqlite")
    migrate(conn)
    repo = ProposalRepository(conn)
    p = _proposal()
    assert repo.add_if_new(p.key, p.rule, p.day, p.title, p.reason, p.change()) is True
    assert repo.add_if_new(p.key, p.rule, p.day, p.title, p.reason, p.change()) is False
    [row] = repo.pending()
    assert row["change"]["proposed"]["title"] == "Easy run" and row["status"] == "pending"

    assert repo.set_status(row["id"], "dismissed") is True
    assert repo.set_status(row["id"], "applied") is False  # only a pending one can change
    assert repo.add_if_new(p.key, p.rule, p.day, p.title, p.reason, p.change()) is False
    assert repo.pending() == []  # a dismissed suggestion never comes back

    q = _proposal(6.0)
    repo.add_if_new(q.key, q.rule, q.day, q.title, q.reason, q.change())
    assert repo.expire_except({q.key}, _tomorrow()) == 0
    assert repo.expire_except({q.key}, _tomorrow() + timedelta(days=1)) == 1  # its day passed
    assert repo.pending() == []
    conn.close()


def test_the_table_refuses_unknown_rules_and_bad_json(tmp_path: Path) -> None:
    conn = connect(tmp_path / "p.sqlite")
    migrate(conn)
    with pytest.raises(Exception, match="CHECK"):
        conn.execute(
            "INSERT INTO proposals (key, rule, day, title, reason, change_json, created_utc) "
            "VALUES ('k', 'add_intervals', '2026-12-02', 't', 'r', '{}', 'x')"
        )
    with pytest.raises(Exception, match="CHECK"):
        conn.execute(
            "INSERT INTO proposals (key, rule, day, title, reason, change_json, created_utc) "
            "VALUES ('k', 'ease_quality', '2026-12-02', 't', 'r', 'not json', 'x')"
        )
    conn.close()


# --- the API -----------------------------------------------------------------------------


@pytest.fixture
def found(monkeypatch: pytest.MonkeyPatch) -> list[Proposal]:
    """What the rules 'find' (mutable per test)."""
    items = [_proposal()]
    monkeypatch.setattr(proposals_service, "find", lambda *a, **kw: list(items))
    return items


@pytest.fixture
def calendar(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {"existing": [], "applied": [], "result": None}

    def fetch(service: Any, calendar_id: str, first: date, last: date, tz: Any) -> Any:
        return [e for e in seen["existing"] if first <= e.day <= last]

    def apply(db_path: Any, settings: Settings, approved: Any, **kw: Any) -> WriteResult:
        seen["applied"].append(approved)
        return seen["result"] or WriteResult(
            created=approved.count("create"), updated=approved.count("update")
        )

    monkeypatch.setattr(calendar_write, "fetch_existing", fetch)
    monkeypatch.setattr(calendar_write, "read_connected", lambda: True)
    monkeypatch.setattr(calendar_write, "write_connected", lambda: True)
    monkeypatch.setattr(calendar_write, "_service", lambda **kw: object())
    monkeypatch.setattr(calendar_write, "apply", apply)
    monkeypatch.setattr(live_sync, "sync_calendar", lambda *a, **kw: None)
    monkeypatch.setattr(api, "_previews", api._Previews())
    return seen


@pytest.fixture
def client(db: Path, program_file: Path, tmp_path: Path) -> TestClient:
    return TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)


def _list(client: TestClient) -> list[dict[str, Any]]:
    r = client.get("/api/proposals")
    assert r.status_code == 200
    return list(r.json()["proposals"])


def test_list_stores_once_and_expires_what_no_longer_applies(
    client: TestClient, found: list[Proposal]
) -> None:
    [p] = _list(client)
    assert p["rule"] == "ease_quality" and p["date"] == _tomorrow().isoformat()
    assert p["proposed"]["km"] == 7.0 and p["current"]["title"] == "Quality run"
    assert [x["id"] for x in _list(client)] == [p["id"]]  # not duplicated
    found.clear()  # recovery is back: the suggestion no longer applies
    assert _list(client) == []


def test_dismiss_needs_the_header_and_hides_for_good(
    client: TestClient, found: list[Proposal]
) -> None:
    [p] = _list(client)
    assert client.post("/api/proposals/dismiss", json={"id": p["id"]}).status_code == 403
    bad = client.post("/api/proposals/dismiss", json={"id": "1"}, headers=CSRF)
    assert bad.status_code == 422
    r = client.post("/api/proposals/dismiss", json={"id": p["id"]}, headers=CSRF)
    assert r.status_code == 200
    assert _list(client) == []  # found again by the rules, but stays dismissed
    again = client.post("/api/proposals/dismiss", json={"id": p["id"]}, headers=CSRF)
    assert again.status_code == 409


def test_preview_then_apply_updates_that_days_run_and_closes_it(
    client: TestClient, found: list[Proposal], calendar: dict[str, Any]
) -> None:
    day = _tomorrow()
    start = datetime.combine(day, datetime.min.time(), TZ).replace(hour=7)
    calendar["existing"] = [
        ExistingEvent("gym", None, day, "Gym – Upper", "", start, start + timedelta(hours=1)),
        ExistingEvent("run1", "e1", day, "Quality run", "6x400", start, start + timedelta(hours=1)),
    ]
    [p] = _list(client)
    assert client.post("/api/proposals/preview", json={"id": p["id"]}).status_code == 403
    r = client.post("/api/proposals/preview", json={"id": p["id"]}, headers=CSRF)
    assert r.status_code == 200
    preview = r.json()
    [change] = preview["changes"]
    assert change["action"] == "update" and change["current"] == "Quality run"
    assert change["title"] == "Easy run" and change["time"] == "07:00–08:00"  # keeps its time
    assert "Distance: 7 km" in change["description"]
    assert _list(client) != []  # a preview changes nothing

    w = client.post("/api/calendar/apply", json={"preview_id": preview["id"]}, headers=CSRF)
    assert w.status_code == 200 and w.json()["updated"] == 1
    [approved] = calendar["applied"]
    [c] = approved.pending
    assert c.existing.event_id == "run1"  # the run, never the gym event
    assert c.planned.private_props()["coachKm"] == "7"
    assert _list(client) == []  # applied: closed


def test_apply_skipped_as_stale_keeps_the_suggestion_open(
    client: TestClient, found: list[Proposal], calendar: dict[str, Any]
) -> None:
    calendar["result"] = WriteResult(stale=1)
    [p] = _list(client)
    preview = client.post("/api/proposals/preview", json={"id": p["id"]}, headers=CSRF).json()
    assert preview["changes"][0]["action"] == "create"  # no run event that day yet
    assert preview["changes"][0]["time"] == "06:00–07:00"
    client.post("/api/calendar/apply", json={"preview_id": preview["id"]}, headers=CSRF)
    assert [x["id"] for x in _list(client)] == [p["id"]]


def test_preview_of_a_closed_or_unknown_suggestion_is_refused(
    client: TestClient, found: list[Proposal], calendar: dict[str, Any]
) -> None:
    [p] = _list(client)
    client.post("/api/proposals/dismiss", json={"id": p["id"]}, headers=CSRF)
    for pid in (p["id"], 999):
        r = client.post("/api/proposals/preview", json={"id": pid}, headers=CSRF)
        assert r.status_code == 409 and "no longer open" in r.json()["error"]


def test_preview_needs_the_calendar(
    client: TestClient, found: list[Proposal], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(calendar_write, "read_connected", lambda: False)
    [p] = _list(client)
    r = client.post("/api/proposals/preview", json={"id": p["id"]}, headers=CSRF)
    assert r.status_code == 409 and "not connected" in r.json()["error"]


def test_refresh_without_a_program_finds_nothing(db: Path) -> None:
    assert proposals_service.refresh(db, TZ, None, _tomorrow()) == []


def test_find_runs_the_real_rules_on_synthetic_data(db: Path, program_file: Path) -> None:
    from coach.program import load_program

    program = load_program(program_file)
    assert program is not None
    for day in (date(2026, 11, 15), date(2026, 11, 19), date(2026, 11, 24)):
        for p in proposals_service.find(db, TZ, program, day):
            assert p.rule in ("ease_quality", "cap_long_run", "pain_long_run")
            assert p.day >= day and p.proposed["kind"] in ("easy", "long")
