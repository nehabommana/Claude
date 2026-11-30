"""Animation compilation: Storyboard -> RenderSpec (keyframes, text, audio)."""

from .keyframer import compile_storyboard, save_render_spec

__all__ = ["compile_storyboard", "save_render_spec"]
