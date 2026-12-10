"""Place a week's sessions on the athlete's chosen days (v3-3b). Pure, no I/O.

The week has three runs (quality, easy, long) and up to three gym sessions (upper body,
leg day, full body). The long run stays on Friday or Saturday; the athlete marks Sunday to
Thursday as run, gym or off, with exactly two run days. `place` tries every arrangement
(at most 2 x 6 = 12) and keeps the one that breaks the fewest rules, compared rule by rule
in this order:

- R1 the quality run is not on Sunday (the day after a Saturday long run);
- R2 the quality run is not on Thursday (the day before a Friday long run);
- R3 leg day is not the day before the quality run, and not on Thursday;
- P1 leg day is the day after the quality run;
- P2 full body is on Thursday (the day before a Friday long run);
- P3 upper body is on the first gym day of the week.

A rule about a session left out that week counts as met. Remaining ties go to the earlier
quality day, then to upper body, leg day and full body on the earliest gym days. The
default days (gym Sun/Tue/Thu, runs Mon/Wed) give today's fixed week with no warning.
See docs/coaching-methodology.md -> "Your training days".
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

from coach.program import (
    TRAINING_WEEKDAYS,
    GymRole,
    StructureDay,
    TrainingDays,
    WeekLayout,
)

SUNDAY, THURSDAY, FRIDAY, SATURDAY = 6, 3, 4, 5
DAY_NAMES = {6: "Sunday", 0: "Monday", 1: "Tuesday", 2: "Wednesday", 3: "Thursday"}
ROLE_NAMES: dict[GymRole, str] = {"upper": "Upper body", "legs": "Leg day", "full": "Full body"}
RULES = ("R1", "R2", "R3", "P1", "P2", "P3")


def _order(weekday: int) -> int:
    """Position in the Sunday-to-Saturday program week."""
    return (weekday + 1) % 7


def kept_roles(gym_days: list[int]) -> list[GymRole]:
    """Which gym sessions fit: full body is left out first, then upper body."""
    if len(gym_days) >= 3:
        return ["upper", "legs", "full"]
    if len(gym_days) == 2:
        return ["upper", "legs"]
    if len(gym_days) == 1:
        return ["full"] if gym_days[0] == THURSDAY else ["legs"]
    return []


@dataclass(frozen=True)
class Placement:
    layout: WeekLayout
    left_out: tuple[str, ...]  # notes, e.g. "Full body left out: 2 gym days."
    reasons: tuple[str, ...]  # seven lines, Sunday to Saturday
    warnings: tuple[str, ...]


def _breaks(layout: WeekLayout, gym_days: list[int]) -> tuple[int, ...]:
    q, legs, full, upper = layout.quality, layout.legs, layout.full, layout.upper
    r3 = 0
    if legs is not None:
        r3 = int(legs == (q - 1) % 7) + int(legs == THURSDAY)
    return (
        int(q == SUNDAY),
        int(q == THURSDAY),
        r3,
        int(legs is not None and legs != (q + 1) % 7),
        int(full is not None and full != THURSDAY),
        int(upper is not None and upper != gym_days[0]),
    )


def _candidates(days: TrainingDays) -> list[WeekLayout]:
    marks = days.weekday_marks()
    runs = sorted((d for d in TRAINING_WEEKDAYS if marks[d] == "run"), key=_order)
    gym_days = sorted((d for d in TRAINING_WEEKDAYS if marks[d] == "gym"), key=_order)
    roles = kept_roles(gym_days)
    out = []
    for quality in runs:
        easy = next(d for d in runs if d != quality)
        for chosen in permutations(gym_days, len(roles)):
            placed = dict(zip(roles, chosen, strict=True))
            out.append(
                WeekLayout(
                    quality=quality,
                    easy=easy,
                    upper=placed.get("upper"),
                    legs=placed.get("legs"),
                    full=placed.get("full"),
                )
            )
    return out


def _rank(layout: WeekLayout, gym_days: list[int]) -> tuple[object, ...]:
    def pos(d: int | None) -> int:
        return _order(d) if d is not None else 9

    return (
        *_breaks(layout, gym_days),
        _order(layout.quality),
        pos(layout.upper),
        pos(layout.legs),
        pos(layout.full),
    )


def place(days: TrainingDays) -> Placement:
    """The best placement of the week's sessions on `days` (always the same for the same days)."""
    marks = days.weekday_marks()
    gym_days = sorted((d for d in TRAINING_WEEKDAYS if marks[d] == "gym"), key=_order)
    best = min(_candidates(days), key=lambda c: _rank(c, gym_days))
    _, r2, _, p1, _, _ = _breaks(best, gym_days)
    legs_thursday = best.legs == THURSDAY
    if r2 or legs_thursday:
        best = best.model_copy(update={"long_day": SATURDAY})

    warnings: list[str] = []
    if r2:
        a, b = sorted((best.quality, best.easy), key=_order)
        warnings.append(
            f"Your run days are {DAY_NAMES[a]} and {DAY_NAMES[b]}, so the quality run is on "
            "Thursday. The calendar puts the long run on Saturday."
        )
    if best.legs is not None and best.legs == (best.quality - 1) % 7:
        warnings.append(
            "Leg day is the day before the quality run: your gym days leave no other place for it."
        )
    if legs_thursday:
        warnings.append("Leg day is on Thursday. The calendar puts the long run on Saturday.")
    if p1:
        after = (best.quality + 1) % 7
        warnings.append(
            "Leg day isn't the day after the quality run: that day isn't a gym day."
            if marks.get(after) != "gym"
            else "Leg day isn't the day after the quality run."
        )
    # R1 always holds: of two different run days, one is Monday to Thursday (r1 == 0).

    roles = kept_roles(gym_days)
    missing = [ROLE_NAMES[r] for r in ("upper", "legs", "full") if r not in roles]
    left_out: tuple[str, ...] = ()
    if missing:
        n = len(gym_days)
        names = [missing[0], *(m.lower() for m in missing[1:])]
        what = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        days_text = "no gym days" if n == 0 else f"{n} gym day" + ("s" if n > 1 else "")
        left_out = (f"{what} left out: {days_text}.",)
    return Placement(best, left_out, _reasons(best, gym_days), tuple(warnings))


def _reasons(layout: WeekLayout, gym_days: list[int]) -> tuple[str, ...]:
    _, r2, _, p1, p2, p3 = _breaks(layout, gym_days)
    lines = []
    for wd in (6, 0, 1, 2, 3, 4, 5):
        if wd in (FRIDAY, SATURDAY):
            if layout.long_day == SATURDAY:
                lines.append(
                    "Long run on Saturday this week (see the warning); rest on Friday."
                    if wd == SATURDAY
                    else "Rest day: the long run is on Saturday."
                )
            else:
                lines.append("Long run on Friday or Saturday; rest on the other.")
        elif wd == layout.quality:
            lines.append(
                "Quality run: on Thursday, because your run days leave no other choice."
                if r2
                else "Quality run: not the day after or before the long run."
            )
        elif wd == layout.easy:
            lines.append("Easy run: your other run day.")
        elif wd == layout.upper:
            lines.append(
                "Upper body: the gym day left." if p3 else "Upper body: your first gym day."
            )
        elif wd == layout.legs:
            lines.append(
                "Leg day: the best day left." if p1 else "Leg day: the day after the quality run."
            )
        elif wd == layout.full:
            lines.append(
                "Full body: your last gym day."
                if p2
                else "Full body: the day before a Friday long run."
            )
        else:
            lines.append("Rest day.")
    return tuple(lines)


def describe(layout: WeekLayout | None) -> list[StructureDay]:
    """Sunday to Thursday plus "Friday / Saturday", for a plan's weekly structure."""
    rows = []
    for wd in (6, 0, 1, 2, 3):
        if layout is None:
            session, kind = _FIXED[wd]
        elif wd == layout.quality:
            session, kind = "Quality run", "quality"
        elif wd == layout.easy:
            session, kind = "Easy run", "easy"
        elif (role := layout.role_on(wd)) is not None:
            session, kind = f"Strength: {ROLE_NAMES[role]}", "strength"
        else:
            session, kind = "Rest", "rest"
        rows.append(StructureDay(day=DAY_NAMES[wd], session=session, kind=kind))
    long_text = (
        "Long run on Saturday, rest on Friday"
        if layout is not None and layout.long_day == SATURDAY
        else "Long run on one day, full rest on the other"
    )
    rows.append(StructureDay(day="Friday / Saturday", session=long_text, kind="long"))
    return rows


_FIXED = {
    6: ("Strength: Upper body", "strength"),
    0: ("Quality run", "quality"),
    1: ("Strength: Leg day", "strength"),
    2: ("Easy run", "easy"),
    3: ("Strength: Full body", "strength"),
}
