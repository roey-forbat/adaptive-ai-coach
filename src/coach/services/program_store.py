"""The active training plan (v3-2c): the newest version in the database, else the plan file.

Versions are append-only (`programs` table): activating a plan, applying an approved plan
update and going back to an earlier version each add a row, so nothing is lost. While the
table is empty the app reads COACH_PROGRAM_FILE exactly as before, so deploying this
changes nothing until a plan is activated.

Every writer here is called from an explicit athlete action (the `coach.active_plan` CLI and
the app's buttons). Jobs only read.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from coach.db import connect, migrate
from coach.db.connection import DbTarget, db_exists, has_column
from coach.db.repositories import ProgramRepository
from coach.program import Program, load_program

log = logging.getLogger(__name__)

Source = Literal["file", "generated", "replan", "restore"]

__all__ = [
    "ActivePlan",
    "activate",
    "active",
    "current",
    "fingerprint",
    "history",
    "replace",
    "restore",
    "stored",
    "undo",
]


@dataclass(frozen=True)
class ActivePlan:
    program: Program
    origin: Literal["database", "file"]
    version: int | None  # the programs row id when it came from the database


def fingerprint(program: Program) -> str:
    """A stable hash of the plan's content (to tell whether it changed).

    A week without a layout (v3-3b) is hashed as before the field existed, so plans stored
    earlier, and the plan updates computed from them, keep their hash.
    """
    dumped = program.model_dump(mode="json")
    for week in dumped["weeks"]:
        if week.get("layout") is None:
            week.pop("layout", None)
    data = json.dumps(dumped, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _from_db(target: DbTarget) -> tuple[int, Program] | None:
    if not db_exists(target):
        return None
    conn = connect(target, read_only=True)
    try:
        if not has_column(conn, "programs", "id"):
            return None  # not migrated yet: the file is the plan
        repo = ProgramRepository(conn)
        latest = repo.latest_id()
        row = repo.get(latest) if latest is not None else None
    finally:
        conn.close()
    if row is None:
        return None
    try:  # parsing a plan takes well under a millisecond, so there is no cache
        return int(row["id"]), Program.model_validate(row["program"])
    except ValidationError as exc:
        log.warning("stored plan version %s is not valid: %s", row["id"], type(exc).__name__)
        return None


def stored(target: DbTarget) -> ActivePlan | None:
    """The database's newest plan version, or None (no table yet, or no versions)."""
    found = _from_db(target)
    return ActivePlan(found[1], "database", found[0]) if found is not None else None


def active(target: DbTarget, file: Path) -> ActivePlan | None:
    """The plan in use: the database's newest version, else the plan file, else None."""
    in_db = stored(target)
    if in_db is not None:
        return in_db
    program = load_program(file)
    return ActivePlan(program, "file", None) if program is not None else None


def current(target: DbTarget, file: Path) -> Program | None:
    plan = active(target, file)
    return plan.program if plan is not None else None


def activate(target: DbTarget, program: Program, source: Source, note: str) -> int:
    """Store `program` as the new active version. Returns its id."""
    valid = Program.model_validate(program.model_dump(mode="json"))  # re-check the boundary
    conn = connect(target)
    try:
        migrate(conn)
        return ProgramRepository(conn).add(source, note, valid.model_dump(mode="json"))
    finally:
        conn.close()


def replace(target: DbTarget, file: Path, program: Program, source: Source, note: str) -> int:
    """Make `program` the active plan. A plan still read from the file is stored first, as
    its own version, so going back to it is always possible."""
    plan = active(target, file)
    if plan is not None and plan.origin == "file":
        activate(target, plan.program, "file", f"From {file.name}.")
    return activate(target, program, source, note)


def history(target: DbTarget) -> list[dict[str, Any]]:
    """Stored versions, newest (active) first: id, source, note, created_utc."""
    if not db_exists(target):
        return []
    conn = connect(target)
    try:
        migrate(conn)
        return ProgramRepository(conn).history()
    finally:
        conn.close()


def restore(target: DbTarget, version: int) -> int:
    """Make an earlier version active again (as a new row). Raises KeyError if unknown."""
    conn = connect(target)
    try:
        migrate(conn)
        row = ProgramRepository(conn).get(version)
    finally:
        conn.close()
    if row is None:
        raise KeyError(version)
    program = Program.model_validate(row["program"])
    return activate(target, program, "restore", f"Back to version {version}.")


def undo(target: DbTarget, expected_version: int) -> int:
    """Go back to the version before `expected_version`, if that is still the active one.

    Raises KeyError when the active version is no longer `expected_version` (something else
    changed the plan since) or there is no earlier version.
    """
    rows = history(target)
    if len(rows) < 2 or int(rows[0]["id"]) != expected_version:
        raise KeyError(expected_version)
    return restore(target, int(rows[1]["id"]))
