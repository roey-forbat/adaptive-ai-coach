"""v3-8a: one run in detail. Synthetic tracks and files only (Garmin's own SDK encoder)."""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from garmin_fit_sdk import Encoder, Profile

from coach.analytics.run_detail import analyze, climb, zone_seconds
from coach.db import connect, migrate
from coach.db.repositories import DetailRepository, IntervalRepository
from coach.domain.models import Lap, TrackPoint
from coach.integrations.garmin import sync
from coach.integrations.garmin.fit_file import FitActivity, read_fit
from coach.services.run_detail import build_run, read_drift
from coach.synthetic import generate, seed_database
from tests.integrations.garmin.fakes import FakeGarmin
from tests.integrations.garmin.test_sync import END, START, TZ, _client
from tests.test_intervals import T0, WORKOUT, fit_file, zipped

BOUNDS = [115, 134, 148, 160, 172, 190]


def track(
    minutes: int = 70, hr2: int = 140, speed2: float = 3.0, alt: float = 0.0
) -> list[TrackPoint]:
    """3 m/s at HR 140; from 40 min on (halfway after the warm-up) HR hr2 and speed2."""
    out, d = [], 0.0
    for t in range(0, minutes * 60 + 1, 5):
        late = t > 40 * 60
        height = alt * (t // 60 % 2)
        out.append(TrackPoint(t_s=t, distance_m=d, hr=hr2 if late else 140, altitude_m=height))
        d += 5 * (speed2 if late else 3.0)
    return out


def detail_file(paused: bool = True, gps: bool = True) -> bytes:
    """20 min at 3 m/s, HR 150, with a 60 s pause after 10 min and the watch's zone table."""
    enc, m = Encoder(), Profile["mesg_num"]
    enc.on_mesg(
        m["FILE_ID"],
        {"type": "activity", "manufacturer": "development", "product": 0, "time_created": T0},
    )
    enc.on_mesg(m["EVENT"], {"timestamp": T0, "event": "timer", "event_type": "start"})
    clock = 0
    for t in range(0, 1201, 5):
        if t == 605 and paused:
            for kind, wait in (("stop_all", 0), ("start", 60)):
                at = T0 + timedelta(seconds=600 + wait)
                enc.on_mesg(m["EVENT"], {"timestamp": at, "event": "timer", "event_type": kind})
            clock = 60
        rec = {
            "timestamp": T0 + timedelta(seconds=t + clock),
            "distance": t * 3.0,
            "heart_rate": 150,
            "enhanced_altitude": 20.0,
        }
        if gps:
            rec |= {"position_lat": 383_000_000, "position_long": 415_000_000}
        enc.on_mesg(m["RECORD"], rec)
    enc.on_mesg(
        m["TIME_IN_ZONE"],
        {
            "timestamp": T0 + timedelta(seconds=1260),
            "reference_mesg": "session",
            "reference_index": 0,
            "time_in_hr_zone": [0.0, 0.0, 0.0, 1200.0, 0.0, 0.0, 0.0],
            "hr_zone_high_boundary": BOUNDS,
        },
    )
    return bytes(enc.close())


def test_splits_use_timer_time_and_keep_the_last_part() -> None:
    d = analyze(track(minutes=20))
    assert d is not None
    assert d["distance_m"] == 3600 and d["time_s"] == 1200 and d["avg_hr"] == 140
    assert [s["distance_m"] for s in d["splits"]] == [1000, 1000, 1000, 600]
    assert all(s["pace_s"] == pytest.approx(333.3, abs=0.1) for s in d["splits"])
    assert d["series"][0]["pace_s"] == 333 and len(d["series"]) <= 160


def test_drift_by_hand() -> None:
    d = analyze(track(hr2=147))
    assert d is not None and d["drift"] is not None
    # Same speed, HR 140 then 147: 1 - 140/147 = 4.8%
    assert d["drift"]["pct"] == pytest.approx(4.8, abs=0.1)
    assert d["drift"]["first"]["avg_hr"] == 140 and d["drift"]["second"]["avg_hr"] == 147
    steady = analyze(track())
    assert steady is not None and steady["drift"]["pct"] == pytest.approx(0, abs=0.05)


@pytest.mark.parametrize(
    ("points", "intervals", "reason"),
    [
        (track(minutes=45), False, "at least 50 minutes"),
        (track(), True, "interval session"),
        (track(speed2=4.0), False, "pace changed"),
        (track(alt=30.0), False, "hilly"),
        ([p.model_copy(update={"hr": None}) for p in track()], False, "gaps in the heart rate"),
    ],
)
def test_no_drift_without_a_fair_comparison(
    points: list[TrackPoint], intervals: bool, reason: str
) -> None:
    d = analyze(points, intervals=intervals)
    assert d is not None and d["drift"] is None and reason in d["drift_reason"]


def test_zones_only_when_they_agree_with_the_watch() -> None:
    points = track(hr2=150)
    watch = [*zone_seconds(points, BOUNDS), 0.0]
    d = analyze(points, bounds=BOUNDS, watch_zone_s=watch)
    assert d is not None and [z["seconds"] for z in d["zones"]] == [0, 0, 2400, 1800, 0, 0]
    assert d["zones"][2]["low"] == 134 and d["zones"][2]["high"] == 147
    # A heart rate exactly on a boundary belongs to the zone above it, as on the watch.
    assert zone_seconds(track(minutes=20), [100, 120, 140, 160, 170, 180])[3] == 1200
    shifted = [0.0, *watch[:-1]]  # another meaning of the same table: never shown
    for bounds, seconds in ((BOUNDS, shifted), (BOUNDS[1:], watch), (BOUNDS, None)):
        out = analyze(points, bounds=bounds, watch_zone_s=seconds)
        assert out is not None and out["zones"] is None


def test_missing_values_stay_missing() -> None:
    bare = [p.model_copy(update={"hr": None, "altitude_m": None}) for p in track(minutes=20)]
    d = analyze(bare)
    assert d is not None
    assert d["avg_hr"] is None and d["climb_m"] is None
    assert d["splits"][0]["avg_hr"] is None and d["series"][3]["alt_m"] is None
    assert analyze([]) is None and analyze(track(minutes=5)) is None  # 900 m: too short


def test_climb_ignores_sensor_noise() -> None:
    def at(alts: list[float]) -> list[TrackPoint]:
        return [TrackPoint(t_s=i, distance_m=i, altitude_m=a) for i, a in enumerate(alts)]

    assert climb(at([10, 11, 10, 11, 10])) == 0
    assert climb(at([10, 20, 12, 18])) == 16


def test_fit_track_leaves_pauses_out_and_never_reads_gps() -> None:
    got = read_fit(detail_file())
    assert got is not None and got.track[-1].t_s == 1200 and got.track[-1].distance_m == 3600
    assert got.hr_bounds == BOUNDS
    d = analyze(got.track, bounds=got.hr_bounds, watch_zone_s=got.zone_s)
    assert d is not None and d["time_s"] == 1200 and d["zones"][3]["seconds"] == 1195 + 5
    text = json.dumps(d)
    assert "lat" not in text and "position" not in text and "38300" not in text


def test_sync_stores_the_detail_once_and_keeps_earlier_reps(conn: sqlite3.Connection) -> None:
    fake = FakeGarmin(START, 3)
    served: list[str] = []

    def files(request: httpx.Request) -> httpx.Response | None:
        if not request.url.path.startswith("/download-service/files/activity/"):
            return None
        served.append(request.url.path)
        return httpx.Response(200, content=zipped(detail_file()))

    fake.override = files
    sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert len(served) == 3 and len(DetailRepository(conn).ids()) == 3
    sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert len(served) == 3  # never the same file twice

    # A run whose reps were read before v3-8a: its file is read once more, the reps stay.
    first = min(DetailRepository(conn).ids())
    IntervalRepository(conn).save(first, "ok", {"kept": True})
    conn.execute("DELETE FROM activity_details WHERE activity_id = ?", (first,))
    conn.commit()
    fake.override = lambda _: None  # and this time the download fails
    sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert IntervalRepository(conn).ok()[first] == {"kept": True}
    row = conn.execute("SELECT status FROM activity_details WHERE activity_id = ?", (first,))
    assert row.fetchone()[0] == "error"


def test_auto_laps_inside_a_workout_do_not_hide_the_drift(conn: sqlite3.Connection) -> None:
    """A long run done as a watch workout: 'active' laps back to back, no recoveries."""
    laps = [Lap(time_s=333, distance_m=1000, intensity="active")] * 12
    laps = [Lap(time_s=333, distance_m=1000, intensity="warmup"), *laps]
    found = FitActivity(laps=laps, track=track(hr2=147))
    fake = FakeGarmin(START, 1)
    fake.override = lambda r: (
        httpx.Response(200, content=zipped(b"x")) if "/files/activity/" in r.url.path else None
    )
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sync, "read_fit", lambda _: found)
        sync.sync_garmin(conn, _client(fake), START, END, TZ)
    detail = DetailRepository(conn).get(min(DetailRepository(conn).ids()))
    assert detail is not None and detail["detail"]["drift"]["pct"] == pytest.approx(4.8, abs=0.1)


def test_a_file_without_records_is_marked(conn: sqlite3.Connection) -> None:
    fake = FakeGarmin(START, 1)
    fake.override = lambda r: (
        httpx.Response(200, content=zipped(fit_file(WORKOUT)))
        if "/files/activity/" in r.url.path
        else None
    )
    sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert conn.execute("SELECT status FROM activity_details").fetchone()[0] == "no_track"


def test_run_service_on_demo_data(tmp_path: Path) -> None:
    db = tmp_path / "demo.sqlite"
    conn = connect(db)
    migrate(conn)
    seed_database(conn, generate(60, end_date=END, seed=1, tz=ZoneInfo("Asia/Jerusalem")))
    found = {i: build_run(db, TZ, i) for i in DetailRepository(conn).ids()}
    conn.close()
    assert len(found) == 15
    with_drift = [r for r in found.values() if r and r["drift"]]
    assert with_drift and all(r["drift_read"]["text"] for r in with_drift)
    latest = max(with_drift, key=lambda r: r["date"])
    assert all(h["date"] <= latest["date"] for h in latest["drift_history"])
    assert build_run(db, TZ, 999_999) is None


def test_a_database_without_the_table_has_no_detail(tmp_path: Path) -> None:
    db = tmp_path / "old.sqlite"
    connect(db).close()
    assert build_run(db, TZ, 1) is None


def test_the_read_never_sounds_like_a_diagnosis() -> None:
    assert read_drift(-2)["tone"] == "good" and read_drift(3)["tone"] == "good"
    high = read_drift(9)
    assert high["tone"] == "note" and "compare similar runs" in high["text"]
