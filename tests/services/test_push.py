"""Phone notifications: subscriptions, sending, the two daily messages, the API, the key CLI
and the jobs. Synthetic data, an in-memory keyring and a fake push service: no network.
"""

from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.testclient import TestClient

from coach import jobs, push_key, secrets
from coach.api import app as api
from coach.config import Settings
from coach.db import connect, migrate
from coach.db.repositories import PushSubscriptionRepository
from coach.integrations.webpush import keys
from coach.services import daily_messages
from coach.services import push as push_service
from coach.services.checkin import CheckIn, save
from tests.api.test_api import CSRF, LOCAL, TZ
from tests.integrations.test_webpush import FakePost, Phone

pytest_plugins = ["tests.api.test_api"]

CONTACT = "mailto:coach@example.com"
DAY = date(2026, 12, 2)


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=TZ)


@pytest.fixture
def real_db(tmp_path: Path) -> Path:
    """An empty, migrated database with no demo rows."""
    path = tmp_path / "real.sqlite"
    conn = connect(path)
    migrate(conn)
    conn.close()
    return path


@pytest.fixture
def settings(real_db: Path, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        db_path=real_db,
        timezone="Asia/Jerusalem",
        push_contact=CONTACT,
        program_file=tmp_path / "none.json",
    )


@pytest.fixture
def key() -> str:
    raw = keys.new_private_key()
    secrets.set_secret(keys.ITEM, raw)
    return raw


def _subs(db: Path) -> list[dict[str, Any]]:
    conn = connect(db, read_only=True)
    try:
        return PushSubscriptionRepository(conn).all()
    finally:
        conn.close()


# --- settings and status -------------------------------------------------------------------


def test_contact_must_be_mailto_or_https() -> None:
    assert Settings(_env_file=None, push_contact=" https://coach.example ").push_contact == (
        "https://coach.example"
    )
    assert Settings(_env_file=None, push_contact="").push_contact is None
    with pytest.raises(ValueError, match="mailto"):
        Settings(_env_file=None, push_contact="coach@example.com")


def test_status_needs_a_key_and_a_contact(settings: Settings) -> None:
    assert push_service.status(settings) == {"available": False, "key": None}
    raw = keys.new_private_key()
    secrets.set_secret(keys.ITEM, raw)
    assert push_service.status(settings) == {"available": True, "key": keys.public_key(raw)}
    no_contact = settings.model_copy(update={"push_contact": None})
    assert push_service.status(no_contact)["available"] is False


# --- subscriptions -------------------------------------------------------------------------


def test_subscribe_checks_dedupes_and_caps(real_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    phone = Phone()
    push_service.subscribe(real_db, phone.sub)
    push_service.subscribe(real_db, phone.sub)  # the same phone again: one row
    assert len(_subs(real_db)) == 1
    with pytest.raises(push_service.PushError, match="push service"):
        push_service.subscribe(real_db, Phone("https://evil.example/push").sub)
    monkeypatch.setattr(push_service, "MAX_SUBSCRIPTIONS", 2)
    push_service.subscribe(real_db, Phone(FCM_2).sub)
    with pytest.raises(push_service.PushError, match="Too many"):
        push_service.subscribe(real_db, Phone(FCM_3).sub)
    push_service.subscribe(real_db, phone.sub)  # an existing phone may always refresh
    assert push_service.unsubscribe(real_db, phone.sub.endpoint) is True
    assert push_service.unsubscribe(real_db, phone.sub.endpoint) is False
    assert len(_subs(real_db)) == 1


FCM_2 = "https://fcm.googleapis.com/fcm/send/second-device"
FCM_3 = "https://fcm.googleapis.com/fcm/send/third-device"


# --- sending -------------------------------------------------------------------------------


def test_send_all_encrypts_for_each_phone_and_cleans_up(
    real_db: Path, settings: Settings, key: str
) -> None:
    a, b = Phone(), Phone(FCM_2)
    push_service.subscribe(real_db, a.sub)
    push_service.subscribe(real_db, b.sub)
    post = FakePost(201)
    msg = push_service.Message("☀️ Today: Easy run · 8 km", "Open the app.", "/#/today", "brief")
    out = push_service.send_all(real_db, settings, msg, post=post)
    assert out.ok and out.sent == 2 and "2 phones" in out.message
    payloads = {c["url"]: c["data"] for c in post.calls}
    assert b'"title": "\\u2600' not in a.read(payloads[a.sub.endpoint])  # real UTF-8
    assert "Easy run" in a.read(payloads[a.sub.endpoint]).decode()
    assert "Easy run" in b.read(payloads[b.sub.endpoint]).decode()

    gone = push_service.send_all(real_db, settings, msg, post=FakePost(410))
    assert gone.removed == 2 and _subs(real_db) == []


def test_a_phone_that_keeps_failing_is_dropped(real_db: Path, settings: Settings, key: str) -> None:
    push_service.subscribe(real_db, Phone().sub)
    msg = push_service.checkin_message()
    for _ in range(push_service.MAX_FAILURES - 1):
        out = push_service.send_all(real_db, settings, msg, post=FakePost(500))
        assert not out.ok and out.failed == 1
    assert _subs(real_db)[0]["failures"] == push_service.MAX_FAILURES - 1
    push_service.send_all(real_db, settings, msg, post=FakePost(500))
    assert _subs(real_db) == []


def test_send_all_without_setup_or_phones(real_db: Path, settings: Settings) -> None:
    out = push_service.send_all(real_db, settings, push_service.checkin_message())
    assert not out.ok and "aren't set up" in out.message
    secrets.set_secret(keys.ITEM, keys.new_private_key())
    out = push_service.send_all(real_db, settings, push_service.checkin_message())
    assert out.ok and out.sent == 0


def test_sending_is_audited_without_endpoints(real_db: Path, settings: Settings, key: str) -> None:
    phone = Phone()
    push_service.subscribe(real_db, phone.sub)
    push_service.send_all(real_db, settings, push_service.checkin_message(), post=FakePost())
    conn = connect(real_db, read_only=True)
    rows = conn.execute("SELECT action, details_json FROM audit_log").fetchall()
    conn.close()
    assert [r["action"] for r in rows] == ["push_subscribed", "push_sent"]
    assert "fcm.googleapis.com" not in " ".join(r["details_json"] for r in rows)


# --- the two daily messages ----------------------------------------------------------------


def test_brief_notification_once_in_its_window_on_training_days(
    real_db: Path, settings: Settings, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    brief = SimpleNamespace(title="☀️ Today: Quality run · 7 km")
    monkeypatch.setattr(daily_messages, "build_brief", lambda *a: brief)
    program: Any = object()
    phone = Phone()
    push_service.subscribe(real_db, phone.sub)
    post = FakePost()
    assert push_service.notify_brief_if_due(real_db, settings, program, at(4, 0), post=post) is None
    assert push_service.notify_brief_if_due(real_db, settings, None, at(5, 25), post=post) is None
    out = push_service.notify_brief_if_due(real_db, settings, program, at(5, 25), post=post)
    assert out is not None and out.sent == 1
    assert "Quality run" in phone.read(post.calls[0]["data"]).decode()
    assert post.calls[0]["headers"]["Topic"] == "brief"
    again = push_service.notify_brief_if_due(real_db, settings, program, at(6, 0), post=post)
    assert again is None and len(post.calls) == 1  # once a day

    monkeypatch.setattr(daily_messages, "build_brief", lambda *a: None)  # rest day
    rest = push_service.notify_brief_if_due(
        real_db, settings, program, at(5, 25, date(2026, 12, 3)), post=post
    )
    assert rest is not None and "No workout" in rest.message and len(post.calls) == 1


def test_checkin_reminder_skips_when_already_checked_in(
    real_db: Path, settings: Settings, key: str
) -> None:
    push_service.subscribe(real_db, Phone().sub)
    post = FakePost()
    assert push_service.notify_checkin_if_due(real_db, settings, at(16, 59), post=post) is None
    save(real_db, CheckIn(day=DAY, rpe=None, soreness=2, fatigue=3, pain=None, ill=False))
    out = push_service.notify_checkin_if_due(real_db, settings, at(17, 30), post=post)
    assert out is not None and "already in" in out.message and post.calls == []
    next_day = at(17, 30, date(2026, 12, 3))
    out = push_service.notify_checkin_if_due(real_db, settings, next_day, post=post)
    assert out is not None and out.sent == 1 and post.calls[0]["headers"]["Topic"] == "checkin"
    assert push_service.notify_checkin_if_due(real_db, settings, next_day, post=post) is None


def test_demo_data_never_notifies(db: Path, tmp_path: Path, key: str) -> None:
    demo = Settings(_env_file=None, db_path=db, timezone="Asia/Jerusalem", push_contact=CONTACT)
    push_service.subscribe(db, Phone().sub)
    post = FakePost()
    out = push_service.notify_checkin_if_due(db, demo, at(17, 30), post=post)
    assert out is not None and not out.ok and "demo" in out.message and post.calls == []


# --- API -----------------------------------------------------------------------------------


@pytest.fixture
def client(real_db: Path, tmp_path: Path) -> TestClient:
    s = Settings(
        _env_file=None,
        db_path=real_db,
        program_file=tmp_path / "none.json",
        web_dist=tmp_path / "no-dist",
        timezone="Asia/Jerusalem",
        push_contact=CONTACT,
    )
    api._last_push_test = None
    return TestClient(api.create_app(s), **LOCAL)


def _body(phone: Phone) -> dict[str, Any]:
    return {
        "endpoint": phone.sub.endpoint,
        "expirationTime": None,
        "keys": {"p256dh": phone.sub.p256dh, "auth": phone.sub.auth},
    }


def test_api_status_subscribe_and_unsubscribe(client: TestClient, real_db: Path, key: str) -> None:
    assert client.get("/api/push").json() == {"available": True, "key": keys.public_key(key)}
    phone = Phone()
    assert client.post("/api/push/subscribe", json=_body(phone)).status_code == 403  # no header
    assert client.post("/api/push/subscribe", json=_body(phone), headers=CSRF).status_code == 200
    assert len(_subs(real_db)) == 1
    evil = {**_body(phone), "endpoint": "https://evil.example/push/x"}
    r = client.post("/api/push/subscribe", json=evil, headers=CSRF)
    assert r.status_code == 422 and "push service" in r.json()["error"]
    extra = {**_body(phone), "admin": True}
    assert client.post("/api/push/subscribe", json=extra, headers=CSRF).status_code == 422
    bad_key = {**_body(phone), "keys": {"p256dh": "x" * 87, "auth": "!" * 22}}
    assert client.post("/api/push/subscribe", json=bad_key, headers=CSRF).status_code == 422
    r = client.post("/api/push/unsubscribe", json={"endpoint": phone.sub.endpoint}, headers=CSRF)
    assert r.json() == {"ok": True, "removed": True} and _subs(real_db) == []


def test_api_test_send_is_rate_limited(
    client: TestClient, real_db: Path, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    post = FakePost()
    monkeypatch.setattr("coach.integrations.webpush.sender.requests.post", post)
    phone = Phone()
    client.post("/api/push/subscribe", json=_body(phone), headers=CSRF)
    assert client.post("/api/push/test", json={}).status_code == 403
    r = client.post("/api/push/test", json={}, headers=CSRF)
    assert r.status_code == 200 and r.json()["sent"] == 1
    assert "working" in phone.read(post.calls[0]["data"]).decode()
    assert client.post("/api/push/test", json={}, headers=CSRF).status_code == 429


def test_api_test_send_without_a_key(client: TestClient) -> None:
    r = client.post("/api/push/test", json={}, headers=CSRF)
    assert r.status_code == 409 and "aren't set up" in r.json()["error"]


# --- the key CLI ---------------------------------------------------------------------------


def test_key_cli_create_status_replace_delete(capsys: pytest.CaptureFixture[str]) -> None:
    assert push_key.main(["--status"]) == 0
    assert "No valid notification key" in capsys.readouterr().out
    assert push_key.main(["--create"]) == 0
    raw = secrets.get_secret(keys.ITEM)
    out = capsys.readouterr().out
    assert keys.public_key(raw) in out and raw not in out  # the private key is never shown
    assert push_key.main(["--create"]) == 2  # no silent replacement
    assert push_key.main(["--create", "--replace"]) == 0
    assert secrets.get_secret(keys.ITEM) != raw
    assert push_key.main(["--delete"]) == 0 and not secrets.has_secret(keys.ITEM)


def test_key_cli_to_cloud_passes_the_key_on_stdin_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[tuple[list[str], str | None]] = []

    def runner(argv: list[str], **kw: Any) -> Any:
        calls.append((argv, kw.get("input")))
        code = 1 if argv[1:3] == ["secrets", "describe"] else 0
        return SimpleNamespace(returncode=code)

    assert push_key.main(["--to-cloud"], runner=runner) == 2  # nothing stored yet
    push_key.main(["--create"])
    raw = secrets.get_secret(keys.ITEM)
    assert push_key.main(["--to-cloud"], runner=runner) == 0
    assert [c[0][1:3] for c in calls] == [
        ["secrets", "describe"],
        ["secrets", "create"],
        ["secrets", "versions"],
    ]
    assert all(raw not in " ".join(argv) for argv, _ in calls)  # never an argument
    assert calls[-1][1] == raw and "--data-file=-" in calls[-1][0]
    assert raw not in capsys.readouterr().out


# --- jobs ----------------------------------------------------------------------------------


def test_evening_job_sends_the_checkin_then_the_review(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from coach import review

    order: list[str] = []
    monkeypatch.setattr(
        push_service,
        "notify_checkin_if_due",
        lambda *a, **kw: order.append("push") or push_service.Outcome(True, "sent"),
    )
    monkeypatch.setattr(push_service, "notify_garmin_key_if_due", lambda *a, **kw: None)
    monkeypatch.setattr(review, "main", lambda argv: order.append(" ".join(argv)) or 0)
    assert jobs.main(["evening"]) == 0
    assert order == ["push", "--publish --if-due"]
    assert "push: sent" in capsys.readouterr().out


def test_morning_job_also_notifies(monkeypatch: pytest.MonkeyPatch) -> None:
    from coach import brief

    monkeypatch.setattr(brief, "main", lambda argv: 0)
    monkeypatch.setattr(
        push_service, "notify_brief_if_due", lambda *a, **kw: push_service.Outcome(False, "x")
    )
    assert jobs.main(["morning-brief"]) == 1  # a failed notification fails the run
    monkeypatch.setattr(push_service, "notify_brief_if_due", lambda *a, **kw: None)
    assert jobs.main(["morning-brief"]) == 0


def test_the_cloud_reads_the_key_from_its_documented_env_var(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert secrets.env_name(keys.ITEM) == "COACH_SECRET_PUSH_VAPID_PRIVATE_KEY"
    raw = keys.new_private_key()
    monkeypatch.setenv("COACH_SECRET_PUSH_VAPID_PRIVATE_KEY", raw)
    assert push_service.status(settings) == {"available": True, "key": keys.public_key(raw)}
    docs = (Path(__file__).resolve().parents[2] / "docs" / "cloud-deployment.md").read_text(
        encoding="utf-8"
    )
    assert "COACH_SECRET_PUSH_VAPID_PRIVATE_KEY" in docs
