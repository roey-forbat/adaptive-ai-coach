"""The phone app's backend: a small JSON API over the existing services, plus the built PWA.

    python -m coach.api [--port 8600]          # local: only this PC may connect

Security (docs/security.md -> "Phone app API"):
- **Who:** every request except /api/health is checked. In the cloud (`COACH_AUTH_MODE=iap`)
  Google IAP's signed header must verify and name an allowed email (`access.iap_user`); fail
  closed. Locally, only requests straight from this PC are served (no proxy headers).
- **Writes** (all POST): the check-in, a calendar *preview* (a read, but it starts a write
  flow), and the calendar *apply*. Each needs the custom `X-Coach-Request: 1` header (a
  cross-site form or script can't send it without a CORS preflight, which is never
  allowed), a same-origin `Origin` when present, a small JSON body, and strict validation.
- **Calendar:** apply writes only a preview this same caller made in the last 10 minutes,
  once. The writer still skips events that changed since, and never deletes anything.
- **Coach suggestions** (plan-change proposals): listing and dismissing them only touch the
  app's own `proposals` table; applying one is the calendar preview/apply flow above.
- **A new plan** (v3-3a): preview generates a plan and holds it for 10 minutes; create stores
  exactly that plan as the active version (`programs` table). The calendar is not touched.
- **Change my days** (v3-3b): preview places the sessions on the chosen days and holds the
  new plan version for 10 minutes; apply stores exactly that version if the plan is
  unchanged. The calendar card that follows lists leftover events; it deletes nothing.
- **Plan updates** (v3-2d): listing, applying, dismissing and undoing them only touch the
  app's own `programs` / `plan_updates` tables; the calendar follows through preview/apply.
- **Notifications** (v2-4): turning them on stores the phone's push subscription after
  checking it (a known push service, valid keys); a test send counts at most once a minute.
- **Headers:** a strict Content-Security-Policy, no framing, no referrer, `no-store` on API
  responses. No CORS.
"""

from __future__ import annotations

import hashlib
import logging
import secrets as pysecrets
import threading
import time as time_
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any, Literal
from urllib.parse import urlsplit

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from coach import access
from coach.config import Settings, get_settings
from coach.engine.plan_generator import PlanError, PlanRequest
from coach.logging import redact
from coach.program import Program, TrainingDays
from coach.services import (
    calendar_write,
    garmin_key,
    plan_days,
    plan_setup,
    program_store,
    workout_export,
)
from coach.services import checkin as checkin_service
from coach.services import injury as injury_service
from coach.services import plan_updates as plan_updates_service
from coach.services import proposals as proposals_service
from coach.services import push as push_service
from coach.services import sync as live_sync
from coach.services.coach_view import build_coach
from coach.services.dashboard import load_dashboard_data
from coach.services.plan import build_plan
from coach.services.progress import RANGES as PROGRESS_RANGES
from coach.services.progress import build_progress
from coach.services.run_detail import build_run
from coach.services.today import build_today

MAX_BODY_BYTES = 2048
CSRF_HEADER = "x-coach-request"
TOKEN_CACHE_S = 300.0  # a verified IAP token is trusted for 5 minutes (it also expires itself)
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
log = logging.getLogger("coach.api")


# --- who may call ------------------------------------------------------------------------


class _TokenCache:
    """IAP tokens already verified (by SHA-256), so each request doesn't refetch Google's keys."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def get(self, token: str, now: float) -> str | None:
        key = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            hit = self._items.get(key)
            if hit and hit[1] > now:
                return hit[0]
            self._items.pop(key, None)
            return None

    def put(self, token: str, email: str, now: float) -> None:
        key = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            if len(self._items) > 256:
                self._items.clear()
            self._items[key] = (email, now + TOKEN_CACHE_S)


_tokens = _TokenCache()


def caller(request: Request, settings: Settings) -> str | None:
    """Who is calling ('local' or the verified email), or None to refuse."""
    if settings.auth_mode == "iap":
        token = request.headers.get(access.IAP_HEADER)
        if not token:
            return None
        now = time_.monotonic()
        if (email := _tokens.get(token, now)) is not None:
            return email
        email = access.iap_user(request.headers, settings.iap_audience, settings.allowed_email_set)
        if email is not None:
            _tokens.put(token, email, now)
        return email
    client = request.client.host if request.client else ""
    if client in _LOOPBACK and not access.is_remote(request.headers):
        return "local"
    return None


class Guard(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings: Settings = request.app.state.settings
        who = caller(request, settings)
        request.state.caller = who
        if request.url.path != "/api/health" and who is None:
            response: Response = PlainTextResponse("Not allowed.", status_code=403)
        else:
            response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


# --- endpoints ---------------------------------------------------------------------------


def _program(settings: Settings) -> Program | None:
    """The active plan: the database's newest version (v3-2c), else the plan file."""
    return program_store.current(settings.db_target, settings.program_file)


def _today(settings: Settings) -> Any:
    return datetime.now(settings.tz).date()


async def health(_: Request) -> Response:
    return JSONResponse({"ok": True})


def _today_view(settings: Settings, day: date) -> dict[str, Any]:
    out = build_today(settings.db_target, settings.tz, _program(settings), day)
    note = None if out["demo"] else garmin_key.notice(settings.db_target, settings, day)
    return {**out, "garmin_key": note.view() if note else None}


async def today(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    return JSONResponse(await run_in_threadpool(_today_view, settings, _today(settings)))


async def progress(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    raw = request.query_params.get("weeks", "8")
    if not raw.isdigit() or int(raw) not in PROGRESS_RANGES:
        return JSONResponse({"error": "invalid", "fields": ["weeks"]}, status_code=422)
    out = await run_in_threadpool(
        build_progress,
        settings.db_target,
        settings.tz,
        _program(settings),
        _today(settings),
        int(raw),
    )
    return JSONResponse(out)


async def run(request: Request) -> Response:
    """v3-8a: one run in detail (splits, zones, heart-rate drift)."""
    settings: Settings = request.app.state.settings
    raw = str(request.path_params["id"])
    if not (raw.isascii() and raw.isdigit() and len(raw) <= 12):
        return JSONResponse({"error": "invalid", "fields": ["id"]}, status_code=422)
    out = await run_in_threadpool(build_run, settings.db_target, settings.tz, int(raw))
    if out is None:
        return JSONResponse({"error": "No detail for that run."}, status_code=404)
    return JSONResponse(out)


async def coach(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    out = await run_in_threadpool(
        build_coach, settings.db_target, settings.tz, _program(settings), _today(settings)
    )
    out["chat_url"] = settings.chat_url  # the coach chat artifact (docs/coach-chat.md), or None
    return JSONResponse(out)


async def plan(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    out = await run_in_threadpool(
        build_plan, settings.db_target, settings.tz, _program(settings), _today(settings)
    )
    return JSONResponse(out)


async def workout_file(request: Request) -> Response:
    """v3-7: the planned run as a FIT workout file, for the watch (copied by the athlete)."""
    settings: Settings = request.app.state.settings
    try:
        day = date.fromisoformat(str(request.path_params["day"]))
    except ValueError:
        return JSONResponse({"error": "invalid", "fields": ["day"]}, status_code=422)
    out = await run_in_threadpool(
        workout_export.build,
        settings.db_target,
        settings.tz,
        _program(settings),
        day,
        _today(settings),
    )
    if out is None:
        return JSONResponse({"error": "No workout file for that day."}, status_code=404)
    name, data = out
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


class CheckInBody(BaseModel):
    """The check-in as sent by the app. Unanswered scores are null (UX audit FORM-01)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    rpe: int | None = Field(default=None, ge=1, le=10)
    soreness: int | None = Field(default=None, ge=0, le=10)
    fatigue: int | None = Field(default=None, ge=0, le=10)
    pain: str | None = None
    ill: bool = False

    @field_validator("pain")
    @classmethod
    def _known_area(cls, v: str | None) -> str | None:
        if v is not None and v not in checkin_service.PAIN_AREAS:
            raise ValueError("unknown pain area")
        return v


def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True  # same-origin GET-less fetches may omit it; the custom header still guards
    return urlsplit(origin).netloc == request.headers.get("host", "")


async def _write_body[M: BaseModel](request: Request, model: type[M]) -> M | Response:
    """A validated JSON body for a write, or the response that refuses it.

    Writes need the custom header (no cross-site page can send it without a CORS
    preflight, which is never allowed), a same-origin Origin when present, JSON, and a
    small body that passes strict validation."""
    if request.headers.get(CSRF_HEADER) != "1" or not _same_origin(request):
        return PlainTextResponse("Forbidden.", status_code=403)
    if not request.headers.get("content-type", "").startswith("application/json"):
        return PlainTextResponse("JSON only.", status_code=415)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return PlainTextResponse("Too large.", status_code=413)
    try:
        return model.model_validate_json(raw)
    except ValidationError as exc:
        fields = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
        return JSONResponse({"error": "invalid", "fields": fields}, status_code=422)


async def checkin(request: Request) -> Response:
    body = await _write_body(request, CheckInBody)
    if isinstance(body, Response):
        return body

    settings: Settings = request.app.state.settings
    day = _today(settings)
    data = load_dashboard_data(settings.db_target, settings.tz, day)
    todays = data.activities[data.activities["date"] == pd.Timestamp(day)]
    activity_id = int(todays.sort_values("start_utc").iloc[-1]["id"]) if not todays.empty else None
    item = checkin_service.CheckIn(
        day=day,
        rpe=body.rpe if not todays.empty else None,  # effort only on a day with a workout
        soreness=body.soreness,
        fatigue=body.fatigue,
        pain=body.pain,
        ill=body.ill,
        activity_id=activity_id,
    )
    if item.is_empty:
        return JSONResponse({"error": "empty"}, status_code=422)
    try:
        checkin_service.save(settings.db_target, item)
    except Exception as exc:  # database trouble: log it (redacted), tell the app only "failed"
        log.error("check-in save failed: %s", redact(f"{type(exc).__name__}: {exc}"))
        return JSONResponse({"error": "save_failed"}, status_code=500)
    return JSONResponse(_today_view(settings, day))


# --- plan -> Google Calendar: preview, then one approving click --------------------------
#
# The preview is a live READ of the calendar. It is kept on the server under a random id
# for PREVIEW_TTL_S, for the caller who made it, and can be applied once: the write can only
# ever be exactly the list the athlete just saw. Each update is still skipped if the event
# changed since the preview (content check in the writer). Nothing is ever deleted.

PREVIEW_TTL_S = 600.0
MAX_PREVIEW_DAYS = 200


@dataclass
class _Stored[T]:
    owner: str
    preview: T
    expires: float
    proposal_id: int | None = None  # set when the preview applies a coach suggestion


class _Previews[T]:
    """One-time previews (a calendar change, a new plan) for the caller who asked, 10 min."""

    def __init__(self) -> None:
        self._items: dict[str, _Stored[T]] = {}
        self._lock = threading.Lock()

    def put(
        self,
        owner: str,
        preview: T,
        now: float,
        proposal_id: int | None = None,
    ) -> str:
        key = pysecrets.token_urlsafe(18)
        with self._lock:
            self._items = {k: v for k, v in self._items.items() if v.expires > now}
            if len(self._items) >= 20:
                self._items.clear()
            self._items[key] = _Stored(owner, preview, now + PREVIEW_TTL_S, proposal_id)
        return key

    def take_item(self, key: str, owner: str, now: float) -> _Stored[T] | None:
        """The stored preview, once: it is removed whether or not it is still valid."""
        with self._lock:
            item = self._items.pop(key, None)
        if item is None or item.expires <= now or item.owner != owner:
            return None
        return item

    def take(self, key: str, owner: str, now: float) -> T | None:
        item = self.take_item(key, owner, now)
        return item.preview if item is not None else None


_previews: _Previews[calendar_write.Preview] = _Previews()
_plans: _Previews[Program] = _Previews()
_days: _Previews[plan_days.DaysPreview] = _Previews()


class PreviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(default="06:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    minutes: int = Field(default=60, ge=15, le=240, multiple_of=15)
    leftovers: bool = False  # list the training events no planned event uses (Change my days)


class ApplyBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    preview_id: str = Field(min_length=10, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


def _change(c: calendar_write.Change) -> dict[str, Any]:
    return {
        "date": c.planned.day.isoformat(),
        "action": c.action,
        "title": c.planned.title,
        "time": f"{c.planned.start:%H:%M}–{c.planned.end:%H:%M}",
        "current": c.existing.title if c.existing else None,
        "description": c.planned.description,
    }


async def calendar_preview(request: Request) -> Response:
    body = await _write_body(request, PreviewBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    program = _program(settings)
    if program is None:
        return JSONResponse({"error": "No training program is loaded."}, status_code=409)
    try:
        first, last = date.fromisoformat(body.start), date.fromisoformat(body.end)
        hour, minute = (int(x) for x in body.time.split(":"))
    except ValueError:
        return JSONResponse({"error": "invalid", "fields": ["start"]}, status_code=422)
    today_ = _today(settings)
    if not (today_ <= first <= last <= program.race.date) or (last - first).days > MAX_PREVIEW_DAYS:
        return JSONResponse(
            {"error": "Pick dates from today to race day, start before end."}, status_code=422
        )
    try:
        preview = await run_in_threadpool(
            calendar_write.preview,
            settings,
            program,
            first,
            last,
            start_time=time(hour, minute),
            minutes=body.minutes,
            with_leftovers=body.leftovers,
        )
    except calendar_write.CalendarWriteError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:
        log.error("calendar preview failed: %s", redact(f"{type(exc).__name__}: {exc}"))
        return JSONResponse({"error": "Couldn't read your calendar. Try again."}, status_code=502)
    key = _previews.put(str(request.state.caller), preview, time_.monotonic())
    return JSONResponse(_preview_json(key, preview))


def _preview_json(key: str, preview: calendar_write.Preview) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": key,
        "start": preview.first.isoformat(),
        "end": preview.last.isoformat(),
        "counts": {a: preview.count(a) for a in ("create", "update", "unchanged")},
        "pending": len(preview.pending),
        "can_write": calendar_write.write_connected(),
        "changes": [_change(c) for c in preview.changes],
    }
    if preview.leftovers is not None:
        out["leftovers"] = {
            "count": len(preview.leftovers.events),
            "series": [
                {"title": s.title, "weekday": s.weekday, "count": s.count}
                for s in preview.leftovers.series
            ],
        }
    return out


async def calendar_apply(request: Request) -> Response:
    body = await _write_body(request, ApplyBody)
    if isinstance(body, Response):
        return body
    item = _previews.take_item(body.preview_id, str(request.state.caller), time_.monotonic())
    if item is None:
        return JSONResponse(
            {"error": "That preview expired. Preview again, then write."}, status_code=409
        )
    preview = item.preview
    settings: Settings = request.app.state.settings
    try:
        result = await run_in_threadpool(
            calendar_write.apply, settings.db_target, settings, preview
        )
    except calendar_write.CalendarWriteError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:
        log.error("calendar write failed: %s", redact(f"{type(exc).__name__}: {exc}"))
        return JSONResponse({"error": "Writing failed. Nothing else was changed."}, status_code=502)
    if item.proposal_id is not None and not result.failed and not result.stale:
        try:
            await run_in_threadpool(
                proposals_service.mark_applied, settings.db_target, item.proposal_id
            )
        except Exception as exc:
            log.warning("marking a suggestion applied failed: %s", redact(type(exc).__name__))
    try:  # read the calendar back so the app shows the new plan (read-only)
        await run_in_threadpool(live_sync.sync_calendar, settings.db_target, settings)
    except Exception as exc:
        log.warning("calendar re-sync after write failed: %s", redact(type(exc).__name__))
    return JSONResponse(
        {
            "created": result.created,
            "updated": result.updated,
            "stale": result.stale,
            "failed": result.failed,
            "errors": [redact(e) for e in result.errors[:5]],
        }
    )


# --- coach suggestions (plan-change proposals, v2-3c) -------------------------------------
#
# The engine proposes; the athlete dismisses, or previews the calendar change and applies it
# with the same one-time preview id as above. Listing refreshes the stored proposals (the
# app's own table); nothing here writes to the calendar.


class ProposalBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: int = Field(ge=1, le=10**9)


async def proposals(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    items = await run_in_threadpool(
        proposals_service.refresh,
        settings.db_target,
        settings.tz,
        _program(settings),
        _today(settings),
    )
    return JSONResponse({"proposals": items})


async def proposal_dismiss(request: Request) -> Response:
    body = await _write_body(request, ProposalBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    try:
        await run_in_threadpool(proposals_service.dismiss, settings.db_target, body.id)
    except proposals_service.ProposalError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return JSONResponse({"ok": True})


async def proposal_preview(request: Request) -> Response:
    body = await _write_body(request, ProposalBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    program = _program(settings)
    if program is None:
        return JSONResponse({"error": "No training program is loaded."}, status_code=409)
    try:
        preview = await run_in_threadpool(
            proposals_service.preview, settings.db_target, settings, program, body.id
        )
    except (proposals_service.ProposalError, calendar_write.CalendarWriteError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:
        log.error("suggestion preview failed: %s", redact(f"{type(exc).__name__}: {exc}"))
        return JSONResponse({"error": "Couldn't read your calendar. Try again."}, status_code=502)
    key = _previews.put(str(request.state.caller), preview, time_.monotonic(), body.id)
    return JSONResponse(_preview_json(key, preview))


# --- plan updates (v3-2d) -----------------------------------------------------------------
#
# The re-plan rules (engine.replan) propose a new version of the plan; the athlete applies,
# dismisses or (for a few days) undoes it. These only touch the app's own `programs` and
# `plan_updates` tables. The calendar follows through the usual preview -> apply above.


class UndoBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: int = Field(ge=1, le=10**9)


async def plan_updates(request: Request) -> Response:
    settings: Settings = request.app.state.settings

    def load() -> dict[str, Any]:
        items = plan_updates_service.refresh(
            settings.db_target, settings.tz, _today(settings), settings.program_file
        )
        return {
            "updates": items,
            "undo": plan_updates_service.last_applied(settings.db_target),
        }

    return JSONResponse(await run_in_threadpool(load))


async def plan_update_apply(request: Request) -> Response:
    body = await _write_body(request, ProposalBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    try:
        version, update = await run_in_threadpool(
            plan_updates_service.apply, settings.db_target, settings.program_file, body.id
        )
    except plan_updates_service.PlanUpdateError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    span = plan_updates_service.calendar_range(update, _today(settings))
    return JSONResponse(
        {
            "version": version,
            "calendar": (
                {"start": span[0].isoformat(), "end": span[1].isoformat()} if span else None
            ),
        }
    )


async def plan_update_dismiss(request: Request) -> Response:
    body = await _write_body(request, ProposalBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    if not await run_in_threadpool(plan_updates_service.dismiss, settings.db_target, body.id):
        return JSONResponse({"error": "That plan update is no longer open."}, status_code=409)
    return JSONResponse({"ok": True})


async def plan_update_undo(request: Request) -> Response:
    body = await _write_body(request, UndoBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    try:
        version = await run_in_threadpool(
            plan_updates_service.undo, settings.db_target, body.version
        )
    except plan_updates_service.PlanUpdateError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return JSONResponse({"version": version})


# --- a new plan from the app (v3-3a) -----------------------------------------------------
#
# GET shows what the data says; preview generates a plan (nothing stored) and holds it for
# 10 minutes under a one-time id; create stores exactly that plan as the active version.


class SetupBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    race_name: str = Field(min_length=1, max_length=80)
    race_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    distance: Literal["10k", "half", "marathon"]
    goal_time: str | None = Field(default=None, max_length=8, pattern=r"^[0-9:]*$")
    weekly_km: float | None = Field(default=None, gt=0, le=250)
    long_km: float | None = Field(default=None, gt=0, le=60)
    result_distance: Literal["5k", "10k", "half", "marathon"] | None = None
    result_time: str | None = Field(default=None, max_length=8, pattern=r"^[0-9:]*$")
    keep_gym: bool = False


async def setup(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    view = await run_in_threadpool(
        plan_setup.setup_view, settings.db_target, settings.tz, _today(settings)
    )
    current = _program(settings)
    view["current"] = (
        {"race": current.race.name, "date": current.race.date.isoformat()} if current else None
    )
    view["can_keep_gym"] = bool(current and current.strength_workouts)
    return JSONResponse(view)


async def setup_preview(request: Request) -> Response:
    body = await _write_body(request, SetupBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    today_ = _today(settings)
    try:
        race_date = date.fromisoformat(body.race_date)
        plan_request = PlanRequest(
            race_name=body.race_name,
            race_date=race_date,
            distance=body.distance,
            goal_time=body.goal_time or None,
            start=today_,
        )
        result = None
        if body.result_distance and body.result_time:
            result = plan_setup.parse_result(f"{body.result_distance}={body.result_time}")
    except (ValueError, ValidationError) as exc:
        reason = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return JSONResponse({"error": reason.removeprefix("Value error, ")}, status_code=422)
    current = _program(settings) if body.keep_gym else None
    try:
        plan, base = await run_in_threadpool(
            lambda: plan_setup.build(
                settings.db_target,
                settings.tz,
                plan_request,
                weekly_km=body.weekly_km,
                long_km=body.long_km,
                result=result,
                workouts=(current.strength_workouts or None) if current else None,
            )
        )
    except PlanError as exc:
        return JSONResponse({"error": " ".join(exc.reasons)}, status_code=422)
    key = _plans.put(str(request.state.caller), plan.program, time_.monotonic())
    return JSONResponse({"id": key, "plan": plan_setup.plan_view(plan, base)})


async def setup_create(request: Request) -> Response:
    body = await _write_body(request, ApplyBody)
    if isinstance(body, Response):
        return body
    program = _plans.take(body.preview_id, str(request.state.caller), time_.monotonic())
    if program is None:
        return JSONResponse(
            {"error": "That preview expired. Make the plan again, then use it."}, status_code=409
        )
    settings: Settings = request.app.state.settings
    note = f"Made in the app: {program.title}."
    version = await run_in_threadpool(
        program_store.replace,
        settings.db_target,
        settings.program_file,
        program,
        "generated",
        note,
    )
    return JSONResponse({"version": version})


# --- change my days (v3-3b step 1) --------------------------------------------------------


class DaysBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    days: TrainingDays
    from_week: int = Field(ge=1, le=60)


async def days(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    program = await run_in_threadpool(_program, settings)
    return JSONResponse(plan_days.days_view(program, _today(settings)))


async def days_preview(request: Request) -> Response:
    body = await _write_body(request, DaysBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    program = await run_in_threadpool(_program, settings)
    try:
        preview = plan_days.preview(program, body.days, body.from_week, _today(settings))
    except plan_days.DaysError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    key = _days.put(str(request.state.caller), preview, time_.monotonic())
    return JSONResponse({"id": key, **plan_days.preview_view(preview)})


async def days_apply(request: Request) -> Response:
    body = await _write_body(request, ApplyBody)
    if isinstance(body, Response):
        return body
    preview = _days.take(body.preview_id, str(request.state.caller), time_.monotonic())
    if preview is None:
        return JSONResponse(
            {"error": "That preview expired. Preview your days again."}, status_code=409
        )
    settings: Settings = request.app.state.settings
    try:
        version, calendar = await run_in_threadpool(
            plan_days.apply,
            settings.db_target,
            settings.program_file,
            preview,
            _today(settings),
        )
    except plan_days.DaysError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return JSONResponse({"version": version, "calendar": calendar})


# --- injury period (v3-7) ------------------------------------------------------------------
#
# The athlete sets "injured from A, back around B"; the app then shows cross-training instead
# of runs and two easier return weeks (engine.injury). Nothing is written to the calendar.


class InjuryBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    start: date
    end: date
    note: str = Field(default="", max_length=200)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _iso(cls, value: object) -> object:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError("dates are YYYY-MM-DD")
        return date.fromisoformat(value)


async def injury(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    today = _today(settings)
    period = await run_in_threadpool(injury_service.current, settings.db_target, today)
    return JSONResponse(injury_service.view(period, today))


async def injury_save(request: Request) -> Response:
    body = await _write_body(request, InjuryBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    today = _today(settings)
    try:
        period = await run_in_threadpool(
            injury_service.save, settings.db_target, body.start, body.end, body.note, today
        )
    except injury_service.InjuryError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return JSONResponse(injury_service.view(period, today))


async def injury_back(request: Request) -> Response:
    body = await _write_body(request, EmptyBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    today = _today(settings)
    try:
        period = await run_in_threadpool(injury_service.back, settings.db_target, today)
    except injury_service.InjuryError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return JSONResponse(injury_service.view(period, today))


async def injury_cancel(request: Request) -> Response:
    body = await _write_body(request, EmptyBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    today = _today(settings)
    if not await run_in_threadpool(injury_service.cancel, settings.db_target, today):
        return JSONResponse({"error": "There's no injury period to cancel."}, status_code=409)
    return JSONResponse(injury_service.view(None, today))


# --- phone notifications (v2-4) -----------------------------------------------------------
#
# The phone subscribes with the app's public key; the scheduled jobs send. Subscriptions are
# untrusted input: the endpoint must be a known push service and the keys must be valid.

PUSH_TEST_MIN_INTERVAL_S = 60.0
_last_push_test: float | None = None
_B64URL = r"^[A-Za-z0-9_-]+$"


class PushKeys(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    p256dh: str = Field(min_length=80, max_length=100, pattern=_B64URL)
    auth: str = Field(min_length=16, max_length=32, pattern=_B64URL)


class SubscribeBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    endpoint: str = Field(min_length=20, max_length=1000, pattern=r"^https://")
    expirationTime: int | None = None
    keys: PushKeys


class UnsubscribeBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    endpoint: str = Field(min_length=20, max_length=1000, pattern=r"^https://")


async def push_status(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    return JSONResponse(await run_in_threadpool(push_service.status, settings))


async def push_subscribe(request: Request) -> Response:
    body = await _write_body(request, SubscribeBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    sub = push_service.Subscription(body.endpoint, body.keys.p256dh, body.keys.auth)
    try:
        await run_in_threadpool(push_service.subscribe, settings.db_target, sub)
    except push_service.PushError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    return JSONResponse({"ok": True})


async def push_unsubscribe(request: Request) -> Response:
    body = await _write_body(request, UnsubscribeBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    removed = await run_in_threadpool(push_service.unsubscribe, settings.db_target, body.endpoint)
    return JSONResponse({"ok": True, "removed": removed})


class EmptyBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


async def push_test(request: Request) -> Response:
    global _last_push_test
    body = await _write_body(request, EmptyBody)
    if isinstance(body, Response):
        return body
    now = time_.monotonic()
    if _last_push_test is not None and now - _last_push_test < PUSH_TEST_MIN_INTERVAL_S:
        return JSONResponse(
            {"error": "Wait a minute before sending another test."}, status_code=429
        )
    _last_push_test = now
    settings: Settings = request.app.state.settings
    message = push_service.Message(
        "🔔 Test notification", "Notifications from your coach are working.", "/", "test"
    )
    out = await run_in_threadpool(
        push_service.send_all, settings.db_target, settings, message, actor="user"
    )
    if not out.ok:
        return JSONResponse({"error": out.message}, status_code=409)
    return JSONResponse({"ok": True, "message": out.message, "sent": out.sent})


# --- keeping data fresh: sync on open / "Sync now" ---------------------------------------
#
# The same rule as the old dashboard: on open, Google Calendar is re-read when older than
# 5 minutes and Garmin when older than 30 (services.sync.refresh). Read-only and free. One
# sync at a time; a forced "Sync now" counts at most once a minute (Garmin rate limits),
# otherwise it falls back to the stale-only rule.

FORCE_MIN_INTERVAL_S = 60.0
_sync_lock = threading.Lock()
_last_forced = [0.0]


class SyncBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    force: bool = False


async def sync(request: Request) -> Response:
    body = await _write_body(request, SyncBody)
    if isinstance(body, Response):
        return body
    settings: Settings = request.app.state.settings
    if not _sync_lock.acquire(blocking=False):
        return JSONResponse({"busy": True, "changed": False, "sources": []})
    try:
        now = time_.monotonic()
        force = body.force and now - _last_forced[0] >= FORCE_MIN_INTERVAL_S
        if force:
            _last_forced[0] = now
        results = await run_in_threadpool(
            live_sync.refresh, settings.db_target, settings, force=force
        )
    finally:
        _sync_lock.release()
    for r in results:
        if r["status"] == "failed":
            log.warning("sync %s failed: %s", r["source"], r.get("message"))
    return JSONResponse(
        {
            "busy": False,
            "forced": force,
            "changed": any(r["changed"] for r in results),
            "sources": results,
        }
    )


async def signin(_: Request) -> Response:
    """Renew Google's sign-in, then go back to the app.

    The PWA's service worker answers page loads from its cache, so a plain reload never
    reaches Google IAP once its session cookie expires (about an hour). /api/ is never
    served from that cache, so navigating here goes through IAP, which signs the athlete
    in again and returns here; the Guard has then verified the caller, and we redirect home.
    """
    return RedirectResponse("/", status_code=303)


async def no_app(_: Request) -> Response:
    return PlainTextResponse(
        "The phone app isn't built yet: run `npm run build` in web/.", status_code=503
    )


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or get_settings()
    routes: list[Route | Mount] = [
        Route("/api/health", health),
        Route("/api/today", today),
        Route("/api/checkin", checkin, methods=["POST"]),
        Route("/api/plan", plan),
        Route("/api/workout/{day}.fit", workout_file),
        Route("/api/progress", progress),
        Route("/api/run/{id}", run),
        Route("/api/coach", coach),
        Route("/api/sync", sync, methods=["POST"]),
        Route("/api/signin", signin),
        Route("/api/calendar/preview", calendar_preview, methods=["POST"]),
        Route("/api/calendar/apply", calendar_apply, methods=["POST"]),
        Route("/api/proposals", proposals),
        Route("/api/proposals/dismiss", proposal_dismiss, methods=["POST"]),
        Route("/api/proposals/preview", proposal_preview, methods=["POST"]),
        Route("/api/setup", setup),
        Route("/api/setup/preview", setup_preview, methods=["POST"]),
        Route("/api/setup/create", setup_create, methods=["POST"]),
        Route("/api/days", days),
        Route("/api/days/preview", days_preview, methods=["POST"]),
        Route("/api/days/apply", days_apply, methods=["POST"]),
        Route("/api/plan-updates", plan_updates),
        Route("/api/plan-updates/apply", plan_update_apply, methods=["POST"]),
        Route("/api/plan-updates/dismiss", plan_update_dismiss, methods=["POST"]),
        Route("/api/plan-updates/undo", plan_update_undo, methods=["POST"]),
        Route("/api/injury", injury),
        Route("/api/injury/save", injury_save, methods=["POST"]),
        Route("/api/injury/back", injury_back, methods=["POST"]),
        Route("/api/injury/cancel", injury_cancel, methods=["POST"]),
        Route("/api/push", push_status),
        Route("/api/push/subscribe", push_subscribe, methods=["POST"]),
        Route("/api/push/unsubscribe", push_unsubscribe, methods=["POST"]),
        Route("/api/push/test", push_test, methods=["POST"]),
    ]
    dist = settings.web_dist
    if (dist / "index.html").is_file():
        routes.append(Mount("/", StaticFiles(directory=dist, html=True), name="web"))
    else:
        routes.append(Route("/", no_app))
    app = Starlette(routes=routes, middleware=[Middleware(Guard)])
    app.state.settings = settings
    return app
