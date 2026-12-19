"""v3-7: the reps of an interval session, from its laps (pure).

With a structured workout the watch marks each lap (warm-up, active, rest, cool-down): the
active laps are the reps. With manual laps every lap is "active"; then the reps are the clearly
faster laps, up to the first jump of at least GAP in lap pace. Otherwise there is no
structure to show, and nothing is guessed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import pairwise
from statistics import median
from typing import Any, Literal

from coach.domain.models import Lap

MIN_REP_M = 100.0
MIN_REP_S = 20.0
MIN_REPS = 2
GAP = 0.10  # manual laps: the next-slower lap is at least 10% slower per km
SAME = 0.06  # reps within 6% of the median distance (or time) have "the same" length
MARKED = {"warmup", "cooldown", "rest", "recovery", "interval"}


@dataclass(frozen=True)
class Rep:
    n: int
    distance_m: float
    time_s: float
    pace_s: float  # seconds per km
    avg_hr: int | None
    max_hr: int | None


@dataclass(frozen=True)
class Intervals:
    source: Literal["workout", "laps"]
    structure: str  # "6 x 400 m", "5 x 3:00" or "5 reps"
    reps: list[Rep]
    rest_s: float | None  # the median recovery between reps
    fade_s: float  # last rep pace minus first rep pace (s/km; positive = slower at the end)
    spread_s: float  # slowest minus fastest rep pace (s/km)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _pace(lap: Lap) -> float:
    return lap.time_s / (lap.distance_m / 1000)


def _usable(lap: Lap) -> bool:
    return lap.distance_m >= MIN_REP_M and lap.time_s >= MIN_REP_S


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _structure(reps: list[Lap]) -> str:
    n = len(reps)
    dists = [r.distance_m for r in reps]
    times = [r.time_s for r in reps]
    md, mt = median(dists), median(times)
    if all(abs(d - md) <= SAME * md for d in dists):
        step = 50 if md < 1000 else 100
        size = round(md / step) * step
        return f"{n} x {size / 1000:g} km" if size >= 1000 else f"{n} x {size:g} m"
    if all(abs(t - mt) <= SAME * mt for t in times):
        return f"{n} x {_clock(mt)}"
    return f"{n} reps"


def find_reps(laps: list[Lap]) -> Intervals | None:
    if len(laps) < 2 * MIN_REPS - 1:
        return None
    marked = any(lap.intensity in MARKED for lap in laps)
    if marked:
        idx = [i for i, lap in enumerate(laps) if lap.intensity in ("active", "interval")]
        idx = [i for i in idx if _usable(laps[i])]
        source: Literal["workout", "laps"] = "workout"
    else:
        usable = [i for i, lap in enumerate(laps) if _usable(lap)]
        if len(usable) < MIN_REPS + 1:
            return None
        paces = sorted((_pace(laps[i]), i) for i in usable)
        # The reps: the fastest laps, up to the first clear jump in pace (warm-up, jogs).
        split = next(
            (
                k
                for k in range(MIN_REPS - 1, len(paces) - 1)
                if paces[k + 1][0] >= paces[k][0] * (1 + GAP)
            ),
            None,
        )
        if split is None:
            return None
        idx = sorted(i for _, i in paces[: split + 1])
        source = "laps"
    if len(idx) < MIN_REPS:
        return None
    reps = [laps[i] for i in idx]
    between = [sum(lap.time_s for lap in laps[a + 1 : b]) for a, b in pairwise(idx)]
    out = [
        Rep(n, round(r.distance_m), round(r.time_s, 1), round(_pace(r), 1), r.avg_hr, r.max_hr)
        for n, r in enumerate(reps, start=1)
    ]
    paces_out = [r.pace_s for r in out]
    return Intervals(
        source=source,
        structure=_structure(reps),
        reps=out,
        rest_s=round(median(between), 1) if between and median(between) > 0 else None,
        fade_s=round(paces_out[-1] - paces_out[0], 1),
        spread_s=round(max(paces_out) - min(paces_out), 1),
    )


def summary(iv: dict[str, Any]) -> str:
    """One line for the Coach's take, from the stored JSON."""
    paces = [float(r["pace_s"]) for r in iv["reps"]]
    avg = sum(paces) / len(paces)
    fade = float(iv["fade_s"])
    line = (
        f"{iv['structure']} at {_clock(avg)}/km on average "
        f"({_clock(min(paces))} to {_clock(max(paces))})"
    )
    if abs(fade) >= 3:
        way = "slower" if fade > 0 else "faster"
        line += f"; the last rep {abs(fade):.0f} s/km {way} than the first"
    return line + "."
