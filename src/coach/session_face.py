"""Horizon (v4): a planned session as the top of the Today screen (pure).

A short title ("6 × 400 m"), the line under it ("at 5:10-5:20 per km, 7 km in all"), the plan's
own words, and the *hills*: the session as a row of efforts, which the app draws as a skyline.

The hills come from `workout_file.parse`, so they only exist for a text that is read exactly.
Anything else has `hills: None` (the app draws plain ground) and keeps its full text: nothing is
guessed. The order, the number and the effort of the hills are the plan's; their widths are
approximate (a cool-down "until you're done" has no length), so the app never puts a scale on them.
"""

from __future__ import annotations

import re
from typing import Any

from coach.program import DaySession, Program, StrengthWorkout
from coach.workout_file import Repeat, Step, parse

EASY_CUE = "Effort 2-3 of 10: you can talk in full sentences."
FALLBACK_PACE_S = 360.0  # only for the width of a hill whose pace the plan doesn't give
OPEN_S = {"cooldown": 360.0, "recovery": 40.0}  # nominal width of a step with no length
PLAIN_S = 1800.0  # an easy run with no distance in the plan

Hill = dict[str, Any]  # {"effort": "easy" | "steady" | "hard" | "rest", "weight": seconds}


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _seconds(step: Step, easy: tuple[float, float] | None) -> float:
    if step.kind == "open" or step.value is None:
        return OPEN_S.get(step.intensity, 60.0)
    if step.kind == "time":
        return step.value
    pace = step.pace or easy
    return step.value / 1000 * (sum(pace) / 2 if pace else FALLBACK_PACE_S)


def hills(s: DaySession, program: Program) -> list[Hill] | None:
    """The efforts of a run in order, or None when its text can't be read exactly.

    An easy run is one low hill whatever its text says (its extras stay in the note)."""
    easy = program.pace_range("Easy")
    blocks = parse(s, program)
    if blocks is None:
        if s.kind not in ("easy", "cross"):
            return None
        pace = sum(easy) / 2 if easy else FALLBACK_PACE_S
        return [{"effort": "easy", "weight": round(s.km * pace if s.km else PLAIN_S)}]
    out: list[Hill] = []
    for b in blocks:
        if isinstance(b, Step):
            hard = b.name == "Test"
            paced = b.intensity == "active" and b.pace is not None and b.pace != easy
            effort = "hard" if hard else "steady" if paced else "easy"
            out.append({"effort": effort, "weight": round(_seconds(b, easy))})
            continue
        for _ in range(b.times):
            for step in b.steps:
                effort = "rest" if step.intensity == "recovery" else "hard"
                out.append({"effort": effort, "weight": round(_seconds(step, easy))})
    return out


def target_text(detail: str) -> str | None:
    """The pace in the plan's own words: "at 5:10-5:20 per km", "at HMP"."""
    m = re.search(r"\bat\s+(.+?)(?=\s+with\b|\s*[,+;]|\.?\s*$)", detail)
    if m is None:
        return None
    pace = m.group(1).replace("/km", "").strip()
    if not re.search(r"\d:\d{2}|HMP|10KP|MP", pace):
        return None
    return f"at {pace}" + ("" if re.search(r"[A-Za-z]", pace) else " per km")


def _tidy(text: str) -> str:
    return re.sub(r"(\d)\s*x\s*(?=\d)", r"\1 × ", text)


def _run_title(s: DaySession, program: Program) -> tuple[str, str | None]:
    blocks = parse(s, program) or []
    total = f"{s.km:g} km in all" if s.km else None
    easy = program.pace_range("Easy")
    if s.kind in ("easy", "long"):
        word = "long" if s.kind == "long" else "easy"
        title = f"{s.km:g} km {word}" if s.km else f"{word.capitalize()} run"
        paced = [b for b in blocks if isinstance(b, Step) and b.pace not in (None, easy)]
        if paced:  # "12 km easy, then 3 km at 5:35-5:45"
            body = s.detail.split(";")[0].split(":", 1)[-1] if ": " in s.detail else s.detail
            return title, ", then ".join(p.strip().rstrip(".") for p in body.split("+"))
        return title, f"{_clock(easy[0])} to {_clock(easy[1])} per km" if easy else None
    if s.kind == "test":
        test = next((b for b in blocks if isinstance(b, Step) and b.name == "Test"), None)
        if test is not None and test.value:
            return f"{test.value / 1000:g} km test", total
        return "Test run", total
    repeats = [b for b in blocks if isinstance(b, Repeat)]
    paced_steps = [
        b for b in blocks if isinstance(b, Step) and b.intensity == "active" and b.pace != easy
    ]
    if len(repeats) == 1 and not paced_steps:
        work = repeats[0].steps[0]
        size = f"{work.value:g} s" if work.name in ("Sprint", "Stride") else work.name
        what = {"Sprint": "sprints", "Stride": "strides"}.get(work.name) or target_text(s.detail)
        return f"{repeats[0].times} × {size}", ", ".join(x for x in (what, total) if x) or None
    if not repeats and len(paced_steps) == 1:
        sub = ", ".join(x for x in (target_text(s.detail), total) if x)
        return f"{paced_steps[0].name} at pace", sub or None
    return "Quality run", total


_ROLES = {"upper": ("upper",), "legs": ("leg", "lower"), "full": ("full", "hypertrophy")}


def _role(text: str) -> set[str]:
    low = text.lower()
    return {role for role, words in _ROLES.items() if any(w in low for w in words)}


def _workout(s: DaySession, program: Program) -> StrengthWorkout | None:
    """That day's gym workout, unless the calendar's own title names a different one."""
    if s.title == "Race week":
        return None
    w = program.strength_workout_on(s.date)
    if w is None:
        return None
    if s.from_calendar and _role(s.title) and _role(w.name) and not _role(s.title) & _role(w.name):
        return None
    return w


def lifts(s: DaySession, program: Program) -> list[dict[str, Any]] | None:
    """The exercises and their sets; `layers` is the number of sets, None if it isn't given."""
    w = _workout(s, program) if s.kind == "strength" else None
    if w is None or not w.exercises:
        return None
    out = []
    for e in w.exercises:
        m = re.match(r"\s*(\d{1,2})\s*[x×]", e.sets)
        out.append(
            {
                "name": e.name,
                "sets": _tidy(e.sets.replace("×", "x")),
                "layers": int(m.group(1)) if m and 1 <= int(m.group(1)) <= 10 else None,
                "focus": e.focus or None,
            }
        )
    return out


def face(s: DaySession, program: Program, *, ease: bool = False, cue: str = "") -> dict[str, Any]:
    """The top of Today for a planned session. `ease`: the safety rules turned a quality
    session into an easy run; the plan stays visible as `planned_hills`."""
    out: dict[str, Any] = {
        "title": s.title,
        "sub": None,
        "note": _tidy(s.detail) or None,
        "cue": cue or None,
        "hills": None,
        "planned_hills": None,
        "lifts": None,
        "reps": None,
        "eased": False,
    }
    more = re.search(r"\+ \d+ more$", s.title)
    if s.kind == "rest":
        out |= {"title": "Rest day", "note": None}
    elif s.kind == "strength":
        out["lifts"] = lifts(s, program)
        name = re.sub(r"^Gym(:| –)?\s*", "", s.title.removesuffix(more.group(0) if more else ""))
        name = name.strip()
        count = f"{len(out['lifts'])} exercises" if out["lifts"] else None
        if name and len(name) <= 8:
            out |= {"title": f"Gym, {name.lower()}", "sub": count}
        else:
            out |= {"title": "Gym", "sub": name or count}
        if out["note"] and out["note"].lower() in (s.title.lower(), name.lower()):
            out["note"] = None
    elif s.kind == "race":
        out |= {"title": "Race day", "sub": f"{program.race.name}, {program.race.distance_km:g} km"}
    elif s.kind == "cross":
        out |= {"sub": out["note"], "note": None, "hills": hills(s, program)}
        out["title"] = "Cross-training"
    else:
        title, sub = _run_title(s, program)
        out |= {"title": title, "sub": _tidy(sub) if sub else None, "hills": hills(s, program)}
        if s.kind in ("easy", "long"):
            out["cue"] = EASY_CUE
        plain = {f"{s.km:g} km easy", f"{s.km:g} km easy."} if s.km else set()
        said = s.detail in plain or (
            s.kind == "long" and ", then " in (sub or "") and ";" not in s.detail
        )
        if said:
            out["note"] = None
        if ease and s.kind in ("quality", "test"):
            out |= {
                "title": "Run easy",
                "sub": f"instead of {'the ' if title[0].isdigit() else 'your '}{title[0].lower()}"
                f"{title[1:]}",
                "note": f"Planned: {out['note']}" if out["note"] else None,
                "cue": EASY_CUE,
                "hills": [{"effort": "easy", "weight": PLAIN_S}],
                "planned_hills": out["hills"],
                "eased": True,
            }
    if more:
        out["note"] = " ".join(x for x in (out["note"], f"({more.group(0)} in your calendar)") if x)
    return out


def done_face(
    facts: dict[str, Any],
    intervals: dict[str, Any] | None,
    session: DaySession | None,
) -> dict[str, Any]:
    """The top of Today after a workout: what was done, from the recording only."""
    out: dict[str, Any] = {
        "title": "Done",
        "sub": None,
        "note": None,
        "cue": None,
        "hills": None,
        "planned_hills": None,
        "lifts": None,
        "reps": None,
        "eased": False,
    }
    minutes, km = facts.get("duration_min"), facts.get("distance_km")
    time = f"{minutes:.0f} min" if minutes else None
    if facts.get("family") == "strength":
        return out | {"title": time or "Gym done", "sub": "in the gym"}
    if facts.get("family") != "run":
        return out | {"title": time or "Done", "sub": "of cross-training"}
    reps = (intervals or {}).get("reps") or []
    if len(reps) >= 2:
        paces = [float(r["pace_s"]) for r in reps]
        sub = f"per km across {len(reps)} reps."
        if session is not None and session.kind == "quality" and (t := target_text(session.detail)):
            sub += f" The target was {t.removeprefix('at ').removesuffix(' per km')}."
        return out | {
            "title": _clock(sum(paces) / len(paces)),
            "sub": sub,
            "reps": [
                {"label": _clock(r["time_s"]), "pace_s": r["pace_s"], "weight": r["time_s"]}
                for r in reps
            ],
        }
    pace = facts.get("pace_s_per_km")
    parts = [f"in {time}" if time else None, f"{_clock(pace)} per km" if pace else None]
    return out | {
        "title": f"{km:.1f} km" if km else time or "Run done",
        "sub": ", ".join(p for p in parts if p) or None,
        "hills": [{"effort": "easy", "weight": PLAIN_S}],
    }
