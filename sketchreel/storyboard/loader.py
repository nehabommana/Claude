"""Load and validate storyboards from JSON (or YAML, if PyYAML is installed)."""

from __future__ import annotations

import json
import os
from typing import Any

from ..models import Storyboard, StoryboardError
from .validate import validate_storyboard


def _parse(text: str, path: str) -> dict[str, Any]:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".yaml", ".yml"):
        try:
            import yaml  # optional dependency
        except ImportError as exc:  # pragma: no cover - env dependent
            raise StoryboardError(
                f"{path}: YAML storyboards need PyYAML (`pip install pyyaml`), "
                "or convert the file to JSON."
            ) from exc
        return yaml.safe_load(text)
    return json.loads(text)


def load_storyboard(path: str, *, strict: bool = True) -> Storyboard:
    """Read, parse, and validate a storyboard file.

    Args:
        path: path to a .json / .yaml / .yml storyboard.
        strict: when True, validation warnings are raised as errors.

    Returns:
        A fully parsed and validated ``Storyboard``.
    """
    with open(path, "r", encoding="utf-8") as fh:
        raw = _parse(fh.read(), path)

    storyboard = Storyboard.from_dict(raw)
    warnings = validate_storyboard(storyboard)
    if warnings and strict:
        joined = "\n  - ".join(warnings)
        raise StoryboardError(f"storyboard failed validation:\n  - {joined}")
    return storyboard


def load_storyboard_warnings(path: str) -> tuple[Storyboard, list[str]]:
    """Like ``load_storyboard`` but returns ``(storyboard, warnings)`` instead
    of raising on warnings. Structural errors still raise."""
    with open(path, "r", encoding="utf-8") as fh:
        raw = _parse(fh.read(), path)
    storyboard = Storyboard.from_dict(raw)
    return storyboard, validate_storyboard(storyboard)
