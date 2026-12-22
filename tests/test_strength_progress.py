"""v3-8b: strength per exercise from Garmin's summaries. Invented values in the real shape."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from coach.analytics.dashboard import strength_weekly
from coach.analytics.strength_progress import from_sets, label, one_rep_max, progress
from coach.db import connect, migrate
from coach.db.read_models import strength_exercises_frame, strength_sessions_frame
from coach.db.repositories import StrengthRepository
from coach.domain.models import Source
from coach.integrations.garmin import sync
from coach.integrations.garmin.mapping import map_exercises
from coach.services.progress import build_progress
from coach.synthetic import generate, seed_database
from tests.integrations.garmin.fakes import FakeGarmin, activity
from tests.integrations.garmin.test_sync import END, START, TZ, _client


def entry(cat: str, sub: str | None, sets: Any, reps: Any, kg: float, secs: float = 200) -> dict:
    return {
        "category": cat,
        "subCategory": sub,
        "sets": sets,
        "reps": reps,
        "volume": reps * kg * 1000 if isinstance(reps, int) else 0,
        "maxWeight": kg * 1000,
        "duration": secs * 1000,
    }


ROW = entry("ROW", "SEATED_CABLE_ROW", 3, 24, 50)
SKIPPED = entry("LUNGE", "DUMBBELL_LUNGE", 3, 0, 10, secs=4)
PLANK = entry("PLANK", "PLANK", 3, 0, 0, secs=135)
WARM = entry("WARM_UP", "HIP_CIRCLES", 2, 0, 0, secs=180)


def test_mapping_uses_kilograms_and_skips_odd_entries() -> None:
    got = map_exercises(
        {
            "summarizedExerciseSets": [
                ROW,
                entry("PULL_UP", None, 4, None, 0),
                entry("<script>", None, 3, 5, 10),
                entry("ROW", "X", 0, 5, 10),
                "junk",
            ]
        }
    )
    assert [e.category for e in got] == ["ROW", "PULL_UP"]
    assert (got[0].max_kg, got[0].volume_kg, got[0].duration_s) == (50, 1200, 200)
    assert got[1].max_kg is None and got[1].reps == 0
    assert map_exercises({}) == () and map_exercises({"summarizedExerciseSets": "x"}) == ()


@pytest.mark.parametrize(
    ("sets", "reps", "kg", "volume", "expected"),
    [
        (3, 24, 50, 1200, 50 * (1 + 8 / 30)),
        (3, 14, 55, 770, 55 * (1 + 5 / 30)),  # 14 reps in 3 sets: one set had at least 5
        (1, 1, 100, 100, 100),
        (3, 45, 30, 1350, None),  # 15 reps a set: the formula is unreliable
        (3, 24, 50, 1000, None),  # not all at the top weight
        (3, 24, None, 0, None),
        (3, 0, 50, 0, None),
    ],
)
def test_one_rep_max(
    sets: int, reps: int, kg: float | None, volume: float, expected: float | None
) -> None:
    assert one_rep_max(sets, reps, kg, volume) == (pytest.approx(expected) if expected else None)


def test_labels() -> None:
    assert label("DEADLIFT", "TRAP_BAR_DEADLIFT") == "Trap bar deadlift"
    assert label("DEADLIFT", "SINGLE_LEG_RDL_CIRCUIT") == "Single leg RDL circuit"
    assert label("PULL_UP", None) == "Pull up"


def gym(conn: sqlite3.Connection, sessions: dict[date, list[dict]]) -> None:
    fake = FakeGarmin(START, 1)
    fake.activities = [
        activity(2000 + d.toordinal(), d, "strength_training", summarizedExerciseSets=items)
        for d, items in sessions.items()
    ]
    sync.sync_garmin(conn, _client(fake), START, END, TZ)


def days(n: int) -> list[date]:
    return [date.fromordinal(START.toordinal() + i) for i in range(n)]


def test_sync_stores_exercises_and_a_later_correction_replaces_them(
    conn: sqlite3.Connection,
) -> None:
    d = START
    gym(conn, {d: [ROW, SKIPPED, PLANK, WARM]})
    session = StrengthRepository(conn).get_session(Source.GARMIN, str(2000 + d.toordinal()))
    assert session is not None and len(session.exercises) == 4

    frame = strength_exercises_frame(conn)
    out = progress(frame, d, d)
    assert [e["name"] for e in out] == ["Plank", "Seated cable row"]  # skipped, warm-up: out
    assert out[0]["weighted"] is False and out[0]["points"][0]["reps"] is None
    weekly = strength_weekly(
        strength_sessions_frame(conn), pd.DataFrame({"is_warmup": pd.Series(dtype=bool),
        "date": pd.Series(dtype="datetime64[ns]")}), d, d, frame,
    )  # fmt: skip
    assert weekly["working_sets"].tolist() == [6]

    gym(conn, {d: [entry("ROW", "SEATED_CABLE_ROW", 3, 24, 57.5)]})
    points = progress(strength_exercises_frame(conn), d, d)[0]["points"]
    assert [p["weight_kg"] for p in points] == [57.5]


def test_an_unchanged_weight_is_pointed_out(conn: sqlite3.Connection) -> None:
    gym(conn, {d: [ROW] for d in days(4)})
    assert progress(strength_exercises_frame(conn), START, END)[0]["same_weight_sessions"] == 4
    heavier = entry("ROW", "SEATED_CABLE_ROW", 3, 24, 52)
    gym(conn, {d: [heavier if i == 3 else ROW] for i, d in enumerate(days(4))})
    out = progress(strength_exercises_frame(conn), START, END)[0]
    assert out["same_weight_sessions"] is None and len(out["points"]) == 4


def test_logged_sets_give_the_same_shape() -> None:
    sets = pd.DataFrame(
        {
            "session_id": [1, 1, 1],
            "date": pd.to_datetime(["2026-12-01"] * 3),
            "exercise": ["Bench Press"] * 3,
            "reps": [10, 6, 6],
            "load_kg": [20.0, 60.0, 60.0],
            "is_warmup": [True, False, False],
        }
    )
    point = progress(from_sets(sets), date(2026, 12, 1), date(2026, 12, 1))[0]["points"][0]
    assert (point["sets"], point["reps"], point["volume_kg"], point["one_rm_kg"]) == (
        2,
        12,
        720,
        72,
    )


def test_progress_payload_on_demo_data(tmp_path: Path) -> None:
    db = tmp_path / "demo.sqlite"
    conn = connect(db)
    migrate(conn)
    seed_database(conn, generate(60, end_date=END, seed=1, tz=TZ))
    conn.close()
    out = build_progress(db, TZ, None, END, weeks=8)
    names = {e["name"] for e in out["exercises"]}
    assert {"Back squat", "Pull-up"} <= names
