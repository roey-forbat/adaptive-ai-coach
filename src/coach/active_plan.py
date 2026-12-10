"""The active training plan (v3-2c): see it, store one, check for updates, approve or go back.

    python -m coach.active_plan status                 # where the plan comes from
    python -m coach.active_plan activate PLAN.json     # make a plan file the active plan
    python -m coach.active_plan history                # stored versions, newest first
    python -m coach.active_plan restore 3              # make version 3 active again
    python -m coach.active_plan check                  # re-check a generated plan; list updates
    python -m coach.active_plan apply 7                # approve plan update 7
    python -m coach.active_plan dismiss 7              # don't show update 7 again

The active plan is the newest version in the database; with none stored, the plan file
(COACH_PROGRAM_FILE) is used as before. Every version is kept, so `restore` can always go
back. Nothing here writes to Google Calendar: after a change, push the weeks from the app's
calendar preview as usual. --db defaults to the coach database (COACH_DATABASE_URL or
COACH_DB_PATH).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from coach.config import get_settings
from coach.db.connection import DbTarget, as_target, describe
from coach.program import load_program
from coach.services import plan_setup, plan_updates, program_store


def _status(db: DbTarget, file: Path) -> int:
    plan = program_store.active(db, file)
    if plan is None:
        print(f"No plan: nothing stored in {describe(db)} and no file at {file}.")
        return 1
    p = plan.program
    where = f"database version {plan.version}" if plan.origin == "database" else f"file {file}"
    print(f"{p.title}\n  from: {where}")
    print(f"  {p.start_date} -> {p.race.date} ({len(p.weeks)} weeks), race: {p.race.name}")
    if p.origin is not None:
        o = p.origin
        print(
            f"  generated ({o.version}): {o.distance}, goal {o.goal_time or 'none'}, "
            f"VDOT {o.vdot:g} ({o.vdot_source}, {o.as_of}), gym {o.gym}"
        )
    else:
        print("  written by hand: re-planning is off (generate a plan to turn it on)")
    return 0


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m coach.active_plan",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--db", type=as_target, default=settings.db_target)
    parser.add_argument("--file", type=Path, default=settings.program_file, help="plan file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    act = sub.add_parser("activate")
    act.add_argument("plan", type=Path)
    act.add_argument("--note", default=None)
    sub.add_parser("history")
    res = sub.add_parser("restore")
    res.add_argument("version", type=int)
    chk = sub.add_parser("check")
    chk.add_argument("--today", type=date.fromisoformat, default=None)
    app = sub.add_parser("apply")
    app.add_argument("update", type=int)
    dis = sub.add_parser("dismiss")
    dis.add_argument("update", type=int)
    args = parser.parse_args(argv)
    db, file = args.db, args.file

    if args.command == "status":
        return _status(db, file)
    if args.command == "activate":
        program = load_program(args.plan)
        if program is None:
            print(f"{args.plan} is not a readable plan.", file=sys.stderr)
            return 2
        note = args.note or f"Activated from {args.plan.name}."
        source: program_store.Source = "generated" if program.origin is not None else "file"
        version = program_store.activate(db, program, source, note)
        print(f"Stored as version {version}; it is now the active plan.")
        print("To put its sessions in your calendar, use the app's calendar preview.")
        return 0
    if args.command == "history":
        rows = program_store.history(db)
        if not rows:
            print(f"No stored versions: the plan file ({file}) is the active plan.")
            return 0
        for i, r in enumerate(rows):
            mark = "*" if i == 0 else " "
            print(f"{mark} {r['id']:>3}  {r['created_utc'][:16]}  {r['source']:<9}  {r['note']}")
        return 0
    if args.command == "restore":
        try:
            version = program_store.restore(db, args.version)
        except KeyError:
            print(f"No version {args.version}.", file=sys.stderr)
            return 2
        print(f"Version {args.version} is active again (stored as version {version}).")
        return 0
    if args.command == "check":
        today = args.today or datetime.now(settings.tz).date()
        updates = plan_updates.refresh(db, settings.tz, today, file)
        if not updates:
            print("No plan updates: the plan still fits your recent running and fitness.")
            return 0
        for u in updates:
            print(f"[update {u['id']}] " + plan_setup.replan_summary(u))
            if not u["advice_only"]:
                print(f"\nApprove: python -m coach.active_plan apply {u['id']}")
            print(f"Dismiss: python -m coach.active_plan dismiss {u['id']}\n")
        return 0
    if args.command == "apply":
        try:
            version, _ = plan_updates.apply(db, file, args.update)
        except plan_updates.PlanUpdateError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"Plan updated (version {version}). Push the changed weeks from the app's")
        print("calendar preview. To undo: python -m coach.active_plan history, then restore.")
        return 0
    ok = plan_updates.dismiss(db, args.update)
    print("Dismissed." if ok else "That plan update is no longer open.")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
