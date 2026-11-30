"""Image/layer generation: prompts -> transparent PNG layers.

The core interfaces and the dependency-free ``stub`` backend are import-safe
everywhere. Real providers register themselves on import and pull in their own
heavy dependencies lazily.
"""

from .base import GenRequest, ImageBackend, available_backends, get_backend, register
from .pipeline import GenManifest, generate_assets
from .segment import SegmentationBackend, get_segmentation

# Registers the "stub" backend.
from . import stub  # noqa: F401

__all__ = [
    "GenRequest",
    "ImageBackend",
    "available_backends",
    "get_backend",
    "register",
    "GenManifest",
    "generate_assets",
    "SegmentationBackend",
    "get_segmentation",
]
