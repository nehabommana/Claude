"""Renderer interface + registry.

A renderer consumes a :class:`RenderSpec` and writes a video file. Keeping this
an abstract contract is what lets a MoviePy/FFmpeg renderer today and a Remotion
renderer later be interchangeable — the pipeline only knows ``render()``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

from ..models.renderspec import RenderSpec


class Renderer(ABC):
    name: str = "base"

    @abstractmethod
    def render(self, spec: RenderSpec, out_path: str) -> str:
        """Render ``spec`` to ``out_path`` and return the written path."""
        raise NotImplementedError


_REGISTRY: dict[str, Callable[..., Renderer]] = {}


def register(name: str):
    def deco(factory: Callable[..., Renderer]):
        _REGISTRY[name] = factory
        return factory
    return deco


def get_renderer(name: str, **kwargs) -> Renderer:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none registered)"
        raise ValueError(f"unknown renderer '{name}'. Available: {available}")
    return _REGISTRY[name](**kwargs)


def available_renderers() -> list[str]:
    return sorted(_REGISTRY)
