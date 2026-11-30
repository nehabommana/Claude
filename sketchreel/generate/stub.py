"""Stub image backend: deterministic, dependency-free placeholder art.

Produces valid transparent PNGs (via the stdlib writer) whose colour is derived
from the prompt, so the whole generation -> render pipeline runs and is testable
offline with zero third-party packages. It is the reference implementation of
the ``ImageBackend`` contract and the default backend until a real provider is
configured.
"""

from __future__ import annotations

import hashlib
import os

from .base import GenRequest, ImageBackend, register
from .png import band_png, solid_png


def _color_from(text: str, seed) -> tuple[int, int, int, int]:
    h = hashlib.sha256(f"{seed}:{text}".encode("utf-8")).digest()
    # Keep it fairly light/saturated so stub layers are easy to tell apart.
    r, g, b = 60 + h[0] % 170, 60 + h[1] % 170, 60 + h[2] % 170
    return r, g, b, 255


@register("stub")
class StubBackend(ImageBackend):
    name = "stub"

    def __init__(self, **_ignored):
        # Accept and ignore config a real backend would use (api keys, model...).
        pass

    def generate_layer(self, req: GenRequest) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(req.out_path)) or ".", exist_ok=True)
        rgba = _color_from(req.prompt or req.role, req.seed)

        if req.role == "background":
            solid_png(req.out_path, req.width, req.height, rgba)
        elif req.role == "character":
            # A centred figure-ish band so character placement reads.
            band_png(req.out_path, req.width, req.height, rgba,
                     top_frac=0.35, bottom_frac=0.9, side_frac=0.32)
        elif req.role == "prop":
            band_png(req.out_path, req.width, req.height, rgba,
                     top_frac=0.3, bottom_frac=0.55, side_frac=0.38)
        else:  # midground / foreground
            band_png(req.out_path, req.width, req.height, rgba,
                     top_frac=0.5, bottom_frac=0.92, side_frac=0.08)
        return req.out_path
