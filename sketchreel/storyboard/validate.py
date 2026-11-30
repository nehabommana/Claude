"""Semantic validation beyond structural parsing.

`Storyboard.from_dict` already rejects malformed shapes. This layer catches
cross-references and consistency issues that only make sense once the whole
storyboard is assembled (unknown character ids, text timings outside the
scene, mismatched format, etc.). It returns a list of human-readable warnings
so callers can decide whether to treat them as fatal.
"""

from __future__ import annotations

from ..models import LayerRole, SceneType, Storyboard


def validate_storyboard(sb: Storyboard) -> list[str]:
    warnings: list[str] = []
    known_characters = {c.id for c in sb.characters}
    seen_scene_ids: set[str] = set()

    # Characters must declare how their reference sheet is obtained.
    for ch in sb.characters:
        if not ch.reference_sheet and not ch.reference_prompt:
            warnings.append(
                f"character '{ch.id}': has neither 'reference_sheet' nor "
                "'reference_prompt'; consistency conditioning won't be possible"
            )

    for i, scene in enumerate(sb.scenes):
        where = f"scene[{i}] '{scene.id}'"

        if scene.id in seen_scene_ids:
            warnings.append(f"{where}: duplicate scene id")
        seen_scene_ids.add(scene.id)

        # Character references must resolve.
        for cid in scene.characters:
            if cid not in known_characters:
                warnings.append(f"{where}: references unknown character '{cid}'")
        for ly in scene.layers:
            if ly.role == LayerRole.CHARACTER and ly.character_id not in known_characters:
                warnings.append(
                    f"{where} layer '{ly.id}': character_id "
                    f"'{ly.character_id}' is not defined"
                )

        # Text timings must fit inside the scene.
        for ti, txt in enumerate(scene.texts):
            end = txt.end if txt.end is not None else scene.duration
            if txt.start > scene.duration:
                warnings.append(
                    f"{where} text[{ti}]: starts at {txt.start}s, after the "
                    f"scene ends ({scene.duration}s)"
                )
            if end > scene.duration + 1e-6:
                warnings.append(
                    f"{where} text[{ti}]: ends at {end}s, past the scene "
                    f"end ({scene.duration}s)"
                )
            if end < txt.start:
                warnings.append(f"{where} text[{ti}]: end is before start")

        # Captions belong to live-action scenes.
        if scene.captions and scene.type != SceneType.LIVE_ACTION:
            warnings.append(f"{where}: captions are only used by live_action scenes")

        # Illustrated scenes should have a clear depth spread for parallax.
        if scene.type == SceneType.ILLUSTRATED:
            depths = [ly.depth for ly in scene.layers]
            if len(depths) > 1 and max(depths) - min(depths) < 1e-6:
                warnings.append(
                    f"{where}: all layers share the same depth; parallax will be flat"
                )

    return warnings
