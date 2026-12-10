"""The active plan in the database (v3-2c), plan updates, and the `coach.active_plan` CLI.

Synthetic databases and made-up plans only; the plan file is always a temp path.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from starlette.testclient import TestClient

from coach import active_plan
from coach.api import app as api
from coach.config import Settings
from coach.db import connect, migrate
from coach.engine.replan import Replan
from coach.program import Program
from coach.services import plan_setup, plan_updates, program_store
from tests.engine.test_replan import TODAY, _acts, _plan, _run
from tests.test_program import PROGRAM

TZ = ZoneInfo("Asia/Jerusalem")


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "coach.sqlite"
    conn = connect(path)
    migrate(conn)
    conn.close()
    return path


@pytest.fixture
def hand_file(tmp_path: Path) -> Path:
    path = tmp_path / "program.json"
    path.write_text(json.dumps(PROGRAM), encoding="utf-8")
    return path


def _write(path: Path, program: Program) -> Path:
    path.write_text(json.dumps(program.model_dump(mode="json")), encoding="utf-8")
    return path


# --- program_store ---------------------------------------------------------------------------


def test_with_nothing_stored_the_file_is_the_plan(db: Path, hand_file: Path) -> None:
    plan = program_store.active(db, hand_file)
    assert plan is not None and plan.origin == "file" and plan.version is None
    assert plan.program.race.name == "Test Half"
    assert program_store.stored(db) is None
    assert program_store.history(db) == []


def test_an_old_database_without_the_table_still_reads_the_file(
    tmp_path: Path, hand_file: Path
) -> None:
    old = tmp_path / "old.sqlite"
    connect(old).close()  # exists, never migrated
    plan = program_store.active(old, hand_file)
    assert plan is not None and plan.origin == "file"


def test_a_stored_version_wins_over_the_file(db: Path, hand_file: Path) -> None:
    generated = _plan()
    version = program_store.activate(db, generated, "generated", "test")
    plan = program_store.active(db, hand_file)
    assert plan is not None and (plan.origin, plan.version) == ("database", version)
    assert plan.program == generated
    assert program_store.current(db, hand_file) == generated


def test_versions_are_kept_and_restore_goes_back(db: Path, hand_file: Path) -> None:
    first = Program.model_validate(PROGRAM)
    v1 = program_store.activate(db, first, "file", "one")
    v2 = program_store.activate(db, _plan(), "generated", "two")
    assert [r["id"] for r in program_store.history(db)] == [v2, v1]
    v3 = program_store.restore(db, v1)
    assert program_store.current(db, hand_file) == first
    assert program_store.history(db)[0] == {
        **program_store.history(db)[0],
        "id": v3,
        "source": "restore",
    }
    with pytest.raises(KeyError):
        program_store.restore(db, 999)


def test_fingerprint_follows_the_content() -> None:
    a, b = _plan(), _plan()
    assert program_store.fingerprint(a) == program_store.fingerprint(b)
    changed = a.model_copy(update={"notes": [*a.notes, "x"]})
    assert program_store.fingerprint(changed) != program_store.fingerprint(a)


def test_the_api_serves_the_stored_plan(db: Path, hand_file: Path, tmp_path: Path) -> None:
    settings = Settings(
        db_path=db, program_file=hand_file, web_dist=tmp_path / "x", timezone="Asia/Jerusalem"
    )
    client = TestClient(
        api.create_app(settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    )
    assert client.get("/api/plan").json()["race"]["name"] == "Test Half"
    program_store.activate(db, _plan(), "generated", "test")
    assert client.get("/api/plan").json()["race"]["name"] == "Demo Half"


# --- plan updates ----------------------------------------------------------------------------


@pytest.fixture
def found(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Re-planning on made-up runs (engine tests' helpers): what the check will find."""
    state: dict[str, Any] = {"share": 0.6, "calls": 0}

    def fake(target: Any, tz: Any, today: date, program: Program) -> Replan | None:
        state["calls"] += 1
        if state["share"] is None:
            return None
        return _run(program, _acts(program, last_two=state["share"]))

    monkeypatch.setattr(plan_setup, "replan_from_data", fake)
    return state


def test_refresh_stores_one_update_and_never_duplicates(
    db: Path, tmp_path: Path, found: dict[str, Any]
) -> None:
    file = _write(tmp_path / "plan.json", _plan())
    first = plan_updates.refresh(db, TZ, TODAY, file)
    assert len(first) == 1 and first[0]["rules"] == ["off_track"]
    assert first[0]["changes"] and first[0]["advice_only"] is False
    assert plan_updates.refresh(db, TZ, TODAY, file) == first


def test_a_hand_written_plan_is_never_checked(
    db: Path, hand_file: Path, found: dict[str, Any]
) -> None:
    assert plan_updates.refresh(db, TZ, TODAY, hand_file) == []
    assert found["calls"] == 0


def test_a_dismissed_update_never_returns(db: Path, tmp_path: Path, found: dict[str, Any]) -> None:
    file = _write(tmp_path / "plan.json", _plan())
    [u] = plan_updates.refresh(db, TZ, TODAY, file)
    assert plan_updates.dismiss(db, u["id"]) is True
    assert plan_updates.refresh(db, TZ, TODAY, file) == []
    assert plan_updates.dismiss(db, u["id"]) is False


def test_an_update_that_no_longer_applies_expires(
    db: Path, tmp_path: Path, found: dict[str, Any]
) -> None:
    file = _write(tmp_path / "plan.json", _plan())
    [u] = plan_updates.refresh(db, TZ, TODAY, file)
    found["share"] = None
    assert plan_updates.refresh(db, TZ, TODAY, file) == []
    with pytest.raises(plan_updates.PlanUpdateError, match="no longer open"):
        plan_updates.apply(db, file, u["id"])


def test_apply_from_the_file_keeps_the_file_version(
    db: Path, tmp_path: Path, found: dict[str, Any]
) -> None:
    plan = _plan()
    file = _write(tmp_path / "plan.json", plan)
    [u] = plan_updates.refresh(db, TZ, TODAY, file)
    version, applied = plan_updates.apply(db, file, u["id"])
    assert applied == u
    active = program_store.active(db, file)
    assert active is not None and active.version == version
    assert active.program != plan and active.program.race == plan.race
    rows = program_store.history(db)
    assert [r["source"] for r in rows] == ["replan", "file"]
    assert rows[0]["note"].startswith(f"Plan update from week {u['from_week']}")
    assert program_store.restore(db, rows[1]["id"])
    assert program_store.current(db, file) == plan  # back to where it was
    with pytest.raises(plan_updates.PlanUpdateError, match="no longer open"):
        plan_updates.apply(db, file, u["id"])


def test_apply_is_refused_when_the_plan_changed(
    db: Path, tmp_path: Path, found: dict[str, Any]
) -> None:
    plan = _plan()
    file = _write(tmp_path / "plan.json", plan)
    [u] = plan_updates.refresh(db, TZ, TODAY, file)
    other = plan.model_copy(update={"notes": [*plan.notes, "edited"]})
    program_store.activate(db, other, "generated", "edited by hand")
    with pytest.raises(plan_updates.PlanUpdateError, match="changed since"):
        plan_updates.apply(db, file, u["id"])
    assert program_store.current(db, file) == other
    with pytest.raises(plan_updates.PlanUpdateError, match="no longer open"):
        plan_updates.apply(db, file, u["id"])  # it expired


def test_advice_only_cannot_be_applied(db: Path, tmp_path: Path, found: dict[str, Any]) -> None:
    found["share"] = 0.3
    file = _write(tmp_path / "plan.json", _plan())
    [u] = plan_updates.refresh(db, TZ, TODAY, file)
    assert u["advice_only"] is True
    with pytest.raises(plan_updates.PlanUpdateError, match="advice only"):
        plan_updates.apply(db, file, u["id"])


# --- the CLI ---------------------------------------------------------------------------------


def _cli(db: Path, file: Path, *args: str) -> int:
    return active_plan.main(["--db", str(db), "--file", str(file), *args])


def test_cli_status_activate_history_restore(
    db: Path, hand_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _cli(db, hand_file, "status") == 0
    assert "from: file" in capsys.readouterr().out
    generated = _write(tmp_path / "generated.json", _plan())
    assert _cli(db, hand_file, "activate", str(generated)) == 0
    assert "version 1" in capsys.readouterr().out
    assert _cli(db, hand_file, "status") == 0
    out = capsys.readouterr().out
    assert "database version 1" in out and "generated (v3-2a): half" in out
    assert _cli(db, hand_file, "activate", str(hand_file)) == 0
    assert _cli(db, hand_file, "history") == 0
    out = capsys.readouterr().out
    assert "*   2" in out and "file" in out and "generated" in out
    assert _cli(db, hand_file, "restore", "1") == 0
    assert program_store.current(db, hand_file) == _plan()
    assert _cli(db, hand_file, "restore", "42") == 2
    assert _cli(db, hand_file, "activate", str(tmp_path / "missing.json")) == 2


def test_cli_check_apply_dismiss(
    db: Path, tmp_path: Path, found: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    file = _write(tmp_path / "plan.json", _plan())
    assert _cli(db, file, "check", "--today", TODAY.isoformat()) == 0
    out = capsys.readouterr().out
    assert out.startswith("[update 1] Proposed plan update:")
    assert "apply 1" in out and "dismiss 1" in out
    assert _cli(db, file, "apply", "1") == 0
    assert "Plan updated (version 2)" in capsys.readouterr().out
    assert _cli(db, file, "apply", "1") == 2
    assert _cli(db, file, "dismiss", "1") == 2
    found["share"] = None
    assert _cli(db, file, "check", "--today", TODAY.isoformat()) == 0
    assert "No plan updates" in capsys.readouterr().out


def test_if_storing_the_plan_fails_the_update_stays_open(
    db: Path, tmp_path: Path, found: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    file = _write(tmp_path / "plan.json", _plan())
    [u] = plan_updates.refresh(db, TZ, TODAY, file)

    def broken(*a: Any) -> int:
        raise OSError("disk full")

    real = program_store.activate
    monkeypatch.setattr(program_store, "activate", broken)
    with pytest.raises(OSError):
        plan_updates.apply(db, file, u["id"])
    monkeypatch.setattr(program_store, "activate", real)
    assert plan_updates.refresh(db, TZ, TODAY, file) == [u]  # not lost
    assert plan_updates.apply(db, file, u["id"])[0] >= 1


def test_chosen_days_change_the_fingerprint_and_none_does_not() -> None:
    """v3-3b: a week without a layout hashes as before the field existed."""
    from coach.program import Program, WeekLayout
    from coach.services.program_store import fingerprint
    from tests.test_program import PROGRAM

    plan = Program.model_validate(PROGRAM)
    weeks = [w.model_copy(update={"layout": WeekLayout(quality=1, easy=6)}) for w in plan.weeks]
    assert fingerprint(plan.model_copy(update={"weeks": weeks})) != fingerprint(plan)
    old = json.dumps(PROGRAM)  # a stored plan from before v3-3b, read back
    assert fingerprint(Program.model_validate_json(old)) == fingerprint(plan)
