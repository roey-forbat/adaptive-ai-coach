"""Phone notifications (v2-4): who gets them, what they say, and when they go out.

- The phone turns notifications on in the app; `subscribe()` stores its subscription after
  checking it (a known push service, valid keys). At most MAX_SUBSCRIPTIONS phones.
- `send_all()` encrypts and signs one message per phone (integrations.webpush). A phone the
  push service reports gone is removed; one that keeps failing is removed after MAX_FAILURES.
- Two scheduled messages, each at most once a day (recorded in sync_state):
  the morning brief (05:25 job, 04:30-09:00, training days only) and the check-in reminder
  (evening job, 17:00-22:00, skipped when today's check-in is already in).
- The Garmin key's expiry (evening job): once 14 days before, once 3 days before, and once when
  Garmin no longer accepts it (`services.garmin_key`).
- Lock-screen text stays short: the session's name, never health numbers. The details are
  one tap away in the app (behind Google sign-in).

Nothing here touches Google Calendar; the calendar messages stay in `daily_messages`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

from coach import secrets
from coach.checkins import for_day
from coach.config import Settings
from coach.db import connect, migrate
from coach.db.connection import DbTarget, db_exists
from coach.db.repositories import (
    AuditLogRepository,
    PushSubscriptionRepository,
    SyncStateRepository,
    has_synthetic_rows,
)
from coach.integrations.webpush import keys, sender
from coach.logging import redact
from coach.program import Program
from coach.services import garmin_key

MAX_SUBSCRIPTIONS = 10
MAX_FAILURES = 5
BRIEF_SOURCE = "push_brief"
CHECKIN_SOURCE = "push_checkin"
GARMIN_KEY_SOURCE = "push_garmin_key"
BRIEF_WINDOW = (time(4, 30), time(9, 0))
CHECKIN_WINDOW = (time(17, 0), time(22, 0))

Post = Callable[..., Any]
Subscription = sender.Subscription  # what the API builds from the phone's request


class PushError(ValueError):
    pass


@dataclass(frozen=True)
class Message:
    title: str
    body: str
    url: str = "/"
    tag: str = "coach"  # a newer notification with the same tag replaces the older one

    def payload(self) -> bytes:
        data = {"title": self.title[:80], "body": self.body[:240], "url": self.url, "tag": self.tag}
        return json.dumps(data, ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True)
class Outcome:
    ok: bool
    message: str
    sent: int = 0
    removed: int = 0
    failed: int = 0


def _private_key() -> str | None:
    if not secrets.has_secret(keys.ITEM):
        return None
    raw = secrets.get_secret(keys.ITEM)
    return raw if keys.is_valid(raw) else None


def status(settings: Settings) -> dict[str, Any]:
    """What the app needs: can notifications work here, and the key to subscribe with."""
    raw = _private_key()
    return {
        "available": raw is not None and settings.push_contact is not None,
        "key": keys.public_key(raw) if raw else None,
    }


# --- subscriptions -------------------------------------------------------------------------


def subscribe(db_path: DbTarget, sub: sender.Subscription) -> None:
    try:
        sender.check(sub)
    except sender.InvalidSubscriptionError as exc:
        raise PushError(str(exc)) from exc
    conn = connect(db_path)
    try:
        migrate(conn)
        repo = PushSubscriptionRepository(conn)
        if not repo.has(sub.endpoint) and repo.count() >= MAX_SUBSCRIPTIONS:
            raise PushError("Too many devices have notifications on. Turn one off first.")
        repo.upsert(sub.endpoint, sub.p256dh, sub.auth)
        AuditLogRepository(conn).record("user", "push_subscribed", "push_subscription")
    finally:
        conn.close()


def unsubscribe(db_path: DbTarget, endpoint: str) -> bool:
    conn = connect(db_path)
    try:
        migrate(conn)
        removed = PushSubscriptionRepository(conn).delete(endpoint)
        if removed:
            AuditLogRepository(conn).record("user", "push_unsubscribed", "push_subscription")
        return removed
    finally:
        conn.close()


# --- sending -------------------------------------------------------------------------------


def send_all(
    db_path: DbTarget,
    settings: Settings,
    message: Message,
    *,
    actor: str = "scheduler",
    topic: str | None = None,
    post: Post | None = None,
) -> Outcome:
    raw = _private_key()
    if raw is None or settings.push_contact is None:
        return Outcome(False, "Notifications aren't set up (no signing key or contact).")
    conn = connect(db_path)
    try:
        migrate(conn)
        repo = PushSubscriptionRepository(conn)
        subs = repo.all()
        if not subs:
            return Outcome(True, "No phone has notifications on.")
        sent = removed = failed = 0
        for row in subs:
            sub = sender.Subscription(row["endpoint"], row["p256dh"], row["auth"])
            try:
                result = sender.send(
                    sub,
                    message.payload(),
                    private_raw=raw,
                    contact=settings.push_contact,
                    topic=topic,
                    post=post,
                )
            except sender.InvalidSubscriptionError:
                result = sender.SendResult("gone")
            if result.status == "ok":
                repo.mark_ok(int(row["id"]))
                sent += 1
            elif result.status == "gone":
                repo.delete_id(int(row["id"]))
                removed += 1
            else:
                failed += 1
                if repo.mark_failed(int(row["id"])) >= MAX_FAILURES:
                    repo.delete_id(int(row["id"]))
                    removed += 1
        AuditLogRepository(conn).record(
            actor,
            "push_sent",
            "push",
            message.tag,
            details={"sent": sent, "removed": removed, "failed": failed},
        )
    except Exception as exc:
        return Outcome(False, redact(f"Sending failed ({type(exc).__name__})."))
    finally:
        conn.close()
    text = f"Notification sent to {sent} phone{'s' if sent != 1 else ''}"
    if removed:
        text += f", {removed} removed (no longer subscribed)"
    if failed:
        text += f", {failed} failed"
    return Outcome(failed == 0 or sent > 0, text + ".", sent, removed, failed)


# --- the two daily messages ----------------------------------------------------------------


def _sent_for(db_path: DbTarget, source: str) -> str | None:
    if not db_exists(db_path):
        return None
    conn = connect(db_path, read_only=True)
    try:
        state = SyncStateRepository(conn).get(source)
    finally:
        conn.close()
    return str(state["cursor"]) if state and state.get("cursor") else None


def _mark_sent(db_path: DbTarget, source: str, day: str) -> None:
    conn = connect(db_path)
    try:
        SyncStateRepository(conn).record_success(source, cursor=day)
    finally:
        conn.close()


def _demo(db_path: DbTarget) -> bool:
    if not db_exists(db_path):
        return False
    conn = connect(db_path, read_only=True)
    try:
        return has_synthetic_rows(conn)
    finally:
        conn.close()


def brief_message(title: str) -> Message:
    """`title` is the brief's own title, e.g. "☀️ Today: Long run · 12 km"."""
    return Message(title, "Open the app for the plan and how you recovered.", "/", "brief")


def checkin_message() -> Message:
    return Message(
        "✅ Daily check-in",
        "10 seconds: how did today feel?",
        "/#checkin",  # Today opens the check-in panel
        "checkin",
    )


def notify_brief_if_due(
    db_path: DbTarget,
    settings: Settings,
    program: Program | None,
    now: datetime | None = None,
    *,
    post: Post | None = None,
) -> Outcome | None:
    """Today's brief as a notification, once, 04:30-09:00, on training days. None: not due."""
    from coach.services.daily_messages import build_brief

    now = now or datetime.now(settings.tz)
    day = now.date().isoformat()
    if not BRIEF_WINDOW[0] <= now.time() < BRIEF_WINDOW[1] or program is None:
        return None
    if _sent_for(db_path, BRIEF_SOURCE) == day:
        return None
    if _demo(db_path):
        return Outcome(False, "This database holds demo data; no notification sent.")
    brief = build_brief(db_path, settings, program, now.date())
    if brief is None:
        _mark_sent(db_path, BRIEF_SOURCE, day)
        return Outcome(True, "No workout planned today: no brief notification.")
    out = send_all(db_path, settings, brief_message(brief.title), topic="brief", post=post)
    if out.ok:
        _mark_sent(db_path, BRIEF_SOURCE, day)
    return out


def notify_checkin_if_due(
    db_path: DbTarget,
    settings: Settings,
    now: datetime | None = None,
    *,
    post: Post | None = None,
) -> Outcome | None:
    """The check-in reminder, once, 17:00-22:00, unless today's check-in is already in."""
    from coach.services.dashboard import load_dashboard_data

    now = now or datetime.now(settings.tz)
    day = now.date().isoformat()
    if not CHECKIN_WINDOW[0] <= now.time() < CHECKIN_WINDOW[1]:
        return None
    if _sent_for(db_path, CHECKIN_SOURCE) == day:
        return None
    if _demo(db_path):
        return Outcome(False, "This database holds demo data; no notification sent.")
    data = load_dashboard_data(db_path, settings.tz, now.date())
    if for_day(data.feedback, now.date()) is not None:
        _mark_sent(db_path, CHECKIN_SOURCE, day)
        return Outcome(True, "Today's check-in is already in: no reminder.")
    out = send_all(db_path, settings, checkin_message(), topic="checkin", post=post)
    if out.ok:
        _mark_sent(db_path, CHECKIN_SOURCE, day)
    return out


def notify_garmin_key_if_due(
    db_path: DbTarget,
    settings: Settings,
    now: datetime | None = None,
    *,
    post: Post | None = None,
) -> Outcome | None:
    """One notification per step (14 days, 3 days, expired), 17:00-22:00. None: not due."""
    now = now or datetime.now(settings.tz)
    if not CHECKIN_WINDOW[0] <= now.time() < CHECKIN_WINDOW[1] or _demo(db_path):
        return None
    note = garmin_key.notice(db_path, settings, now.date())
    if note is None or _sent_for(db_path, GARMIN_KEY_SOURCE) == note.step:
        return None
    message = Message(f"🔑 {note.title}", note.text, "/", "garmin-key")
    out = send_all(db_path, settings, message, topic="garmin-key", post=post)
    if out.ok:
        _mark_sent(db_path, GARMIN_KEY_SOURCE, note.step)
    return out
