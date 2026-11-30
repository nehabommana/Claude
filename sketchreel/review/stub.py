"""Stub vision backend: deterministic, dependency-free passing scores.

Scores a scene from a hash of its asset bytes and prompt, landing in a high
range so a clean build passes without a real model. It makes the review loop
runnable and testable offline; swap in a real backend for genuine checking.
"""

from __future__ import annotations

import hashlib
import os

from .base import Assessment, VisionBackend, register


def _score(parts: list[str]) -> float:
    h = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    # Map into [0.82, 0.99] — comfortably above the default thresholds.
    return 0.82 + (h[0] / 255.0) * 0.17


def _fingerprint(path: str) -> str:
    try:
        return f"{path}:{os.path.getsize(path)}"
    except OSError:
        return f"{path}:0"


@register("stub")
class StubVision(VisionBackend):
    name = "stub"

    def __init__(self, **_ignored):
        pass

    def assess(self, scene_id, image_paths, prompt, character_refs) -> Assessment:
        fp = [scene_id, prompt] + [_fingerprint(p) for p in image_paths]
        scene_score = _score(fp)
        char_scores = {
            cid: _score([scene_id, cid, _fingerprint(ref)])
            for cid, ref in character_refs.items()
        }
        return Assessment(scene_score=scene_score, character_scores=char_scores,
                          notes="stub assessment")
