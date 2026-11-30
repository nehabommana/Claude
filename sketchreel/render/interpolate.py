"""Pure animation math shared by every renderer.

None of this touches MoviePy/FFmpeg, so it is fully unit-tested in the sandbox.
A renderer backend only has to:

  1. ask :func:`sample_transform` for a layer's transform at time ``t``;
  2. turn that transform into a on-screen box with :func:`placement`;
  3. ask :func:`transition_state` how much of a boundary effect to draw.

Keyframes emitted by the keyframer are already ``linear`` with easing baked in,
but ``sample_transform`` still honours a per-keyframe easing name so hand-written
specs behave sensibly too.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..animate import easing
from ..models.renderspec import Keyframe, TransitionClip


@dataclass
class Transform:
    x: float = 0.0
    y: float = 0.0
    scale: float = 1.0
    opacity: float = 1.0
    rotation: float = 0.0


def _lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def sample_transform(keyframes: list[Keyframe], t: float) -> Transform:
    """Interpolate the transform at absolute time ``t``.

    Clamps to the first/last keyframe outside the keyframed range. The easing
    named on the *destination* keyframe shapes the segment leading into it.
    """
    if not keyframes:
        return Transform()
    kfs = sorted(keyframes, key=lambda k: k.t)
    if t <= kfs[0].t:
        k = kfs[0]
        return Transform(k.x, k.y, k.scale, k.opacity, k.rotation)
    if t >= kfs[-1].t:
        k = kfs[-1]
        return Transform(k.x, k.y, k.scale, k.opacity, k.rotation)

    # Locate the segment [k0, k1] containing t.
    lo, hi = 0, len(kfs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if kfs[mid].t <= t:
            lo = mid
        else:
            hi = mid
    k0, k1 = kfs[lo], kfs[hi]

    span = k1.t - k0.t
    u = 0.0 if span <= 0 else (t - k0.t) / span
    u = easing.get(k1.ease)(u)

    return Transform(
        x=_lerp(k0.x, k1.x, u),
        y=_lerp(k0.y, k1.y, u),
        scale=_lerp(k0.scale, k1.scale, u),
        opacity=_lerp(k0.opacity, k1.opacity, u),
        rotation=_lerp(k0.rotation, k1.rotation, u),
    )


@dataclass
class Box:
    left: float
    top: float
    width: float
    height: float


def placement(frame_w: int, frame_h: int, clip_w: float, clip_h: float, tr: Transform) -> Box:
    """Place a layer centered in the frame, then apply its scale and (x, y)
    pixel offset. Returns the top-left corner and drawn size."""
    draw_w = clip_w * tr.scale
    draw_h = clip_h * tr.scale
    left = (frame_w - draw_w) / 2.0 + tr.x
    top = (frame_h - draw_h) / 2.0 + tr.y
    return Box(left=left, top=top, width=draw_w, height=draw_h)


@dataclass
class TransitionState:
    active: bool
    progress: float  # 0..1 across the transition window
    alpha: float  # 0..1 dip-to-cover amount (peaks mid-transition)


def transition_state(tc: TransitionClip, t: float) -> TransitionState:
    """Where we are within a boundary transition at absolute time ``t``.

    ``progress`` runs 0->1 across the window; ``alpha`` is a triangular
    0->1->0 used for dip-to-black fades and for a sweeping wipe panel's
    coverage. Outside the window the transition is inactive.
    """
    half = tc.duration / 2.0
    if half <= 0:
        return TransitionState(active=abs(t - tc.at) < 1e-9, progress=1.0, alpha=0.0)

    start = tc.at - half
    d = t - start
    if d < 0 or d > tc.duration:
        return TransitionState(active=False, progress=0.0, alpha=0.0)

    progress = d / tc.duration
    alpha = 1.0 - abs(t - tc.at) / half  # 1 at center, 0 at edges
    return TransitionState(active=True, progress=progress, alpha=max(0.0, alpha))
