"""Web Push building blocks: the signing key, encryption (RFC 8291) and signing (RFC 8292).

No network: the HTTP POST is a fake. The encryption is checked by decrypting with the
"phone's" key, and the signature by verifying it with the public key the phone receives.
"""

from __future__ import annotations

import json
import os
from typing import Any

import http_ece
import pytest
import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from coach.integrations.webpush import keys, sender

FCM = "https://fcm.googleapis.com/fcm/send/abc123-device-token"


class Phone:
    """A browser's side of a subscription: its key pair and auth secret."""

    def __init__(self, endpoint: str = FCM) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        point = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.sub = sender.Subscription(endpoint, keys.b64url(point), keys.b64url(self.auth))

    def read(self, body: bytes) -> bytes:
        out: bytes = http_ece.decrypt(
            body, private_key=self.key, auth_secret=self.auth, version="aes128gcm"
        )
        return out


class FakePost:
    def __init__(self, status: int = 201, error: Exception | None = None) -> None:
        self.status, self.error = status, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, **kw: Any) -> Any:
        self.calls.append({"url": url, **kw})
        if self.error:
            raise self.error
        return type("R", (), {"status_code": self.status})()


# --- keys ----------------------------------------------------------------------------------


def test_new_key_is_a_valid_p256_key_with_an_uncompressed_public_point() -> None:
    raw = keys.new_private_key()
    assert len(raw) == 43 and keys.is_valid(raw)
    point = keys.b64url_decode(keys.public_key(raw))
    assert len(point) == 65 and point[0] == 4
    assert keys.new_private_key() != raw


@pytest.mark.parametrize("junk", ["", "short", "!!!!", keys.b64url(b"x" * 31), "A" * 43])
def test_invalid_keys_are_refused(junk: str) -> None:
    assert keys.is_valid(junk) is False


def test_stored_public_key_reads_the_keyring() -> None:
    from coach import secrets

    assert keys.stored_public_key() is None
    raw = keys.new_private_key()
    secrets.set_secret(keys.ITEM, raw)
    assert keys.stored_public_key() == keys.public_key(raw)


# --- endpoints and subscriptions -----------------------------------------------------------


@pytest.mark.parametrize(
    ("endpoint", "ok"),
    [
        (FCM, True),
        ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
        ("https://wns2-db5p.notify.windows.com/w/?token=x", True),
        ("https://web.push.apple.com/abc", True),
        ("http://fcm.googleapis.com/fcm/send/x", False),  # not HTTPS
        ("https://fcm.googleapis.com.evil.example/x", False),
        ("https://evil.example/fcm.googleapis.com", False),
        ("https://user@fcm.googleapis.com/x", False),
        ("https://fcm.googleapis.com:8443/x", False),
        ("https://localhost/x", False),
        ("https://169.254.169.254/computeMetadata/v1/", False),
    ],
)
def test_only_known_push_services_are_contacted(endpoint: str, ok: bool) -> None:
    assert sender.allowed_endpoint(endpoint) is ok


def test_subscription_keys_are_checked() -> None:
    phone = Phone()
    assert sender.check(phone.sub)
    bad = [
        sender.Subscription("https://evil.example/x", phone.sub.p256dh, phone.sub.auth),
        sender.Subscription(FCM, phone.sub.p256dh[:-4], phone.sub.auth),
        sender.Subscription(FCM, phone.sub.p256dh, phone.sub.auth[:-2]),
        sender.Subscription(FCM, keys.b64url(b"\x04" + b"\x01" * 64), phone.sub.auth),  # off-curve
    ]
    for sub in bad:
        with pytest.raises(sender.InvalidSubscriptionError):
            sender.check(sub)


# --- encrypt, sign, send -------------------------------------------------------------------


def test_only_the_phone_can_read_the_message() -> None:
    phone = Phone()
    dh, auth = sender.check(phone.sub)
    body = sender.encrypt(b'{"title": "Today"}', dh, auth)
    assert b"Today" not in body
    assert phone.read(body) == b'{"title": "Today"}'
    with pytest.raises(Exception):  # noqa: B017 - any decryption failure
        Phone().read(body)
    assert sender.encrypt(b"same", dh, auth) != sender.encrypt(b"same", dh, auth)  # fresh keys


def _verify_jwt(token: str, public_point: bytes) -> dict[str, Any]:
    head, claims, sig = token.split(".")
    raw = keys.b64url_decode(sig)
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public_point)
    public.verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
    assert json.loads(keys.b64url_decode(head))["alg"] == "ES256"
    data: dict[str, Any] = json.loads(keys.b64url_decode(claims))
    return data


def test_requests_are_signed_with_the_apps_key() -> None:
    raw = keys.new_private_key()
    h = sender.headers(FCM, raw, "mailto:coach@example.com", ttl=60, urgency="high", topic="x")
    scheme, rest = h["Authorization"].split(" ", 1)
    parts = dict(p.split("=", 1) for p in rest.split(","))
    assert scheme == "vapid" and parts["k"] == keys.public_key(raw)
    claims = _verify_jwt(parts["t"], keys.b64url_decode(parts["k"]))
    assert claims["aud"] == "https://fcm.googleapis.com"
    assert claims["sub"] == "mailto:coach@example.com"
    assert h["TTL"] == "60" and h["Urgency"] == "high" and h["Topic"] == "x"
    assert h["Content-Encoding"] == "aes128gcm"
    other = keys.public_key(keys.new_private_key())
    with pytest.raises(InvalidSignature):
        _verify_jwt(parts["t"], keys.b64url_decode(other))


@pytest.mark.parametrize(
    ("status", "expected"), [(201, "ok"), (404, "gone"), (410, "gone"), (429, "failed")]
)
def test_send_reports_what_the_push_service_said(status: int, expected: str) -> None:
    phone, post = Phone(), FakePost(status)
    result = sender.send(
        phone.sub, b"hi", private_raw=keys.new_private_key(), contact="mailto:a@b.c", post=post
    )
    assert result.status == expected and result.code == status
    [call] = post.calls
    assert call["url"] == FCM and call["allow_redirects"] is False and call["timeout"] > 0
    assert phone.read(call["data"]) == b"hi"


def test_send_survives_network_errors_and_refuses_big_or_foreign_messages() -> None:
    phone, raw = Phone(), keys.new_private_key()
    down = FakePost(error=requests.ConnectionError("down"))
    assert sender.send(phone.sub, b"x", private_raw=raw, contact="mailto:a@b.c", post=down) == (
        sender.SendResult("failed")
    )
    with pytest.raises(ValueError, match="too large"):
        sender.send(
            phone.sub, b"x" * 4000, private_raw=raw, contact="mailto:a@b.c", post=FakePost()
        )
    post = FakePost()
    with pytest.raises(sender.InvalidSubscriptionError):
        sender.send(
            Phone("https://evil.example/x").sub,
            b"x",
            private_raw=raw,
            contact="mailto:a@b.c",
            post=post,
        )
    assert post.calls == []
