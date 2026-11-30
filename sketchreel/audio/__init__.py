"""Audio: voiceover synthesis. Core + silent stub are stdlib-only; real TTS
providers register themselves and load their deps lazily."""

from .base import (
    SynthResult,
    TTSBackend,
    TTSRequest,
    available_tts,
    estimate_speech_seconds,
    get_tts,
    register,
)
from .pipeline import VoiceManifest, generate_voiceovers

# Registers the "stub" (silent) backend.
from . import stub  # noqa: F401

__all__ = [
    "SynthResult",
    "TTSBackend",
    "TTSRequest",
    "available_tts",
    "estimate_speech_seconds",
    "get_tts",
    "register",
    "VoiceManifest",
    "generate_voiceovers",
]
