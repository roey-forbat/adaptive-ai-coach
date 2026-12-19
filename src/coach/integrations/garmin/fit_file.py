"""v3-7: the laps of an activity, from its original file (Garmin's FIT SDK decodes it).

The download is untrusted: the ZIP and the FIT inside are size-capped, only lap numbers are
read (no GPS, no names), and every value is validated at the boundary.
"""

from __future__ import annotations

import io
import logging
import zipfile

from garmin_fit_sdk import Decoder, Stream
from pydantic import ValidationError

from coach.domain.models import LAP_INTENSITIES, Lap

log = logging.getLogger(__name__)

MAX_ZIP_BYTES = 25 * 1024 * 1024
MAX_FIT_BYTES = 40 * 1024 * 1024
MAX_LAPS = 400


def fit_from_zip(data: bytes) -> bytes | None:
    """The FIT file inside the download, or None (another format, or too big)."""
    if len(data) > MAX_ZIP_BYTES:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [i for i in z.infolist() if i.filename.lower().endswith(".fit")]
            if len(members) != 1 or members[0].file_size > MAX_FIT_BYTES:
                return None
            with z.open(members[0]) as f:
                raw = f.read(MAX_FIT_BYTES + 1)
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    return raw if len(raw) <= MAX_FIT_BYTES else None


def _int(v: object) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def laps(fit: bytes) -> list[Lap] | None:
    """The laps in a FIT activity file, or None when it isn't a valid FIT file."""
    decoder = Decoder(Stream.from_byte_array(bytearray(fit)))
    if not decoder.is_fit() or not decoder.check_integrity():
        return None
    decoder = Decoder(Stream.from_byte_array(bytearray(fit)))
    messages, errors = decoder.read(merge_heart_rates=False)
    if errors:
        log.warning("FIT file had %d decode errors", len(errors))
        return None
    out: list[Lap] = []
    for m in (messages.get("lap_mesgs") or [])[:MAX_LAPS]:
        if not isinstance(m, dict):
            continue
        intensity = m.get("intensity")
        try:
            out.append(
                Lap(
                    time_s=float(m.get("total_timer_time") or 0),
                    distance_m=float(m.get("total_distance") or 0),
                    avg_hr=_int(m.get("avg_heart_rate")),
                    max_hr=_int(m.get("max_heart_rate")),
                    intensity=intensity if intensity in LAP_INTENSITIES else None,
                )
            )
        except (ValidationError, TypeError, ValueError):
            continue  # one odd lap is skipped, not guessed
    return out
