"""v3-7: interval reps from an activity's FIT file. Synthetic files only, made with Garmin's
own FIT SDK encoder, so no real activity file is ever committed."""

from __future__ import annotations

import io
import sqlite3
import zipfile
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from garmin_fit_sdk import Encoder, Profile

from coach.analytics.intervals import find_reps, summary
from coach.db.repositories import IntervalRepository
from coach.domain.models import Lap
from coach.integrations.garmin import sync
from coach.integrations.garmin.fit_file import fit_from_zip, laps
from tests.integrations.garmin.fakes import FakeGarmin
from tests.integrations.garmin.test_sync import END, START, TZ, _client

T0 = datetime(2026, 12, 15, 4, 0, tzinfo=UTC)
WORKOUT = [  # (m, s, intensity): 2 km warm-up, 4 x 400 m with 90 s jog, 1.5 km cool-down
    (2000, 660, "warmup"),
    (400, 112, "active"),
    (200, 90, "rest"),
    (400, 113, "active"),
    (200, 90, "rest"),
    (400, 114, "active"),
    (200, 90, "rest"),
    (400, 118, "active"),
    (1500, 540, "cooldown"),
]


def fit_file(rows: list[tuple[int, int, str]]) -> bytes:
    enc = Encoder()
    m = Profile["mesg_num"]
    enc.on_mesg(
        m["FILE_ID"],
        {"type": "activity", "manufacturer": "development", "product": 0, "time_created": T0},
    )
    t = T0
    for i, (dist, secs, intensity) in enumerate(rows):
        enc.on_mesg(
            m["LAP"],
            {
                "message_index": i,
                "start_time": t,
                "timestamp": t + timedelta(seconds=secs),
                "total_timer_time": secs,
                "total_elapsed_time": secs,
                "total_distance": dist,
                "avg_heart_rate": 150 + i,
                "max_heart_rate": 160 + i,
                "intensity": intensity,
            },
        )
        t += timedelta(seconds=secs)
    return bytes(enc.close())


def zipped(data: bytes, name: str = "123_ACTIVITY.fit") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, data)
    return buf.getvalue()


def test_a_structured_workout_gives_its_reps() -> None:
    got = laps(fit_file(WORKOUT))
    assert got is not None and len(got) == 9 and got[1].intensity == "active"
    iv = find_reps(got)
    assert iv is not None and iv.source == "workout" and iv.structure == "4 x 400 m"
    assert [r.pace_s for r in iv.reps] == [280.0, 282.5, 285.0, 295.0]
    assert iv.rest_s == 90 and iv.fade_s == 15.0 and iv.spread_s == 15.0
    assert summary(iv.to_json()) == (
        "4 x 400 m at 4:46/km on average (4:40 to 4:55); the last rep 15 s/km slower "
        "than the first."
    )


def test_manual_laps_use_the_clearly_faster_laps() -> None:
    manual = [(d, s, "active") for d, s, _ in WORKOUT]
    iv = find_reps(laps(fit_file(manual)) or [])
    assert iv is not None and iv.source == "laps" and iv.structure == "4 x 400 m"


def test_an_easy_run_with_auto_laps_has_no_structure() -> None:
    auto = [(1000, 400 + (i % 3), "active") for i in range(8)]
    assert find_reps(laps(fit_file(auto)) or []) is None


def test_time_based_reps() -> None:
    rows = [(1800, 600, "warmup")] + [(900, 180, "active"), (300, 120, "rest")] * 4
    iv = find_reps(laps(fit_file(rows)) or [])
    assert iv is not None and iv.structure == "4 x 900 m"
    rows = [(1800, 600, "warmup"), (900, 180, "active"), (300, 120, "rest"), (800, 181, "active")]
    rows += [(300, 120, "rest"), (1000, 179, "active")]
    iv = find_reps(laps(fit_file(rows)) or [])
    assert iv is not None and iv.structure == "3 x 3:00"


def test_bad_downloads_are_refused() -> None:
    assert fit_from_zip(b"not a zip") is None
    assert fit_from_zip(zipped(b"<gpx/>", "a.gpx")) is None  # not a FIT file
    assert laps(b"\x0e\x10garbage") is None
    two = io.BytesIO()
    with zipfile.ZipFile(two, "w") as z:
        z.writestr("a.fit", b"x")
        z.writestr("b.fit", b"y")
    assert fit_from_zip(two.getvalue()) is None
    assert fit_from_zip(zipped(fit_file(WORKOUT))) == fit_file(WORKOUT)


def test_lap_values_are_validated() -> None:
    with pytest.raises(ValueError):
        Lap(time_s=-1, distance_m=10)
    with pytest.raises(ValueError):
        Lap(time_s=10, distance_m=10, avg_hr=400)


def test_sync_reads_a_few_recent_run_files_once(conn: sqlite3.Connection) -> None:
    fake = FakeGarmin(START, 10)
    served: list[str] = []

    def files(request: httpx.Request) -> httpx.Response | None:
        if not request.url.path.startswith("/download-service/files/activity/"):
            return None
        served.append(request.url.path.rsplit("/", 1)[-1])
        assert request.headers["Accept"] == "application/x-zip-compressed"
        return httpx.Response(200, content=zipped(fit_file(WORKOUT)))

    fake.override = files
    result = sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert result.intervals == sync.FILES_PER_SYNC and served == ["1009", "1008", "1007"]
    stored = IntervalRepository(conn).ok()
    assert len(stored) == 3 and next(iter(stored.values()))["structure"] == "4 x 400 m"
    sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert served[3:] == ["1006", "1005", "1004"]  # never the same file twice


def test_a_failed_file_never_fails_the_sync(conn: sqlite3.Connection) -> None:
    fake = FakeGarmin(START, 10)  # the fake answers 404 for files
    result = sync.sync_garmin(conn, _client(fake), START, END, TZ)
    assert result.activities == 10 and result.intervals == 0
    rows = conn.execute("SELECT status FROM activity_intervals").fetchall()
    assert [r[0] for r in rows] == ["error"] * 3


def test_old_runs_are_not_downloaded(conn: sqlite3.Connection) -> None:
    fake = FakeGarmin(START, 10)
    sync.sync_garmin(conn, _client(fake), START, END + timedelta(days=30), TZ)
    assert conn.execute("SELECT count(*) FROM activity_intervals").fetchone()[0] == 0
    assert date(2026, 11, 1) < END  # the runs are all older than 14 days before the end
