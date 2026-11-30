"""Rendering: turn a RenderSpec into a video.

The pure animation math (`interpolate`) and the renderer registry (`base`) are
import-safe everywhere. Concrete renderers import their heavy dependencies
lazily, and importing a renderer module registers it.
"""

from .base import Renderer, available_renderers, get_renderer, register

# Importing registers the "moviepy" renderer. It must stay import-safe without
# moviepy installed (heavy imports are deferred into render()).
from . import moviepy_renderer  # noqa: F401

__all__ = ["Renderer", "available_renderers", "get_renderer", "register"]
