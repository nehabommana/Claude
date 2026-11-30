"""Storyboard data model.

This is the *input contract* for the whole pipeline: the user authors a
storyboard (JSON) describing a video, and every later stage derives its work
from these objects.

Deliberately built on the standard library only (dataclasses + enums) so the
core is runnable and testable without installing anything. Heavy backends
(image generation, segmentation, rendering, TTS) live in separate modules and
never leak their dependencies into this file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# --------------------------------------------------------------------------- #
# Enumerations
# --------------------------------------------------------------------------- #
class SceneType(str, Enum):
    LIVE_ACTION = "live_action"
    ILLUSTRATED = "illustrated"


class LayerRole(str, Enum):
    BACKGROUND = "background"
    MIDGROUND = "midground"
    FOREGROUND = "foreground"
    CHARACTER = "character"
    PROP = "prop"


class CameraMove(str, Enum):
    HOLD = "hold"
    PULL_BACK = "pull_back"
    PUSH_IN = "push_in"
    PAN_LEFT = "pan_left"
    PAN_RIGHT = "pan_right"
    PARALLAX_DRIFT = "parallax_drift"


class TextStyle(str, Enum):
    SERIF = "serif"
    SCRIPT = "script"
    SANS = "sans"


class TransitionType(str, Enum):
    CUT = "cut"
    WIPE = "wipe"
    FADE = "fade"


class Anim(str, Enum):
    """Entrance/exit animation for a layer or a text overlay."""

    NONE = "none"
    FADE = "fade"
    WIPE = "wipe"
    SLIDE_LEFT = "slide_left"
    SLIDE_RIGHT = "slide_right"
    SLIDE_UP = "slide_up"
    SLIDE_DOWN = "slide_down"


# --------------------------------------------------------------------------- #
# Small parsing helpers (clear errors with a field path)
# --------------------------------------------------------------------------- #
class StoryboardError(ValueError):
    """Raised when a storyboard dict is malformed."""


def _as_dict(value: Any, path: str) -> dict:
    if not isinstance(value, dict):
        raise StoryboardError(f"{path}: expected an object, got {type(value).__name__}")
    return value


def _req(d: dict, key: str, path: str) -> Any:
    if key not in d:
        raise StoryboardError(f"{path}.{key}: required field is missing")
    return d[key]


def _enum(enum_cls, value: Any, path: str):
    try:
        return enum_cls(value)
    except ValueError:
        allowed = ", ".join(e.value for e in enum_cls)
        raise StoryboardError(f"{path}: '{value}' is invalid; allowed: {allowed}")


def _num(value: Any, path: str, *, minimum: Optional[float] = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StoryboardError(f"{path}: expected a number, got {type(value).__name__}")
    value = float(value)
    if minimum is not None and value < minimum:
        raise StoryboardError(f"{path}: must be >= {minimum}, got {value}")
    return value


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass
class Project:
    title: str
    width: int = 720
    height: int = 1280
    fps: int = 30

    @classmethod
    def from_dict(cls, d: dict, path: str = "project") -> "Project":
        d = _as_dict(d, path)
        return cls(
            title=str(_req(d, "title", path)),
            width=int(_num(d.get("width", 720), f"{path}.width", minimum=1)),
            height=int(_num(d.get("height", 1280), f"{path}.height", minimum=1)),
            fps=int(_num(d.get("fps", 30), f"{path}.fps", minimum=1)),
        )


@dataclass
class Character:
    id: str
    name: str
    description: str
    # Exactly one of these drives the fixed reference sheet used as conditioning
    # for every scene the character appears in.
    reference_sheet: Optional[str] = None  # path to an existing image
    reference_prompt: Optional[str] = None  # prompt to generate the sheet once

    @classmethod
    def from_dict(cls, d: dict, path: str) -> "Character":
        d = _as_dict(d, path)
        return cls(
            id=str(_req(d, "id", path)),
            name=str(d.get("name", _req(d, "id", path))),
            description=str(d.get("description", "")),
            reference_sheet=d.get("reference_sheet"),
            reference_prompt=d.get("reference_prompt"),
        )


@dataclass
class CameraSpec:
    """Scene-level camera move. Per-layer parallax is derived from this plus
    each layer's `depth` by the keyframer (Phase 2)."""

    move: CameraMove = CameraMove.HOLD
    intensity: float = 0.12  # fraction of frame travelled over the scene
    ease: str = "ease_in_out"  # linear | ease_in | ease_out | ease_in_out

    @classmethod
    def from_dict(cls, d: Optional[dict], path: str) -> "CameraSpec":
        if d is None:
            return cls()
        d = _as_dict(d, path)
        return cls(
            move=_enum(CameraMove, d.get("move", "hold"), f"{path}.move"),
            intensity=_num(d.get("intensity", 0.12), f"{path}.intensity", minimum=0.0),
            ease=str(d.get("ease", "ease_in_out")),
        )


@dataclass
class PropAnim:
    """A small, local motion applied to a prop/character layer while the rest
    of the scene holds (e.g. lifting a bowl)."""

    type: str  # e.g. "lift", "bob", "sway", "steam", "lift_bowl"
    amount: float = 0.08  # fraction of frame height/width, meaning depends on type
    period: float = 2.0  # seconds, for cyclic motions
    params: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Optional[dict], path: str) -> Optional["PropAnim"]:
        if d is None:
            return None
        d = _as_dict(d, path)
        return cls(
            type=str(_req(d, "type", path)),
            amount=_num(d.get("amount", 0.08), f"{path}.amount"),
            period=_num(d.get("period", 2.0), f"{path}.period", minimum=0.01),
            params=dict(d.get("params", {})),
        )


@dataclass
class Layer:
    """One 2D cut-out in a scene. Rendered as a transparent PNG and animated
    independently."""

    id: str
    role: LayerRole
    prompt: Optional[str] = None  # how to generate this layer's art
    asset: Optional[str] = None  # or a pre-made PNG path (skips generation)
    depth: float = 0.5  # 0.0 = far (slow parallax) .. 1.0 = near (fast parallax)
    enter: Anim = Anim.NONE  # entrance animation
    anim: Optional[PropAnim] = None  # ongoing local motion
    character_id: Optional[str] = None  # set when role == CHARACTER
    # Hybrid workflow: name a hand-drawn pose for this character. Resolves to a
    # provided PNG (e.g. art/characters/<character_id>/<pose>.png) instead of
    # being AI-generated, so the character stays exactly on-model.
    pose: Optional[str] = None

    @classmethod
    def from_dict(cls, d: dict, path: str) -> "Layer":
        d = _as_dict(d, path)
        role = _enum(LayerRole, _req(d, "role", path), f"{path}.role")
        layer = cls(
            id=str(_req(d, "id", path)),
            role=role,
            prompt=d.get("prompt"),
            asset=d.get("asset"),
            depth=_num(d.get("depth", 0.5), f"{path}.depth", minimum=0.0),
            enter=_enum(Anim, d.get("enter", "none"), f"{path}.enter"),
            anim=PropAnim.from_dict(d.get("anim"), f"{path}.anim"),
            character_id=d.get("character_id"),
            pose=d.get("pose"),
        )
        if role == LayerRole.CHARACTER and not layer.character_id:
            raise StoryboardError(f"{path}.character_id: required when role is 'character'")
        if not layer.prompt and not layer.asset and role != LayerRole.CHARACTER:
            raise StoryboardError(f"{path}: provide either 'prompt' or 'asset'")
        return layer


@dataclass
class TextOverlay:
    text: str
    style: TextStyle = TextStyle.SERIF
    position: str = "center"  # top | center | bottom | "x,y" fractions
    start: float = 0.0  # seconds, relative to scene start
    end: Optional[float] = None  # None = until scene end
    enter: Anim = Anim.FADE

    @classmethod
    def from_dict(cls, d: dict, path: str) -> "TextOverlay":
        d = _as_dict(d, path)
        return cls(
            text=str(_req(d, "text", path)),
            style=_enum(TextStyle, d.get("style", "serif"), f"{path}.style"),
            position=str(d.get("position", "center")),
            start=_num(d.get("start", 0.0), f"{path}.start", minimum=0.0),
            end=None if d.get("end") is None else _num(d["end"], f"{path}.end", minimum=0.0),
            enter=_enum(Anim, d.get("enter", "fade"), f"{path}.enter"),
        )


@dataclass
class Caption:
    """Timed caption used by the live-action intro."""

    text: str
    start: float
    end: float

    @classmethod
    def from_dict(cls, d: dict, path: str) -> "Caption":
        d = _as_dict(d, path)
        return cls(
            text=str(_req(d, "text", path)),
            start=_num(_req(d, "start", path), f"{path}.start", minimum=0.0),
            end=_num(_req(d, "end", path), f"{path}.end", minimum=0.0),
        )


@dataclass
class Transition:
    type: TransitionType = TransitionType.CUT
    direction: str = "left"  # for wipes: left | right | up | down
    duration: float = 0.3

    @classmethod
    def from_dict(cls, d: Optional[dict], path: str) -> Optional["Transition"]:
        if d is None:
            return None
        d = _as_dict(d, path)
        return cls(
            type=_enum(TransitionType, d.get("type", "cut"), f"{path}.type"),
            direction=str(d.get("direction", "left")),
            duration=_num(d.get("duration", 0.3), f"{path}.duration", minimum=0.0),
        )


@dataclass
class AudioSpec:
    voiceover: Optional[str] = None  # text to synthesize with TTS
    voice: Optional[str] = None  # provider voice id
    audio_file: Optional[str] = None  # or a pre-recorded narration file
    music: Optional[str] = None  # background music file

    @classmethod
    def from_dict(cls, d: Optional[dict], path: str) -> Optional["AudioSpec"]:
        if d is None:
            return None
        d = _as_dict(d, path)
        return cls(
            voiceover=d.get("voiceover"),
            voice=d.get("voice"),
            audio_file=d.get("audio_file"),
            music=d.get("music"),
        )


@dataclass
class Scene:
    id: str
    type: SceneType
    duration: float  # seconds
    description: Optional[str] = None

    # live-action only
    clip: Optional[str] = None
    captions: list[Caption] = field(default_factory=list)

    # illustrated only
    layers: list[Layer] = field(default_factory=list)
    camera: CameraSpec = field(default_factory=CameraSpec)
    characters: list[str] = field(default_factory=list)  # character ids present

    # both
    texts: list[TextOverlay] = field(default_factory=list)
    transition_in: Optional[Transition] = None
    transition_out: Optional[Transition] = None
    audio: Optional[AudioSpec] = None

    @classmethod
    def from_dict(cls, d: dict, path: str) -> "Scene":
        d = _as_dict(d, path)
        stype = _enum(SceneType, _req(d, "type", path), f"{path}.type")
        scene = cls(
            id=str(_req(d, "id", path)),
            type=stype,
            duration=_num(_req(d, "duration", path), f"{path}.duration", minimum=0.01),
            description=d.get("description"),
            clip=d.get("clip"),
            captions=[
                Caption.from_dict(c, f"{path}.captions[{i}]")
                for i, c in enumerate(d.get("captions", []))
            ],
            layers=[
                Layer.from_dict(ly, f"{path}.layers[{i}]")
                for i, ly in enumerate(d.get("layers", []))
            ],
            camera=CameraSpec.from_dict(d.get("camera"), f"{path}.camera"),
            characters=[str(c) for c in d.get("characters", [])],
            texts=[
                TextOverlay.from_dict(t, f"{path}.texts[{i}]")
                for i, t in enumerate(d.get("texts", []))
            ],
            transition_in=Transition.from_dict(d.get("transition_in"), f"{path}.transition_in"),
            transition_out=Transition.from_dict(d.get("transition_out"), f"{path}.transition_out"),
            audio=AudioSpec.from_dict(d.get("audio"), f"{path}.audio"),
        )
        if stype == SceneType.LIVE_ACTION and not scene.clip:
            raise StoryboardError(f"{path}.clip: required for a live_action scene")
        if stype == SceneType.ILLUSTRATED and not scene.layers:
            raise StoryboardError(f"{path}.layers: an illustrated scene needs at least one layer")
        return scene


@dataclass
class Storyboard:
    project: Project
    characters: list[Character] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Storyboard":
        d = _as_dict(d, "storyboard")
        sb = cls(
            project=Project.from_dict(_req(d, "project", "storyboard")),
            characters=[
                Character.from_dict(c, f"characters[{i}]")
                for i, c in enumerate(d.get("characters", []))
            ],
            scenes=[
                Scene.from_dict(s, f"scenes[{i}]")
                for i, s in enumerate(_req(d, "scenes", "storyboard"))
            ],
        )
        if not sb.scenes:
            raise StoryboardError("scenes: a storyboard needs at least one scene")
        return sb

    @property
    def total_duration(self) -> float:
        return sum(s.duration for s in self.scenes)

    def character(self, cid: str) -> Optional[Character]:
        return next((c for c in self.characters if c.id == cid), None)
