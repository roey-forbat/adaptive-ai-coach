"""v3-8a: one run in detail, from the records of its FIT file (pure).

- **Splits:** each km by timer time (pauses left out), with average heart rate and the height
  difference from its start to its end.
- **Zones:** time in the watch's own heart-rate zones. Shown only when our count agrees with
  the watch's own totals, so a misread zone table is never displayed.
- **Drift:** how much the speed per heartbeat fell from the first to the second half of a long,
  even run, after a warm-up (often called aerobic decoupling). Only for runs where the
  comparison is fair; otherwise a reason, never a number.
- **Series:** at most SERIES_POINTS buckets for the charts.

Descriptive only: never a diagnosis, a limit or an injury signal.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from itertools import pairwise
from statistics import mean, pstdev
from typing import Any

from coach.domain.models import TrackPoint

SERIES_POINTS = 160
MIN_RUN_M = 1000.0
MIN_LAST_SPLIT_M = 200.0
MAX_GAP_S = 30.0  # a longer silence between records is not counted as heart-rate data
STANDING_S_PER_KM = 900.0  # slower than 15:00/km is standing or walking: no pace shown
CLIMB_STEP_M = 3.0  # smaller ups and downs are sensor noise

WARMUP_S = 600.0
MIN_STEADY_S = 2400.0
MIN_HR_SHARE = 0.9
MAX_PACE_CV = 0.08
MAX_CLIMB_M_PER_KM = 15.0

ZONE_BOUNDS = 6  # the tops of "below zone 1" and of zones 1 to 5
ZONE_TOLERANCE = 0.05  # our count against the watch's, as a share of the whole run


def _interp(xs: list[float], ys: list[float], x: float) -> float:
    i = bisect_left(xs, x)
    if i <= 0:
        return ys[0]
    if i >= len(xs):
        return ys[-1]
    x0, x1 = xs[i - 1], xs[i]
    return ys[i] if x1 == x0 else ys[i - 1] + (ys[i] - ys[i - 1]) * (x - x0) / (x1 - x0)


def _hr(points: list[TrackPoint], t0: float, t1: float) -> tuple[float | None, float]:
    """The time-weighted average heart rate in (t0, t1], and the seconds that have one."""
    total = beats = 0.0
    for a, b in pairwise(points):
        if b.t_s <= t0 or a.t_s >= t1 or b.hr is None or b.t_s - a.t_s > MAX_GAP_S:
            continue
        dt = min(b.t_s, t1) - max(a.t_s, t0)
        total += dt
        beats += b.hr * dt
    return (beats / total if total > 0 else None), total


def climb(points: list[TrackPoint]) -> float | None:
    """Metres climbed, ignoring wobbles under CLIMB_STEP_M."""
    alts = [p.altitude_m for p in points if p.altitude_m is not None]
    if len(alts) < 2:
        return None
    low, gain = alts[0], 0.0
    for a in alts:
        if a >= low + CLIMB_STEP_M:
            gain += a - low
            low = a
        elif a < low:
            low = a
    return gain


def zone_seconds(points: list[TrackPoint], bounds: list[int]) -> list[float]:
    """Seconds below zone 1, then in zones 1 to 5 (anything above the top counts as zone 5).

    A heart rate equal to a boundary belongs to the zone above it: on a real file (2026-12-22)
    counting it below put about 4 minutes of an 81-minute run in the wrong zone."""
    out = [0.0] * ZONE_BOUNDS
    for a, b in pairwise(points):
        if b.hr is not None and b.t_s - a.t_s <= MAX_GAP_S:
            out[min(bisect_right(bounds, b.hr), ZONE_BOUNDS - 1)] += b.t_s - a.t_s
    return out


def _zones(
    points: list[TrackPoint], bounds: list[int] | None, watch_s: list[float] | None
) -> list[dict[str, Any]] | None:
    if bounds is None or watch_s is None or len(bounds) != ZONE_BOUNDS:
        return None
    if len(watch_s) < ZONE_BOUNDS or any(b <= a for a, b in pairwise(bounds)):
        return None
    ours = zone_seconds(points, bounds)
    watch = [*watch_s[: ZONE_BOUNDS - 1], sum(watch_s[ZONE_BOUNDS - 1 :])]
    total = sum(ours)
    if total <= 0 or any(
        abs(a - b) > ZONE_TOLERANCE * total for a, b in zip(ours, watch, strict=True)
    ):
        return None
    rows = [{"zone": 0, "low": None, "high": bounds[0] - 1, "seconds": round(ours[0])}]
    rows += [
        {
            "zone": z,
            "low": bounds[z - 1],
            "high": bounds[z] - 1 if z < ZONE_BOUNDS - 1 else None,
            "seconds": round(ours[z]),
        }
        for z in range(1, ZONE_BOUNDS)
    ]
    return rows


def _splits(points: list[TrackPoint], ts: list[float], ds: list[float]) -> list[dict[str, Any]]:
    alt = [(p.distance_m, p.altitude_m) for p in points if p.altitude_m is not None]
    alt_d, alt_m = [a[0] for a in alt], [float(a[1]) for a in alt]
    out: list[dict[str, Any]] = []
    start = ds[0]
    while ds[-1] - start >= MIN_LAST_SPLIT_M:
        end = min(start + 1000.0, ds[-1])
        t0, t1 = _interp(ds, ts, start), _interp(ds, ts, end)
        hr, _ = _hr(points, t0, t1)
        out.append(
            {
                "n": len(out) + 1,
                "distance_m": round(end - start),
                "time_s": round(t1 - t0, 1),
                "pace_s": round((t1 - t0) / ((end - start) / 1000), 1),
                "avg_hr": round(hr) if hr is not None else None,
                "climb_m": round(_interp(alt_d, alt_m, end) - _interp(alt_d, alt_m, start))
                if len(alt) > 1
                else None,
            }
        )
        start = end
    return out


def _drift(
    points: list[TrackPoint], ts: list[float], ds: list[float], intervals: bool
) -> tuple[dict[str, Any] | None, str | None]:
    if intervals:
        return None, "An interval session: heart-rate drift only means something on an even run."
    t0, t1 = ts[0] + WARMUP_S, ts[-1]
    if t1 - t0 < MIN_STEADY_S:
        need = round((WARMUP_S + MIN_STEADY_S) / 60)
        return None, f"Heart-rate drift needs a run of at least {need} minutes."
    if _hr(points, t0, t1)[1] < MIN_HR_SHARE * (t1 - t0):
        return None, "Too many gaps in the heart rate to compare the two halves."
    d0 = _interp(ts, ds, t0)
    gain = climb([p for p in points if p.t_s >= t0])
    if gain is not None and gain / ((ds[-1] - d0) / 1000 or 1) > MAX_CLIMB_M_PER_KM:
        return None, "Too hilly to compare the two halves fairly."
    step = (t1 - t0) / max(4, round((t1 - t0) / 300))  # about five minutes each
    marks = [t0 + i * step for i in range(round((t1 - t0) / step) + 1)]
    speeds = [(_interp(ts, ds, b) - _interp(ts, ds, a)) / (b - a) for a, b in pairwise(marks)]
    if mean(speeds) <= 0 or pstdev(speeds) / mean(speeds) > MAX_PACE_CV:
        return None, "The pace changed too much to compare the two halves."

    halves: list[dict[str, Any]] = []
    per_beat: list[float] = []
    mid = (t0 + t1) / 2
    for a, b in ((t0, mid), (mid, t1)):
        speed = (_interp(ts, ds, b) - _interp(ts, ds, a)) / (b - a)
        hr, _ = _hr(points, a, b)
        if hr is None or speed <= 0:
            return None, "Too many gaps in the heart rate to compare the two halves."
        per_beat.append(speed / hr)
        halves.append({"pace_s": round(1000 / speed, 1), "avg_hr": round(hr)})
    pct = 100 * (per_beat[0] - per_beat[1]) / per_beat[0]
    return {"pct": round(pct, 1), "first": halves[0], "second": halves[1]}, None


def _series(points: list[TrackPoint], ts: list[float], ds: list[float]) -> list[dict[str, Any]]:
    n = min(SERIES_POINTS, len(points) - 1)
    width = (ts[-1] - ts[0]) / n
    alts = [(p.t_s, p.altitude_m) for p in points if p.altitude_m is not None]
    alt_t, alt_m = [a[0] for a in alts], [float(a[1]) for a in alts]
    out: list[dict[str, Any]] = []
    for i in range(n):
        a, b = ts[0] + i * width, ts[0] + (i + 1) * width
        da, db = _interp(ts, ds, a), _interp(ts, ds, b)
        pace = (b - a) / ((db - da) / 1000) if db > da else None
        hr, _ = _hr(points, a, b)
        out.append(
            {
                "km": round(((da + db) / 2 - ds[0]) / 1000, 3),
                "pace_s": round(pace) if pace is not None and pace <= STANDING_S_PER_KM else None,
                "hr": round(hr) if hr is not None else None,
                "alt_m": round(_interp(alt_t, alt_m, (a + b) / 2), 1) if len(alts) > 1 else None,
            }
        )
    return out


def analyze(
    track: list[TrackPoint],
    *,
    bounds: list[int] | None = None,
    watch_zone_s: list[float] | None = None,
    intervals: bool = False,
) -> dict[str, Any] | None:
    """The run in detail as plain JSON data, or None when the records don't describe a run."""
    points: list[TrackPoint] = []
    for p in track:  # time and distance only go forward
        if not points or (p.t_s > points[-1].t_s and p.distance_m >= points[-1].distance_m):
            points.append(p)
    if len(points) < 2 or points[-1].distance_m - points[0].distance_m < MIN_RUN_M:
        return None
    ts, ds = [p.t_s for p in points], [p.distance_m for p in points]
    hr, _ = _hr(points, ts[0], ts[-1])
    gain = climb(points)
    drift, reason = _drift(points, ts, ds, intervals)
    return {
        "distance_m": round(ds[-1] - ds[0]),
        "time_s": round(ts[-1] - ts[0]),
        "avg_hr": round(hr) if hr is not None else None,
        "climb_m": round(gain) if gain is not None else None,
        "splits": _splits(points, ts, ds),
        "zones": _zones(points, bounds, watch_zone_s),
        "drift": drift,
        "drift_reason": reason,
        "series": _series(points, ts, ds),
    }
