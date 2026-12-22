"""Pull Garmin data for a date range and upsert it (idempotent).

    python -m coach.integrations.garmin.sync --days 30

This makes LIVE, authenticated, read-only requests to the Garmin Personal API using the key
stored in Windows Credential Manager. It writes to the configured database
(COACH_DB_PATH, default data/coach.sqlite) and refuses to mix real data into a database that
contains synthetic demo data.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from coach import secrets
from coach.analytics.intervals import find_reps
from coach.analytics.run_detail import analyze
from coach.config import get_settings
from coach.db import connect, migrate
from coach.db.connection import Connection, as_target
from coach.db.repositories import (
    ActivityRepository,
    AuditLogRepository,
    DetailRepository,
    IntervalRepository,
    StrengthRepository,
    SyncStateRepository,
    WellnessRepository,
    has_synthetic_rows,
)
from coach.integrations.garmin.client import GarminAuthError, GarminClient, GarminError
from coach.integrations.garmin.fit_file import fit_from_zip, read_fit
from coach.integrations.garmin.mapping import (
    MappingReport,
    map_activity,
    map_exercises,
    map_wellness,
    strength_session_for,
)
from coach.logging import redact, setup_logging
from coach.timeutil import to_db

log = logging.getLogger("coach.garmin.sync")
SOURCE = "garmin"
MAX_DAYS = 365


@dataclass
class SyncResult:
    start: date
    end: date
    activities: int = 0
    strength_sessions: int = 0
    wellness_days: int = 0
    skipped: int = 0
    unknown_type_keys: dict[str, int] = field(default_factory=dict)
    skip_reasons: dict[str, int] = field(default_factory=dict)
    requests: int = 0
    intervals: int = 0  # v3-7: activity files read this sync


FILE_DAYS = 14  # only recent runs: the Coach's take looks at the last few days
FILES_PER_SYNC = 3  # rate limits are undocumented: a few files per sync, never a backfill


def fetch_files(conn: Connection, client: GarminClient, end: date) -> int:
    """Read a few recent runs from their original files (once each): the interval reps (v3-7)
    and the run in detail (v3-8a).

    A failure here never fails the sync: the activity is marked and skipped."""
    repo, details = IntervalRepository(conn), DetailRepository(conn)
    since = to_db(datetime.combine(end - timedelta(days=FILE_DAYS), time(), tzinfo=UTC))
    done = 0
    for activity_id, garmin_id, has_laps in repo.missing_runs(since, FILES_PER_SYNC):

        def failed(status: str, activity: int = activity_id, keep: bool = has_laps) -> None:
            details.save(activity, status, None)
            if not keep:  # reps read earlier stay
                repo.save(activity, status, None)

        try:
            fit = fit_from_zip(client.activity_file(garmin_id))
        except GarminAuthError:
            raise
        except GarminError as exc:
            log.warning("activity file not read: %s", exc)
            failed("error")
            continue
        found = read_fit(fit) if fit is not None else None
        if found is None:
            failed("not_fit")
            continue
        reps = find_reps(found.laps)
        if not has_laps:
            repo.save(
                activity_id, "ok" if reps else "no_structure", reps.to_json() if reps else None
            )
        detail = analyze(
            found.track,
            bounds=found.hr_bounds,
            watch_zone_s=found.zone_s,
            # Laps with no recovery between them (auto-laps in a workout) are a continuous run.
            intervals=reps is not None and reps.rest_s is not None,
        )
        details.save(activity_id, "ok" if detail else "no_track", detail)
        done += 1
    return done


def sync_garmin(
    conn: Connection, client: GarminClient, start: date, end: date, tz: ZoneInfo
) -> SyncResult:
    """Fetch everything first, then write; a failed fetch writes nothing."""
    report = MappingReport()
    try:
        activities = [
            (a, map_exercises(raw))
            for raw in client.iter_activities(start, end)
            if (a := map_activity(raw, report))
        ]
        wellness = map_wellness(
            client.sleep_summaries(start, end),
            client.hrv_summaries(start, end),
            client.daily_summaries(start, end),
            report,
        )
    except GarminError as exc:
        # The type name leads: services.garmin_key looks for GarminAuthError (a refused key).
        SyncStateRepository(conn).record_failure(SOURCE, f"{type(exc).__name__}: {exc}")
        raise

    result = SyncResult(
        start=start,
        end=end,
        skipped=report.skipped,
        unknown_type_keys=report.unknown_type_keys,
        skip_reasons=report.skip_reasons,
        requests=client.request_count,
    )
    activity_repo, strength_repo = ActivityRepository(conn), StrengthRepository(conn)
    for activity, exercises in activities:
        activity_id = activity_repo.upsert(activity)
        result.activities += 1
        session = strength_session_for(
            activity, activity.start_utc.astimezone(tz).date(), exercises
        )
        if session is not None:
            strength_repo.upsert_session(session.model_copy(update={"activity_id": activity_id}))
            result.strength_sessions += 1
    wellness_repo = WellnessRepository(conn)
    for day in wellness:
        wellness_repo.upsert(day)
        result.wellness_days += 1

    result.intervals = fetch_files(conn, client, end)
    SyncStateRepository(conn).record_success(SOURCE, cursor=end.isoformat())
    AuditLogRepository(conn).record(
        "user",
        "garmin_sync",
        SOURCE,
        details={
            "start": start.isoformat(),
            "end": end.isoformat(),
            "activities": result.activities,
            "wellness_days": result.wellness_days,
            "skipped": result.skipped,
            "requests": result.requests,
        },
    )
    return result


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m coach.integrations.garmin.sync",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--days", type=int, default=30, help=f"days back from today (1-{MAX_DAYS})")
    parser.add_argument("--db", type=as_target, default=settings.db_target)
    args = parser.parse_args(argv)
    setup_logging(settings.log_level)

    if not 1 <= args.days <= MAX_DAYS:
        log.error("--days must be between 1 and %d", MAX_DAYS)
        return 2
    if not secrets.has_secret(secrets.GARMIN_API_KEY):
        log.error("No Garmin key stored. Run: python -m coach.integrations.garmin.set_key")
        return 2

    end = datetime.now(settings.tz).date()
    start = end - timedelta(days=args.days - 1)
    conn = connect(args.db)
    try:
        migrate(conn)
        if has_synthetic_rows(conn):
            log.error(
                "refusing to sync: %s contains synthetic demo data. Use a separate DB "
                "(default data/coach.sqlite).",
                args.db,
            )
            return 2
        with GarminClient(
            lambda: secrets.get_secret(secrets.GARMIN_API_KEY), base_url=settings.garmin_base_url
        ) as client:
            result = sync_garmin(conn, client, start, end, settings.tz)
    except GarminError as exc:
        log.error("Garmin sync failed: %s", redact(str(exc)))
        return 1
    finally:
        conn.close()

    log.info(
        "Garmin sync %s to %s: %d activities (%d strength), %d wellness days, %d skipped, "
        "%d requests -> %s",
        result.start,
        result.end,
        result.activities,
        result.strength_sessions,
        result.wellness_days,
        result.skipped,
        result.requests,
        args.db,
    )
    if result.skip_reasons:
        log.info("skipped records by reason: %s", result.skip_reasons)
    if result.unknown_type_keys:
        log.info("activity types mapped to 'other': %s", result.unknown_type_keys)
    return 0


if __name__ == "__main__":
    sys.exit(main())
