"""v3-8a: GET /api/run/{id}: one run in detail, as stored by the Garmin sync, with a short
rule-based read of the heart-rate drift. Read-only."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

from coach.db import connect
from coach.db.connection import DbTarget, has_column
from coach.db.repositories import DetailRepository
from coach.timeutil import from_db, to_db

SMALL_DRIFT = 5.0  # percent; a common rule of thumb for "held steady", not a limit
LOOK_BACK = 60  # earlier runs searched for a drift value
SHOWN = 4


def read_drift(pct: float) -> dict[str, str]:
    if pct < 0:
        text = (
            "You ran faster for the same heart rate in the second half. That often means an "
            "easy start or a cooler finish."
        )
        return {"tone": "good", "text": text}
    if pct < SMALL_DRIFT:
        return {"tone": "good", "text": "Heart rate and pace stayed close together to the end."}
    text = (
        "Heart rate rose against your pace in the second half. Heat, little water, tiredness "
        "or a quick start can all do this; one run says little, so compare similar runs."
    )
    return {"tone": "note", "text": text}


def build_run(db_path: DbTarget, tz: ZoneInfo, activity_id: int) -> dict[str, Any] | None:
    conn = connect(db_path, read_only=True)
    try:
        if not has_column(conn, "activity_details", "status"):
            return None
        repo = DetailRepository(conn)
        row = repo.get(activity_id)
        if row is None:
            return None
        earlier = repo.before(to_db(row["start_utc"]), LOOK_BACK)
    finally:
        conn.close()
    detail = row["detail"]
    start = row["start_utc"].astimezone(tz)
    drift = detail["drift"]
    history = [
        {
            "date": from_db(at).astimezone(tz).date().isoformat(),
            "km": round(d["distance_m"] / 1000, 1),
            "pct": d["drift"]["pct"],
        }
        for at, d in earlier
        if d["drift"] is not None
    ][:SHOWN]
    name = row["name"]
    return {
        "id": activity_id,
        "date": start.date().isoformat(),
        "time": start.strftime("%H:%M"),
        "name": name[:60] if isinstance(name, str) and name else None,
        **detail,
        "drift_read": read_drift(drift["pct"]) if drift else None,
        "drift_history": history if drift else [],
    }
