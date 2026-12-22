"""v3-8b: what was lifted, per exercise over time (pure).

Garmin gives one summary per exercise and session: sets, reps, the top weight and the volume.
An exercise counts as done only when it has reps, or lasted long enough per set to be a timed
hold; a set skipped on the watch keeps its planned weight, so a weight alone proves nothing.

The 1RM estimate is on the low side by design. It needs every rep at the same weight; then at
least one set had the average number of reps (rounded up), and Epley's formula is applied to
that set. Over MAX_1RM_REPS the formula is unreliable, so there is no estimate.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

WARM_UP = "WARM_UP"
MIN_HOLD_S = 10.0  # per set, for an exercise without reps (a plank)
MAX_1RM_REPS = 10
SAME_WEIGHT_SESSIONS = 4  # from here the app asks whether the weight is still right
COLUMNS = ["session_id", "date", "category", "exercise", "sets", "reps", "max_kg", "volume_kg",
           "duration_s"]  # fmt: skip


def label(category: str, exercise: str | None) -> str:
    """Garmin's code as words: TRAP_BAR_DEADLIFT -> Trap bar deadlift."""
    text = (exercise or category).replace("_", " ").strip().lower().replace("rdl", "RDL")
    return text[:1].upper() + text[1:]


def done(exercises: pd.DataFrame) -> pd.DataFrame:
    """The rows that were really trained: no warm-ups, no skipped sets."""
    per_set = exercises["duration_s"].astype(float).fillna(0) / exercises["sets"]
    trained = (exercises["reps"] > 0) | (per_set >= MIN_HOLD_S)
    return exercises[trained & (exercises["category"] != WARM_UP)]


def from_sets(sets: pd.DataFrame) -> pd.DataFrame:
    """Logged sets (demo data) in the same shape as Garmin's summaries."""
    work = sets[~sets["is_warmup"]]
    if work.empty:
        return pd.DataFrame(columns=COLUMNS)
    work = work.assign(volume_kg=work["reps"] * work["load_kg"].astype(float).fillna(0))
    out = (
        work.groupby(["session_id", "date", "exercise"], sort=False)
        .agg(
            sets=("reps", "size"),
            reps=("reps", "sum"),
            max_kg=("load_kg", "max"),
            volume_kg=("volume_kg", "sum"),
        )
        .reset_index()
    )
    return out.assign(category="", duration_s=None)[COLUMNS]


def one_rep_max(sets: int, reps: int, max_kg: float | None, volume_kg: float) -> float | None:
    if not max_kg or sets < 1 or reps < 1 or abs(volume_kg - reps * max_kg) > 0.01 * volume_kg:
        return None
    best = math.ceil(reps / sets)
    if best > MAX_1RM_REPS:
        return None
    return max_kg if best == 1 else max_kg * (1 + best / 30)


def progress(exercises: pd.DataFrame, start: Any, end: Any) -> list[dict[str, Any]]:
    """Each exercise trained in [start, end], the most often trained first."""
    if exercises.empty:
        return []
    window = exercises[
        (exercises["date"] >= pd.Timestamp(start)) & (exercises["date"] <= pd.Timestamp(end))
    ]
    rows = done(window)
    if rows.empty:
        return []
    names = [label(str(c), e if isinstance(e, str) else None) for c, e in
             zip(rows["category"], rows["exercise"], strict=True)]  # fmt: skip
    rows = rows.assign(name=names)
    out: list[dict[str, Any]] = []
    for name, group in rows.groupby("name", sort=True):
        points: list[dict[str, Any]] = []
        for day, g in group.groupby("date", sort=True):
            weights = g["max_kg"].astype(float).dropna()
            top = float(weights.max()) if len(weights) else None
            sets, reps = int(g["sets"].sum()), int(g["reps"].sum())
            volume = float(g["volume_kg"].sum())
            rm = one_rep_max(sets, reps, top, volume)
            points.append(
                {
                    "date": pd.Timestamp(str(day)).date().isoformat(),
                    "sets": sets,
                    "reps": reps or None,
                    "weight_kg": round(top, 1) if top else None,
                    "volume_kg": round(volume) if volume else None,
                    "one_rm_kg": round(rm, 1) if rm else None,
                }
            )
        same = 0
        for p in reversed(points):
            if p["weight_kg"] is None or p["weight_kg"] != points[-1]["weight_kg"]:
                break
            same += 1
        out.append(
            {
                "name": str(name),
                "weighted": any(p["weight_kg"] for p in points),
                "points": points,
                "same_weight_sessions": same if same >= SAME_WEIGHT_SESSIONS else None,
            }
        )
    return sorted(out, key=lambda e: (-len(e["points"]), e["name"]))
