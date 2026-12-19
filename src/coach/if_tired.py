"""v3-7: a lighter option for each session, decided in advance (pure, rule-based).

Said before the day so a tired athlete does not have to decide in the moment. Never adds
anything: every option is shorter or easier than the plan. Rules in
docs/coaching-methodology.md -> "If tired".
"""

from __future__ import annotations

from coach.program import DaySession

LONG_SHARE = 2 / 3  # a tired long run: about two-thirds of the distance, all easy


def if_tired(s: DaySession | None) -> str | None:
    """The lighter option for this session, or None (rest, race, nothing planned)."""
    if s is None:
        return None
    if s.kind in ("quality", "test"):
        return (
            "If you're tired: skip the reps and run 30-40 min easy, or rest. "
            "Don't squeeze them into tomorrow."
        )
    if s.kind == "long":
        if s.km:
            short = max(1, round(s.km * LONG_SHARE))
            return f"If you're tired: run about {short} km easy instead of {s.km:g}."
        return "If you're tired: run about two-thirds of the distance, all easy."
    if s.kind == "easy":
        return "If you're tired: 20-30 min very easy, or rest. One easy run changes nothing."
    if s.kind == "strength":
        return "If you're tired: the first two exercises only, 2 sets each, or skip it."
    if s.kind == "cross":
        return "If it hurts or you're tired: rest today."
    return None
