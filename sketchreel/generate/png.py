"""A dependency-free PNG writer (standard library only).

Used by the ``stub`` image backend so the generation pipeline is fully runnable
and testable without Pillow or any ML stack. Real backends produce their PNGs
however they like; this exists purely so the plumbing has a zero-dependency
reference implementation.

Writes 8-bit RGBA (PNG color type 6) with filter type 0 scanlines.
"""

from __future__ import annotations

import struct
import zlib
from typing import Callable

_SIG = b"\x89PNG\r\n\x1a\n"
_TRANSPARENT = (0, 0, 0, 0)


def _chunk(out: bytearray, typ: bytes, data: bytes) -> None:
    out += struct.pack(">I", len(data))
    out += typ
    out += data
    out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)


def write_png_rows(path: str, width: int, height: int, row_fn: Callable[[int], bytes]) -> None:
    """Write a PNG where ``row_fn(y)`` returns exactly ``width * 4`` bytes (RGBA)."""
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        row = row_fn(y)
        if len(row) != stride:
            raise ValueError(f"row {y} has {len(row)} bytes, expected {stride}")
        raw.append(0)  # filter type: none
        raw += row

    out = bytearray(_SIG)
    _chunk(out, b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    _chunk(out, b"IDAT", zlib.compress(bytes(raw), 6))
    _chunk(out, b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(out)


def solid_png(path: str, width: int, height: int, rgba: tuple[int, int, int, int]) -> None:
    row = bytes(rgba) * width
    write_png_rows(path, width, height, lambda y: row)


def band_png(
    path: str,
    width: int,
    height: int,
    rgba: tuple[int, int, int, int],
    *,
    top_frac: float = 0.45,
    bottom_frac: float = 0.95,
    side_frac: float = 0.1,
) -> None:
    """Transparent frame with a solid horizontal band of ``rgba`` — enough shape
    for compositing/parallax to be visible in a stub render."""
    top = int(height * top_frac)
    bottom = int(height * bottom_frac)
    side = int(width * side_frac)

    transparent_row = bytes(_TRANSPARENT) * width
    inside_row = (
        bytes(_TRANSPARENT) * side
        + bytes(rgba) * (width - 2 * side)
        + bytes(_TRANSPARENT) * side
    )
    # Guard against rounding leaving the row the wrong length.
    if len(inside_row) != width * 4:
        inside_row = (inside_row + transparent_row)[: width * 4]

    def row_fn(y: int) -> bytes:
        return inside_row if top <= y < bottom else transparent_row

    write_png_rows(path, width, height, row_fn)


def read_png_size(path: str) -> tuple[int, int]:
    """Parse width/height from a PNG's IHDR. Used by tests to verify output."""
    with open(path, "rb") as fh:
        sig = fh.read(8)
        if sig != _SIG:
            raise ValueError("not a PNG")
        fh.read(4)  # IHDR length
        if fh.read(4) != b"IHDR":
            raise ValueError("missing IHDR")
        w, h = struct.unpack(">II", fh.read(8))
        return w, h
