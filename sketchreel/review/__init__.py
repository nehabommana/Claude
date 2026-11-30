"""Vision review: check scenes on-prompt and characters on-model, regenerate
failures. Core + stub are stdlib-only; real vision backends load lazily."""

from .base import Assessment, VisionBackend, available_vision, get_vision, register
from .manager import ReviewReport, SceneReview, review_and_fix

# Registers the "stub" vision backend.
from . import stub  # noqa: F401

__all__ = [
    "Assessment",
    "VisionBackend",
    "available_vision",
    "get_vision",
    "register",
    "ReviewReport",
    "SceneReview",
    "review_and_fix",
]
