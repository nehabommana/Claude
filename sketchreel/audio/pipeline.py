"""Synthesize voiceovers for a storyboard.

For each scene whose ``audio.voiceover`` text is set (and that has no
pre-recorded ``audio_file``), synthesize narration to
``<assets_dir>/<scene>/voiceover.wav`` — the exact path the keyframer planned —
and flag any voiceover whose estimated speech length overruns its scene.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from ..models import Storyboard
from .base import TTSBackend, TTSRequest, estimate_speech_seconds


@dataclass
class VoiceManifest:
    tracks: dict[str, str] = field(default_factory=dict)  # scene id -> wav path
    skipped: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def generate_voiceovers(
    sb: Storyboard,
    backend: TTSBackend,
    *,
    assets_dir: str = "out/assets",
    overwrite: bool = False,
) -> VoiceManifest:
    manifest = VoiceManifest()

    for scene in sb.scenes:
        audio = scene.audio
        if audio is None or not audio.voiceover or audio.audio_file:
            continue

        out = os.path.join(assets_dir, scene.id, "voiceover.wav")
        if os.path.exists(out) and not overwrite:
            manifest.tracks[scene.id] = out
            manifest.skipped.append(out)
            continue

        est = estimate_speech_seconds(audio.voiceover)
        if est > scene.duration + 0.25:
            manifest.notes.append(
                f"scene '{scene.id}': voiceover ~{est:.1f}s may overrun the "
                f"{scene.duration:g}s scene; it will be fit to the scene length"
            )

        result = backend.synthesize(TTSRequest(
            text=audio.voiceover,
            out_path=out,
            voice=audio.voice,
            target_duration=scene.duration,
        ))
        manifest.tracks[scene.id] = result.path

    return manifest
