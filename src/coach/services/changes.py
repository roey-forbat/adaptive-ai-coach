"""v3-7: "after your changes" on the Coach screen: each recent approved change, and the same
numbers in the week before and after it (analytics.before_after). Read-only.

The coach chat's calendar edits are not listed: the app's database keeps no record of them
(the calendar event's description does).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from coach.analytics.before_after import WINDOW, BeforeAfter, compare
from coach.db import connect
from coach.db.connection import DbTarget, db_exists
from coach.db.read_models import changes_frame
from coach.services.dashboard import DashboardData
from coach.timeutil import from_db

LOOKBACK_DAYS = 42
MAX_CHANGES = 4
LABEL = {
    "plan": "Plan changed",
    "suggestion": "Coach suggestion applied",
    "injury": "Injury period",
}


def _day(kind: str, at: str, tz: ZoneInfo) -> date | None:
    try:
        return date.fromisoformat(at) if kind == "injury" else from_db(at).astimezone(tz).date()
    except (TypeError, ValueError):
        return None


def recent(target: DbTarget, tz: ZoneInfo, today: date) -> list[tuple[date, str, str]]:
    """(day, kind, title) of the changes in the last LOOKBACK_DAYS, newest first."""
    if not db_exists(target):
        return []
    conn = connect(target, read_only=True)
    try:
        frame = changes_frame(conn)
    finally:
        conn.close()
    out: list[tuple[date, str, str]] = []
    for kind, title, at in frame.itertuples(index=False):
        day = _day(str(kind), str(at), tz)
        if day is not None and today - timedelta(days=LOOKBACK_DAYS) <= day <= today:
            out.append((day, str(kind), str(title or "").strip()[:160]))
    out.sort(key=lambda c: c[0], reverse=True)
    seen: set[tuple[date, str]] = set()
    unique = []
    for c in out:  # one entry per day and kind (an update and its undo on one day)
        if (c[0], c[1]) not in seen:
            seen.add((c[0], c[1]))
            unique.append(c)
    return unique[:MAX_CHANGES]


def _metric_view(r: BeforeAfter) -> list[dict[str, Any]]:
    return [
        {
            "key": m.key,
            "label": m.label,
            "unit": m.unit,
            "before": m.before,
            "after": m.after,
            "better": m.better,
        }
        for m in r.metrics
        if m.before is not None or m.after is not None
    ]


def build_changes(
    target: DbTarget, tz: ZoneInfo, data: DashboardData, today: date
) -> list[dict[str, Any]]:
    """Mirrored by web/src/lib/types.ts `ChangeEffect`."""
    out = []
    empty = pd.DataFrame(columns=["date"])
    for day, kind, title in recent(target, tz, today):
        r = compare(
            day,
            today,
            data.activities,
            data.wellness if not data.wellness.empty else empty,
            data.feedback if not data.feedback.empty else empty,
        )
        out.append(
            {
                "day": day.isoformat(),
                "kind": kind,
                "label": LABEL.get(kind, kind),
                "title": title or None,
                "days_after": r.days_after,
                "window": WINDOW,
                "status": r.status,
                "metrics": _metric_view(r),
            }
        )
    return out
