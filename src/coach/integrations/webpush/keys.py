"""The app's VAPID signing key (P-256): create it, and derive the public key phones use.

The private key is stored as its raw 32-byte scalar in base64url (43 characters), the form
`py_vapid.Vapid02.from_raw` reads. It is never printed or logged; the public key is not a
secret and is shown by `python -m coach.push_key --status`.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid02

from coach import secrets

ITEM = secrets.PUSH_VAPID_KEY


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_private_key() -> str:
    """A fresh private key, encoded for storage."""
    key = ec.generate_private_key(ec.SECP256R1())
    return b64url(key.private_numbers().private_value.to_bytes(32, "big"))


def is_valid(private_raw: str) -> bool:
    try:
        raw = b64url_decode(private_raw.strip())
    except ValueError:
        return False
    if len(raw) != 32:
        return False
    try:
        Vapid02.from_raw(private_raw.strip().encode("ascii"))
    except ValueError:
        return False
    return True


def vapid(private_raw: str) -> Vapid02:
    return Vapid02.from_raw(private_raw.strip().encode("ascii"))


def public_key(private_raw: str) -> str:
    """The applicationServerKey for the browser: the uncompressed public point, base64url."""
    point = vapid(private_raw).public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return b64url(point)


def stored_public_key() -> str | None:
    """The public key of the stored signing key, or None when there is no (valid) key."""
    if not secrets.has_secret(ITEM):
        return None
    raw = secrets.get_secret(ITEM)
    return public_key(raw) if is_valid(raw) else None
