"""Plan updates (v3-2c): what the re-plan rules propose, stored until the athlete decides.

`refresh()` re-checks the active plan (engine.replan, read-only) and keeps at most one
pending update: the current one. An update the athlete dismissed or applied never comes
back (unique key); one that no longer applies expires. `apply()` stores the new plan as the
next version (services.program_store) only if the active plan is still the one the update
was computed from. Nothing here runs by itself: the `coach.active_plan` CLI (and, in v3-2d,
the app's buttons) call it. Google Calendar is not touched: the athlete pushes the updated
weeks with the normal preview -> apply flow.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from coach.db import connect, migrate
from coach.db.connection import DbTarget, db_exists
from coach.db.repositories import PlanUpdateRepository
from coach.program import Program
from coach.services import plan_setup, program_store
from coach.timeutil import from_db, utc_now

__all__ = [
    "PlanUpdateError",
    "apply",
    "calendar_range",
    "dismiss",
    "last_applied",
    "refresh",
    "undo",
]

UNDO_DAYS = 7  # an applied update can be undone from the app for this long


class PlanUpdateError(RuntimeError):
    pass


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": int(row["id"]), "created_utc": row["created_utc"], **row["summary"]}


def refresh(target: DbTarget, tz: ZoneInfo, today: date, file: Path) -> list[dict[str, Any]]:
    """Re-check the active plan; store a new update if there is one; return the pending."""
    if not db_exists(target):
        return []
    plan = program_store.active(target, file)
    found = None
    if plan is not None and plan.program.origin is not None:
        found = plan_setup.replan_from_data(target, tz, today, plan.program)
    conn = connect(target)
    try:
        migrate(conn)
        repo = PlanUpdateRepository(conn)
        keep = None
        if found is not None and plan is not None:
            base = program_store.fingerprint(plan.program)
            keep = f"{found.key}:{base[:12]}"
            program = found.program.model_dump(mode="json") if found.program else None
            repo.add_if_new(keep, base, found.from_week, plan_setup.replan_view(found), program)
        repo.expire_except(keep)
        return [_public(r) for r in repo.pending()]
    finally:
        conn.close()


def dismiss(target: DbTarget, update_id: int) -> bool:
    conn = connect(target)
    try:
        migrate(conn)
        return PlanUpdateRepository(conn).set_status(update_id, "dismissed")
    finally:
        conn.close()


def apply(target: DbTarget, file: Path, update_id: int) -> tuple[int, dict[str, Any]]:
    """Make the update's plan the active version. Returns the new version id and the update.

    The plan is stored before the update is marked applied: if storing fails, the update
    stays open instead of being lost.
    """
    conn = connect(target)
    try:
        migrate(conn)
        repo = PlanUpdateRepository(conn)
        row = repo.get(update_id)
        if row is None or row["status"] != "pending":
            raise PlanUpdateError("That plan update is no longer open.")
        if row["program"] is None:
            raise PlanUpdateError("That update is advice only: there is no new plan to apply.")
        program = Program.model_validate(row["program"])  # stored data: check it again
        plan = program_store.active(target, file)
        if plan is None or program_store.fingerprint(plan.program) != row["base_hash"]:
            repo.set_status(update_id, "expired")
            raise PlanUpdateError("Your plan changed since this update was made. Check again.")
        note = f"Plan update from week {row['from_week']}: " + " ".join(row["summary"]["reasons"])
        version = program_store.replace(target, file, program, "replan", note)
        repo.set_status(update_id, "applied")
        return version, _public(row)
    finally:
        conn.close()


def calendar_range(update: dict[str, Any], today: date) -> tuple[date, date] | None:
    """The days the applied update changed, from tomorrow on (for the calendar preview)."""
    starts = [date.fromisoformat(c["start"]) for c in update["changes"]]
    if not starts:
        return None
    first = max(min(starts), today + timedelta(days=1))
    last = max(starts) + timedelta(days=6)
    return (first, last) if first <= last else None


def last_applied(target: DbTarget) -> dict[str, Any] | None:
    """The active version, when an applied update or a new plan made it in the last UNDO_DAYS."""
    rows = program_store.history(target)
    if len(rows) < 2 or rows[0]["source"] not in ("replan", "generated"):
        return None
    if utc_now() - from_db(rows[0]["created_utc"]) > timedelta(days=UNDO_DAYS):
        return None
    return {
        "version": int(rows[0]["id"]),
        "created_utc": rows[0]["created_utc"],
        "source": rows[0]["source"],
    }


def undo(target: DbTarget, version: int) -> int:
    """Go back to the plan before applied update `version`. Raises PlanUpdateError."""
    if last_applied(target) is None:
        raise PlanUpdateError("There is no recent plan update to undo.")
    try:
        return program_store.undo(target, version)
    except KeyError:
        raise PlanUpdateError("Your plan changed since that update. Nothing was undone.") from None
