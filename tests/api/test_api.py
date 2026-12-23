"""The phone app's API (coach.api) and its Today data (services.today).

Synthetic data and a synthetic program only; the IAP check is replaced by a fake verifier.
No network: the test client talks to the ASGI app in-process.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from starlette.testclient import TestClient

from coach import access
from coach.api import app as api
from coach.checkins import for_day
from coach.config import Settings
from coach.db import connect, migrate
from coach.program import Program, load_program
from coach.services.dashboard import load_dashboard_data
from coach.services.today import build_today
from coach.synthetic import generate, seed_database
from tests.test_program import PROGRAM

TZ = ZoneInfo("Asia/Jerusalem")
LOCAL = {"base_url": "http://localhost", "client": ("127.0.0.1", 50000)}
CSRF = {"X-Coach-Request": "1", "Content-Type": "application/json"}
GOOD = "good-token"  # a fake IAP token the fake verifier accepts (not a secret)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "demo.sqlite"
    conn = connect(path)
    migrate(conn)
    seed_database(conn, generate(70, end_date=datetime.now(TZ).date(), seed=3, tz=TZ))
    conn.close()
    return path


@pytest.fixture
def program_file(tmp_path: Path) -> Path:
    path = tmp_path / "program.json"
    path.write_text(json.dumps(PROGRAM), encoding="utf-8")
    return path


def _settings(db: Path, program_file: Path, tmp_path: Path, **kw: Any) -> Settings:
    return Settings(
        db_path=db,
        program_file=program_file,
        web_dist=tmp_path / "no-dist",
        timezone="Asia/Jerusalem",
        **kw,
    )


@pytest.fixture
def client(db: Path, program_file: Path, tmp_path: Path) -> TestClient:
    return TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)


# --- services.today ------------------------------------------------------------------------


def test_build_today_is_json_ready_and_follows_the_plan(db: Path, program_file: Path) -> None:
    program = load_program(program_file)
    assert isinstance(program, Program)
    day = date(2026, 11, 18)  # a Wednesday in the synthetic program: 6 km easy
    out = build_today(db, TZ, program, day)
    json.dumps(out)  # every value is plain JSON
    assert out["date"] == "2026-11-18" and out["demo"] is True
    assert out["session"]["kind"] == "easy" and out["session"]["km"] == 6
    assert out["session"]["hint"].startswith("Easy pace")
    assert out["readiness"]["label"] in {"Ready to train", "Take it easier", "Recover today"}
    assert out["week"]["number"] == 2 and out["week"]["of"] == 3
    assert out["goal"] is None  # no goals in this database
    assert set(out["checkin"]) == {"done", "trained", "values", "pain_areas"}
    assert set(out["hero"]) == {
        "title", "sub", "note", "cue", "hills", "planned_hills", "lifts", "reps", "eased"
    }  # fmt: skip
    days = out["week"]["days"]
    assert len(days) == 7 and set(days[0]) == {"date", "family", "km", "status"}
    assert [d["date"] for d in days] == sorted(d["date"] for d in days)
    if out["phase"] == "before":
        assert out["hero"]["title"] == "6 km easy"


def test_build_today_without_a_program(db: Path) -> None:
    out = build_today(db, TZ, None, datetime.now(TZ).date())
    assert out["session"] is None and out["brief"] is None and out["week"] is None
    assert out["hero"]["title"] and out["hero"]["lifts"] is None


# --- who may call --------------------------------------------------------------------------


def test_local_mode_serves_this_pc_with_security_headers(client: TestClient) -> None:
    r = client.get("/api/today")
    assert r.status_code == 200
    assert r.json()["demo"] is True
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    ("kwargs", "headers"),
    [
        ({"base_url": "http://localhost", "client": ("192.168.1.20", 50000)}, {}),
        (LOCAL, {"X-Forwarded-For": "100.64.0.2"}),
        ({"base_url": "http://coach.example", "client": ("127.0.0.1", 50000)}, {}),
    ],
)
def test_local_mode_refuses_anyone_else(
    db: Path, program_file: Path, tmp_path: Path, kwargs: Any, headers: dict[str, str]
) -> None:
    c = TestClient(api.create_app(_settings(db, program_file, tmp_path)), **kwargs)
    assert c.get("/api/today", headers=headers).status_code == 403
    assert c.get("/api/health").status_code == 200  # health carries no data


@pytest.fixture
def iap_client(
    db: Path, program_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> TestClient:
    calls: list[str] = []

    def fake_iap_user(headers: Mapping[str, str], audience: str | None, allowed: set[str]) -> Any:
        token = {k.lower(): v for k, v in headers.items()}.get(access.IAP_HEADER)
        calls.append(token or "")
        return "runner@example.com" if token == GOOD and audience else None

    monkeypatch.setattr(access, "iap_user", fake_iap_user)
    monkeypatch.setattr(api, "_tokens", api._TokenCache())
    settings = _settings(
        db,
        program_file,
        tmp_path,
        auth_mode="iap",
        iap_audience="/projects/1/locations/x/services/coach",
        allowed_emails="runner@example.com",
    )
    c = TestClient(api.create_app(settings), base_url="https://coach.example")
    c.calls = calls  # type: ignore[attr-defined]
    return c


def test_iap_mode_needs_a_verified_token(iap_client: TestClient) -> None:
    assert iap_client.get("/api/today").status_code == 403
    bad = {access.IAP_HEADER: "forged"}
    assert iap_client.get("/api/today", headers=bad).status_code == 403
    good = {access.IAP_HEADER: "good-token"}
    assert iap_client.get("/api/today", headers=good).status_code == 200
    assert iap_client.get("/api/today", headers=good).status_code == 200
    # The second request reused the verified token instead of verifying again.
    assert iap_client.calls.count("good-token") == 1  # type: ignore[attr-defined]


# --- the check-in ------------------------------------------------------------------------


def _rows(db: Path) -> list[tuple[object, ...]]:
    conn = connect(db, read_only=True)
    try:
        rows = conn.execute(
            "SELECT rpe, soreness, fatigue, pain_flag, pain_location, illness_flag "
            "FROM feedback WHERE source_id LIKE 'checkin-%'"
        ).fetchall()
    finally:
        conn.close()
    return [tuple(r) for r in rows]


def test_checkin_saves_only_what_was_answered(client: TestClient, db: Path) -> None:
    r = client.post("/api/checkin", json={"soreness": 4, "pain": "Calf"}, headers=CSRF)
    assert r.status_code == 200, r.text
    assert r.json()["checkin"]["done"] is True
    assert _rows(db) == [(None, 4, None, 1, "Calf", 0)]
    got = for_day(
        load_dashboard_data(db, TZ, datetime.now(TZ).date()).feedback, datetime.now(TZ).date()
    )
    assert got is not None and got["fatigue"] is None


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({}, 422),  # nothing answered
        ({"soreness": 11}, 422),
        ({"rpe": 0}, 422),
        ({"soreness": "4"}, 422),  # strict: no strings for numbers
        ({"pain": "Elbow"}, 422),  # not a known area
        ({"soreness": 2, "admin": True}, 422),  # unknown fields are refused
    ],
)
def test_checkin_validation(
    client: TestClient, db: Path, body: dict[str, Any], status: int
) -> None:
    assert client.post("/api/checkin", json=body, headers=CSRF).status_code == status
    assert _rows(db) == []


def test_checkin_refuses_cross_site_requests(client: TestClient, db: Path) -> None:
    body = {"soreness": 2}
    no_header = client.post("/api/checkin", json=body)
    assert no_header.status_code == 403
    other_site = client.post(
        "/api/checkin", json=body, headers={**CSRF, "Origin": "https://evil.example"}
    )
    assert other_site.status_code == 403
    form = client.post("/api/checkin", content=b"soreness=2", headers={"X-Coach-Request": "1"})
    assert form.status_code == 415
    huge = client.post("/api/checkin", content=b"{" + b" " * 4096 + b"}", headers=CSRF)
    assert huge.status_code == 413
    assert _rows(db) == []
    assert client.get("/api/checkin").status_code == 405


# --- renewing the sign-in ----------------------------------------------------------------


def test_signin_returns_to_the_app_only_after_the_login_check(
    client: TestClient, db: Path, program_file: Path, tmp_path: Path
) -> None:
    r = client.get("/api/signin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    outsider = TestClient(
        api.create_app(_settings(db, program_file, tmp_path)),
        base_url="http://localhost",
        client=("10.0.0.9", 1),
    )
    assert outsider.get("/api/signin", follow_redirects=False).status_code == 403


# --- starting the server -----------------------------------------------------------------


def test_server_refuses_to_listen_beyond_this_pc_without_iap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from coach.api import __main__ as entry
    from coach.config import get_settings

    get_settings.cache_clear()  # settings from an earlier test must not leak in
    any_host = "0.0.0.0"  # noqa: S104 - deliberately testing the refusal to bind it
    started: list[str] = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, host, port, **kw: started.append(host))
    assert entry.main(["--host", any_host]) == 2 and started == []  # local mode: refused
    assert entry.main(["--host", "127.0.0.1", "--port", "8601"]) == 0 and started == ["127.0.0.1"]
    monkeypatch.setenv("COACH_AUTH_MODE", "iap")
    get_settings.cache_clear()
    try:
        assert entry.main(["--host", any_host]) == 0 and started[-1] == any_host
    finally:
        get_settings.cache_clear()


# --- the built app -------------------------------------------------------------------------


def test_static_app_is_served_when_built(db: Path, program_file: Path, tmp_path: Path) -> None:
    missing = TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)
    assert missing.get("/").status_code == 503
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Coach</title>", encoding="utf-8")
    built = _settings(db, program_file, tmp_path).model_copy(update={"web_dist": dist})
    c = TestClient(api.create_app(built), **LOCAL)
    r = c.get("/")
    assert r.status_code == 200 and "<title>Coach</title>" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
