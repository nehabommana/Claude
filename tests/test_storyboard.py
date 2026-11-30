"""Stdlib unittest suite for the Phase 1 core. Runs offline, no third-party
dependencies required:  python -m unittest discover -s tests
"""

import json
import os
import tempfile
import unittest

from sketchreel.models import RenderSpec, Storyboard, StoryboardError
from sketchreel.models.renderspec import Keyframe, LayerClip
from sketchreel.storyboard import load_storyboard, validate_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "street_food_story.json")


class TestExampleStoryboard(unittest.TestCase):
    def test_loads_and_passes_validation(self):
        sb = load_storyboard(EXAMPLE, strict=True)
        self.assertEqual(sb.project.width, 720)
        self.assertEqual(sb.project.height, 1280)
        self.assertEqual(sb.project.fps, 30)
        self.assertEqual(sb.total_duration, 76)
        self.assertEqual(len(sb.scenes), 5)

    def test_character_lookup(self):
        sb = load_storyboard(EXAMPLE, strict=True)
        self.assertIsNotNone(sb.character("mila"))
        self.assertIsNone(sb.character("nobody"))


class TestValidation(unittest.TestCase):
    def _write(self, data: dict) -> str:
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(data, fh)
        fh.close()
        return fh.name

    def test_missing_project_raises(self):
        path = self._write({"scenes": []})
        with self.assertRaises(StoryboardError):
            load_storyboard(path)

    def test_illustrated_scene_needs_layers(self):
        path = self._write({
            "project": {"title": "x"},
            "scenes": [{"id": "s1", "type": "illustrated", "duration": 5}],
        })
        with self.assertRaises(StoryboardError):
            load_storyboard(path)

    def test_character_layer_requires_character_id(self):
        path = self._write({
            "project": {"title": "x"},
            "scenes": [{
                "id": "s1", "type": "illustrated", "duration": 5,
                "layers": [{"id": "c", "role": "character"}],
            }],
        })
        with self.assertRaises(StoryboardError):
            load_storyboard(path)

    def test_unknown_character_is_a_warning(self):
        path = self._write({
            "project": {"title": "x"},
            "scenes": [{
                "id": "s1", "type": "illustrated", "duration": 5,
                "characters": ["ghost"],
                "layers": [{"id": "bg", "role": "background", "prompt": "sky"}],
            }],
        })
        sb = load_storyboard(path, strict=False)
        warnings = validate_storyboard(sb)
        self.assertTrue(any("ghost" in w for w in warnings))

    def test_invalid_enum_value(self):
        path = self._write({
            "project": {"title": "x"},
            "scenes": [{"id": "s1", "type": "cartoon", "duration": 5}],
        })
        with self.assertRaises(StoryboardError):
            load_storyboard(path)


class TestRenderSpecRoundTrip(unittest.TestCase):
    def test_json_round_trip(self):
        spec = RenderSpec(
            width=720, height=1280, fps=30, duration=5.0,
            layers=[LayerClip(
                layer_id="bg", asset="a.png", z_index=0, start=0.0, end=5.0,
                keyframes=[Keyframe(t=0.0, x=0.0), Keyframe(t=5.0, x=50.0)],
            )],
        )
        restored = RenderSpec.from_dict(json.loads(json.dumps(spec.to_dict())))
        self.assertEqual(restored.layers[0].keyframes[1].x, 50.0)
        self.assertEqual(restored.duration, 5.0)


if __name__ == "__main__":
    unittest.main()
