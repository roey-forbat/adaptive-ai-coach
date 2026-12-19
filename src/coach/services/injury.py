"""v3-7: the athlete's injury period: read, save, end early, cancel (engine.injury rules).

The only writer is the athlete, from the app. Dates are the athlete's local dates.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any

from coach.db import connect, migrate
from coach.db.connection import DbTarget, db_exists, has_column
from coach.db.repositories import InjuryRepository
from coach.engine.injury import MAX_DAYS, RETURN_SHARES, InjuryPeriod, summary

log = logging.getLogger(__name__)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
MAX_PAST_DAYS = 60  # an injury that started earlier than this is entered from today


class InjuryError(ValueError):
    """The dates can't be saved; the message says why, in plain words."""


def _period(row: dict[str, Any] | None) -> InjuryPeriod | None:
    if row is None:
        return None
    return InjuryPeriod(
        date.fromisoformat(row["start_date"]),
        date.fromisoformat(row["end_date"]),
        row["note"],
        int(row["id"]),
    )


def from_conn(conn: Any) -> InjuryPeriod | None:
    """The active period from an open connection (None before the migration)."""
    if not has_column(conn, "injury_periods", "id"):
        return None
    return _period(InjuryRepository(conn).latest())


def current(target: DbTarget, today: date) -> InjuryPeriod | None:
    """The active period while it still matters (until the return weeks end), else None."""
    if not db_exists(target):
        return None
    conn = connect(target, read_only=True)
    try:
        period = from_conn(conn)
    finally:
        conn.close()
    return period if period is not None and period.relevant(today) else None


def validate(start: date, end: date, today: date) -> None:
    if end < start:
        raise InjuryError("The return date must be on or after the first injured day.")
    if start < today - timedelta(days=MAX_PAST_DAYS):
        raise InjuryError(f"Start no more than {MAX_PAST_DAYS} days back.")
    if end < today:
        raise InjuryError("The expected return date is already past; choose today or later.")
    if (end - start).days + 1 > MAX_DAYS:
        raise InjuryError(
            f"That's more than {MAX_DAYS} days: set a shorter period and extend it later, or "
            "make a new plan."
        )


def save(target: DbTarget, start: date, end: date, note: str, today: date) -> InjuryPeriod:
    validate(start, end, today)
    note = " ".join(_CONTROL.sub(" ", note or "").split())[:120]
    conn = connect(target)
    try:
        migrate(conn)
        repo = InjuryRepository(conn)
        latest = _period(repo.latest())
        keep = latest.id if latest is not None and latest.relevant(today) else None
        period_id = repo.save(start.isoformat(), end.isoformat(), note, keep)
    finally:
        conn.close()
    log.info("injury period saved (id %s, %s days)", period_id, (end - start).days + 1)
    return InjuryPeriod(start, end, note, period_id)


def back(target: DbTarget, today: date) -> InjuryPeriod:
    """Back earlier than expected: the return weeks start today."""
    period = current(target, today)
    if period is None or period.phase(today) != ("injured", 0):
        raise InjuryError("There's no injury period running today.")
    end = max(period.start, today - timedelta(days=1))
    if end == period.start and today == period.start:
        raise InjuryError("The injury started today; cancel it instead.")
    conn = connect(target)
    try:
        InjuryRepository(conn).save(
            period.start.isoformat(), end.isoformat(), period.note, period.id
        )
    finally:
        conn.close()
    return InjuryPeriod(period.start, end, period.note, period.id)


def cancel(target: DbTarget, today: date) -> bool:
    period = current(target, today)
    if period is None or period.id is None:
        return False
    conn = connect(target)
    try:
        return InjuryRepository(conn).cancel(period.id)
    finally:
        conn.close()


def view(period: InjuryPeriod | None, today: date) -> dict[str, Any]:
    """GET /api/injury, mirrored by web/src/lib/types.ts `Injury`."""
    if period is None:
        return {"period": None, "max_days": MAX_DAYS}
    found = period.phase(today)
    return {
        "period": {
            "start": period.start.isoformat(),
            "end": period.end.isoformat(),
            "note": period.note or None,
            "return_end": period.return_end.isoformat(),
            "phase": found[0] if found else "upcoming",
            "return_week": found[1] if found and found[0] == "return" else None,
            "summary": summary(period, today),
            "can_end_today": found is not None and found[0] == "injured" and period.start < today,
        },
        "return_shares": list(RETURN_SHARES),
        "max_days": MAX_DAYS,
    }
