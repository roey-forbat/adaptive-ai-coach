"""Turn the training program into Google Calendar events, and diff them with the calendar.

Pure functions, no I/O. The athlete's choices (2026-11-18):
- one event per training day, 06:00-07:00 local time by default;
- the title is just the session ("Easy run", "Long run", "Gym – Upper", ...), in English;
- the description holds the full session from the program (structure, distance, paces,
  or the gym exercises with sets/reps);
- the long run goes on Friday (Saturday is rest), unless a week's chosen days put it on
  Saturday (`WeekLayout.long_day`, v3-3b);
- existing training events on the same day are UPDATED IN PLACE (no duplicates).

Nothing here talks to Google: `integrations/gcal/writer.py` applies a reviewed list of
changes, and only after the athlete clicks the approve button in the app.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from coach.domain.models import Sport
from coach.integrations.gcal.classify import classify, is_cross
from coach.program import DaySession, GymRole, Program, session_for

Category = Literal["run", "strength"]
Action = Literal["create", "update", "unchanged"]

TAG_KEY = "adaptiveCoach"  # extendedProperties.private marker on events the app wrote
DATE_KEY = "coachDate"
KM_KEY = "coachKm"
DETAIL_KEY = "coachDetail"
HASH_KEY = "coachHash"  # what the app wrote (title, start, description), see content_hash
DETAIL_MAX = 300
MAX_TEXT = 8000  # the longest description written or read

GYM_TITLES: dict[GymRole, str] = {
    "upper": "Gym – Upper",
    "legs": "Gym – Legs",
    "full": "Gym – Full body",
}
RUN_TITLES = {"quality": "Quality run", "test": "Test run", "easy": "Easy run", "long": "Long run"}
FOOTER = (
    "Planned by Adaptive AI Coach from your training program. You can move or edit this "
    "event; the app follows your calendar."
)


def content_hash(title: str, start: datetime, description: str) -> str:
    """A short mark of what the app wrote, so a later edit by the athlete can be told apart.

    The same value for a planned event and for that event read back from Google.
    """
    parts = (title[:500], start.astimezone(UTC).isoformat(), description[:MAX_TEXT])
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class PlannedEvent:
    day: date
    category: Category
    title: str
    description: str
    detail: str  # short session text, also kept in the event's private properties
    km: float | None
    start: datetime
    end: datetime

    def private_props(self) -> dict[str, str]:
        props = {TAG_KEY: "1", DATE_KEY: self.day.isoformat(), DETAIL_KEY: self.detail[:DETAIL_MAX]}
        if self.km is not None:
            props[KM_KEY] = f"{self.km:g}"
        props[HASH_KEY] = content_hash(self.title, self.start, self.description)
        return props


@dataclass(frozen=True)
class ExistingEvent:
    """A timed event already in the calendar (fields as read from Google, untrusted)."""

    event_id: str
    etag: str | None
    day: date
    title: str
    description: str
    start: datetime
    end: datetime
    private: dict[str, str] = field(default_factory=dict)
    recurring_id: str | None = None  # the repeating series this event belongs to

    @property
    def category(self) -> Category | None:
        kind = classify(self.title)
        if kind is None or is_cross(kind[0]):  # cross-training is never matched or rewritten
            return None
        return "strength" if kind[0] is Sport.STRENGTH else "run"


@dataclass(frozen=True)
class Change:
    action: Action
    planned: PlannedEvent
    existing: ExistingEvent | None = None


# --- planning ------------------------------------------------------------------------


def _header(program: Program, day: date) -> str:
    week = program.week_for(day)
    if week is None:
        return program.title
    total = max((w.week for w in program.weeks), default=week.week)
    block = program.block_for(week)
    parts = [f"Week {week.week} of {total}"]
    if block:
        parts.append(f"Block {block.number}: {block.name}")
    if week.phase:
        parts.append(week.phase if week.phase.lower().endswith("week") else f"{week.phase} week")
    return " · ".join(parts)


def _run_description(program: Program, s: DaySession, kind: str) -> str:
    lines = [_header(program, s.date), "", f"Session: {s.detail}"]
    if s.km:
        lines.append(f"Distance: {s.km:g} km")
    week = program.week_for(s.date)
    if kind == "race":
        race = program.race
        if race.goal_time:
            lines.append(
                f"Goal: {race.goal_time}" + (f" ({race.goal_pace})" if race.goal_pace else "")
            )
        if program.race_strategy:
            lines += ["", "Race plan:"]
            lines += [f"• {r.segment}: {r.pace} — {r.guidance}" for r in program.race_strategy]
        if program.race_note:
            lines += ["", program.race_note]
        return "\n".join([*lines, "", FOOTER])
    if kind in ("easy", "long"):
        wanted = ["easy"] + (["hmp"] if "hmp" in s.detail.lower() else [])
        for prefix in wanted:
            zone = next((z for z in program.paces if z.type.lower().startswith(prefix)), None)
            if zone:
                lines.append(f"Pace: {zone.type} {zone.pace} (RPE {zone.rpe})")
    elif program.paces:
        lines += ["", "Pace guide:"]
        lines += [f"• {z.type}: {z.pace} (RPE {z.rpe})" for z in program.paces]
        lines += [f"• {n}" for n in program.notes if "quality" in n.lower()]
    if week is not None and week.total_km:
        lines += ["", f"Week total: {week.total_km:g} km running"]
    return "\n".join([*lines, "", FOOTER])


def _gym_description(program: Program, s: DaySession) -> str:
    lines = [_header(program, s.date), ""]
    race_week = any(r.date == s.date for r in program.race_week)
    if race_week:
        lines += [s.detail, ""]
    workout = program.strength_workout_on(s.date)
    if workout and (not race_week or "strength a" in s.detail.lower()):
        lines.append(workout.name)
        lines += [
            f"• {e.name}: {e.sets}" + (f" ({e.focus})" if e.focus else "")
            for e in workout.exercises
        ]
    week = program.week_for(s.date)
    volume = program.strength_volume_for(week) if week else None
    if volume:
        lines += ["", f"Volume now: upper body: {volume.upper}; lower body: {volume.lower}"]
    if program.strength_notes and not race_week:
        lines += ["", "Progression:"] + [f"• {n}" for n in program.strength_notes]
    return "\n".join([*lines, "", FOOTER]).replace("\n\n\n", "\n\n")


def plan_for_day(
    program: Program,
    day: date,
    tz: ZoneInfo,
    *,
    start_time: time = time(6, 0),
    minutes: int = 60,
    long_run_weekday: int = 4,  # Friday
) -> PlannedEvent | None:
    s = session_for(program, day)
    if s.kind in ("rest", "none"):
        return None
    if s.flexible and day.weekday() != long_run_weekday:
        return None  # the other flexible day is the rest day
    start = datetime.combine(day, start_time, tzinfo=tz)
    end = start + timedelta(minutes=minutes)
    if s.kind == "strength":
        title = GYM_TITLES[s.gym_role] if s.gym_role else "Gym"
        workout = program.strength_workout_on(day)
        detail = s.detail if s.title == "Race week" else (workout.name if workout else title)
        return PlannedEvent(
            day, "strength", title, _gym_description(program, s), detail, None, start, end
        )
    kind = "long" if s.flexible else s.kind
    km: float | None
    if kind == "race":
        title, km = f"Race – {program.race.name}", program.race.distance_km
    else:
        title, km = RUN_TITLES.get(kind, "Run"), s.km
    return PlannedEvent(
        day, "run", title, _run_description(program, s, kind), s.detail, km, start, end
    )


def event_for_change(
    program: Program,
    day: date,
    proposed: dict[str, object],
    start: datetime,
    end: datetime,
) -> PlannedEvent:
    """The run event for an approved plan change (an engine proposal), at the given time.

    `proposed` is the engine's session dict: kind (easy/long), title, km, detail.
    """
    kind = str(proposed["kind"])
    km_raw = proposed.get("km")
    km = float(km_raw) if isinstance(km_raw, int | float) else None
    detail = str(proposed.get("detail") or proposed.get("title") or "")
    s = DaySession(day, "long" if kind == "long" else "easy", str(proposed["title"]), detail, km)
    title = RUN_TITLES.get(s.kind, "Run")
    return PlannedEvent(
        day, "run", title, _run_description(program, s, s.kind), detail, km, start, end
    )


def planned_events(
    program: Program,
    first: date,
    last: date,
    tz: ZoneInfo,
    *,
    start_time: time = time(6, 0),
    minutes: int = 60,
) -> list[PlannedEvent]:
    """Events for every training day from `first` to `last` (inclusive), within the program."""
    last = min(last, program.race.date)
    out: list[PlannedEvent] = []
    day = first
    while day <= last:
        week = program.week_for(day)
        long_day = week.layout.long_day if week and week.layout and week.layout.long_day else 4
        event = plan_for_day(
            program, day, tz, start_time=start_time, minutes=minutes, long_run_weekday=long_day
        )
        if event is not None:
            out.append(event)
        day += timedelta(days=1)
    return out


# --- diff ----------------------------------------------------------------------------


def _same(p: PlannedEvent, e: ExistingEvent) -> bool:
    return (
        e.title == p.title
        and e.description == p.description
        and e.start == p.start
        and e.end == p.end
        and all(e.private.get(k) == v for k, v in p.private_props().items() if k != HASH_KEY)
    )


def diff(planned: list[PlannedEvent], existing: list[ExistingEvent]) -> list[Change]:
    """Match each planned event with an existing training event on the same day.

    Preference: the event the app wrote for that date, then any training event of the same
    kind (run or gym). A match is updated in place; no match means a new event. Events of
    the other kind, and non-training events, are never touched.
    """
    by_day: dict[date, list[ExistingEvent]] = {}
    for e in existing:
        by_day.setdefault(e.day, []).append(e)
    used: set[str] = set()
    changes: list[Change] = []
    for p in planned:
        candidates = [
            e for e in by_day.get(p.day, []) if e.event_id not in used and e.category == p.category
        ]
        candidates.sort(
            key=lambda e: (e.private.get(DATE_KEY) != p.day.isoformat(), e.start, e.event_id)
        )
        if not candidates:
            changes.append(Change("create", p))
            continue
        match = candidates[0]
        used.add(match.event_id)
        changes.append(Change("unchanged" if _same(p, match) else "update", p, match))
    return changes


# --- leftovers (v3-3b) -----------------------------------------------------------------


@dataclass(frozen=True)
class SeriesLine:
    title: str
    weekday: int  # Monday = 0 ... Sunday = 6
    count: int


@dataclass(frozen=True)
class Leftovers:
    """Training events in the range that no planned event will use (after a change of days)."""

    events: tuple[ExistingEvent, ...]
    series: tuple[SeriesLine, ...]


def leftovers(changes: list[Change], existing: list[ExistingEvent]) -> Leftovers:
    used = {c.existing.event_id for c in changes if c.existing is not None}
    left = tuple(
        e
        for e in sorted(existing, key=lambda e: (e.start, e.event_id))
        if e.event_id not in used and e.category is not None
    )
    groups: dict[str, list[ExistingEvent]] = {}
    for e in left:
        if e.recurring_id:
            groups.setdefault(e.recurring_id, []).append(e)
    series = tuple(
        SeriesLine(events[0].title, events[0].day.weekday(), len(events))
        for events in groups.values()
    )
    return Leftovers(left, series)
