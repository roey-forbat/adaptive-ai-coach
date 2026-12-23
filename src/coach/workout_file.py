"""v3-7: a planned run as a workout file for a Garmin watch (FIT, written with Garmin's SDK).

The Personal API is read-only, so the file is downloaded and copied to the watch by the athlete
(USB: GARMIN/NewFiles). Only sessions whose text can be read exactly become a file: "8 km easy",
"7 km: 2 km warm-up, 6x400 m at 5:10-5:20 with 200 m jog, cool-down", "12 km: 6 km easy +
4 km at HMP + 2 km easy", "5 km easy + 6x20 s strides", "2 km warm-up + 5 km test + 1.5 km
cool-down". Anything else (a race, hill sprints) gets no file: nothing is guessed. A step with
no length in the text (a cool-down, the walk back after a stride) ends with the lap button.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from garmin_fit_sdk import Encoder, Profile

from coach.program import DaySession, Program

RUN_KINDS = ("easy", "long", "quality", "test")
SINGLE_PACE_S = 5  # "at 5:00 /km" becomes 4:55-5:05
MAX_STEPS = 40

Intensity = Literal["warmup", "active", "recovery", "cooldown"]


@dataclass(frozen=True)
class Step:
    name: str
    intensity: Intensity
    kind: Literal["distance", "time", "open"]
    value: float | None  # metres or seconds
    pace: tuple[float, float] | None = None  # (fast, slow) s/km


@dataclass(frozen=True)
class Repeat:
    steps: list[Step]
    times: int


Block = Step | Repeat

_CLOCK = r"\d{1,2}:\d{2}"
_PACE = re.compile(rf"^~?({_CLOCK})(?:\s*-\s*({_CLOCK}))?(?:\s*/km)?$")
_KM = r"(\d+(?:\.\d+)?)\s*km"


def _secs(clock: str) -> int:
    m, s = clock.split(":")
    return int(m) * 60 + int(s)


def _pace(text: str, program: Program) -> tuple[float, float] | Literal[False] | None:
    """(fast, slow) s/km; None for no target; False when the text isn't a pace we know."""
    text = text.strip()
    m = re.match(r"^([A-Za-z]+)\s*\((.+)\)$", text)  # "HMP (5:13-5:18)"
    if m:
        text = m.group(2)
    elif re.fullmatch(r"[A-Za-z]+", text):  # "HMP": the plan's own zone
        zone = next((z for z in program.paces if z.type.split()[0] == text), None)
        if zone is None:
            return False
        rng = program.pace_range(zone.type)
        if rng is not None:
            return rng
        text = zone.pace
    text = re.sub(r"\s*\([A-Za-z0-9]+\)$", "", text)  # "4:50-4:55 (10KP)": the zone's name
    m = _PACE.match(text.strip())
    if not m:
        return False
    a = _secs(m.group(1))
    if m.group(2):
        b = _secs(m.group(2))
        return (min(a, b), max(a, b))
    return (a - SINGLE_PACE_S, a + SINGLE_PACE_S)


def _recovery(text: str) -> Step | None:
    m = re.fullmatch(r"(\d+(?::\d{2})?)\s*min\s+(jog|easy|recovery)", text)
    if m:
        v = m.group(1)
        secs = _secs(v) if ":" in v else int(v) * 60
        return Step("Recovery", "recovery", "time", secs)
    m = re.fullmatch(r"(\d+)\s*m\s+(jog|easy|recovery)", text)
    if m:
        return Step("Recovery", "recovery", "distance", int(m.group(1)))
    return None


def _part(text: str, program: Program, easy: tuple[float, float] | None) -> list[Block] | None:
    """One segment of a session text, or None when it can't be read exactly."""
    t = text.strip().rstrip(".")
    if m := re.fullmatch(rf"{_KM}\s+(warm-up|warmup)", t):
        return [Step("Warm-up", "warmup", "distance", float(m.group(1)) * 1000, easy)]
    if m := re.fullmatch(rf"{_KM}\s+(cool-down|cooldown)", t):
        return [Step("Cool-down", "cooldown", "distance", float(m.group(1)) * 1000, easy)]
    if t in ("cool-down", "cooldown"):
        return [Step("Cool-down", "cooldown", "open", None, easy)]
    if m := re.fullmatch(rf"{_KM}\s+(very easy|easy)", t):
        return [Step("Easy", "active", "distance", float(m.group(1)) * 1000, easy)]
    if m := re.fullmatch(r"(\d+)\s*x\s*(\d+)\s*s\s+strides", t):  # recover by feel: lap button
        work = Step("Stride", "active", "time", int(m.group(2)))
        return [Repeat([work, Step("Walk back", "recovery", "open", None)], int(m.group(1)))]
    if m := re.fullmatch(r"(\d+)\s*x\s*(\d+)\s*s\s+sprint\s*/\s*(\d+)\s*s\s+walk", t):
        work = Step("Sprint", "active", "time", int(m.group(2)))
        walk = Step("Walk", "recovery", "time", int(m.group(3)))
        return [Repeat([work, walk], int(m.group(1)))]
    if m := re.fullmatch(rf"{_KM}\s+test", t):
        return [Step("Test", "active", "distance", float(m.group(1)) * 1000)]
    reps = re.fullmatch(
        r"(\d+)\s*x\s*(\d+(?:\.\d+)?)\s*(m|km|min|s)\s+at\s+(.+?)(?:\s+with\s+(.+))?", t
    )
    if reps:
        n, size, unit, pace_text, rest = reps.groups()
        pace = _pace(pace_text, program)
        if pace is False or not 2 <= int(n) <= 30:
            return None
        value = float(size) * {"m": 1, "km": 1000, "min": 60, "s": 1}[unit]
        kind: Literal["distance", "time"] = "distance" if unit in ("m", "km") else "time"
        work = Step(f"{size} {unit}", "active", kind, value, pace)
        if rest is None:
            return [Repeat([work], int(n))]
        recovery = _recovery(rest.strip())
        return [Repeat([work, recovery], int(n))] if recovery else None
    if m := re.fullmatch(rf"{_KM}\s+at\s+(.+)", t):
        pace = _pace(m.group(2), program)
        if pace is False:
            return None
        return [Step(f"{m.group(1)} km", "active", "distance", float(m.group(1)) * 1000, pace)]
    return None


def parse(s: DaySession, program: Program) -> list[Block] | None:
    """The watch steps for a planned run, or None when its text can't be read exactly."""
    if s.kind not in RUN_KINDS:
        return None
    text = (s.detail or "").split(";")[0].strip()  # "18 km easy; practise drinks and gels"
    easy = program.pace_range("Easy")
    head = re.match(rf"^{_KM}:\s*(.+)$", text)  # "7 km: 2 km warm-up, ..., cool-down"
    body = head.group(2) if head else text
    pieces = [p for chunk in body.split("+") for p in chunk.split(",")]
    blocks: list[Block] = []
    for piece in pieces:
        part = _part(piece, program, easy)
        if part is None:
            return None
        blocks += part
    if not blocks or _count(blocks) > MAX_STEPS:
        return None
    return blocks


def _count(blocks: list[Block]) -> int:
    return sum(len(b.steps) + 1 if isinstance(b, Repeat) else 1 for b in blocks)


def _step_mesg(index: int, s: Step) -> dict[str, object]:
    mesg: dict[str, object] = {
        "message_index": index,
        "wkt_step_name": s.name[:15],
        "intensity": s.intensity,
    }
    if s.kind == "distance" and s.value is not None:
        mesg |= {"duration_type": "distance", "duration_value": round(s.value * 100)}
    elif s.kind == "time" and s.value is not None:
        mesg |= {"duration_type": "time", "duration_value": round(s.value * 1000)}
    else:
        mesg |= {"duration_type": "open", "duration_value": 0}
    if s.pace is not None:
        fast, slow = s.pace
        mesg |= {
            "target_type": "speed",
            "target_value": 0,  # a custom range, not a zone
            "custom_target_value_low": round(1000 / slow * 1000),  # m/s x 1000
            "custom_target_value_high": round(1000 / fast * 1000),
        }
    else:
        mesg |= {"target_type": "open", "target_value": 0}
    return mesg


def encode(name: str, blocks: list[Block], created: datetime | None = None) -> bytes:
    """A FIT workout file (Garmin's SDK encoder; fields as in its Profile)."""
    num = Profile["mesg_num"]
    enc = Encoder()
    enc.on_mesg(
        num["FILE_ID"],
        {
            "type": "workout",
            "manufacturer": "development",
            "product": 0,
            "serial_number": 1,
            "time_created": created or datetime.now(UTC),
        },
    )
    enc.on_mesg(
        num["WORKOUT"],
        {"sport": "running", "num_valid_steps": _count(blocks), "wkt_name": name[:30]},
    )
    i = 0
    for b in blocks:
        if isinstance(b, Step):
            enc.on_mesg(num["WORKOUT_STEP"], _step_mesg(i, b))
            i += 1
            continue
        first = i
        for s in b.steps:
            enc.on_mesg(num["WORKOUT_STEP"], _step_mesg(i, s))
            i += 1
        enc.on_mesg(
            num["WORKOUT_STEP"],
            {
                "message_index": i,
                "duration_type": "repeat_until_steps_cmplt",
                "duration_value": first,
                "target_type": "open",
                "target_value": b.times,
            },
        )
        i += 1
    return bytes(enc.close())


def workout_file(s: DaySession, program: Program) -> bytes | None:
    """The FIT file for a planned run, or None when it can't be made exactly."""
    blocks = parse(s, program)
    if blocks is None:
        return None
    return encode(f"{s.date:%a %d %b} {s.title}", blocks)
