"""The Progress and Coach screens' API: GET /api/progress and GET /api/coach.

Synthetic data and a synthetic program only; no network.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from coach.api import app as api
from coach.program import load_program
from coach.services.coach_view import build_coach
from coach.services.progress import build_progress
from coach.services.today import build_today
from tests.api.test_api import LOCAL, TZ, _settings

pytest_plugins = ["tests.api.test_api"]


@pytest.fixture
def c(db: Path, program_file: Path, tmp_path: Path) -> TestClient:
    return TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)


def test_progress_has_every_series_and_no_nan(db: Path, program_file: Path) -> None:
    out = build_progress(db, TZ, load_program(program_file), date(2026, 11, 20), weeks=8)
    text = json.dumps(out, allow_nan=False)  # NaN would break the app's JSON parser
    assert out["weeks"] == 8 and out["demo"] is True
    assert 1 <= len(out["weekly_km"]) <= 9
    assert out["pace"] and all(p["pace_s"] is None or p["pace_s"] > 150 for p in out["pace"])
    assert {"run_h", "strength_h", "other_h"} <= set(out["training"][0])
    assert out["recovery"] and "hrv_low" in out["recovery"][0]
    assert "NaN" not in text
    assert out["year"]["days"] and out["year"]["data_from"] > out["year"]["start"]


def test_progress_includes_descriptive_training_load(db: Path, program_file: Path) -> None:
    today = datetime.now(TZ).date()
    out = build_progress(db, TZ, load_program(program_file), today, weeks=8)
    load = out["load"]
    assert load is not None
    s = load["summary"]
    assert s["status"] in {"ok", "incomplete", "insufficient_baseline"}
    assert s["history_days"] >= 60  # the synthetic data covers 70 days
    assert s["acwr"] is None  # under 12 weeks of history: not shown yet
    assert load["series"] and load["series"][0]["date"] >= out["start"]
    assert load["series"][-1]["date"] < today.isoformat()  # completed days only


def test_progress_includes_a_labelled_race_prediction(db: Path, program_file: Path) -> None:
    today = datetime.now(TZ).date()
    out = build_progress(db, TZ, load_program(program_file), today, weeks=8)
    f = out["fitness"]
    json.dumps(f, allow_nan=False)
    assert f["status"] in {"estimate", "lower_bound", "insufficient"}
    assert f["race"]["goal"] == "1:50:00" and f["race"]["goal_vdot"] == pytest.approx(40.4, abs=0.2)
    if f["vdot"] is not None:
        assert f["race"]["predicted"] and f["basis"] and len(f["zones"]) == 4
        assert [e["name"] for e in f["equivalents"]] == ["10 km", "Half marathon", "Marathon"]
    if f["status"] == "lower_bound":
        assert "lower bound" in f["reasons"][0]
    assert 1 <= len(f["trend"]) <= 9


def test_progress_range_is_validated(c: TestClient) -> None:
    assert c.get("/api/progress?weeks=12").json()["weeks"] == 12
    for bad in ("5", "abc", "-4", "1000"):
        assert c.get(f"/api/progress?weeks={bad}").status_code == 422
    with pytest.raises(ValueError):
        build_progress(Path("unused"), TZ, None, date(2026, 11, 20), weeks=3)


def test_coach_reviews_and_numbers_only_summary(db: Path, program_file: Path) -> None:
    out = build_coach(db, TZ, load_program(program_file), date(2026, 11, 18))
    json.dumps(out, allow_nan=False)
    assert out["available"] is True
    assert out["this_week"]["week"] == 2 and out["this_week"]["headline"]
    assert out["last_week"]["week"] == 1
    assert out["summary"]  # numbers-only context for the athlete's own Claude chat
    assert "@" not in out["summary"]


def test_coach_week_strip_is_the_same_as_on_today(db: Path, program_file: Path) -> None:
    today = date(2026, 11, 18)
    program = load_program(program_file)
    days = build_coach(db, TZ, program, today)["days"]
    assert len(days) == 7
    assert days == build_today(db, TZ, program, today)["week"]["days"]


def test_coach_without_a_program_still_offers_the_summary(db: Path) -> None:
    out = build_coach(db, TZ, None, date(2026, 11, 18))
    assert out["available"] is False and out["this_week"] is None and out["summary"]
    assert out["days"] == []  # no plan: no hills, never invented ones


def test_endpoints_need_the_same_login(db: Path, program_file: Path, tmp_path: Path) -> None:
    outsider = TestClient(
        api.create_app(_settings(db, program_file, tmp_path)),
        base_url="http://localhost",
        client=("10.0.0.9", 1),
    )
    assert outsider.get("/api/progress").status_code == 403
    assert outsider.get("/api/coach").status_code == 403


CHAT = "https://claude.ai/artifact/example-coach-chat"


def test_coach_links_the_chat_only_when_configured(
    db: Path, program_file: Path, tmp_path: Path
) -> None:
    plain = TestClient(api.create_app(_settings(db, program_file, tmp_path)), **LOCAL)
    assert plain.get("/api/coach").json()["chat_url"] is None
    linked = TestClient(
        api.create_app(_settings(db, program_file, tmp_path, chat_url=CHAT)), **LOCAL
    )
    assert linked.get("/api/coach").json()["chat_url"] == CHAT


def test_chat_url_must_be_a_claude_link() -> None:
    from pydantic import ValidationError

    from coach.config import Settings

    assert Settings(_env_file=None, chat_url=f" {CHAT} ").chat_url == CHAT
    assert Settings(_env_file=None, chat_url="").chat_url is None
    for bad in (
        "http://claude.ai/artifact/x",
        "https://evil.example/claude.ai/",
        "javascript:alert(1)",
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, chat_url=bad)


def test_run_detail_endpoint(c: TestClient, db: Path) -> None:
    today = c.get("/api/today").json()
    ids = [w["id"] for w in today["recent"] if w["detail"]]
    assert ids and today["take"]["run_id"] in {None, *ids}
    r = c.get(f"/api/run/{ids[0]}")
    assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store"
    out = r.json()
    assert out["id"] == ids[0] and out["splits"] and out["series"]
    assert {"zones", "drift", "drift_reason", "drift_read", "drift_history"} <= set(out)
    assert c.get("/api/run/99999999").status_code == 404
    assert c.get("/api/run/1x").status_code == 422
