"""Golden output from before v3-3b (training days): plans without a layout must read,
plan to the calendar and hash exactly as they did (design G6, CUJ 4).

The fixtures in `tests/fixtures/golden_v3_3a/` were recorded from the v3-3a code with
`python -m tests.test_golden_v3_3b`. Re-record only for a deliberate change, never to make
this test pass. Synthetic plans only.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from coach.calendar_plan import ExistingEvent, diff, planned_events
from coach.engine.plan_generator import Baseline, PlanRequest, generate
from coach.program import Program, session_for
from coach.services.program_store import fingerprint

TZ = ZoneInfo("Asia/Jerusalem")
DIR = Path(__file__).parent / "fixtures" / "golden_v3_3a"
START = date(2026, 8, 2)  # a Sunday
NEW_KEYS = {"coachHash"}  # private properties added by v3-3b, ignored here


def _handwritten() -> Program:
    """Shaped like the athlete's hand-written plan: 20 weeks, no origin, kept gym A/B/C."""
    weeks = []
    for n in range(1, 21):
        start = START + timedelta(weeks=n - 1)
        test = n in (4, 12)
        weeks.append(
            {
                "week": n,
                "start": start.isoformat(),
                "end": (start + timedelta(days=6)).isoformat(),
                "phase": "Base" if n <= 6 else "Build" if n <= 16 else "Taper",
                "monday": "8 km: 2 km warm-up, 6x400 m at 5:10-5:20, cool-down",
                "monday_km": 8,
                "wednesday": (
                    "2 km warm-up + 5 km test + 1.5 km cool-down" if test else "7 km easy"
                ),
                "wednesday_km": 8.5 if test else 7,
                "long": f"{10 + n % 8} km easy, last 2 km at HMP",
                "long_km": 10 + n % 8,
                "total_km": 25 + n % 8,
            }
        )
    race = START + timedelta(weeks=20, days=5)  # Friday of week 21
    return Program.model_validate(
        {
            "title": "Golden half",
            "race": {"name": "Golden Half", "date": race.isoformat(), "distance_km": 21.1},
            "start_date": START.isoformat(),
            "notes": ["Quality sessions: warm up well."],
            "paces": [
                {"type": "Easy / Recovery", "pace": "6:05-6:40 /km", "rpe": "2-3", "purpose": "x"},
                {"type": "HMP", "pace": "5:10-5:15 /km", "rpe": "6-7", "purpose": "x"},
            ],
            "blocks": [
                {"number": 1, "name": "Base", "weeks": [1, 6], "goal": "Base."},
                {"number": 2, "name": "Build", "weeks": [7, 16], "goal": "Build."},
                {"number": 3, "name": "Taper", "weeks": [17, 21], "goal": "Taper."},
            ],
            "weeks": [
                *weeks,
                {
                    "week": 21,
                    "start": (race - timedelta(days=5)).isoformat(),
                    "end": (race + timedelta(days=1)).isoformat(),
                    "phase": "Race week",
                    "monday": "5 km easy + 4 strides",
                    "monday_km": 5,
                    "wednesday": "4 km easy",
                    "wednesday_km": 4,
                    "long": "Race",
                    "long_km": 21.1,
                    "total_km": 30,
                },
            ],
            "race_week": [
                {"date": (race - timedelta(days=5)).isoformat(), "plan": "Strength A light"},
                {"date": (race - timedelta(days=4)).isoformat(), "plan": "5 km easy + strides"},
                {"date": (race - timedelta(days=3)).isoformat(), "plan": "Activation only"},
                {"date": (race - timedelta(days=2)).isoformat(), "plan": "4 km easy"},
                {"date": (race - timedelta(days=1)).isoformat(), "plan": "Rest"},
                {"date": race.isoformat(), "plan": "Race!"},
            ],
            "strength_workouts": [
                {
                    "key": k,
                    "name": f"Workout {k}",
                    "weekday": wd,
                    "exercises": [{"name": "Squat", "sets": "3x8", "focus": "legs"}],
                }
                for k, wd in (("A", 6), ("B", 1), ("C", 3))
            ],
            "strength_volume": [{"weeks": [1, 21], "upper": "3 sets", "lower": "2 sets"}],
            "strength_notes": ["Add weight when all sets feel easy."],
        }
    )


def _generated() -> Program:
    req = PlanRequest(
        race_name="Golden Gen Half",
        race_date=date(2027, 3, 5),
        distance="half",
        goal_time="1:55:00",
        start=date(2026, 11, 29),
    )
    return generate(req, Baseline(30, 12, 42.0, "lower_bound", date(2026, 11, 28))).program


PLANS = {"handwritten": _handwritten, "generated": _generated}


def _existing(program: Program) -> list[ExistingEvent]:
    """A fixed mix: an app event, a hand-made run, a gym event, an event on a rest day."""
    out = []
    for i, day in enumerate(
        program.start_date + timedelta(days=d) for d in (0, 1, 2, 5, 6, 8, 10, 12)
    ):
        start = datetime.combine(day, time(6), tzinfo=TZ).astimezone(UTC)
        title = (
            "Gym",
            "Run",
            "Gym – Legs",
            "Long run",
            "Easy run",
            "Quality run",
            "Easy run",
            "Gym",
        )[i]
        private = {"adaptiveCoach": "1", "coachDate": day.isoformat()} if i % 2 else {}
        out.append(
            ExistingEvent(
                f"e{i}", "x", day, title, "old", start, start + timedelta(hours=1), private
            )
        )
    race_days = [r.date for r in program.race_week]
    for i, day in enumerate(race_days[:3]):
        start = datetime.combine(day, time(6), tzinfo=TZ).astimezone(UTC)
        out.append(
            ExistingEvent(f"r{i}", "x", day, "Gym", "", start, start + timedelta(hours=1), {})
        )
    return out


def record(name: str) -> dict[str, Any]:
    program = PLANS[name]()
    days = (program.race.date - program.start_date).days + 1
    sessions = []
    for i in range(days):
        s = session_for(program, program.start_date + timedelta(days=i))
        sessions.append([s.date.isoformat(), s.kind, s.title, s.detail, s.flexible])
    planned = planned_events(program, program.start_date, program.race.date, TZ)
    events = [
        {
            "day": p.day.isoformat(),
            "category": p.category,
            "title": p.title,
            "description": p.description,
            "detail": p.detail,
            "km": p.km,
            "start": p.start.isoformat(),
            "end": p.end.isoformat(),
            "private": {k: v for k, v in p.private_props().items() if k not in NEW_KEYS},
        }
        for p in planned
    ]
    actions = [
        [c.planned.day.isoformat(), c.action, c.existing.event_id if c.existing else None]
        for c in diff(planned, _existing(program))
    ]
    return {
        "sessions": sessions,
        "calendar": {"events": events, "diff": actions},
        "fingerprint": fingerprint(program),
    }


def _load(kind: str) -> dict[str, Any]:
    return json.loads((DIR / f"{kind}.json").read_text(encoding="utf-8"))


def test_sessions_are_unchanged() -> None:
    golden = _load("sessions")
    for name in PLANS:
        assert record(name)["sessions"] == golden[name], name


def test_calendar_events_are_unchanged() -> None:
    golden = _load("calendar")
    for name in PLANS:
        assert record(name)["calendar"] == golden[name], name


def test_fingerprints_are_unchanged() -> None:
    golden = _load("fingerprints")
    for name in PLANS:
        assert record(name)["fingerprint"] == golden[name], name


def _write() -> None:  # pragma: no cover - a one-off recorder, not run in CI
    DIR.mkdir(parents=True, exist_ok=True)
    out = {name: record(name) for name in PLANS}
    for kind in ("sessions", "calendar", "fingerprint"):
        file = "fingerprints" if kind == "fingerprint" else kind
        data = {name: out[name][kind] for name in PLANS}
        (DIR / f"{file}.json").write_text(
            json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    _write()
