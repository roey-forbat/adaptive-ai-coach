"""Replacing the Garmin key: the expiry notice, its notification, and the one-command swap."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from starlette.testclient import TestClient

from coach import secrets
from coach.api import app as api
from coach.config import Settings
from coach.db import connect
from coach.db.repositories import SyncStateRepository
from coach.integrations.garmin import set_key
from coach.integrations.garmin.client import GarminAuthError, GarminClient, GarminRequestError
from coach.services import garmin_key
from coach.services import push as push_service
from coach.services import sync as live_sync
from tests.api.test_api import LOCAL
from tests.integrations.garmin.fakes import FAKE_KEY, FakeGarmin
from tests.integrations.test_webpush import FakePost, Phone

pytest_plugins = ["tests.api.test_api", "tests.services.test_push"]

UNTIL = date(2027, 2, 15)


def fail(db: Path, error: str) -> None:
    conn = connect(db)
    SyncStateRepository(conn).record_failure("garmin", error)
    conn.close()


def refuse(settings: Settings, times: int = 1) -> None:
    """Real syncs against a fake Garmin that answers 401 to the key exchange."""
    secrets.set_secret(secrets.GARMIN_API_KEY, FAKE_KEY)
    fake = FakeGarmin(date(2026, 10, 1), 1)
    fake.override = lambda _r: httpx.Response(401)
    for _ in range(times):
        client = GarminClient(
            lambda: FAKE_KEY, transport=fake.transport(), sleep=lambda _s: None, clock=lambda: 0.0
        )
        assert not live_sync.sync_garmin(settings.db_target, settings, client=client).ok


def with_date(settings: Settings) -> Settings:
    return settings.model_copy(update={"garmin_key_expires": UNTIL})


@pytest.mark.parametrize(
    ("left", "state", "title"),
    [
        (15, None, None),
        (14, "soon", "in 14 days"),
        (1, "soon", "tomorrow"),
        (0, "soon", "today"),
        (-1, "expired", "has expired"),
    ],
)
def test_notice_by_days_left(
    real_db: Path, settings: Settings, left: int, state: str | None, title: str | None
) -> None:
    note = garmin_key.notice(real_db, with_date(settings), UNTIL - timedelta(days=left))
    assert (note.state if note else None) == state
    assert note is None or str(title) in note.title


def test_no_date_means_no_early_warning(real_db: Path, settings: Settings) -> None:
    assert garmin_key.notice(real_db, settings, UNTIL) is None
    secrets.set_secret(secrets.GARMIN_KEY_EXPIRES, UNTIL.isoformat())  # on the PC
    assert garmin_key.notice(real_db, settings, UNTIL) is not None


def test_a_refused_key_is_reported_but_not_a_hiccup(real_db: Path, settings: Settings) -> None:
    refuse(settings)
    assert garmin_key.notice(real_db, settings, UNTIL) is None
    refuse(settings)
    note = garmin_key.notice(real_db, settings, UNTIL)
    assert note is not None and note.state == "expired" and "refused" in note.title
    fail(real_db, "GarminRequestError: GET /x: HTTP 500 after 4 attempts")
    assert garmin_key.notice(real_db, settings, UNTIL) is None


def test_a_key_that_still_works_after_its_date_is_not_expired(
    real_db: Path, settings: Settings
) -> None:
    conn = connect(real_db)
    SyncStateRepository(conn).record_success("garmin", None)
    conn.close()
    old = settings.model_copy(update={"garmin_key_expires": date(2020, 1, 1)})
    assert garmin_key.notice(real_db, old, date(2020, 2, 1)) is None


def test_one_notification_per_step(real_db: Path, settings: Settings) -> None:
    from coach.integrations.webpush import keys

    secrets.set_secret(keys.ITEM, keys.new_private_key())
    push_service.subscribe(real_db, Phone().sub)
    s, post = with_date(settings), FakePost()

    def evening(left: int, hour: int = 17) -> Any:
        now = datetime.combine(UNTIL - timedelta(days=left), time(hour, 30), tzinfo=s.tz)
        return push_service.notify_garmin_key_if_due(real_db, s, now, post=post)

    assert evening(20) is None and evening(14, hour=9) is None
    sent = [left for left in range(14, -4, -1) if (o := evening(left)) and o.sent == 1]
    assert sent == [14, 3, -1] and len(post.calls) == 3


def test_today_shows_the_notice(real_db: Path, settings: Settings) -> None:
    refuse(settings, times=2)
    client = TestClient(api.create_app(settings), **LOCAL)
    note = client.get("/api/today").json()["garmin_key"]
    assert note["state"] == "expired" and note["url"].startswith("https://connect.garmin.com/")


# --- set_key ---------------------------------------------------------------------------------


class Gcloud:
    def __init__(self, fail_on: str = "") -> None:
        self.calls: list[tuple[list[str], str | None]] = []
        self.fail_on = fail_on

    def __call__(self, argv: list[str], **kw: Any) -> Any:
        self.calls.append((argv, kw.get("input")))
        return SimpleNamespace(returncode=1 if self.fail_on and self.fail_on in argv else 0)


def replace(monkeypatch: pytest.MonkeyPatch, *argv: str, days: str = "", **kw: Any) -> int:
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    args = {"check": lambda _k: None, "runner": Gcloud(), **kw}
    return set_key.main(list(argv), prompt=lambda _m: FAKE_KEY, ask=lambda _m: days, **args)


def test_replace_here_and_in_the_cloud(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = Gcloud()
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date()
    assert replace(monkeypatch, "--cloud", days="90", runner=run) == 0
    until = secrets.get_secret(secrets.GARMIN_KEY_EXPIRES)
    assert 89 <= (date.fromisoformat(until) - today).days <= 91
    assert [c[0][1:4] for c in run.calls] == [
        ["secrets", "versions", "add"],
        ["run", "services", "update"],
        ["run", "jobs", "update"],
    ]
    assert run.calls[0][1] == FAKE_KEY  # on stdin, never an argument, never printed
    assert all(FAKE_KEY not in " ".join(argv) for argv, _ in run.calls)
    assert all(f"--update-env-vars=COACH_GARMIN_KEY_EXPIRES={until}" in c[0] for c in run.calls[1:])
    assert FAKE_KEY not in capsys.readouterr().out


@pytest.mark.parametrize("error", [GarminAuthError("no"), GarminRequestError("down")])
def test_a_key_garmin_does_not_accept_replaces_nothing(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    secrets.set_secret(secrets.GARMIN_API_KEY, "the-old-key-0123456789")

    def check(_key: str) -> None:
        raise error

    run = Gcloud()
    assert replace(monkeypatch, "--cloud", check=check, runner=run) == 1
    assert replace(monkeypatch, "--cloud", days="45", runner=run) == 2
    assert secrets.get_secret(secrets.GARMIN_API_KEY) == "the-old-key-0123456789"
    assert run.calls == []


def test_a_failed_cloud_step_can_be_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    assert set_key.main(["--retry-cloud"], runner=Gcloud()) == 2  # nothing stored yet
    broken = Gcloud(fail_on="secrets")
    assert replace(monkeypatch, "--cloud", runner=broken) == 1
    assert len(broken.calls) == 1  # the app isn't told about a key it doesn't have
    assert set_key.main(["--retry-cloud"], runner=Gcloud(fail_on="jobs")) == 1
    assert set_key.main(["--retry-cloud"], runner=Gcloud()) == 0


def test_only_the_date_of_the_current_key(capsys: pytest.CaptureFixture[str]) -> None:
    run = Gcloud()
    assert set_key.main(["--expires", "2027-02-15", "--cloud"], runner=run) == 0
    assert [c[0][1] for c in run.calls] == ["run", "run"]  # the key isn't touched
    set_key.main(["--status"])
    assert "2027-02-15" in capsys.readouterr().out
