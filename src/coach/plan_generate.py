"""Generate a training plan from a race goal and your recent data (v3-1, rule-based, free).

    python -m coach.plan_generate --race-name "City Marathon" --race-date 2027-05-14 \\
        --distance marathon --goal 3:55:00
    python -m coach.plan_generate ... --out data/program.next.json    # also write the plan

It reads your recent runs (read-only) for the starting volume and fitness. When the data is
too thin, enter them: --weekly-km, --long-km and --recent-result (e.g. 5k=27:30).
It prints a preview. --out writes a NEW program file and refuses to replace an existing one;
to use it, point COACH_PROGRAM_FILE at it (your current program is never touched).
Gym sessions (A/B/C) are generated; --keep-gym keeps the workouts of the current program
(--program) instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from pydantic import ValidationError

from coach.config import get_settings
from coach.db.connection import as_target, db_exists
from coach.engine.plan_generator import PlanError, PlanRequest, generate
from coach.program import load_program
from coach.services import plan_setup


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m coach.plan_generate",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--race-name", required=True)
    parser.add_argument("--race-date", required=True, type=date.fromisoformat)
    parser.add_argument("--distance", required=True, choices=("10k", "half", "marathon"))
    parser.add_argument("--goal", default=None, help="goal time, e.g. 1:50:00 (optional)")
    parser.add_argument("--start", type=date.fromisoformat, default=None, help="default: today")
    parser.add_argument("--weekly-km", type=float, default=None)
    parser.add_argument("--long-km", type=float, default=None)
    parser.add_argument("--recent-result", default=None, help="e.g. 5k=27:30 or 10k=55:00")
    parser.add_argument("--db", type=as_target, default=settings.db_target)
    parser.add_argument("--program", type=Path, default=settings.program_file)
    parser.add_argument(
        "--keep-gym", action="store_true", help="keep the current program's gym workouts"
    )
    parser.add_argument("--out", type=Path, default=None, help="write the plan to a new file")
    args = parser.parse_args(argv)

    today = datetime.now(settings.tz).date()
    try:
        request = PlanRequest(
            race_name=args.race_name,
            race_date=args.race_date,
            distance=args.distance,
            goal_time=args.goal,
            start=args.start or today,
        )
        result = plan_setup.parse_result(args.recent_result) if args.recent_result else None
    except (ValidationError, ValueError) as exc:
        print(f"Can't make a plan: {_first_error(exc)}", file=sys.stderr)
        return 2
    if args.out is not None and args.out.exists():
        print(f"{args.out} already exists; choose a new file name.", file=sys.stderr)
        return 2

    found = (
        plan_setup.read_baseline(args.db, settings.tz, request.start)
        if db_exists(args.db)
        else None
    )
    try:
        if found is None:
            if None in (args.weekly_km, args.long_km, result):
                raise PlanError(
                    [
                        "No database to read your runs from. Enter --weekly-km, --long-km "
                        "and --recent-result."
                    ]
                )
            found = plan_setup.empty_baseline(request.start)
        base = plan_setup.make_baseline(
            found, weekly_km=args.weekly_km, long_km=args.long_km, result=result
        )
        current = load_program(args.program) if args.keep_gym else None
        plan = generate(
            request,
            base,
            strength_workouts=current.strength_workouts if current else None,
        )
    except PlanError as exc:
        print("Can't make a plan:", file=sys.stderr)
        for reason in exc.reasons:
            print(f"- {reason}", file=sys.stderr)
        return 2

    print(plan_setup.summary(plan, base))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as fh:  # "x": never replace a file
            json.dump(plan.program.model_dump(mode="json"), fh, indent=2, ensure_ascii=False)
        print(f"\nWrote {args.out}. To use it: set COACH_PROGRAM_FILE={args.out}")
    return 0


def _first_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        err = exc.errors()[0]
        field = ".".join(str(p) for p in err.get("loc", ()))
        return f"{field}: {err.get('msg', 'invalid')}"
    return str(exc)


if __name__ == "__main__":
    sys.exit(main())
