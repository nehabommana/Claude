"""Text-to-speech backend interface + registry.

A ``TTSBackend`` synthesizes a scene's voiceover text to an audio file at the
path the keyframer already planned (``<assets_dir>/<scene>/voiceover.wav``), so
the renderer picks it up with no further wiring. Real providers (ElevenLabs,
OpenAI, local Coqui) register themselves and load their dependencies lazily.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Optional

# Rough conversational narration pace, used to estimate speech length and to
# warn when a voiceover won't fit its scene.
WORDS_PER_SECOND = 2.6


def estimate_speech_seconds(text: str) -> float:
    words = len(text.split())
    return max(0.8, words / WORDS_PER_SECOND)


@dataclass
class TTSRequest:
    text: str
    out_path: str
    voice: Optional[str] = None
    target_duration: Optional[float] = None  # scene length, when fitting matters


@dataclass
class SynthResult:
    path: str
    duration: float


class TTSBackend(ABC):
    name: str = "base"

    @abstractmethod
    def synthesize(self, req: TTSRequest) -> SynthResult:
        raise NotImplementedError


_REGISTRY: dict[str, Callable[..., TTSBackend]] = {}


def register(name: str):
    def deco(factory: Callable[..., TTSBackend]):
        _REGISTRY[name] = factory
        return factory
    return deco


def get_tts(name: str, **kwargs) -> TTSBackend:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise ValueError(f"unknown TTS backend '{name}'. Available: {available}")
    return _REGISTRY[name](**kwargs)


def available_tts() -> list[str]:
    return sorted(_REGISTRY)
