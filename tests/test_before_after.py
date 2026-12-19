"""v3-7: before/after a change. Descriptive; missing data stays missing."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from coach.analytics.before_after import compare
from coach.db import connect, migrate
from coach.services import injury as injury_service
from coach.services.changes import recent

TZ = ZoneInfo("Asia/Jerusalem")
DAY = date(2026, 12, 10)


def _frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    days = [DAY + timedelta(days=i) for i in range(-7, 7)]
    acts = pd.DataFrame(
        [
            {"date": pd.Timestamp(d), "family": "run", "distance_m": 8000 if d < DAY else 4000}
            for d in days[::2]
        ]
    )
    well = pd.DataFrame(
        [
            {"date": pd.Timestamp(d), "hrv_rmssd_ms": 40 if d < DAY else 50, "resting_hr": 55}
            for d in days
        ]
    )
    fb = pd.DataFrame(
        [
            {
                "date": pd.Timestamp(d),
                "soreness": 6 if d < DAY else 3,
                "fatigue": None,
                "pain_flag": d < DAY,
            }
            for d in days
        ]
    )
    return acts, well, fb


def test_a_complete_week_on_each_side() -> None:
    r = compare(DAY, DAY + timedelta(days=7), *_frames())
    assert r.status == "complete" and r.days_after == 7
    m = {x.key: x for x in r.metrics}
    assert (m["run_km"].before, m["run_km"].after) == (32.0, 12.0)  # 4 runs x 8, 3 x 4
    assert (m["hrv"].before, m["hrv"].after) == (40.0, 50.0)
    assert (m["soreness"].before, m["soreness"].after) == (6.0, 3.0)
    assert (m["pain_days"].before, m["pain_days"].after) == (7.0, 0.0)
    assert m["fatigue"].before is None and m["fatigue"].after is None  # never answered


def test_too_early_and_partial() -> None:
    assert compare(DAY, DAY + timedelta(days=2), *_frames()).status == "too_early"
    assert compare(DAY, DAY + timedelta(days=2), *_frames()).metrics == []
    r = compare(DAY, DAY + timedelta(days=4), *_frames())
    assert r.status == "partial" and r.days_after == 4
    assert {x.key: x for x in r.metrics}["run_km"].after == 14.0  # 2 runs x 4 km, per 7 days


def test_without_wellness_data_the_numbers_are_missing() -> None:
    acts, _, _ = _frames()
    empty = pd.DataFrame(columns=["date"])
    r = compare(DAY, DAY + timedelta(days=7), acts, empty, empty)
    m = {x.key: x for x in r.metrics}
    assert m["hrv"].before is None and m["pain_days"].after is None


def test_recent_lists_approved_changes(tmp_path: Path) -> None:
    db = tmp_path / "c.sqlite"
    conn = connect(db)
    migrate(conn)
    conn.close()
    today = date(2026, 12, 19)
    assert recent(db, TZ, today) == []
    injury_service.save(db, date(2026, 12, 14), date(2026, 12, 27), "shin", today)
    assert recent(db, TZ, today) == [(date(2026, 12, 14), "injury", "shin")]
