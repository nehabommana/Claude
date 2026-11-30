"""Single source of truth for where a layer's image lives.

Keeping this in one place means the keyframer (which tells the renderer where
to read art) and the generation pipeline (which decides what to draw) can never
disagree about a layer's path.

Resolution order for a layer:
  1. an explicit ``asset`` path on the layer (provided art, wins outright);
  2. a character ``pose`` -> ``<poses_dir>/<character_id>/<pose>.png`` (hybrid
     workflow: hand-drawn character cut-out);
  3. otherwise the generated path ``<assets_dir>/<scene_id>/<layer_id>.png``.
"""

from __future__ import annotations

import os

from .models import Layer, LayerRole

DEFAULT_POSES_DIR = "art/characters"


def character_pose_path(poses_dir: str, character_id: str, pose: str) -> str:
    return os.path.join(poses_dir, character_id, f"{pose}.png")


def is_provided_art(layer: Layer) -> bool:
    """True when the layer's art is supplied by the user (explicit asset or a
    hand-drawn character pose) rather than AI-generated."""
    if layer.asset:
        return True
    return layer.role == LayerRole.CHARACTER and bool(layer.pose)


def resolve_layer_asset(
    layer: Layer,
    scene_id: str,
    assets_dir: str,
    poses_dir: str = DEFAULT_POSES_DIR,
) -> str:
    if layer.asset:
        return layer.asset
    if layer.role == LayerRole.CHARACTER and layer.pose and layer.character_id:
        return character_pose_path(poses_dir, layer.character_id, layer.pose)
    return os.path.join(assets_dir, scene_id, f"{layer.id}.png")
