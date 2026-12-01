"""Send one encrypted, signed notification to one subscription (RFC 8291 + RFC 8292).

`send()` never raises for push-service answers: it reports `ok`, `gone` (404/410: the
phone unsubscribed or the app was removed; delete the subscription) or `failed`.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

import http_ece
import requests
from cryptography.hazmat.primitives.asymmetric import ec

from coach.integrations.webpush.keys import b64url_decode, vapid

# Only these push services are ever contacted (a subscription is untrusted input: without
# this an attacker could make the server POST to any URL).
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
PUSH_HOST_SUFFIXES = (".notify.windows.com", ".push.apple.com")
MAX_PAYLOAD = 3000  # the push services accept 4 KB after encryption
TIMEOUT_S = 10.0
CLAIM_LIFETIME_S = 12 * 3600  # VAPID tokens may live at most 24 h

Status = Literal["ok", "gone", "failed"]
Post = Callable[..., Any]


class InvalidSubscriptionError(ValueError):
    pass


@dataclass(frozen=True)
class Subscription:
    endpoint: str
    p256dh: str  # the phone's public key, base64url (65 bytes)
    auth: str  # the phone's auth secret, base64url (16 bytes)


@dataclass(frozen=True)
class SendResult:
    status: Status
    code: int | None = None


def allowed_endpoint(endpoint: str) -> bool:
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    return (
        parts.scheme == "https"
        and parts.port in (None, 443)
        and not parts.username
        and (host in PUSH_HOSTS or host.endswith(PUSH_HOST_SUFFIXES))
    )


def check(sub: Subscription) -> tuple[bytes, bytes]:
    """The decoded keys, or InvalidSubscriptionError."""
    if not allowed_endpoint(sub.endpoint):
        raise InvalidSubscriptionError("not a known push service")
    try:
        dh, auth = b64url_decode(sub.p256dh), b64url_decode(sub.auth)
    except ValueError as exc:
        raise InvalidSubscriptionError("bad key encoding") from exc
    if len(dh) != 65 or dh[0] != 4 or len(auth) != 16:
        raise InvalidSubscriptionError("bad key length")
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), dh)
    except ValueError as exc:
        raise InvalidSubscriptionError("not a P-256 point") from exc
    return dh, auth


def encrypt(payload: bytes, dh: bytes, auth: bytes) -> bytes:
    """RFC 8291 aes128gcm: a fresh sender key and salt for every message."""
    sender = ec.generate_private_key(ec.SECP256R1())
    # With no keyid, http-ece puts the sender's public key in the header (RFC 8291 s. 4).
    body: bytes = http_ece.encrypt(
        payload,
        salt=os.urandom(16),
        private_key=sender,
        dh=dh,
        auth_secret=auth,
        version="aes128gcm",
    )
    return body


def headers(
    endpoint: str, private_raw: str, contact: str, *, ttl: int, urgency: str, topic: str | None
) -> dict[str, str]:
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "sub": contact,
        "exp": int(time.time()) + CLAIM_LIFETIME_S,
    }
    out: dict[str, str] = dict(vapid(private_raw).sign(claims))
    out.update(
        {
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(ttl),
            "Urgency": urgency,
        }
    )
    if topic:
        out["Topic"] = topic  # a newer message with the same topic replaces an undelivered one
    return out


def send(
    sub: Subscription,
    payload: bytes,
    *,
    private_raw: str,
    contact: str,
    ttl: int = 4 * 3600,
    urgency: str = "normal",
    topic: str | None = None,
    post: Post | None = None,
) -> SendResult:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload too large")
    dh, auth = check(sub)
    body = encrypt(payload, dh, auth)
    try:
        res = (post or requests.post)(
            sub.endpoint,
            data=body,
            headers=headers(
                sub.endpoint, private_raw, contact, ttl=ttl, urgency=urgency, topic=topic
            ),
            timeout=TIMEOUT_S,
            allow_redirects=False,
        )
    except requests.RequestException:
        return SendResult("failed")
    code = int(res.status_code)
    if 200 <= code < 300:
        return SendResult("ok", code)
    if code in (404, 410):
        return SendResult("gone", code)
    return SendResult("failed", code)
