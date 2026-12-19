"""The athlete's training program (translated plan document), loaded from JSON.

The program file is personal data and lives in the git-ignored `data/` folder
(`COACH_PROGRAM_FILE`, default `data/program.json`). Weeks run Sunday to Saturday.
The calendar remains the source of truth for *when* a session happens; the program adds
*what* the session is (distance, structure, target paces).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

log = logging.getLogger(__name__)

SessionKind = Literal[
    "strength", "quality", "easy", "test", "long", "rest", "race", "none", "cross"
]
GymRole = Literal["upper", "legs", "full"]
DayMark = Literal["run", "gym", "off"]

# The days a week's sessions may use (Python weekdays: Monday = 0 ... Sunday = 6); Friday and
# Saturday hold the long run on one and rest on the other.
TRAINING_WEEKDAYS = (6, 0, 1, 2, 3)
FIXED_GYM_ROLES: dict[int, GymRole] = {6: "upper", 1: "legs", 3: "full"}  # today's fixed week
ROLE_WEEKDAY: dict[GymRole, int] = {"upper": 6, "legs": 1, "full": 3}
DAYS_NOTE = "Your days"  # the plan note that records chosen days starts with this


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class Race(_M):
    name: str
    date: date
    distance_km: float
    goal_time: str | None = None
    goal_pace: str | None = None


class StructureDay(_M):
    day: str
    session: str
    kind: str


class PaceZone(_M):
    type: str
    pace: str
    rpe: str
    purpose: str


class Block(_M):
    number: int
    name: str
    weeks: tuple[int, int]
    goal: str


class WeekLayout(_M):
    """Which weekday holds each part of a week, when the athlete chose their days (v3-3b).

    `quality`/`easy` are the two run days; a gym role of None is left out that week.
    `long_day` is 5 (Saturday) when the placement had to break a rule for a Friday long run.
    """

    quality: int
    easy: int
    upper: int | None = None
    legs: int | None = None
    full: int | None = None
    long_day: Literal[5] | None = None

    @model_validator(mode="after")
    def _check(self) -> WeekLayout:
        days = [
            d for d in (self.quality, self.easy, self.upper, self.legs, self.full) if d is not None
        ]
        if any(d not in TRAINING_WEEKDAYS for d in days) or len(set(days)) != len(days):
            raise ValueError("run and gym days must be different days from Sunday to Thursday")
        return self

    def role_on(self, weekday: int) -> GymRole | None:
        roles: dict[int | None, GymRole] = {
            self.upper: "upper",
            self.legs: "legs",
            self.full: "full",
        }
        return roles.get(weekday)


class TrainingDays(BaseModel):
    """The athlete's marks for Sunday to Thursday (an input, never stored): two run days."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sun: DayMark
    mon: DayMark
    tue: DayMark
    wed: DayMark
    thu: DayMark

    @model_validator(mode="after")
    def _two_runs(self) -> TrainingDays:
        if list(self.weekday_marks().values()).count("run") != 2:
            raise ValueError("choose exactly two run days")
        return self

    def weekday_marks(self) -> dict[int, DayMark]:
        """Sunday first, as the program week runs."""
        return {6: self.sun, 0: self.mon, 1: self.tue, 2: self.wed, 3: self.thu}

    def as_dict(self) -> dict[str, DayMark]:
        return {"sun": self.sun, "mon": self.mon, "tue": self.tue, "wed": self.wed, "thu": self.thu}

    @classmethod
    def from_layout(cls, layout: WeekLayout | None) -> TrainingDays:
        if layout is None:
            return DEFAULT_DAYS
        keys = {6: "sun", 0: "mon", 1: "tue", 2: "wed", 3: "thu"}
        marks: dict[str, DayMark] = dict.fromkeys(keys.values(), "off")
        for d in (layout.quality, layout.easy):
            marks[keys[d]] = "run"
        for g in (layout.upper, layout.legs, layout.full):
            if g is not None:
                marks[keys[g]] = "gym"
        return cls.model_validate(marks)


DEFAULT_DAYS = TrainingDays(sun="gym", mon="run", tue="gym", wed="run", thu="gym")


class ProgramWeek(_M):
    week: int
    start: date
    end: date
    phase: str
    monday: str
    monday_km: float | None
    wednesday: str
    wednesday_km: float | None
    long: str
    long_km: float | None
    total_km: float | None
    layout: WeekLayout | None = None  # None: today's fixed week (Mon quality, Wed easy, ...)


class RaceDay(_M):
    date: date
    plan: str


class StrategyRow(_M):
    segment: str
    pace: str
    guidance: str


class GymExercise(_M):
    name: str
    sets: str
    focus: str = ""


class StrengthWorkout(_M):
    key: str
    name: str
    weekday: int  # Monday = 0 ... Sunday = 6
    exercises: list[GymExercise] = []


class StrengthVolume(_M):
    weeks: tuple[int, int]
    upper: str
    lower: str


class PlanOrigin(_M):
    """How a generated plan was made (v3-2), so it can be rebuilt from any week.

    None for a hand-written plan. `weekly_km`/`long_km` are the starting point the plan was
    built from; `vdot`/`as_of` move when a re-plan updates the paces.
    """

    version: str
    distance: str
    goal_time: str | None = None
    weekly_km: float
    long_km: float
    vdot: float
    vdot_source: str
    as_of: date
    gym: str = "generated"  # "generated" or "kept" (the athlete's own workouts)


class Program(_M):
    title: str
    race: Race
    start_date: date
    notes: list[str] = []
    weekly_structure: list[StructureDay] = []
    paces: list[PaceZone] = []
    blocks: list[Block] = []
    weeks: list[ProgramWeek]
    race_week: list[RaceDay] = []
    race_strategy: list[StrategyRow] = []
    race_note: str | None = None
    success_signs: list[str] = []
    strength_workouts: list[StrengthWorkout] = []
    strength_volume: list[StrengthVolume] = []
    strength_notes: list[str] = []
    origin: PlanOrigin | None = None

    def week_for(self, day: date) -> ProgramWeek | None:
        return next((w for w in self.weeks if w.start <= day <= w.end), None)

    def block_for(self, week: ProgramWeek) -> Block | None:
        return next((b for b in self.blocks if b.weeks[0] <= week.week <= b.weeks[1]), None)

    def pace_range(self, zone_prefix: str) -> tuple[float, float] | None:
        """(fast, slow) seconds per km for a pace zone such as 'Easy', or None."""
        zone = next((z for z in self.paces if z.type.lower().startswith(zone_prefix.lower())), None)
        if zone is None:
            return None
        parts = zone.pace.replace("/km", "").strip().split("-")
        try:
            secs = [int(p.split(":")[0]) * 60 + int(p.split(":")[1]) for p in parts if ":" in p]
        except ValueError:
            return None
        return (min(secs), max(secs)) if len(secs) == 2 else None

    def strength_workout(self, weekday: int) -> StrengthWorkout | None:
        return next((w for w in self.strength_workouts if w.weekday == weekday), None)

    def strength_workout_on(self, day: date) -> StrengthWorkout | None:
        """The gym workout for a date: by weekday, or on a chosen-days week by its role."""
        week = self.week_for(day)
        race_week = any(r.date == day for r in self.race_week)
        if week is None or week.layout is None or race_week:
            return self.strength_workout(day.weekday())
        role = week.layout.role_on(day.weekday())
        return self.strength_workout(ROLE_WEEKDAY[role]) if role else None

    def strength_volume_for(self, week: ProgramWeek) -> StrengthVolume | None:
        return next(
            (v for v in self.strength_volume if v.weeks[0] <= week.week <= v.weeks[1]), None
        )

    @property
    def peak_long_run(self) -> tuple[float, date] | None:
        """Longest planned long run before race week, and the end of its week."""
        candidates = [
            w for w in self.weeks if w.long_km and w.end < self.race.date - timedelta(days=6)
        ]
        if not candidates:
            return None
        peak = max(candidates, key=lambda w: (w.long_km or 0, -w.week))
        return float(peak.long_km or 0), peak.end


@dataclass(frozen=True)
class DaySession:
    date: date
    kind: SessionKind
    title: str
    detail: str
    km: float | None
    flexible: bool = False  # Friday/Saturday: long run on one day, rest on the other
    from_calendar: bool = False  # True when the athlete's calendar defined this day
    gym_role: GymRole | None = None  # on gym days: upper / legs / full


GYM_NAMES: dict[GymRole, str] = {
    "upper": "Gym: Upper body",
    "legs": "Gym: Leg day",
    "full": "Gym: Full body",
}


_STRENGTH_DAYS = {
    6: "Gym: Upper body",
    1: "Gym: Lower body",
    3: "Gym: Upper hypertrophy + leg strengthening",
}


def _run_kind(text: str, default: SessionKind) -> SessionKind:
    low = text.lower()
    if "test" in low:
        return "test"
    if any(t in low for t in ("warm-up", "sprint", " at ", "x4", "x1")) and default == "quality":
        return "quality"
    return "easy" if "easy" in low and "warm-up" not in low else default


def is_test_week(week: ProgramWeek) -> bool:
    return _run_kind(week.wednesday, "easy") == "test"


def text_days(week: ProgramWeek) -> tuple[int, int]:
    """The weekdays showing the week's `monday` and `wednesday` texts.

    A 5 km test (the `wednesday` text of a test week) goes on the easy day, unless that day
    is Sunday or Thursday (next to the long run); then it takes the quality day.
    """
    layout = week.layout
    if layout is None:
        return 0, 2
    if is_test_week(week) and layout.easy in (6, 3):
        return layout.easy, layout.quality
    return layout.quality, layout.easy


def _run_session(week: ProgramWeek, day: date, text: Literal["monday", "wednesday"]) -> DaySession:
    if text == "monday":
        kind = _run_kind(week.monday, "quality")
        title = "Quality run" if kind == "quality" else "Run"
        return DaySession(day, kind, title, week.monday, week.monday_km)
    kind = _run_kind(week.wednesday, "easy")
    title = "Test run" if kind == "test" else "Easy run"
    return DaySession(day, kind, title, week.wednesday, week.wednesday_km)


def _long(week: ProgramWeek, day: date) -> DaySession:
    return DaySession(day, "long", "Long run (Fri or Sat)", week.long, week.long_km, flexible=True)


def _layout_session(week: ProgramWeek, layout: WeekLayout, day: date) -> DaySession:
    wd = day.weekday()
    if wd in (4, 5):
        return _long(week, day)
    first, second = text_days(week)
    if wd == first:
        return _run_session(week, day, "monday")
    if wd == second:
        return _run_session(week, day, "wednesday")
    role = layout.role_on(wd)
    if role is not None:
        return DaySession(day, "strength", GYM_NAMES[role], "", None, gym_role=role)
    return DaySession(day, "rest", "Rest day", "", None)


def session_for(program: Program, day: date) -> DaySession:
    race_day = next((r for r in program.race_week if r.date == day), None)
    if race_day is not None:
        kind: SessionKind = (
            "race"
            if day == program.race.date
            else "strength"
            if "strength" in race_day.plan.lower() or "activation" in race_day.plan.lower()
            else "easy"
            if "easy" in race_day.plan.lower() and " at " not in race_day.plan
            else "quality"
        )
        role = FIXED_GYM_ROLES.get(day.weekday()) if kind == "strength" else None
        return DaySession(day, kind, "Race week", race_day.plan, None, gym_role=role)
    week = program.week_for(day)
    if week is None:
        return DaySession(day, "none", "Outside the program", "", None)
    if week.layout is not None:
        return _layout_session(week, week.layout, day)
    wd = day.weekday()  # Monday = 0 ... Sunday = 6
    if wd in _STRENGTH_DAYS:
        # No filler detail: the title says it all (UX audit COPY-02).
        return DaySession(
            day, "strength", _STRENGTH_DAYS[wd], "", None, gym_role=FIXED_GYM_ROLES[wd]
        )
    if wd == 0:
        return _run_session(week, day, "monday")
    if wd == 2:
        return _run_session(week, day, "wednesday")
    return _long(week, day)


def week_sessions(program: Program, week: ProgramWeek) -> list[DaySession]:
    days = (week.end - week.start).days + 1
    return [session_for(program, week.start + timedelta(days=i)) for i in range(days)]


def load_program(path: Path) -> Program | None:
    if not path.is_file():
        return None
    try:
        return Program.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError) as exc:
        log.warning("could not load training program %s: %s", path, type(exc).__name__)
        return None
