"""v3-7: an injury period and the return to running (pure rules, no I/O).

While injured, the runs of the plan become cross-training (or rest): the athlete never has to
change each day by hand. After the expected return date come two return weeks at about 50%
and 70% of the planned running, all easy (walk-run in the first), then the plan as written.
Every rule only takes away: nothing is added. Gym days stay, pain-free exercises only.
Rules: docs/coaching-methodology.md -> "Injury period".
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal

from coach.program import DaySession

RETURN_SHARES = (0.5, 0.7)  # the share of the planned km in return week 1 and 2
MAX_DAYS = 120  # a longer injury needs a new plan, not a pause
RUN_KINDS = ("easy", "long", "quality", "test")

Phase = Literal["injured", "return"]


@dataclass(frozen=True)
class InjuryPeriod:
    start: date
    end: date  # the expected last injured day; the return weeks start the day after
    note: str = ""
    id: int | None = None

    @property
    def return_end(self) -> date:
        return self.end + timedelta(days=7 * len(RETURN_SHARES))

    def phase(self, day: date) -> tuple[Phase, int] | None:
        """("injured", 0), ("return", 1 or 2), or None when the day is outside the period."""
        if self.start <= day <= self.end:
            return ("injured", 0)
        if self.end < day <= self.return_end:
            return ("return", (day - self.end - timedelta(days=1)).days // 7 + 1)
        return None

    def relevant(self, today: date) -> bool:
        """Still shown: not over yet, return weeks included."""
        return today <= self.return_end


def _half(x: float) -> float:
    return round(x * 2) / 2


def adjust(s: DaySession, period: InjuryPeriod | None) -> DaySession:
    """The session as it should be done in an injury period (unchanged outside it)."""
    found = period.phase(s.date) if period is not None else None
    if found is None or s.kind in ("rest", "none", "race", "cross"):
        return s
    phase, week = found
    was = s.detail or s.title
    if s.kind == "strength":
        return replace(s, detail=f"{s.detail} (pain-free exercises only)".strip())
    if phase == "injured":
        return DaySession(
            s.date,
            "cross",
            "Cross-training",
            f"Injury: instead of {was}. 30-40 min bike, swim or elliptical, easy and "
            "pain-free, or rest.",
            None,
            from_calendar=s.from_calendar,
        )
    share = RETURN_SHARES[week - 1]
    km = max(1.0, _half(s.km * share)) if s.km else None
    how = "walk-run (4 min run, 1 min walk)" if week == 1 else "easy"
    size = f"{km:g} km" if km else f"about {share:.0%} of the plan"
    detail = f"Return week {week}: {size} {how}, instead of {was}."
    title = "Easy run" if s.kind in ("quality", "test") else s.title
    return DaySession(s.date, "easy", title, detail, km, s.flexible, s.from_calendar)


def adjust_all(sessions: list[DaySession], period: InjuryPeriod | None) -> list[DaySession]:
    return [adjust(s, period) for s in sessions] if period is not None else sessions


def summary(period: InjuryPeriod, today: date) -> str:
    """One line for the app: where the athlete is in the period."""
    found = period.phase(today)
    back = period.end + timedelta(days=1)
    if found is None:
        return f"Injury from {period.start:%a %d %b}: return weeks from {back:%a %d %b}."
    if found[0] == "injured":
        return (
            f"Injured until {period.end:%a %d %b}: runs become cross-training or rest. "
            f"Two easier return weeks start {back:%a %d %b}."
        )
    return (
        f"Return week {found[1]} of {len(RETURN_SHARES)}: about "
        f"{RETURN_SHARES[found[1] - 1]:.0%} of the planned running, all easy. Only if walking "
        "is pain-free; if it hurts, go back to cross-training and see a physiotherapist."
    )
