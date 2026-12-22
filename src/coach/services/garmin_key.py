"""When the Garmin key needs replacing. Garmin's keys last at most a year and can't be extended.

The expiry date isn't secret and Garmin's API doesn't give it: the athlete enters the key's
lifetime in `set_key`, which keeps the date (COACH_GARMIN_KEY_EXPIRES in the cloud, the keyring
on the PC). Without a date there is no early warning, only the notice once Garmin refuses the key.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from coach import secrets
from coach.config import Settings
from coach.db import connect
from coach.db.connection import DbTarget, db_exists
from coach.db.repositories import SyncStateRepository
from coach.timeutil import from_db

KEY_PAGE = "https://connect.garmin.com/app/settings/personalApiToken"
WARN_DAYS = 14
LAST_CALL_DAYS = 3
MIN_REFUSALS = 2  # one 401/403 can be a hiccup at Garmin


@dataclass(frozen=True)
class KeyNotice:
    state: Literal["soon", "expired"]
    title: str
    text: str
    step: str  # what this notice is about, so a notification goes out once per step

    def view(self) -> dict[str, str]:
        return {"state": self.state, "title": self.title, "text": self.text, "url": KEY_PAGE}


def expires(settings: Settings) -> date | None:
    if settings.garmin_key_expires is not None:
        return settings.garmin_key_expires
    if not secrets.has_secret(secrets.GARMIN_KEY_EXPIRES):
        return None
    try:
        return date.fromisoformat(secrets.get_secret(secrets.GARMIN_KEY_EXPIRES))
    except ValueError:
        return None


def _garmin_state(db_path: DbTarget) -> dict[str, Any]:
    if not db_exists(db_path):
        return {}
    conn = connect(db_path, read_only=True)
    try:
        return SyncStateRepository(conn).get("garmin") or {}
    finally:
        conn.close()


def notice(db_path: DbTarget, settings: Settings, today: date) -> KeyNotice | None:
    """What to tell the athlete about the key, or None when there is nothing to do."""
    until = expires(settings)
    state = _garmin_state(db_path)
    error = str(state.get("last_error") or "")
    refused = int(state.get("consecutive_failures") or 0) >= MIN_REFUSALS and (
        error.startswith("GarminAuthError")
    )
    last_ok = state.get("last_success_utc")
    if refused:
        return KeyNotice(
            "expired",
            "Garmin refused your key",
            "It has probably expired or been deleted. Your saved data is safe, but new workouts "
            "won't come in until you replace it.",
            f"refused:{last_ok}",
        )
    if until is None:
        return None
    left = (until - today).days
    if left < 0:
        if last_ok and from_db(last_ok).astimezone(settings.tz).date() > until:
            return None  # it still works, so the saved date is out of date
        return KeyNotice(
            "expired",
            "Your Garmin key has expired",
            "Your saved data is safe, but new workouts won't come in until you replace it.",
            f"{until}:expired",
        )
    if left > WARN_DAYS:
        return None
    when = {0: "today", 1: "tomorrow"}.get(left, f"in {left} days")
    return KeyNotice(
        "soon",
        f"Your Garmin key expires {when}",
        "Replace it before then, so your workouts keep coming in.",
        f"{until}:{LAST_CALL_DAYS if left <= LAST_CALL_DAYS else WARN_DAYS}",
    )
