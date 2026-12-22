"""Scheduled jobs for the cloud (Cloud Run jobs started by Cloud Scheduler).

    python -m coach.jobs morning-brief   # daily 05:25: sync, post today's brief + notify
    python -m coach.jobs evening         # daily 17:30: check-in notification, a warning
                                         # before the Garmin key expires; Saturdays the
                                         # weekly review too
    python -m coach.jobs weekly-review   # the weekly review only (the old Saturday command)
    python -m coach.jobs nightly         # nightly: sync, check-in reminder event, backup

Exactly three scheduled jobs: Cloud Scheduler's free tier is three jobs per billing account,
so the evening job carries both the daily check-in notification and the Saturday review. Output is
plain lines on stdout (Cloud Logging), already redacted. Never imports the AI code.
Exit code 0 = done or nothing to do; 1 = a step failed (Cloud Run marks the run failed).
"""

from __future__ import annotations

import sys
from collections.abc import Callable

from coach.logging import redact


def morning_brief() -> int:
    from coach import brief
    from coach.config import get_settings
    from coach.services import program_store, push

    code = brief.main(["--publish", "--if-due"])
    settings = get_settings()
    out = push.notify_brief_if_due(
        settings.db_target,
        settings,
        program_store.current(settings.db_target, settings.program_file),
    )
    if out is not None:
        print(f"push: {out.message}")
        if not out.ok:
            code = code or 1
    return code


def evening() -> int:
    """The check-in notification (daily), then the weekly review when it is due (Saturday)."""
    from coach import review
    from coach.config import get_settings
    from coach.services import push

    settings = get_settings()
    out = push.notify_checkin_if_due(settings.db_target, settings)
    print(f"push: {out.message if out else 'check-in reminder not due'}")
    key = push.notify_garmin_key_if_due(settings.db_target, settings)
    if key is not None:
        print(f"garmin key: {key.message}")
    code = review.main(["--publish", "--if-due"])
    return code or (0 if all(o is None or o.ok for o in (out, key)) else 1)


def weekly_review() -> int:
    from coach import review

    return review.main(["--publish", "--if-due"])


def nightly() -> int:
    from coach import backup
    from coach.config import get_settings
    from coach.services import daily_messages
    from coach.services import sync as live_sync

    settings = get_settings()
    target = settings.db_target
    ok = True
    for outcome in (
        live_sync.sync_garmin(target, settings, days=3),
        live_sync.sync_calendar(target, settings),
    ):
        print(f"{outcome.source}: {outcome.message}")
        ok &= outcome.ok or "not connected" in outcome.message
    reminder = daily_messages.ensure_checkin_reminder(target, settings)
    if reminder is not None:
        print(reminder.message)
        ok &= reminder.ok
    try:  # v3-2d: check a generated plan against the fresh data (only proposes)
        from datetime import datetime

        from coach.services import plan_updates

        today = datetime.now(settings.tz).date()
        found = plan_updates.refresh(target, settings.tz, today, settings.program_file)
        print(f"plan updates: {len(found)} open")
    except Exception as exc:
        print(f"plan updates: check failed ({redact(type(exc).__name__)})")
        ok = False
    made = backup.backup_if_due(settings)
    print(f"backup: {made.path.name if made else 'not due'}")
    return 0 if ok else 1


JOBS: dict[str, Callable[[], int]] = {
    "morning-brief": morning_brief,
    "evening": evening,
    "weekly-review": weekly_review,
    "nightly": nightly,
}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in JOBS:
        print(__doc__)
        return 2
    try:
        return JOBS[args[0]]()
    except Exception as exc:
        print(redact(f"{args[0]} failed: {type(exc).__name__}: {exc}"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
