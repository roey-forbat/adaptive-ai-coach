"""Check a generated plan against your recent data and propose an update (v3-2b, rule-based).

    python -m coach.replan                                   # the active plan (preview)
    python -m coach.replan --program PLAN.json --out NEW.json

It reads your recent runs (read-only). A newer test or race (or a clearly faster training run)
updates the paces; two weeks well under plan rebuild the remaining weeks from what you
actually ran. Only weeks that start after today change, and the goal is never changed.
--out writes the updated plan to a NEW file and refuses to replace one; your plan file is
never touched. Hand-written plans (without an origin) can't be rebuilt.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from coach.config import get_settings
from coach.db.connection import as_target, db_exists
from coach.program import load_program
from coach.services import plan_setup, program_store


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m coach.replan",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--program", type=Path, default=None, help="default: the active plan")
    parser.add_argument("--db", type=as_target, default=settings.db_target)
    parser.add_argument("--today", type=date.fromisoformat, default=None)
    parser.add_argument("--out", type=Path, default=None, help="write the update to a new file")
    args = parser.parse_args(argv)

    program = (
        load_program(args.program)
        if args.program is not None
        else program_store.current(args.db, settings.program_file)
    )
    if program is None:
        print(f"No readable plan at {args.program or 'the active plan'}.", file=sys.stderr)
        return 2
    if program.origin is None:
        print(
            "This plan was written by hand, so it can't be rebuilt. Generate one with "
            "python -m coach.plan_generate.",
            file=sys.stderr,
        )
        return 2
    if not db_exists(args.db):
        print("No database to read your runs from.", file=sys.stderr)
        return 2
    if args.out is not None and args.out.exists():
        print(f"{args.out} already exists; choose a new file name.", file=sys.stderr)
        return 2
    today = args.today or datetime.now(settings.tz).date()
    result = plan_setup.replan_from_data(args.db, settings.tz, today, program)
    if result is None:
        print("No changes: the plan still fits your recent running and fitness.")
        return 0
    print(plan_setup.replan_summary(plan_setup.replan_view(result)))
    if args.out is not None and result.program is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as fh:  # "x": never replace a file
            json.dump(result.program.model_dump(mode="json"), fh, indent=2, ensure_ascii=False)
        print(f"\nWrote {args.out}. To use it: set COACH_PROGRAM_FILE={args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
