"""Draw the phone app's PNG icons (the same shapes as web/public/icon.svg). Stdlib only.

python scripts/make_icons.py   # writes web/public/icon-{192,512,maskable-512}.png
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

NIGHT = (0x0B, 0x10, 0x20)
SUNRISE = (0xF9, 0x73, 0x16)
MUTED = (0x94, 0xA3, 0xB8)
OUT = Path(__file__).resolve().parents[1] / "web" / "public"


def _round_rect(x: float, y: float, x0: float, y0: float, x1: float, y1: float, r: float) -> bool:
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _color(x: float, y: float, *, maskable: bool) -> tuple[tuple[int, int, int], float]:
    """Colour and alpha at a point in the 512-unit design space."""
    if not maskable and not _round_rect(x, y, 0, 0, 512, 512, 112):
        return NIGHT, 0.0
    if y <= 320 and (x - 256) ** 2 + (y - 320) ** 2 <= 120 * 120:
        return SUNRISE, 1.0
    if _round_rect(x, y, 96, 336, 416, 352, 8):
        return MUTED, 1.0
    if _round_rect(x, y, 160, 376, 352, 392, 8):
        mix = 0.55
        return tuple(round(m * mix + n * (1 - mix)) for m, n in zip(MUTED, NIGHT, strict=True)), 1.0  # type: ignore[return-value]
    return NIGHT, 1.0


def render(size: int, *, maskable: bool = False) -> bytes:
    scale = 512 / size
    # Maskable icons must keep the art inside the central 80%: shrink it around the centre.
    shrink = 0.8 if maskable else 1.0
    rows = bytearray()
    offsets = (0.25, 0.75)
    for py in range(size):
        rows.append(0)  # PNG filter: none
        for px in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for oy in offsets:
                for ox in offsets:
                    x = ((px + ox) * scale - 256) / shrink + 256
                    y = ((py + oy) * scale - 256) / shrink + 256
                    (r, g, b), a = _color(x, y, maskable=maskable)
                    acc[0] += r * a
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            alpha = acc[3] / 4
            if alpha:
                rows += bytes(round(c / acc[3]) for c in acc[:3]) + bytes([round(alpha * 255)])
            else:
                rows += b"\x00\x00\x00\x00"
    return _png(size, size, bytes(rows))


def _png(w: int, h: int, raw: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, maskable in (
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("icon-maskable-512.png", 512, True),
    ):
        (OUT / name).write_bytes(render(size, maskable=maskable))
        print(f"wrote {OUT / name}")


if __name__ == "__main__":
    main()
