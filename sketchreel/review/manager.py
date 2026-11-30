"""The review loop.

For each illustrated scene: assess it, and if the scene score or any present
character's match falls below threshold, regenerate that scene's layers with a
fresh seed and re-assess — up to ``max_retries`` times. This is the
self-correcting behaviour that keeps characters on-model and scenes on-prompt.

The loop logic is pure orchestration and fully testable offline with the stub
backends; a real vision backend and image backend slot in unchanged.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from ..generate import ImageBackend, generate_assets
from ..models import LayerRole, SceneType, Storyboard
from .base import Assessment, VisionBackend


@dataclass
class SceneReview:
    scene_id: str
    passed: bool
    attempts: int
    scene_score: float
    character_scores: dict[str, float] = field(default_factory=dict)
    notes: str = ""


@dataclass
class ReviewReport:
    scenes: list[SceneReview] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(s.passed for s in self.scenes)

    @property
    def regenerated(self) -> int:
        return sum(max(0, s.attempts - 1) for s in self.scenes)


def _scene_prompt(scene) -> str:
    if scene.description:
        return scene.description
    return "; ".join(ly.prompt for ly in scene.layers if ly.prompt)


def _scene_images(scene, assets_dir: str) -> list[str]:
    paths = []
    for ly in scene.layers:
        p = ly.asset if (ly.asset and os.path.exists(ly.asset)) \
            else os.path.join(assets_dir, scene.id, f"{ly.id}.png")
        if os.path.exists(p):
            paths.append(p)
    return paths


def _character_refs(sb: Storyboard, scene, assets_dir: str) -> dict[str, str]:
    char_dir = os.path.join(assets_dir, "_characters")
    ids = set(scene.characters)
    ids.update(ly.character_id for ly in scene.layers
               if ly.role == LayerRole.CHARACTER and ly.character_id)
    refs = {}
    for cid in ids:
        ch = sb.character(cid)
        if ch and ch.reference_sheet and os.path.exists(ch.reference_sheet):
            refs[cid] = ch.reference_sheet
        elif os.path.exists(os.path.join(char_dir, f"{cid}.png")):
            refs[cid] = os.path.join(char_dir, f"{cid}.png")
    return refs


def _passes(a: Assessment, scene_threshold: float, char_threshold: float) -> bool:
    if a.scene_score < scene_threshold:
        return False
    return all(score >= char_threshold for score in a.character_scores.values())


def review_and_fix(
    sb: Storyboard,
    vision: VisionBackend,
    image_backend: ImageBackend,
    *,
    assets_dir: str = "out/assets",
    scene_threshold: float = 0.75,
    character_threshold: float = 0.75,
    max_retries: int = 2,
    mode: str = "separate",
) -> ReviewReport:
    report = ReviewReport()

    for scene in sb.scenes:
        if scene.type != SceneType.ILLUSTRATED:
            continue

        prompt = _scene_prompt(scene)
        attempts = 0
        assessment: Optional[Assessment] = None

        while True:
            attempts += 1
            assessment = vision.assess(
                scene.id, _scene_images(scene, assets_dir), prompt,
                _character_refs(sb, scene, assets_dir),
            )
            if _passes(assessment, scene_threshold, character_threshold):
                break
            if attempts > max_retries:
                break
            # Re-roll just this scene's layers with a fresh seed.
            generate_assets(
                sb, image_backend, assets_dir=assets_dir, mode=mode,
                only_scene=scene.id, seed_salt=attempts, skip_characters=True,
                overwrite=True,
            )

        report.scenes.append(SceneReview(
            scene_id=scene.id,
            passed=_passes(assessment, scene_threshold, character_threshold),
            attempts=attempts,
            scene_score=assessment.scene_score,
            character_scores=dict(assessment.character_scores),
            notes=assessment.notes,
        ))

    return report
