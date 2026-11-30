"""Segmentation interface for ``segment`` mode.

In ``segment`` mode a full scene is generated once, then split into transparent
layers (foreground cut-outs + an inpainted background) instead of generating
each layer independently. A real backend wires SAM for masks and an inpainter
(LaMa / SD-inpaint) for filling holes behind foreground elements; those need a
GPU and model weights, so they arrive as provider modules.

The ``stub`` segmentation here does not actually segment — it reports that and
lets the pipeline fall back to per-layer generation, so ``segment`` mode is
exercisable end-to-end offline without pretending to do real masking.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable


class SegmentationBackend(ABC):
    name: str = "base"
    #: True only for backends that actually produce masks. When False the
    #: pipeline falls back to per-layer generation.
    real: bool = False

    @abstractmethod
    def split(self, scene_image: str, layer_specs: list[dict], out_dir: str) -> dict[str, str]:
        """Split ``scene_image`` into ``{layer_id: png_path}``. ``layer_specs``
        describes each target layer (id, role, prompt) to guide masking."""
        raise NotImplementedError


class StubSegmentation(SegmentationBackend):
    name = "stub"
    real = False

    def split(self, scene_image: str, layer_specs: list[dict], out_dir: str) -> dict[str, str]:
        return {}  # signals the pipeline to fall back to per-layer generation


_REGISTRY: dict[str, Callable[..., SegmentationBackend]] = {"stub": StubSegmentation}


def get_segmentation(name: str, **kwargs) -> SegmentationBackend:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise ValueError(f"unknown segmentation backend '{name}'. Available: {available}")
    return _REGISTRY[name](**kwargs)


def register(name: str):
    def deco(factory: Callable[..., SegmentationBackend]):
        _REGISTRY[name] = factory
        return factory
    return deco
