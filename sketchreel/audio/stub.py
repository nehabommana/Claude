"""Silent stub TTS backend.

Writes a valid, silent WAV sized to the scene (or to the estimated speech
length) using the standard-library ``wave`` module — no network, no models, no
cost. It lets the full pipeline produce a timed, muxable audio track offline so
timing can be previewed before a real voice is wired in. Register a real
backend to get actual narration.
"""

from __future__ import annotations

import os
import wave

from .base import SynthResult, TTSBackend, TTSRequest, estimate_speech_seconds, register

_FRAMERATE = 22050
_SAMPWIDTH = 2  # 16-bit
_CHANNELS = 1


@register("stub")
class SilentTTS(TTSBackend):
    name = "stub"

    def __init__(self, **_ignored):
        pass

    def synthesize(self, req: TTSRequest) -> SynthResult:
        duration = req.target_duration or estimate_speech_seconds(req.text)
        os.makedirs(os.path.dirname(os.path.abspath(req.out_path)) or ".", exist_ok=True)

        nframes = int(duration * _FRAMERATE)
        with wave.open(req.out_path, "wb") as w:
            w.setnchannels(_CHANNELS)
            w.setsampwidth(_SAMPWIDTH)
            w.setframerate(_FRAMERATE)
            w.writeframes(b"\x00\x00" * nframes)  # silence
        return SynthResult(path=req.out_path, duration=duration)
