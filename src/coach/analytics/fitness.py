"""Running fitness from your own runs: a VDOT estimate, race predictions and pace zones.

Pure (no I/O). Uses Daniels & Gilbert's published equations (Daniels' Running Formula):

    %VO2max(t) = 0.8 + 0.1894393 e^(-0.012778 t) + 0.2989558 e^(-0.1932605 t)   t in minutes
    VO2(v)     = -4.60 + 0.182258 v + 0.000104 v^2                             v in m/min
    VDOT       = VO2(v) / %VO2max(t)

Honesty rules (docs/coaching-methodology.md -> "Fitness estimate"):
- Only whole-run averages are available (no splits), so the estimate is the best VDOT among
  recent runs of at least 3 km and 12 minutes. From a run named as a test or race it is an
  *estimate*; from ordinary training it is a *lower bound* (you weren't racing).
- Implausible values (GPS glitches) are dropped. Too little data -> no number, and it says so.
- Predictions are equivalent performances on a good day, not promises: heat, hills, pacing
  and the long-run base all change the real result.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import pandas as pd

WINDOW_DAYS = 42
MIN_RUN_M = 3000.0
MIN_RUN_S = 12 * 60
PLAUSIBLE = (20.0, 85.0)  # VDOT outside this is a data error, not a runner
HALF_M = 21097.5
TEN_K_M = 10000.0
MARATHON_M = 42195.0
# Effort words in an activity's own name (untrusted text, used only for matching).
TEST_WORDS = re.compile(
    r"\b(test|race|time ?trial|tt|parkrun|10k race|half marathon)\b|מבחן|מרוץ|תחרות|טסט", re.I
)

# Daniels' training intensities as fractions of VDOT (lower, upper).
ZONES: tuple[tuple[str, float, float], ...] = (
    ("Easy", 0.59, 0.74),
    ("Marathon", 0.75, 0.84),
    ("Threshold", 0.83, 0.88),
    ("Interval", 0.95, 1.00),
)

Status = Literal["estimate", "lower_bound", "insufficient"]


def pct_vo2max(minutes: float) -> float:
    return (
        0.8 + 0.1894393 * math.exp(-0.012778 * minutes) + 0.2989558 * math.exp(-0.1932605 * minutes)
    )


def vo2_cost(v_m_per_min: float) -> float:
    return -4.60 + 0.182258 * v_m_per_min + 0.000104 * v_m_per_min**2


def vdot(distance_m: float, seconds: float) -> float:
    minutes = seconds / 60
    return vo2_cost(distance_m / minutes) / pct_vo2max(minutes)


def race_seconds(vdot_value: float, distance_m: float) -> float:
    """The time over `distance_m` that matches `vdot_value` (bisection; VDOT falls with time)."""
    lo, hi = distance_m / 1000 * 120, distance_m / 1000 * 1200  # 2:00 to 20:00 per km
    for _ in range(80):
        mid = (lo + hi) / 2
        if vdot(distance_m, mid) > vdot_value:
            lo = mid  # too fast for this fitness: take longer
        else:
            hi = mid
    return (lo + hi) / 2


def velocity_for_vo2(vo2: float) -> float:
    """m/min at which running costs `vo2` (the positive root of the cost equation)."""
    a, b, c = 0.000104, 0.182258, -4.60 - vo2
    return (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)


def pace_s_per_km(v_m_per_min: float) -> float:
    return 60_000 / v_m_per_min


def zones(vdot_value: float) -> list[tuple[str, float, float]]:
    """(name, fastest pace, slowest pace) in s/km."""
    return [
        (
            name,
            pace_s_per_km(velocity_for_vo2(hi * vdot_value)),
            pace_s_per_km(velocity_for_vo2(lo * vdot_value)),
        )
        for name, lo, hi in ZONES
    ]


@dataclass(frozen=True)
class BestRun:
    day: date
    distance_m: float
    seconds: float
    test_like: bool


@dataclass(frozen=True)
class FitnessEstimate:
    status: Status
    vdot: float | None = None
    best: BestRun | None = None
    runs_used: int = 0
    reasons: list[str] = field(default_factory=list)


def estimate(
    activities: pd.DataFrame, as_of: date, window_days: int = WINDOW_DAYS
) -> FitnessEstimate:
    """The best plausible VDOT among runs in the `window_days` before `as_of` (inclusive)."""
    start = pd.Timestamp(as_of - timedelta(days=window_days - 1))
    runs = activities[
        (activities["family"] == "run")
        & (activities["date"] >= start)
        & (activities["date"] <= pd.Timestamp(as_of))
    ]
    best: tuple[float, BestRun] | None = None
    used = 0
    for r in runs.itertuples():
        dist, secs = r.distance_m, r.duration_s
        if pd.isna(dist) or pd.isna(secs) or dist < MIN_RUN_M or secs < MIN_RUN_S:
            continue
        value = vdot(float(dist), float(secs))
        if not PLAUSIBLE[0] <= value <= PLAUSIBLE[1]:
            continue
        used += 1
        name = r.name if isinstance(r.name, str) else ""
        run = BestRun(
            pd.Timestamp(r.date).date(), float(dist), float(secs), bool(TEST_WORDS.search(name))
        )
        # Every run is at most what you could race, so the highest value is the best evidence.
        if best is None or value > best[0]:
            best = (value, run)
    if best is None:
        return FitnessEstimate(
            "insufficient",
            reasons=[
                f"No runs of at least {MIN_RUN_M / 1000:g} km and {MIN_RUN_S // 60} min in the "
                f"last {window_days // 7} weeks, so there is no fitness estimate yet."
            ],
        )
    value, run = best
    if run.test_like:
        return FitnessEstimate("estimate", round(value, 1), run, used)
    return FitnessEstimate(
        "lower_bound",
        round(value, 1),
        run,
        used,
        [
            "From your fastest recent training run, so it's a lower bound: you weren't racing. "
            "A test or race run (name it so in Garmin) makes it more accurate."
        ],
    )


def weekly_trend(
    activities: pd.DataFrame, end: date, weeks: int
) -> list[tuple[date, float | None]]:
    """The estimate as it stood at the end of each of the last `weeks` weeks."""
    out: list[tuple[date, float | None]] = []
    for k in range(weeks - 1, -1, -1):
        day = end - timedelta(days=7 * k)
        out.append((day, estimate(activities, day).vdot))
    return out


def parse_time(text: str | None) -> float | None:
    """'1:50:00' or '50:00' -> seconds; None if it can't be read."""
    if not text:
        return None
    parts = text.strip().split(":")
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        return None
    nums = [int(p) for p in parts]
    return (
        float(nums[0] * 3600 + nums[1] * 60 + nums[2])
        if len(nums) == 3
        else float(nums[0] * 60 + nums[1])
    )


def clock(seconds: float) -> str:
    s = round(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"
