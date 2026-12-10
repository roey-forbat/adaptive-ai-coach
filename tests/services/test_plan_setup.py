"""Plan setup: data -> starting point -> plan, and the `coach.plan_generate` CLI.

Synthetic database and made-up races only. Every CLI call passes --program (a temp path),
so the tests never read the athlete's real program file.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from coach import plan_generate, replan
from coach.analytics import fitness as fit
from coach.db import connect, migrate
from coach.engine.plan_generator import PlanError, PlanRequest, generate
from coach.program import load_program
from coach.services import plan_setup
from coach.synthetic import generate as synth
from coach.synthetic import seed_database
from tests.test_program import PROGRAM

TZ = ZoneInfo("Asia/Jerusalem")
TODAY = date(2026, 12, 10)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "demo.sqlite"
    conn = connect(path)
    migrate(conn)
    seed_database(conn, synth(70, end_date=TODAY, seed=3, tz=TZ))
    conn.close()
    return path


def _args(db: Path | str, tmp_path: Path, *extra: str) -> list[str]:
    return [
        "--race-name",
        "Demo City Marathon",
        "--race-date",
        "2027-05-14",
        "--distance",
        "marathon",
        "--start",
        TODAY.isoformat(),
        "--db",
        str(db),
        "--program",
        str(tmp_path / "no-program.json"),
        *extra,
    ]


# --- the service ---------------------------------------------------------------------------


def test_read_baseline_from_demo_data(db: Path) -> None:
    found = plan_setup.read_baseline(db, TZ, TODAY)
    assert found.running.status == "ok" and (found.running.weekly_km or 0) > 0
    assert found.fitness.vdot is not None
    base = plan_setup.make_baseline(found)
    assert base.weekly_km == found.running.weekly_km
    assert base.vdot_source in ("estimate", "lower_bound")


def test_what_the_athlete_enters_wins(db: Path) -> None:
    found = plan_setup.read_baseline(db, TZ, TODAY)
    result = plan_setup.parse_result("10k=50:00")
    base = plan_setup.make_baseline(found, weekly_km=30, long_km=14, result=result)
    assert (base.weekly_km, base.long_km, base.vdot_source) == (30, 14, "entered")
    assert base.vdot == round(fit.vdot(10000, 3000), 1)


def test_no_data_and_nothing_entered_asks_instead_of_guessing() -> None:
    with pytest.raises(PlanError) as err:
        plan_setup.make_baseline(plan_setup.empty_baseline(TODAY))
    text = " ".join(err.value.reasons)
    assert "weekly km" in text and "recent race or test result" in text


@pytest.mark.parametrize(
    ("text", "metres", "seconds"),
    [("5k=27:30", 5000, 1650), ("half=1:58:00", fit.HALF_M, 7080), (" 7.5 = 40:00 ", 7500, 2400)],
)
def test_parse_result(text: str, metres: float, seconds: float) -> None:
    assert plan_setup.parse_result(text) == (metres, seconds)


@pytest.mark.parametrize("text", ["5k", "5k=fast", "2=8:00", "5k=9:00", "marathon=1:00:00"])
def test_parse_result_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError):
        plan_setup.parse_result(text)


def test_summary_shows_goal_check_and_weeks(db: Path) -> None:
    base = plan_setup.make_baseline(plan_setup.read_baseline(db, TZ, TODAY))
    req = PlanRequest(
        race_name="Demo Half", race_date=date(2027, 3, 12), distance="half", start=TODAY
    )
    text = plan_setup.summary(generate(req, base), base)
    assert text.startswith("Half marathon plan: Demo Half")
    assert "Goal check (no goal)" in text and "Race week:" in text
    assert "Calibration: 5 km test" in text


# --- the CLI -------------------------------------------------------------------------------


def test_cli_previews_without_writing(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert plan_generate.main(_args(db, tmp_path, "--goal", "3:55:00")) == 0
    out = capsys.readouterr().out
    assert "Marathon plan: Demo City Marathon" in out and "Goal check" in out
    assert not list(tmp_path.glob("*.json"))


def test_cli_writes_a_new_program_file(db: Path, tmp_path: Path) -> None:
    out = tmp_path / "plans" / "next.json"
    assert plan_generate.main(_args(db, tmp_path, "--out", str(out))) == 0
    program = load_program(out)
    assert program is not None and program.race.name == "Demo City Marathon"
    assert json.loads(out.read_text(encoding="utf-8"))["race"]["distance_km"] == 42.2


def test_cli_never_replaces_a_file(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "program.json"
    out.write_text("{}", encoding="utf-8")
    assert plan_generate.main(_args(db, tmp_path, "--out", str(out))) == 2
    assert out.read_text(encoding="utf-8") == "{}"
    assert "already exists" in capsys.readouterr().err


def test_cli_explains_bad_input(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert plan_generate.main(_args(db, tmp_path, "--goal", "soon")) == 2
    assert "goal" in capsys.readouterr().err
    assert plan_generate.main(_args(db, tmp_path, "--recent-result", "5k")) == 2


def test_cli_without_a_database_needs_every_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "none.sqlite"
    assert plan_generate.main(_args(missing, tmp_path)) == 2
    err = capsys.readouterr().err
    assert "No running data yet" in err and "--recent-result" in err
    entered = ("--weekly-km", "32", "--long-km", "16", "--recent-result", "10k=52:00")
    assert plan_generate.main(_args(missing, tmp_path, *entered)) == 0
    assert "VDOT" in capsys.readouterr().out
    assert not missing.exists()  # reading never creates a database


def test_cli_refuses_an_impossible_plan(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _args(db, tmp_path)
    args[args.index("2027-05-14")] = "2027-01-10"
    assert plan_generate.main(args) == 2
    assert "needs at least 12" in capsys.readouterr().err


# --- re-planning (v3-2b) -------------------------------------------------------------------


def _generated(db: Path, tmp_path: Path) -> Path:
    out = tmp_path / "generated.json"
    args = _args(db, tmp_path, "--out", str(out))
    args[args.index(TODAY.isoformat())] = "2026-11-01"
    assert plan_generate.main(args) == 0
    return out


def test_replan_cli_checks_a_generated_plan(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    program = _generated(db, tmp_path)
    capsys.readouterr()
    args = ["--program", str(program), "--db", str(db), "--today", TODAY.isoformat()]
    assert replan.main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("Proposed plan update:") or out.startswith("No changes")


def test_replan_cli_refuses_a_hand_written_plan(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hand = tmp_path / "hand.json"
    hand.write_text(json.dumps(PROGRAM), encoding="utf-8")
    assert replan.main(["--program", str(hand), "--db", str(db)]) == 2
    assert "written by hand" in capsys.readouterr().err


def test_replan_cli_never_replaces_a_file(db: Path, tmp_path: Path) -> None:
    program = _generated(db, tmp_path)
    before = program.read_text(encoding="utf-8")
    assert replan.main(["--program", str(program), "--db", str(db), "--out", str(program)]) == 2
    assert program.read_text(encoding="utf-8") == before


def test_replan_summary_lists_reasons_and_week_changes() -> None:
    from tests.engine.test_replan import _acts, _plan, _run

    plan = _plan()
    result = _run(plan, _acts(plan, last_two=0.6))
    text = plan_setup.replan_summary(plan_setup.replan_view(result))
    assert text.startswith("Proposed plan update:")
    assert "Weeks from week 10" in text and "(was:" in text and "Goal check" in text


def test_replan_view_labels_the_chosen_days() -> None:
    """v3-3b: a plan update on chosen days says "Quality · Tue", not "Mon"."""
    from tests.engine.test_replan import TEST_DAY, _acts, _plan, _run, _with_days

    plan = _with_days(_plan(), 11)
    result = _run(plan, _acts(plan, extra=[(TEST_DAY, 5.0, 23.5, "5k test")]))
    assert result is not None and result.program is not None
    view = plan_setup.replan_view(result)
    chosen = [c for c in view["changes"] if c["week"] >= 11 and c["phase"] != "Race week"]
    labels = {s["label"] for c in chosen for s in c["sessions"]}
    assert labels, view["changes"]
    assert labels <= {
        "Quality · Tue",
        "Easy · Sun",
        "Easy · Tue",
        "Test · Sun",
        "Test · Tue",
        "Long",
    }
