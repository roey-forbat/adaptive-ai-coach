"""Keeping the phone app's data fresh: services.sync.refresh and POST /api/sync.

The real syncs are replaced by fakes, so nothing here reaches Garmin or Google.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.config import Settings
from coach.services import sync as live_sync
from coach.services.sync import SyncOutcome
from coach.services.today import build_today
from tests.api.test_api import CSRF, LOCAL, TZ, _settings

pytest_plugins = ["tests.api.test_api"]
FAKE_TOKEN = "Ab1x" * 12  # looks like a bearer token; must never come back unredacted


@pytest.fixture
def fake_sources(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Both sources connected; `stale` decides which are out of date; calls are recorded."""
    state: dict[str, Any] = {"stale": {"gcal": True, "garmin": True}, "calls": [], "fail": set()}

    def outcome(source: str) -> SyncOutcome:
        state["calls"].append(source)
        if source in state["fail"]:
            return SyncOutcome(source, False, "Garmin said 401: Bearer " + FAKE_TOKEN)
        return SyncOutcome(source, True, "ok", changed=True)

    monkeypatch.setattr(live_sync, "connected", lambda source: True)
    monkeypatch.setattr(
        live_sync, "is_stale", lambda db, source, age, now=None: state["stale"][source]
    )
    monkeypatch.setattr(live_sync, "sync_calendar", lambda db, s, **k: outcome("gcal"))
    monkeypatch.setattr(live_sync, "sync_garmin", lambda db, s, **k: outcome("garmin"))
    monkeypatch.setattr(api, "_last_forced", [0.0])
    return state


@pytest.fixture
def client(db: Path, program_file: Path, tmp_path: Path) -> TestClient:
    return TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)


def _settings_only(tmp_path: Path) -> Settings:
    return Settings(db_path=tmp_path / "x.sqlite", web_dist=tmp_path / "none")


# --- services.sync.refresh -----------------------------------------------------------------


def test_refresh_syncs_only_stale_sources(fake_sources: dict[str, Any], tmp_path: Path) -> None:
    fake_sources["stale"] = {"gcal": False, "garmin": True}
    out = live_sync.refresh(tmp_path / "x.sqlite", _settings_only(tmp_path))
    assert [(r["source"], r["status"]) for r in out] == [("gcal", "fresh"), ("garmin", "ok")]
    assert fake_sources["calls"] == ["garmin"]


def test_refresh_force_and_failures(fake_sources: dict[str, Any], tmp_path: Path) -> None:
    fake_sources["stale"] = {"gcal": False, "garmin": False}
    fake_sources["fail"] = {"garmin"}
    out = live_sync.refresh(tmp_path / "x.sqlite", _settings_only(tmp_path), force=True)
    assert fake_sources["calls"] == ["gcal", "garmin"]
    failed = out[1]
    assert failed["status"] == "failed" and FAKE_TOKEN not in failed["message"]  # redacted


def test_refresh_skips_sources_that_are_not_connected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(live_sync, "connected", lambda source: False)
    out = live_sync.refresh(tmp_path / "x.sqlite", _settings_only(tmp_path), force=True)
    assert [r["status"] for r in out] == ["off", "off"]


# --- POST /api/sync ------------------------------------------------------------------------


def test_sync_on_open_is_stale_only(client: TestClient, fake_sources: dict[str, Any]) -> None:
    fake_sources["stale"] = {"gcal": True, "garmin": False}
    r = client.post("/api/sync", json={}, headers=CSRF)
    assert r.status_code == 200, r.text
    assert r.json()["changed"] is True and r.json()["forced"] is False
    assert fake_sources["calls"] == ["gcal"]


def test_sync_now_forces_at_most_once_a_minute(
    client: TestClient, fake_sources: dict[str, Any]
) -> None:
    fake_sources["stale"] = {"gcal": False, "garmin": False}
    first = client.post("/api/sync", json={"force": True}, headers=CSRF).json()
    assert first["forced"] is True and fake_sources["calls"] == ["gcal", "garmin"]
    second = client.post("/api/sync", json={"force": True}, headers=CSRF).json()
    assert second["forced"] is False  # within a minute: back to the stale-only rule
    assert fake_sources["calls"] == ["gcal", "garmin"]


def test_only_one_sync_at_a_time(client: TestClient, fake_sources: dict[str, Any]) -> None:
    assert api._sync_lock.acquire(blocking=False)
    try:
        r = client.post("/api/sync", json={}, headers=CSRF)
    finally:
        api._sync_lock.release()
    assert r.json()["busy"] is True and fake_sources["calls"] == []


def test_sync_needs_the_write_header_and_login(
    client: TestClient, fake_sources: dict[str, Any], db: Path, program_file: Path, tmp_path: Path
) -> None:
    assert client.post("/api/sync", json={}).status_code == 403
    assert client.post("/api/sync", json={"force": "yes"}, headers=CSRF).status_code == 422
    outsider = TestClient(
        api.create_app(_settings(db, program_file, tmp_path)),
        base_url="http://localhost",
        client=("10.0.0.9", 1),
    )
    assert outsider.post("/api/sync", json={}, headers=CSRF).status_code == 403
    assert fake_sources["calls"] == []


# --- recent workouts on Today ------------------------------------------------------------


def test_today_lists_the_last_week_of_workouts(db: Path) -> None:
    today = datetime.now(TZ).date()
    out = build_today(db, TZ, None, today)
    recent = out["recent"]
    assert recent, "the synthetic data has workouts this week"
    assert recent == sorted(recent, key=lambda w: (w["date"], w["time"] or ""), reverse=True)
    oldest = (today - timedelta(days=6)).isoformat()
    assert all(w["date"] >= oldest for w in recent)
    runs = [w for w in recent if w["family"] == "run" and w["km"]]
    assert all(w["pace"] and w["pace"].endswith("/km") for w in runs)
