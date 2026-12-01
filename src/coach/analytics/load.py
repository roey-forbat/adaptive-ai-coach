"""Training load: daily load and the descriptive ATL / CTL / TSB / ACWR indicators.

Implements docs/coaching-methodology.md -> "Session load" and "Load indicators: descriptive,
not predictive". Pure (no I/O). These describe how training has changed; they are not injury
predictors, fitness measurements or safety thresholds, and nothing here blocks a session.

- Session load: Garmin's `training_load` (device-computed). A session without it makes its
  day *unknown*: the methods are on different scales and are never mixed silently.
- A day with no session counts as 0 only when the device was in use that day (a wellness
  row exists); otherwise the day is unknown. Unknown days are left out: the averages carry
  over unchanged, and the result is flagged `incomplete`.
- ATL / CTL / ACWR-chronic are EWMAs with time constants 7 / 42 / 28 days,
  `x_t = x_{t-1} + λ (L_t - x_{t-1})`, `λ = 1 - e^{-1/τ}`; TSB = CTL_{t-1} - ATL_{t-1}.
- ACWR is shown only after 84 days of history (the averages start at 0 and need time to
  settle; shown earlier it would make steady training look like a rise).
- Status: `insufficient_baseline` with under 42 days of history (CTL needs ~6 weeks),
  `incomplete` with unknown days in the last 42, else `ok`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import pandas as pd

TAU_ATL = 7
TAU_CTL = 42
TAU_CHRONIC = 28  # the ACWR's chronic side (Williams et al., 2017)
MIN_HISTORY_DAYS = 42
# The averages start at 0 (nothing is assumed), so the 28-day side of the ACWR needs ~3 time
# constants to settle; before that a steady athlete would read as "rising". Not shown earlier.
MIN_ACWR_DAYS = 3 * TAU_CHRONIC

Status = Literal["ok", "incomplete", "insufficient_baseline"]


def _lam(tau: int) -> float:
    return 1 - math.exp(-1 / tau)


@dataclass(frozen=True)
class LoadDay:
    day: date
    load: float | None  # None: unknown
    atl: float
    ctl: float
    tsb: float | None  # None on the first day (needs yesterday's values)
    acwr: float | None  # None while the chronic side is ~0


@dataclass(frozen=True)
class LoadSummary:
    status: Status
    reasons: list[str] = field(default_factory=list)
    atl: float | None = None
    ctl: float | None = None
    tsb: float | None = None
    acwr: float | None = None
    ctl_change_7d: float | None = None
    history_days: int = 0
    unknown_days_42: int = 0


def daily_loads(
    activities: pd.DataFrame, wellness: pd.DataFrame, start: date, end: date
) -> list[tuple[date, float | None]]:
    """(day, load) for every day from start to end; None where the load is unknown."""
    if start > end:
        return []
    acts = activities[(activities["date"] >= pd.Timestamp(start))]
    acts = acts[acts["date"] <= pd.Timestamp(end)]
    by_day: dict[date, list[float | None]] = {}
    for r in acts.itertuples():
        value = r.training_load
        known = value is not None and not pd.isna(value) and float(value) >= 0
        by_day.setdefault(pd.Timestamp(r.date).date(), []).append(float(value) if known else None)
    worn = {pd.Timestamp(d).date() for d in wellness["date"]} if not wellness.empty else set()
    out: list[tuple[date, float | None]] = []
    day = start
    while day <= end:
        loads = by_day.get(day)
        if loads:
            out.append((day, None if any(v is None for v in loads) else sum(loads)))  # type: ignore[arg-type]
        else:
            out.append((day, 0.0 if day in worn else None))
        day += timedelta(days=1)
    return out


def load_series(days: list[tuple[date, float | None]]) -> list[LoadDay]:
    """EWMA indicators per day. Unknown days carry the previous values over."""
    la, lc, lch = _lam(TAU_ATL), _lam(TAU_CTL), _lam(TAU_CHRONIC)
    atl = ctl = chronic = 0.0
    out: list[LoadDay] = []
    prev: tuple[float, float] | None = None
    for day, load in days:
        tsb = prev[1] - prev[0] if prev is not None else None
        if load is not None:
            atl += la * (load - atl)
            ctl += lc * (load - ctl)
            chronic += lch * (load - chronic)
        acwr = atl / chronic if chronic > 1e-6 else None
        out.append(LoadDay(day, load, atl, ctl, tsb, acwr))
        prev = (atl, ctl)
    return out


def summarize(series: list[LoadDay]) -> LoadSummary:
    """The latest values with a data-sufficiency status and plain-language reasons."""
    if not series:
        return LoadSummary("insufficient_baseline", ["No training data yet."])
    known = [i for i, d in enumerate(series) if d.load is not None]
    if not known:
        return LoadSummary("insufficient_baseline", ["No training load recorded yet."])
    history = len(series) - known[0]
    last = series[-1]
    recent = series[-MIN_HISTORY_DAYS:]
    unknown = sum(d.load is None for d in recent)
    reasons: list[str] = []
    status: Status = "ok"
    if history < MIN_HISTORY_DAYS:
        status = "insufficient_baseline"
        reasons.append(
            f"Fitness needs about 6 weeks of data to mean much; there are {history} days so far."
        )
    if unknown:
        if status == "ok":
            status = "incomplete"
        reasons.append(
            f"{unknown} of the last {len(recent)} days have no load (no device data, or a "
            "session without Garmin's training load). Those days are left out, not guessed."
        )
    week_ago = series[-8] if len(series) >= 8 else None
    return LoadSummary(
        status=status,
        reasons=reasons,
        atl=round(last.atl, 1),
        ctl=round(last.ctl, 1),
        tsb=round(last.tsb, 1) if last.tsb is not None else None,
        acwr=(round(last.acwr, 2) if last.acwr is not None and history >= MIN_ACWR_DAYS else None),
        ctl_change_7d=round(last.ctl - week_ago.ctl, 1) if week_ago is not None else None,
        history_days=history,
        unknown_days_42=unknown,
    )
