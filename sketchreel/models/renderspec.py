"""RenderSpec: the resolved, renderer-agnostic timeline.

The keyframer (Phase 2) compiles a `Storyboard` plus generated layer assets
into a `RenderSpec`. A renderer (Phase 3: MoviePy/FFmpeg; later: Remotion)
consumes *only* this spec, so swapping renderers never touches pipeline logic.

Everything here is plain data (dataclasses) with `to_dict`/`from_dict` so a
spec round-trips cleanly through JSON on disk.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional


@dataclass
class Keyframe:
    """A layer's transform at time `t` (seconds, absolute on the global
    timeline). The renderer interpolates between consecutive keyframes."""

    t: float
    x: float = 0.0  # pixels, offset from centered position
    y: float = 0.0
    scale: float = 1.0
    opacity: float = 1.0
    rotation: float = 0.0  # degrees
    ease: str = "ease_in_out"  # easing used to reach THIS keyframe


@dataclass
class LayerClip:
    """One asset on screen for a time range, animated by its keyframes."""

    layer_id: str
    asset: str  # path to a transparent PNG
    z_index: int  # higher = nearer the viewer
    start: float  # seconds, absolute
    end: float
    keyframes: list[Keyframe] = field(default_factory=list)

    def duration(self) -> float:
        return self.end - self.start


@dataclass
class TextClip:
    text: str
    style: str  # serif | script | sans
    start: float
    end: float
    x: float  # fraction 0..1 of frame width (anchor = center of text)
    y: float  # fraction 0..1 of frame height
    enter: str = "fade"
    z_index: int = 1000  # text sits above illustration layers by default


@dataclass
class AudioClip:
    src: str
    start: float
    end: Optional[float] = None
    gain: float = 1.0
    is_voiceover: bool = False


@dataclass
class TransitionClip:
    """A transition centered at time `at` on the global timeline."""

    at: float
    type: str  # cut | wipe | fade
    direction: str = "left"
    duration: float = 0.3


@dataclass
class RenderSpec:
    width: int
    height: int
    fps: int
    duration: float
    layers: list[LayerClip] = field(default_factory=list)
    texts: list[TextClip] = field(default_factory=list)
    audio: list[AudioClip] = field(default_factory=list)
    transitions: list[TransitionClip] = field(default_factory=list)

    # ----- serialization ------------------------------------------------- #
    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "duration": self.duration,
            "layers": [asdict(c) for c in self.layers],
            "texts": [asdict(t) for t in self.texts],
            "audio": [asdict(a) for a in self.audio],
            "transitions": [asdict(x) for x in self.transitions],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "RenderSpec":
        return cls(
            width=int(d["width"]),
            height=int(d["height"]),
            fps=int(d["fps"]),
            duration=float(d["duration"]),
            layers=[
                LayerClip(
                    layer_id=c["layer_id"],
                    asset=c["asset"],
                    z_index=int(c["z_index"]),
                    start=float(c["start"]),
                    end=float(c["end"]),
                    keyframes=[Keyframe(**k) for k in c.get("keyframes", [])],
                )
                for c in d.get("layers", [])
            ],
            texts=[TextClip(**t) for t in d.get("texts", [])],
            audio=[AudioClip(**a) for a in d.get("audio", [])],
            transitions=[TransitionClip(**x) for x in d.get("transitions", [])],
        )
