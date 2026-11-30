"""Drive asset generation for a whole storyboard.

Responsibilities:
  * generate each character's reference sheet once (or reuse a provided one),
  * generate every illustrated layer, conditioning character layers on their
    reference sheet so a character stays consistent across scenes,
  * write everything to the paths the keyframer/renderer expect
    (``<assets_dir>/<scene>/<layer>.png``, characters under ``_characters/``).

Supports two modes:
  * ``separate`` — one generation per layer (default, cleanest alpha).
  * ``segment`` — one scene generation split into layers; falls back to
    ``separate`` when the segmentation backend isn't a real one.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from ..models import LayerRole, SceneType, Storyboard
from ..paths import DEFAULT_POSES_DIR, is_provided_art, resolve_layer_asset
from .base import GenRequest, ImageBackend
from .segment import SegmentationBackend, StubSegmentation


@dataclass
class GenManifest:
    character_sheets: dict[str, str] = field(default_factory=dict)  # character id -> path
    layers: dict[str, str] = field(default_factory=dict)  # "scene:layer" -> path
    skipped: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.character_sheets) + len(self.layers)


def _seed_for(*parts: str) -> int:
    import zlib
    return zlib.adler32(":".join(parts).encode("utf-8")) & 0x7FFFFFFF


def _character_prompt(character, layer_prompt: Optional[str]) -> str:
    """Prompt for a character *within a scene*. Prefer an explicit layer prompt,
    else derive from the character's description."""
    if layer_prompt:
        return layer_prompt
    return f"{character.description} in scene, full body, consistent with reference sheet"


def generate_assets(
    sb: Storyboard,
    backend: ImageBackend,
    *,
    assets_dir: str = "out/assets",
    mode: str = "separate",
    segmentation: Optional[SegmentationBackend] = None,
    overwrite: bool = False,
    only_scene: Optional[str] = None,
    seed_salt: int = 0,
    skip_characters: bool = False,
    poses_dir: str = DEFAULT_POSES_DIR,
) -> GenManifest:
    """Generate assets for a storyboard.

    ``only_scene`` restricts work to one scene, ``seed_salt`` perturbs seeds to
    get a different result on regeneration, and ``skip_characters`` reuses
    existing reference sheets instead of regenerating them. The review loop uses
    all three to re-roll just the scenes that failed.
    """
    manifest = GenManifest()
    W, H = sb.project.width, sb.project.height

    # 1) Character reference sheets (generated once, reused everywhere).
    char_dir = os.path.join(assets_dir, "_characters")
    for ch in sb.characters:
        existing = None
        if ch.reference_sheet and os.path.exists(ch.reference_sheet):
            existing = ch.reference_sheet
        elif os.path.exists(os.path.join(char_dir, f"{ch.id}.png")):
            existing = os.path.join(char_dir, f"{ch.id}.png")

        if skip_characters:
            if existing:
                manifest.character_sheets[ch.id] = existing
            continue
        if ch.reference_sheet and os.path.exists(ch.reference_sheet):
            manifest.character_sheets[ch.id] = ch.reference_sheet
            continue
        if not ch.reference_prompt:
            manifest.notes.append(f"character '{ch.id}': no reference_prompt; skipping sheet")
            continue
        out = os.path.join(char_dir, f"{ch.id}.png")
        if os.path.exists(out) and not overwrite:
            manifest.character_sheets[ch.id] = out
            manifest.skipped.append(out)
            continue
        backend.generate_reference_sheet(ch.reference_prompt, out, W, H, seed=_seed_for("char", ch.id))
        manifest.character_sheets[ch.id] = out

    # 2) Per-scene layers.
    use_segment = mode == "segment"
    seg = segmentation or StubSegmentation()
    if use_segment and not seg.real:
        manifest.notes.append(
            f"segmentation backend '{seg.name}' is not a real segmenter; "
            "falling back to per-layer generation for every scene"
        )

    for scene in sb.scenes:
        if scene.type != SceneType.ILLUSTRATED:
            continue
        if only_scene is not None and scene.id != only_scene:
            continue

        if use_segment and seg.real:
            produced = _generate_by_segmentation(scene, backend, seg, assets_dir, W, H, overwrite,
                                                 seed_salt)
            manifest.layers.update(produced)
            continue

        for layer in scene.layers:
            key = f"{scene.id}:{layer.id}"
            out = resolve_layer_asset(layer, scene.id, assets_dir, poses_dir)

            # Provided art (explicit asset or a hand-drawn character pose) is the
            # user's, never AI-drawn and never overwritten. If it's missing we
            # drop in a placeholder once so previews still work.
            if is_provided_art(layer):
                if os.path.exists(out):
                    manifest.layers[key] = out
                    continue
                backend.generate_layer(GenRequest(
                    prompt=layer.prompt or f"placeholder for {layer.id}",
                    out_path=out, width=W, height=H, role=layer.role.value,
                    seed=_seed_for(scene.id, layer.id),
                ))
                manifest.layers[key] = out
                manifest.notes.append(
                    f"scene '{scene.id}' layer '{layer.id}': provided art missing at "
                    f"{out}; wrote a placeholder (drop your real PNG there)"
                )
                continue

            if os.path.exists(out) and not overwrite:
                manifest.layers[key] = out
                manifest.skipped.append(out)
                continue

            char_ref = None
            prompt = layer.prompt or ""
            if layer.role == LayerRole.CHARACTER and layer.character_id:
                ch = sb.character(layer.character_id)
                char_ref = manifest.character_sheets.get(layer.character_id)
                if ch is not None:
                    prompt = _character_prompt(ch, layer.prompt)

            backend.generate_layer(GenRequest(
                prompt=prompt,
                out_path=out,
                width=W,
                height=H,
                role=layer.role.value,
                character_ref=char_ref,
                seed=_seed_for(scene.id, layer.id, str(seed_salt)),
            ))
            manifest.layers[key] = out

    return manifest


def _generate_by_segmentation(scene, backend, seg, assets_dir, W, H, overwrite, seed_salt=0) -> dict[str, str]:
    scene_dir = os.path.join(assets_dir, scene.id)
    os.makedirs(scene_dir, exist_ok=True)
    scene_img = os.path.join(scene_dir, "_scene.png")
    if overwrite or not os.path.exists(scene_img):
        backend.generate_scene(GenRequest(
            prompt=scene.description or scene.id, out_path=scene_img, width=W, height=H,
            seed=_seed_for(scene.id, "scene", str(seed_salt)),
        ))
    specs = [{"id": ly.id, "role": ly.role.value, "prompt": ly.prompt or ""} for ly in scene.layers]
    produced = seg.split(scene_img, specs, scene_dir)
    return {f"{scene.id}:{lid}": path for lid, path in produced.items()}
