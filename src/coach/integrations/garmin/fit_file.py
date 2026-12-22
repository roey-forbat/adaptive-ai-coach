"""The laps (v3-7) and the track (v3-8a) of an activity, from its original file (Garmin's FIT
SDK decodes it).

The download is untrusted: the ZIP and the FIT inside are size-capped, only lap numbers and
each record's time, distance, heart rate and altitude are read (no GPS, no names), and every
value is validated at the boundary.
"""

from __future__ import annotations

import io
import logging
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from garmin_fit_sdk import Decoder, Stream
from pydantic import ValidationError

from coach.domain.models import LAP_INTENSITIES, Lap, TrackPoint

log = logging.getLogger(__name__)

MAX_ZIP_BYTES = 25 * 1024 * 1024
MAX_FIT_BYTES = 40 * 1024 * 1024
MAX_LAPS = 400
MAX_RECORDS = 90_000  # a day of one-second records


@dataclass(frozen=True)
class FitActivity:
    laps: list[Lap]
    track: list[TrackPoint]
    hr_bounds: list[int] | None = None  # the watch's zone tops: below zone 1, zones 1-5
    zone_s: list[float] | None = None  # the watch's own seconds per zone, same order


def fit_from_zip(data: bytes) -> bytes | None:
    """The FIT file inside the download, or None (another format, or too big)."""
    if len(data) > MAX_ZIP_BYTES:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [i for i in z.infolist() if i.filename.lower().endswith(".fit")]
            if len(members) != 1 or members[0].file_size > MAX_FIT_BYTES:
                return None
            with z.open(members[0]) as f:
                raw = f.read(MAX_FIT_BYTES + 1)
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    return raw if len(raw) <= MAX_FIT_BYTES else None


def _int(v: object) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def read_fit(fit: bytes) -> FitActivity | None:
    """The laps and the track of a FIT activity file, or None when it isn't a valid one."""
    decoder = Decoder(Stream.from_byte_array(bytearray(fit)))
    if not decoder.is_fit() or not decoder.check_integrity():
        return None
    decoder = Decoder(Stream.from_byte_array(bytearray(fit)))
    messages, errors = decoder.read(merge_heart_rates=False)
    if errors:
        log.warning("FIT file had %d decode errors", len(errors))
        return None
    pauses = _pauses(_dicts(messages, "event_mesgs"))
    bounds, zone_s = _zone_table(_dicts(messages, "time_in_zone_mesgs"))
    return FitActivity(
        laps=_laps(_dicts(messages, "lap_mesgs")),
        track=_track(_dicts(messages, "record_mesgs"), pauses),
        hr_bounds=bounds,
        zone_s=zone_s,
    )


def laps(fit: bytes) -> list[Lap] | None:
    """The laps in a FIT activity file, or None when it isn't a valid FIT file."""
    activity = read_fit(fit)
    return activity.laps if activity is not None else None


def _dicts(messages: Mapping[str, Any], key: str) -> list[dict[Any, Any]]:
    return [m for m in (messages.get(key) or []) if isinstance(m, dict)]


def _laps(messages: list[dict[Any, Any]]) -> list[Lap]:
    out: list[Lap] = []
    for m in messages[:MAX_LAPS]:
        intensity = m.get("intensity")
        try:
            out.append(
                Lap(
                    time_s=float(m.get("total_timer_time") or 0),
                    distance_m=float(m.get("total_distance") or 0),
                    avg_hr=_int(m.get("avg_heart_rate")),
                    max_hr=_int(m.get("max_heart_rate")),
                    intensity=intensity if intensity in LAP_INTENSITIES else None,
                )
            )
        except (ValidationError, TypeError, ValueError):
            continue  # one odd lap is skipped, not guessed
    return out


def _pauses(events: list[dict[Any, Any]]) -> list[tuple[datetime, datetime]]:
    """When the timer was stopped and started again (by hand or by auto-pause)."""
    out: list[tuple[datetime, datetime]] = []
    stopped: datetime | None = None
    for e in events:
        at, kind = e.get("timestamp"), str(e.get("event_type"))
        if e.get("event") != "timer" or not isinstance(at, datetime):
            continue
        if kind.startswith("stop"):
            stopped = stopped or at
        elif kind == "start" and stopped is not None:
            if at > stopped:
                out.append((stopped, at))
            stopped = None
    return out


def _track(
    records: list[dict[Any, Any]], pauses: list[tuple[datetime, datetime]]
) -> list[TrackPoint]:
    out: list[TrackPoint] = []
    start: datetime | None = None
    done = 0  # pauses that ended before this record
    paused = 0.0
    for m in records[:MAX_RECORDS]:
        at, distance = m.get("timestamp"), m.get("distance")
        if not isinstance(at, datetime) or not isinstance(distance, (int, float)):
            continue
        start = start or at
        while done < len(pauses) and pauses[done][1] <= at:
            a, b = pauses[done]
            paused += max(0.0, (b - max(a, start)).total_seconds())
            done += 1
        if done < len(pauses) and pauses[done][0] < at:
            continue  # recorded while the timer was stopped
        altitude = m.get("enhanced_altitude", m.get("altitude"))
        try:
            out.append(
                TrackPoint(
                    t_s=(at - start).total_seconds() - paused,
                    distance_m=float(distance),
                    hr=_int(m.get("heart_rate")),
                    altitude_m=float(altitude) if isinstance(altitude, (int, float)) else None,
                )
            )
        except (ValidationError, TypeError, ValueError):
            continue  # one odd record is skipped, not guessed
    return out


def _zone_table(messages: list[dict[Any, Any]]) -> tuple[list[int] | None, list[float] | None]:
    """The whole session's heart-rate zones, as the watch stored them."""
    for m in messages:
        bounds, seconds = m.get("hr_zone_high_boundary"), m.get("time_in_hr_zone")
        if m.get("reference_mesg") not in ("session", 18):
            continue
        if not isinstance(bounds, list) or not isinstance(seconds, list):
            continue
        if all(isinstance(v, int) for v in bounds) and all(
            isinstance(v, (int, float)) for v in seconds
        ):
            return [int(v) for v in bounds], [float(v) for v in seconds]
    return None, None
