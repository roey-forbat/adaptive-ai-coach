"""The phone app's backend: a small JSON API over the existing services, plus the built PWA.

    python -m coach.api [--port 8600]          # local: only this PC may connect

Security (docs/security.md -> "Phone app API"):
- **Who:** every request except /api/health is checked. In the cloud (`COACH_AUTH_MODE=iap`)
  Google IAP's signed header must verify and name an allowed email (`access.iap_user`); fail
  closed. Locally, only requests straight from this PC are served (no proxy headers).
- **Writes:** only POST /api/checkin. It needs the custom `X-Coach-Request: 1` header (a
  cross-site form or script can't send it without a CORS preflight, which is never allowed),
  a same-origin `Origin` when present, a small JSON body, and passes strict validation.
- **Headers:** a strict Content-Security-Policy, no framing, no referrer, `no-store` on API
  responses. No CORS.
- Calendar writes and syncs are not exposed here yet (later v2 steps).
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from coach import access
from coach.config import Settings, get_settings
from coach.logging import redact
from coach.program import Program, load_program
from coach.services import checkin as checkin_service
from coach.services.dashboard import load_dashboard_data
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
        now = time.monotonic()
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
        if request.url.path != "/api/health" and caller(request, settings) is None:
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

_program_cache: dict[str, tuple[float, Program | None]] = {}


def _program(settings: Settings) -> Program | None:
    path = settings.program_file
    if not path.is_file():
        return None
    mtime = path.stat().st_mtime
    hit = _program_cache.get(str(path))
    if hit is None or hit[0] != mtime:
        hit = (mtime, load_program(path))
        _program_cache[str(path)] = hit
    return hit[1]


def _today(settings: Settings) -> Any:
    return datetime.now(settings.tz).date()


async def health(_: Request) -> Response:
    return JSONResponse({"ok": True})


async def today(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    return JSONResponse(
        build_today(settings.db_target, settings.tz, _program(settings), _today(settings))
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


async def checkin(request: Request) -> Response:
    if request.headers.get(CSRF_HEADER) != "1" or not _same_origin(request):
        return PlainTextResponse("Forbidden.", status_code=403)
    if not request.headers.get("content-type", "").startswith("application/json"):
        return PlainTextResponse("JSON only.", status_code=415)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return PlainTextResponse("Too large.", status_code=413)
    try:
        body = CheckInBody.model_validate_json(raw)
    except ValidationError as exc:
        fields = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
        return JSONResponse({"error": "invalid", "fields": fields}, status_code=422)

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
    return JSONResponse(build_today(settings.db_target, settings.tz, _program(settings), day))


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
    ]
    dist = settings.web_dist
    if (dist / "index.html").is_file():
        routes.append(Mount("/", StaticFiles(directory=dist, html=True), name="web"))
    else:
        routes.append(Route("/", no_app))
    app = Starlette(routes=routes, middleware=[Middleware(Guard)])
    app.state.settings = settings
    return app
