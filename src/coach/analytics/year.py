"""v3-8c: the last 12 months of training, day by day (pure).

Days before the first recorded data are "no data", never rest days. No streaks: rest days are
part of the plan, and a streak would reward skipping them.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

WEEKS = 53  # full Monday-to-Sunday columns, so the same weekday a year ago is included


def year_view(activities: pd.DataFrame, data_start: date | None, today: date) -> dict[str, Any]:
    start = today - timedelta(days=today.weekday(), weeks=WEEKS - 1)
    window = activities[
        (activities["date"] >= pd.Timestamp(start)) & (activities["date"] <= pd.Timestamp(today))
    ]
    days: list[dict[str, Any]] = []
    for day, g in window.groupby("date", sort=True):
        seconds = g.groupby("family")["duration_s"].sum()
        km = g.loc[g["family"] == "run", "distance_m"].astype(float).sum() / 1000
        days.append(
            {
                "date": pd.Timestamp(str(day)).date().isoformat(),
                "minutes": round(float(seconds.sum()) / 60),
                "run_min": round(float(seconds.get("run", 0)) / 60),
                "strength_min": round(float(seconds.get("strength", 0)) / 60),
                "other_min": round(float(seconds.get("other", 0)) / 60),
                "run_km": round(km, 1) if km > 0 else None,
            }
        )
    months: dict[str, dict[str, Any]] = {}
    for d in days:
        m = months.setdefault(d["date"][:7], {"month": d["date"][:7], "days": 0, "minutes": 0})
        m["days"] += 1
        m["minutes"] += d["minutes"]
    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "data_from": max(data_start, start).isoformat() if data_start else None,
        "training_days": len(days),
        "hours": round(sum(d["minutes"] for d in days) / 60),
        "days": days,
        "months": list(months.values()),
    }
