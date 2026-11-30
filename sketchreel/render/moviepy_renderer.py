"""MoviePy/FFmpeg renderer.

Consumes a RenderSpec and writes an MP4. The heavy imports (moviepy, numpy,
Pillow) are deferred into :meth:`render` so importing this module — and the
rest of the package — never requires those packages. Install them with::

    pip install -e ".[render]"

and make sure FFmpeg is on PATH.

Targets MoviePy 2.x. A small compatibility shim (`_api`) also accepts the
MoviePy 1.x method names so either major version works.

NOTE: this path cannot run in the offline dev sandbox (no FFmpeg, no PyPI). It
is designed to run on your machine; the pure animation math it relies on
(`interpolate`) is unit-tested independently.
"""

from __future__ import annotations

import os
from typing import Any

from ..models.renderspec import LayerClip, RenderSpec, TextClip, TransitionClip
from .base import Renderer, register
from .interpolate import placement, sample_transform, transition_state

VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".m4v")


# --------------------------------------------------------------------------- #
# MoviePy 1.x / 2.x compatibility shim
# --------------------------------------------------------------------------- #
class _api:
    """Resolve the method-name differences between MoviePy 1.x and 2.x."""

    @staticmethod
    def _call(clip, names: tuple[str, ...], *args, **kwargs):
        for n in names:
            fn = getattr(clip, n, None)
            if fn is not None:
                return fn(*args, **kwargs)
        raise AttributeError(f"clip has none of {names}; unexpected MoviePy version")

    @classmethod
    def with_start(cls, clip, t):
        return cls._call(clip, ("with_start", "set_start"), t)

    @classmethod
    def with_duration(cls, clip, d):
        return cls._call(clip, ("with_duration", "set_duration"), d)

    @classmethod
    def with_position(cls, clip, pos):
        return cls._call(clip, ("with_position", "set_position"), pos)

    @classmethod
    def resized(cls, clip, factor):
        return cls._call(clip, ("resized", "resize"), factor)

    @classmethod
    def with_mask(cls, clip, mask):
        return cls._call(clip, ("with_mask", "set_mask"), mask)

    @classmethod
    def with_audio(cls, clip, audio):
        return cls._call(clip, ("with_audio", "set_audio"), audio)

    @classmethod
    def transform(cls, clip, func, **kw):
        # 2.x: transform(func); 1.x: fl(func)
        return cls._call(clip, ("transform", "fl"), func, **kw)

    @classmethod
    def subclip(cls, clip, start, end):
        return cls._call(clip, ("subclipped", "subclip"), start, end)


@register("moviepy")
class MoviePyRenderer(Renderer):
    name = "moviepy"

    def __init__(self, *, codec: str = "libx264", crf: int = 18, audio_codec: str = "aac",
                 wipe_color: tuple[int, int, int] = (12, 12, 16),
                 missing_asset: str = "placeholder", threads: int = 4):
        self.codec = codec
        self.crf = crf
        self.audio_codec = audio_codec
        self.wipe_color = wipe_color
        self.missing_asset = missing_asset  # "placeholder" | "error"
        self.threads = threads

    # ----- public ------------------------------------------------------- #
    def render(self, spec: RenderSpec, out_path: str) -> str:
        mpy, np, Image = _import_deps()
        W, H, fps = spec.width, spec.height, spec.fps

        clips: list[Any] = []
        for lc in spec.layers:
            clips.append(self._build_layer_clip(lc, spec, mpy, np, Image))
        for tx in spec.texts:
            clips.append(self._build_text_clip(tx, spec, mpy, np, Image))
        for tr in spec.transitions:
            clips.append(self._build_transition_clip(tr, spec, mpy, np))

        comp = mpy.CompositeVideoClip(clips, size=(W, H))
        comp = _api.with_duration(comp, spec.duration)

        audio = self._build_audio(spec, mpy)
        if audio is not None:
            comp = _api.with_audio(comp, audio)

        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        comp.write_videofile(
            out_path,
            fps=fps,
            codec=self.codec,
            audio_codec=self.audio_codec,
            ffmpeg_params=["-crf", str(self.crf)],
            threads=self.threads,
        )
        return out_path

    # ----- layers ------------------------------------------------------- #
    def _source_clip(self, lc: LayerClip, spec: RenderSpec, mpy, np, Image):
        ext = os.path.splitext(lc.asset)[1].lower()
        exists = lc.asset and os.path.exists(lc.asset)

        if ext in VIDEO_EXTS:
            if exists:
                clip = mpy.VideoFileClip(lc.asset)
                # Trim an over-long live-action clip to its scene length so the
                # illustrated body starts on time.
                want = lc.duration()
                if getattr(clip, "duration", None) and clip.duration > want + 1e-3:
                    try:
                        clip = _api.subclip(clip, 0, want)
                    except Exception:
                        pass
                return clip
            return self._placeholder_color(spec, mpy, (40, 40, 48), lc.duration())

        if exists:
            return mpy.ImageClip(lc.asset, transparent=True)

        if self.missing_asset == "error":
            raise FileNotFoundError(f"layer asset not found: {lc.asset}")
        # A visible magenta block flags a missing asset without crashing.
        return self._placeholder_color(spec, mpy, (200, 40, 160), lc.duration())

    def _build_layer_clip(self, lc: LayerClip, spec: RenderSpec, mpy, np, Image):
        base = self._source_clip(lc, spec, mpy, np, Image)
        cw, ch = base.w, base.h

        def pos(t, cw=cw, ch=ch, lc=lc):
            tr = sample_transform(lc.keyframes, lc.start + t)
            box = placement(spec.width, spec.height, cw, ch, tr)
            return (box.left, box.top)

        def scale(t, lc=lc):
            return max(1e-3, sample_transform(lc.keyframes, lc.start + t).scale)

        clip = _api.resized(base, scale)
        clip = _api.with_position(clip, pos)
        clip = self._apply_opacity(clip, lc, mpy, time_offset=lc.start)
        clip = _api.with_start(clip, lc.start)
        clip = _api.with_duration(clip, lc.duration())
        return clip

    def _apply_opacity(self, clip, lc: LayerClip, mpy, time_offset: float):
        """Multiply the clip's alpha mask by the keyframed opacity over time."""
        opac = [kf.opacity for kf in lc.keyframes]
        if not opac or (min(opac) > 0.999 and max(opac) < 1.001):
            return clip  # constant full opacity, nothing to do

        mask = clip.mask
        if mask is None:
            mask = _call_mask(clip, mpy)

        def mod(get_frame, t, lc=lc):
            frame = get_frame(t)
            o = sample_transform(lc.keyframes, time_offset + t).opacity
            return frame * max(0.0, min(1.0, o))

        new_mask = _api.transform(mask, mod)
        return _api.with_mask(clip, new_mask)

    # ----- text --------------------------------------------------------- #
    def _build_text_clip(self, tx: TextClip, spec: RenderSpec, mpy, np, Image):
        from .text import render_text_image  # local import: needs Pillow

        img = render_text_image(tx.text, tx.style, spec.width, spec.height)
        arr = np.array(img)
        clip = mpy.ImageClip(arr, transparent=True)
        cw, ch = clip.w, clip.h

        left = tx.x * spec.width - cw / 2.0
        top = tx.y * spec.height - ch / 2.0
        clip = _api.with_position(clip, (left, top))

        clip = _api.with_start(clip, tx.start)
        clip = _api.with_duration(clip, max(0.01, tx.end - tx.start))

        if tx.enter == "fade":
            clip = _fadein(clip, min(0.4, (tx.end - tx.start) / 2), mpy)
        return clip

    # ----- transitions -------------------------------------------------- #
    def _build_transition_clip(self, tr: TransitionClip, spec: RenderSpec, mpy, np):
        """Overlay effect centered on the boundary.

        fade -> dip to black (animated-opacity panel).
        wipe -> opaque panel sweeping across in `direction` (stylized hard wipe).
        """
        half = tr.duration / 2.0
        start = max(0.0, tr.at - half)
        dur = tr.duration

        color = (0, 0, 0) if tr.type == "fade" else self.wipe_color
        panel = self._placeholder_color(spec, mpy, color, dur)

        if tr.type == "fade":
            def op(get_frame, t, tr=tr):
                frame = get_frame(t)
                st = transition_state(tr, start + t)
                return frame * st.alpha
            mask = _call_mask(panel, mpy)
            panel = _api.with_mask(panel, _api.transform(mask, op))
            panel = _api.with_position(panel, (0, 0))
        else:  # wipe: move a full-frame panel across the screen
            W, Hh = spec.width, spec.height

            def pos(t, tr=tr, W=W, Hh=Hh):
                st = transition_state(tr, start + t)
                p = st.progress  # 0..1
                # panel sweeps fully across: enters, covers at center, exits.
                d = tr.direction
                if d in ("left", "right"):
                    travel = (2 * p - 1)  # -1..1
                    x = travel * W if d == "left" else -travel * W
                    return (x, 0)
                travel = (2 * p - 1)
                y = travel * Hh if d == "up" else -travel * Hh
                return (0, y)

            panel = _api.with_position(panel, pos)

        panel = _api.with_start(panel, start)
        panel = _api.with_duration(panel, dur)
        return panel

    # ----- audio -------------------------------------------------------- #
    def _build_audio(self, spec: RenderSpec, mpy):
        tracks = []
        for a in spec.audio:
            if not a.src or not os.path.exists(a.src):
                continue  # silently skip not-yet-generated voiceover
            clip = mpy.AudioFileClip(a.src)
            clip = _api.with_start(clip, a.start)
            if a.gain != 1.0 and hasattr(clip, "volumex"):
                clip = clip.volumex(a.gain)
            tracks.append(clip)
        if not tracks:
            return None
        return mpy.CompositeAudioClip(tracks)

    # ----- helpers ------------------------------------------------------ #
    def _placeholder_color(self, spec: RenderSpec, mpy, rgb, duration):
        clip = mpy.ColorClip(size=(spec.width, spec.height), color=rgb)
        return _api.with_duration(clip, max(0.01, duration))


# --------------------------------------------------------------------------- #
# Module-level helpers
# --------------------------------------------------------------------------- #
def _import_deps():
    try:
        import moviepy  # noqa
        try:
            import moviepy as mpy  # MoviePy 2.x exposes classes at top level
            _ = mpy.CompositeVideoClip
        except AttributeError:  # pragma: no cover - 1.x fallback
            import moviepy.editor as mpy  # type: ignore
        import numpy as np
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - env dependent
        raise ImportError(
            "The MoviePy renderer needs extra packages. Install them with:\n"
            '    pip install -e ".[render]"\n'
            "and make sure FFmpeg is installed and on your PATH."
        ) from exc
    return mpy, np, Image


def _call_mask(clip, mpy):
    for n in ("to_mask", "add_mask"):
        fn = getattr(clip, n, None)
        if fn is not None:
            return fn()
    return clip.mask


def _fadein(clip, d, mpy):
    # Prefer the version-appropriate effect; fall back to the old helper.
    try:
        from moviepy.video.fx.FadeIn import FadeIn  # 2.x
        return clip.with_effects([FadeIn(d)])
    except Exception:
        try:
            import moviepy.video.fx.all as vfx  # 1.x
            return vfx.fadein(clip, d)
        except Exception:
            return clip
