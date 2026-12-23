"""Plan-change proposals for the phone app (v2-3c): find, list, dismiss, preview, apply.

The rules live in `engine.proposals` (pure). This module stores what they found in the
`proposals` table, so a proposal the athlete dismissed or applied never comes back, and one
that no longer applies (the situation changed, or its day passed) expires.

Applying is the normal calendar write path: `preview()` reads that day's calendar
(read-only) and returns a `calendar_write.Preview` with a single run event changed; the
athlete sees it and clicks; `calendar_write.apply` writes it. Nothing is written to the
calendar from here, and the engine never gets a write path.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from coach.calendar_plan import diff, event_for_change
from coach.config import Settings
from coach.db import connect, migrate
from coach.db.connection import DbTarget
from coach.db.repositories import AuditLogRepository, ProposalRepository
from coach.engine.proposals import Proposal, propose
from coach.program import DaySession, Program
from coach.services import calendar_write
from coach.services.today import load_state
from coach.session_face import hills
from coach.week_plan import build_week_plan

__all__ = ["ProposalError", "dismiss", "find", "mark_applied", "preview", "refresh"]


class ProposalError(RuntimeError):
    pass


def find(db_path: DbTarget, tz: ZoneInfo, program: Program, today: date) -> list[Proposal]:
    """What the rules propose right now (reads only)."""
    state = load_state(db_path, tz, today)
    data = state.data
    view = build_week_plan(program, data.activities, state.safety, today, data.planned, data.injury)
    if view is None:
        return []
    return propose(program, view, state.safety, data.feedback, data.activities, today)


def _drawn(day: date, change: dict[str, Any], program: Program | None) -> dict[str, Any]:
    """A proposal's session with its hills, for the small before/after drawing (Horizon)."""
    # "13 km easy (capped from 15 km)": the words after the session are for the reader.
    detail = re.sub(r"\s*\(.*$", "", change["detail"] or "")
    s = DaySession(day, change["kind"], change["title"], detail, change["km"])
    return {**change, "hills": hills(s, program) if program is not None else None}


def _public(row: dict[str, Any], program: Program | None) -> dict[str, Any]:
    day = date.fromisoformat(str(row["day"]))
    return {
        "id": int(row["id"]),
        "rule": row["rule"],
        "date": row["day"],
        "title": row["title"],
        "reason": row["reason"],
        "current": _drawn(day, row["change"]["current"], program),
        "proposed": _drawn(day, row["change"]["proposed"], program),
    }


def refresh(
    db_path: DbTarget, tz: ZoneInfo, program: Program | None, today: date
) -> list[dict[str, Any]]:
    """Store new proposals, expire stale ones, and return the pending ones (oldest day first)."""
    found = find(db_path, tz, program, today) if program is not None else []
    conn = connect(db_path)
    try:
        migrate(conn)
        repo = ProposalRepository(conn)
        for p in found:
            repo.add_if_new(p.key, p.rule, p.day, p.title, p.reason, p.change())
        repo.expire_except({p.key for p in found}, today)
        return [_public(r, program) for r in repo.pending()]
    finally:
        conn.close()


def _pending(conn: Any, proposal_id: int) -> dict[str, Any]:
    row = ProposalRepository(conn).get(proposal_id)
    if row is None or row["status"] != "pending":
        raise ProposalError("That suggestion is no longer open.")
    return row


def dismiss(db_path: DbTarget, proposal_id: int) -> None:
    conn = connect(db_path)
    try:
        migrate(conn)
        row = _pending(conn, proposal_id)
        if not ProposalRepository(conn).set_status(proposal_id, "dismissed"):
            raise ProposalError("That suggestion is no longer open.")
        AuditLogRepository(conn).record(
            "user",
            "proposal_dismissed",
            "proposal",
            str(proposal_id),
            details={"rule": row["rule"]},
        )
    finally:
        conn.close()


def preview(
    db_path: DbTarget,
    settings: Settings,
    program: Program,
    proposal_id: int,
    *,
    service: Any = None,
) -> calendar_write.Preview:
    """The calendar change for one pending proposal: that day's run event, updated in place.

    Keeps the time of the run event already in the calendar (06:00-07:00 if there is none).
    """
    conn = connect(db_path)
    try:
        migrate(conn)
        row = _pending(conn, proposal_id)
    finally:
        conn.close()
    day = date.fromisoformat(row["day"])
    tz = settings.tz
    existing = calendar_write.existing_events(settings, day, day, service=service)
    runs = sorted((e for e in existing if e.category == "run"), key=lambda e: e.start)
    if runs:
        start, end = runs[0].start, runs[0].end
    else:
        start = datetime.combine(day, time(6, 0), tzinfo=tz)
        end = start + timedelta(hours=1)
    planned = event_for_change(program, day, row["change"]["proposed"], start, end)
    return calendar_write.Preview(
        settings.google_calendar_write_id, day, day, diff([planned], existing)
    )


def mark_applied(db_path: DbTarget, proposal_id: int) -> bool:
    conn = connect(db_path)
    try:
        migrate(conn)
        return ProposalRepository(conn).set_status(proposal_id, "applied")
    finally:
        conn.close()
