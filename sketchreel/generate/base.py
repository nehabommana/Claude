"""Image-generation backend interface + registry.

An ``ImageBackend`` turns prompts into transparent PNG layers and character
reference sheets. Character consistency is expressed by passing a character's
fixed reference-sheet path as conditioning on every layer that character
appears in — how a backend uses that (IP-Adapter, reference image, prompt
prefix) is its own business.

Real providers (local SDXL+IP-Adapter, hosted APIs) are added as modules that
register themselves; the pipeline only depends on this contract.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class GenRequest:
    prompt: str
    out_path: str
    width: int
    height: int
    role: str = "background"  # LayerRole value; hints composition/alpha
    character_ref: Optional[str] = None  # reference-sheet path for conditioning
    seed: Optional[int] = None
    extra: dict = field(default_factory=dict)


class ImageBackend(ABC):
    name: str = "base"

    @abstractmethod
    def generate_layer(self, req: GenRequest) -> str:
        """Generate one transparent layer PNG at ``req.out_path``; return it."""
        raise NotImplementedError

    def generate_reference_sheet(self, prompt: str, out_path: str, width: int, height: int,
                                 seed: Optional[int] = None) -> str:
        """Generate a character reference sheet. Defaults to a plain layer
        generation; providers may override with a multi-pose layout."""
        return self.generate_layer(
            GenRequest(prompt=prompt, out_path=out_path, width=width, height=height,
                       role="character", seed=seed)
        )

    def generate_scene(self, req: GenRequest) -> str:
        """Generate a full flat scene image (used by ``segment`` mode).
        Defaults to a background-style layer."""
        req.role = "background"
        return self.generate_layer(req)


_REGISTRY: dict[str, Callable[..., ImageBackend]] = {}


def register(name: str):
    def deco(factory: Callable[..., ImageBackend]):
        _REGISTRY[name] = factory
        return factory
    return deco


def get_backend(name: str, **kwargs) -> ImageBackend:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise ValueError(f"unknown image backend '{name}'. Available: {available}")
    return _REGISTRY[name](**kwargs)


def available_backends() -> list[str]:
    return sorted(_REGISTRY)
