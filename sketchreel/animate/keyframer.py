"""Keyframer: compile a Storyboard into a RenderSpec.

This is the heart of Phase 2. It turns each scene's declarative intent —
a camera move, per-layer depth, entrance animations and small prop motion —
into concrete per-layer keyframes on a single global timeline, plus resolved
text, audio and transition clips.

Key ideas
---------
* **Global timeline.** Scenes play back to back; scene *i* starts at the sum of
  earlier durations. Transitions are overlaid effects at the boundaries, so
  the total duration stays the sum of scene durations.

* **Parallax from depth.** Each layer has ``depth`` in [0, 1] (0 = far, 1 =
  near). Camera moves translate/scale near layers more than far ones, which is
  what sells the layered 2D-cutout look.

* **Composition by sampling.** A layer's transform at time ``t`` is the sum of
  three independent parts: the camera base move, a one-shot entrance, and an
  ongoing cyclic prop motion. Rather than reason about their interaction
  analytically, we sample the composed transform at a sensible rate and emit
  linear keyframes (easing is baked in). Static holds collapse to two
  keyframes; cyclic motions sample densely enough to look smooth.

Assets referenced by the spec may not exist yet when this runs: for layers
without an explicit ``asset`` the keyframer fills in the conventional path the
Phase 4 generator will write to (``<assets_dir>/<scene>/<layer>.png``).
"""

from __future__ import annotations

import math
import os
from typing import Optional

from . import easing
from ..models import (
    Anim,
    CameraMove,
    LayerRole,
    PropAnim,
    Scene,
    SceneType,
    Storyboard,
    TextOverlay,
    TransitionType,
)
from ..models.renderspec import (
    AudioClip,
    Keyframe,
    LayerClip,
    RenderSpec,
    TextClip,
    TransitionClip,
)
from ..paths import DEFAULT_POSES_DIR, resolve_layer_asset

# Sampling rates (keyframes per second). Low for smooth eased camera curves,
# higher for cyclic prop motion so sines don't look faceted.
CAMERA_SAMPLE_FPS = 6.0
CYCLIC_SAMPLE_FPS = 10.0
# Default duration of a layer's entrance animation.
ENTER_DEFAULT = 0.6

_ROLE_BIAS = {
    LayerRole.BACKGROUND: 0,
    LayerRole.MIDGROUND: 1,
    LayerRole.FOREGROUND: 2,
    LayerRole.PROP: 3,
    LayerRole.CHARACTER: 4,
}


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def compile_storyboard(
    sb: Storyboard,
    *,
    assets_dir: str = "out/assets",
    poses_dir: str = DEFAULT_POSES_DIR,
) -> RenderSpec:
    """Compile a validated storyboard into a renderer-agnostic RenderSpec."""
    W, H, fps = sb.project.width, sb.project.height, sb.project.fps
    spec = RenderSpec(width=W, height=H, fps=fps, duration=sb.total_duration)

    t0 = 0.0
    for i, scene in enumerate(sb.scenes):
        t_start, t_end = t0, t0 + scene.duration

        if scene.type == SceneType.LIVE_ACTION:
            _compile_live_action(scene, t_start, t_end, spec)
        else:
            _compile_illustrated(scene, t_start, t_end, W, H, assets_dir, poses_dir, spec)

        _compile_texts(scene, t_start, t_end, W, H, spec)
        _compile_audio(scene, t_start, t_end, assets_dir, spec)
        _compile_transitions(scene, i, sb, t_start, t_end, spec)

        t0 = t_end

    # Stable paint order: far to near, then by role.
    spec.layers.sort(key=lambda c: (c.z_index, c.start))
    return spec


def save_render_spec(spec: RenderSpec, path: str) -> None:
    import json

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(spec.to_dict(), fh, indent=2)


# --------------------------------------------------------------------------- #
# Live action
# --------------------------------------------------------------------------- #
def _compile_live_action(scene: Scene, t_start: float, t_end: float, spec: RenderSpec) -> None:
    # A single full-frame clip (the renderer treats a video source by extension).
    spec.layers.append(
        LayerClip(
            layer_id=f"{scene.id}:clip",
            asset=scene.clip or "",
            z_index=0,
            start=t_start,
            end=t_end,
            keyframes=[Keyframe(t=t_start), Keyframe(t=t_end)],
        )
    )
    # Captions are rendered as plain sans text pinned near the bottom.
    for ci, cap in enumerate(scene.captions):
        spec.texts.append(
            TextClip(
                text=cap.text,
                style="sans",
                start=t_start + cap.start,
                end=t_start + cap.end,
                x=0.5,
                y=0.86,
                enter="fade",
            )
        )


# --------------------------------------------------------------------------- #
# Illustrated scenes
# --------------------------------------------------------------------------- #
def _compile_illustrated(
    scene: Scene,
    t_start: float,
    t_end: float,
    W: int,
    H: int,
    assets_dir: str,
    poses_dir: str,
    spec: RenderSpec,
) -> None:
    dur = scene.duration
    ease_fn = easing.get(scene.camera.ease)

    for layer in scene.layers:
        asset = resolve_layer_asset(layer, scene.id, assets_dir, poses_dir)
        z = int(round(layer.depth * 1000)) + _ROLE_BIAS.get(layer.role, 0)

        enter_dur = min(ENTER_DEFAULT, dur) if layer.enter != Anim.NONE else 0.0
        times = _sample_times(dur, scene, layer, enter_dur)

        keyframes = []
        for t in times:
            u = (t / dur) if dur > 0 else 0.0
            eu = ease_fn(u)  # eased progress for the camera base move

            bx, by, bscale = _camera_base(scene.camera.move, eu, layer.depth, W, H, scene.camera.intensity)
            edx, edy, eop = _entrance(layer.enter, t, enter_dur, W, H)
            pdx, pdy, pscale, pop = _prop(layer.anim, t)

            keyframes.append(
                Keyframe(
                    t=round(t_start + t, 4),
                    x=round(bx + edx + pdx, 2),
                    y=round(by + edy + pdy, 2),
                    scale=round(bscale * pscale, 4),
                    opacity=round(eop * pop, 4),
                    rotation=0.0,
                    ease="linear",  # easing already baked into the sampled values
                )
            )

        spec.layers.append(
            LayerClip(
                layer_id=f"{scene.id}:{layer.id}",
                asset=asset,
                z_index=z,
                start=t_start,
                end=t_end,
                keyframes=keyframes,
            )
        )


def _sample_times(dur: float, scene: Scene, layer, enter_dur: float) -> list[float]:
    """Choose keyframe sample times for one layer, densest where it needs to be."""
    pts: set[float] = {0.0, dur}

    moving = scene.camera.move != CameraMove.HOLD
    if moving:
        _add_samples(pts, dur, CAMERA_SAMPLE_FPS)

    if layer.anim is not None:
        _add_samples(pts, dur, CYCLIC_SAMPLE_FPS)

    if enter_dur > 0:
        # Capture the entrance window finely so the slide/fade reads cleanly.
        _add_samples(pts, enter_dur, CYCLIC_SAMPLE_FPS)
        pts.add(enter_dur)

    return sorted(t for t in pts if 0.0 <= t <= dur)


def _add_samples(pts: set[float], span: float, fps: float) -> None:
    n = int(math.floor(span * fps))
    for i in range(n + 1):
        pts.add(min(i / fps, span))


# --------------------------------------------------------------------------- #
# Transform components
# --------------------------------------------------------------------------- #
def _camera_base(
    move: CameraMove, eu: float, depth: float, W: int, H: int, intensity: float
) -> tuple[float, float, float]:
    """Camera contribution to (x, y, scale) at eased progress ``eu`` in [0, 1]."""
    D = intensity * W  # horizontal travel budget in pixels

    if move == CameraMove.PARALLAX_DRIFT:
        span = 0.5 * D * (0.3 + depth)  # near layers drift more
        return span * (1.0 - 2.0 * eu), 0.0, 1.0

    if move == CameraMove.PAN_LEFT:
        return D * depth * eu, 0.0, 1.0
    if move == CameraMove.PAN_RIGHT:
        return -D * depth * eu, 0.0, 1.0

    if move == CameraMove.PULL_BACK:
        s_start = 1.0 + intensity * (0.5 + depth)
        return 0.0, 0.0, s_start + (1.0 - s_start) * eu
    if move == CameraMove.PUSH_IN:
        s_end = 1.0 + intensity * (0.5 + depth)
        return 0.0, 0.0, 1.0 + (s_end - 1.0) * eu

    return 0.0, 0.0, 1.0  # HOLD


def _entrance(enter: Anim, t: float, enter_dur: float, W: int, H: int) -> tuple[float, float, float]:
    """One-shot entrance: returns (dx, dy, opacity_factor)."""
    if enter == Anim.NONE or enter_dur <= 0:
        return 0.0, 0.0, 1.0

    p = easing.ease_out(easing.clamp01(t / enter_dur))  # 0..1, decelerating
    remain = 1.0 - p

    if enter == Anim.FADE:
        return 0.0, 0.0, p
    if enter == Anim.SLIDE_UP:
        return 0.0, remain * (0.30 * H), 1.0
    if enter == Anim.SLIDE_DOWN:
        return 0.0, -remain * (0.30 * H), 1.0
    if enter == Anim.SLIDE_LEFT:
        return remain * (0.35 * W), 0.0, 1.0
    if enter == Anim.SLIDE_RIGHT:
        return -remain * (0.35 * W), 0.0, 1.0
    return 0.0, 0.0, 1.0


def _prop(anim: Optional[PropAnim], t: float) -> tuple[float, float, float, float]:
    """Ongoing local motion: returns (dx, dy, scale_factor, opacity_factor).

    Amounts are fractions of a nominal 1000px reference so motion reads at a
    similar scale regardless of frame size; callers pass pixel-space results
    straight through.
    """
    if anim is None:
        return 0.0, 0.0, 1.0, 1.0

    ref = 1000.0
    a = anim.amount
    phase = 2.0 * math.pi * (t / anim.period)
    kind = anim.type.lower()

    if kind in ("lift", "lift_bowl"):
        # Smooth rise and settle, always upward (negative y).
        return 0.0, -a * ref * (0.5 - 0.5 * math.cos(phase)), 1.0, 1.0
    if kind == "bob":
        return 0.0, a * ref * math.sin(phase), 1.0, 1.0
    if kind == "sway":
        return a * ref * math.sin(phase), 0.0, 1.0, 1.0
    if kind == "steam":
        rise = -a * ref * (0.5 - 0.5 * math.cos(phase))
        return 0.0, rise, 1.0, 0.85 + 0.15 * math.sin(phase)
    if kind in ("pulse", "breathe"):
        return 0.0, 0.0, 1.0 + a * 0.1 * math.sin(phase), 1.0
    # Unknown types degrade to a gentle vertical bob.
    return 0.0, a * ref * math.sin(phase), 1.0, 1.0


# --------------------------------------------------------------------------- #
# Text, audio, transitions
# --------------------------------------------------------------------------- #
_POSITIONS = {"top": (0.5, 0.12), "center": (0.5, 0.5), "bottom": (0.5, 0.86)}


def _resolve_position(position: str) -> tuple[float, float]:
    if position in _POSITIONS:
        return _POSITIONS[position]
    if "," in position:
        try:
            xs, ys = position.split(",", 1)
            return float(xs), float(ys)
        except ValueError:
            pass
    return _POSITIONS["center"]


def _compile_texts(scene: Scene, t_start: float, t_end: float, W: int, H: int, spec: RenderSpec) -> None:
    for txt in scene.texts:
        x, y = _resolve_position(txt.position)
        end = t_start + (txt.end if txt.end is not None else scene.duration)
        spec.texts.append(
            TextClip(
                text=txt.text,
                style=txt.style.value,
                start=t_start + txt.start,
                end=min(end, t_end),
                x=x,
                y=y,
                enter=txt.enter.value,
            )
        )


def _compile_audio(scene: Scene, t_start: float, t_end: float, assets_dir: str, spec: RenderSpec) -> None:
    audio = scene.audio
    if audio is None:
        return
    if audio.audio_file:
        spec.audio.append(AudioClip(src=audio.audio_file, start=t_start, end=t_end, is_voiceover=True))
    elif audio.voiceover:
        # Conventional path the Phase 5 TTS step will synthesize to.
        vo_path = os.path.join(assets_dir, scene.id, "voiceover.wav")
        spec.audio.append(AudioClip(src=vo_path, start=t_start, end=t_end, is_voiceover=True))
    if audio.music:
        spec.audio.append(AudioClip(src=audio.music, start=t_start, end=t_end, gain=0.3))


def _compile_transitions(
    scene: Scene, index: int, sb: Storyboard, t_start: float, t_end: float, spec: RenderSpec
) -> None:
    # A scene's incoming transition is centered on its start (first scene only;
    # otherwise the previous scene's transition_out owns the boundary).
    if scene.transition_in and scene.transition_in.type != TransitionType.CUT and index == 0:
        spec.transitions.append(
            TransitionClip(
                at=t_start,
                type=scene.transition_in.type.value,
                direction=scene.transition_in.direction,
                duration=scene.transition_in.duration,
            )
        )
    # Outgoing transition sits on the boundary to the next scene.
    if scene.transition_out and scene.transition_out.type != TransitionType.CUT:
        spec.transitions.append(
            TransitionClip(
                at=t_end,
                type=scene.transition_out.type.value,
                direction=scene.transition_out.direction,
                duration=scene.transition_out.duration,
            )
        )
