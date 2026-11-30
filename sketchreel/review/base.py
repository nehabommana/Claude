"""Vision review backend interface + registry.

A ``VisionBackend`` inspects a scene's imagery and returns raw quality scores:
how well the scene matches its intended prompt, and how well each present
character matches its reference sheet. Pass/fail thresholds live in the review
manager, not the backend, so policy stays in one place.

Real backends send a rendered scene frame (and the reference sheets) to a
vision model; the stub scores deterministically from the asset bytes so the
review loop is testable offline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Assessment:
    scene_score: float  # 0..1, higher is better
    character_scores: dict[str, float] = field(default_factory=dict)  # character id -> 0..1
    notes: str = ""


class VisionBackend(ABC):
    name: str = "base"

    @abstractmethod
    def assess(
        self,
        scene_id: str,
        image_paths: list[str],
        prompt: str,
        character_refs: dict[str, str],
    ) -> Assessment:
        """Score a scene. ``image_paths`` are the scene's layer PNGs (or a
        rendered frame); ``character_refs`` maps present character ids to their
        reference-sheet paths."""
        raise NotImplementedError


_REGISTRY: dict[str, Callable[..., VisionBackend]] = {}


def register(name: str):
    def deco(factory: Callable[..., VisionBackend]):
        _REGISTRY[name] = factory
        return factory
    return deco


def get_vision(name: str, **kwargs) -> VisionBackend:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise ValueError(f"unknown vision backend '{name}'. Available: {available}")
    return _REGISTRY[name](**kwargs)


def available_vision() -> list[str]:
    return sorted(_REGISTRY)
