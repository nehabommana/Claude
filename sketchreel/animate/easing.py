"""Easing curves used when baking animation into keyframes.

The keyframer bakes easing directly into sampled keyframe values and marks
every emitted keyframe as ``linear``. That keeps the renderer contract trivial
(straight line interpolation between keyframes) while still producing eased
motion, and it means a future Remotion renderer needs no shared easing code.
"""

from __future__ import annotations

from typing import Callable


def linear(u: float) -> float:
    return u


def ease_in(u: float) -> float:
    return u * u


def ease_out(u: float) -> float:
    return 1.0 - (1.0 - u) * (1.0 - u)


def ease_in_out(u: float) -> float:
    # smoothstep
    return u * u * (3.0 - 2.0 * u)


_CURVES: dict[str, Callable[[float], float]] = {
    "linear": linear,
    "ease_in": ease_in,
    "ease_out": ease_out,
    "ease_in_out": ease_in_out,
}


def get(name: str) -> Callable[[float], float]:
    """Resolve an easing name, falling back to linear for unknown names."""
    return _CURVES.get(name, linear)


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x
