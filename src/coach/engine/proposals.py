"""Plan-change proposals: the adaptive part of the coach (v2-3c / 3d). Pure (no I/O).

The engine only *proposes*; the athlete applies (through a calendar preview and one click)
or dismisses. Each rule is a documented one from docs/coaching-methodology.md, so a proposal
never contradicts the weekly review or the safety rules, and no rule ever adds intensity.

- ease_quality: recovery markers forbid intensity (engine.safety: low HRV, high resting HR,
  pain, illness...) and a quality or test session is today or tomorrow -> run it easy.
- cap_long_run: last week's long run fell short -> cap this week's at last week's + 1.5 km,
  or repeat last week's planned distance if it was missed (the weekly-review rule).
- pain_long_run (check-ins close the loop): pain reported today or yesterday and the long
  run is today or tomorrow -> a short easy run instead (about half), or rest.
- ease_after_effort (v2-3d, check-ins close the loop): the body says intensity is allowed,
  but the check-ins say otherwise -> the quality/test session today or tomorrow goes easy.
  Signals: two or more easy/long runs that felt hard (effort >= 7) in the last 7 days; a
  quality session at effort >= 9 within the two days before; or today's/yesterday's
  check-in tired (>= 7) or sore (>= 6). The same thresholds as the Coach's take and the
  weekly review (workout_analysis, weekly_review).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pandas as pd

from coach.checkins import HARD_FATIGUE, HARD_SORENESS, between, for_day
from coach.engine.safety import NO_INTENSITY, REST_SUGGESTED, SafetyAssessment
from coach.program import DaySession, Program, session_for
from coach.week_plan import WeekPlanView, long_run_target

HORIZON_DAYS = 1  # proposals look at today and tomorrow (and the rest of the week for long runs)
OPEN = ("today", "upcoming")
MIN_CAP_KM = 1.0  # a cap smaller than this is noise, not a plan change
HARD_EASY_EFFORT = 7  # effort (RPE 1-10) at which an easy or long run "felt hard"
HARD_EASY_RUNS = 2  # one hard easy run is noise (heat, a bad night); two in a week is a pattern
VERY_HARD_EFFORT = 9  # a quality session this hard -> keep the next two days easy
EFFORT_WINDOW_DAYS = 7


@dataclass(frozen=True)
class Proposal:
    rule: str
    day: date
    title: str  # "Run Monday's intervals easy"
    reason: str
    current: dict[str, Any]
    proposed: dict[str, Any]

    @property
    def key(self) -> str:
        km = self.proposed.get("km")
        return f"{self.rule}:{self.day.isoformat()}:{self.proposed['kind']}:{km}"

    def change(self) -> dict[str, Any]:
        return {"current": self.current, "proposed": self.proposed}


def _session(s: DaySession) -> dict[str, Any]:
    return {"kind": s.kind, "title": s.title, "km": s.km, "detail": s.detail or None}


def _weekday(day: date, today: date) -> str:
    return "today" if day == today else "tomorrow" if day == today + timedelta(1) else f"{day:%A}"


def _kind_on(program: Program, view: WeekPlanView, day: date) -> str:
    """The planned session kind that day: this week's view, else the program."""
    for d in view.days:
        if d.session.date == day:
            return str(d.session.kind)
    return str(session_for(program, day).kind)


def _effort_reasons(
    program: Program,
    view: WeekPlanView,
    feedback: pd.DataFrame | None,
    today: date,
    session_day: date,
) -> list[str]:
    """Why the check-ins say "not hard yet" before `session_day` (empty: they don't)."""
    rows = between(feedback, today - timedelta(days=EFFORT_WINDOW_DAYS - 1), today)
    reasons: list[str] = []
    hard_easy = [
        r
        for r in rows
        if (r["rpe"] or 0) >= HARD_EASY_EFFORT
        and _kind_on(program, view, r["date"]) in ("easy", "long")
    ]
    if len(hard_easy) >= HARD_EASY_RUNS:
        days = ", ".join(f"{r['date']:%a} {r['rpe']}/10" for r in hard_easy)
        reasons.append(f"Your easy runs have felt hard lately (effort {days}).")
    very_hard = [
        r
        for r in rows
        if (r["rpe"] or 0) >= VERY_HARD_EFFORT
        and 0 < (session_day - r["date"]).days <= 2
        and _kind_on(program, view, r["date"]) in ("quality", "test")
    ]
    if very_hard:
        r = very_hard[-1]
        reasons.append(
            f"{r['date']:%A}'s quality session felt very hard (effort {r['rpe']}/10); the "
            "next two days should be easy."
        )
    for day in (today, today - timedelta(days=1)):
        c = for_day(feedback, day)
        if not c:
            continue
        worn = []
        if (c["fatigue"] or 0) >= HARD_FATIGUE:
            worn.append(f"tired ({c['fatigue']}/10)")
        if (c["soreness"] or 0) >= HARD_SORENESS:
            worn.append(f"sore ({c['soreness']}/10)")
        if worn:
            when = "today" if day == today else "yesterday"
            reasons.append(f"You checked in {' and '.join(worn)} {when}.")
        break  # the latest check-in counts
    return reasons


def propose(
    program: Program,
    view: WeekPlanView,
    safety: SafetyAssessment,
    feedback: pd.DataFrame | None,
    activities: pd.DataFrame,
    today: date,
) -> list[Proposal]:
    out: list[Proposal] = []
    soon = {today, today + timedelta(days=HORIZON_DAYS)}
    open_days = [d for d in view.days if d.status in OPEN]

    # 1. Recovery says no intensity -> the next quality/test session goes easy.
    if not safety.intensity_allowed:
        why = " ".join(
            g.reason for g in safety.guardrails if g.code in (NO_INTENSITY, REST_SUGGESTED)
        )
        for d in open_days:
            s = d.session
            if s.kind in ("quality", "test") and s.date in soon:
                km = s.km
                what = "test" if s.kind == "test" else "quality session"
                detail = f"{km:g} km easy, no fast reps" if km else "Easy run, no fast reps"
                out.append(
                    Proposal(
                        "ease_quality",
                        s.date,
                        f"Run {_weekday(s.date, today)}'s {s.title.lower()} easy",
                        f"{why} An easy run keeps the week moving without adding fatigue; "
                        f"do the {what} once you have recovered.",
                        _session(s),
                        {"kind": "easy", "title": "Easy run", "km": km, "detail": detail},
                    )
                )

    # 3d. Check-ins say the body hasn't absorbed the training yet -> the next quality/test
    # session goes easy. Only when recovery allows intensity (otherwise rule 1 covers it).
    if safety.intensity_allowed:
        for d in open_days:
            s = d.session
            if s.kind not in ("quality", "test") or s.date not in soon:
                continue
            reasons = _effort_reasons(program, view, feedback, today, s.date)
            if not reasons:
                continue
            km = s.km
            what = "test" if s.kind == "test" else "quality session"
            detail = f"{km:g} km easy, no fast reps" if km else "Easy run, no fast reps"
            out.append(
                Proposal(
                    "ease_after_effort",
                    s.date,
                    f"Run {_weekday(s.date, today)}'s {s.title.lower()} easy",
                    " ".join(reasons) + " An easy run lets you absorb the training; do the "
                    f"{what} once you feel fresh again.",
                    _session(s),
                    {"kind": "easy", "title": "Easy run", "km": km, "detail": detail},
                )
            )

    # 3d. Pain reported today or yesterday -> the next long run becomes short and easy.
    pain: str | None = None  # "" = pain without a location
    for day in (today, today - timedelta(days=1)):
        c = for_day(feedback, day)
        if c and c.get("pain"):
            pain = (c.get("pain_location") or "").strip().lower()
            break
    long_days = [d for d in open_days if d.session.kind == "long" and d.session.km]
    if pain is not None and long_days and long_days[0].session.date in soon:
        s = long_days[0].session
        short = max(3.0, math.floor((s.km or 0) * 0.5))
        out.append(
            Proposal(
                "pain_long_run",
                s.date,
                f"Make {_weekday(s.date, today)}'s long run a short easy {short:g} km",
                f"You reported {pain + ' ' if pain else ''}pain in your check-in. Run short "
                "and easy only "
                "if it doesn't hurt while running, otherwise rest; if it persists, see a "
                "professional.",
                _session(s),
                {
                    "kind": "easy",
                    "title": "Easy run",
                    "km": short,
                    "detail": f"{short:g} km easy (shortened for {pain or 'the'} pain), or rest",
                },
            )
        )

    # 2. Long-run progression -> cap this week's long run (if no pain proposal already).
    target = long_run_target(program, view.week, activities)
    capped = (
        target is not None and long_days and (long_days[0].session.km or 0) - target >= MIN_CAP_KM
    )
    if capped and target is not None and not any(p.rule == "pain_long_run" for p in out):
        s = long_days[0].session
        out.append(
            Proposal(
                "cap_long_run",
                s.date,
                f"Long run: {target:g} km instead of {s.km:g} km",
                "Last week's long run fell short of the plan. Building from what you actually "
                f"ran is safer than jumping to {s.km:g} km; the plan catches up next week.",
                _session(s),
                {
                    "kind": "long",
                    "title": "Long run",
                    "km": target,
                    "detail": f"{target:g} km easy (capped from {s.km:g} km)",
                },
            )
        )
    return out
