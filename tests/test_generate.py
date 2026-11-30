"""Generation pipeline tests, run offline against the dependency-free stub
backend. Verifies valid PNG output, the keyframer path convention, character
reference reuse, skip/overwrite behaviour and segment-mode fallback."""

import os
import tempfile
import unittest

from sketchreel.animate import compile_storyboard
from sketchreel.generate import available_backends, generate_assets, get_backend
from sketchreel.generate.png import read_png_size, solid_png
from sketchreel.generate.segment import get_segmentation
from sketchreel.models import SceneType
from sketchreel.storyboard import load_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "street_food_story.json")


class TestPngWriter(unittest.TestCase):
    def test_valid_png_with_dimensions(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.png")
            solid_png(p, 64, 96, (10, 20, 30, 255))
            with open(p, "rb") as fh:
                self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
            self.assertEqual(read_png_size(p), (64, 96))


class TestStubRegistered(unittest.TestCase):
    def test_stub_available(self):
        self.assertIn("stub", available_backends())


class TestGeneratePipeline(unittest.TestCase):
    def setUp(self):
        self.sb = load_storyboard(EXAMPLE, strict=True)
        self.backend = get_backend("stub")

    def test_generates_sheets_and_layers(self):
        with tempfile.TemporaryDirectory() as d:
            m = generate_assets(self.sb, self.backend, assets_dir=d)
            # Two characters -> two reference sheets.
            self.assertEqual(len(m.character_sheets), 2)
            # Every illustrated layer gets a file.
            n_layers = sum(len(s.layers) for s in self.sb.scenes
                           if s.type == SceneType.ILLUSTRATED)
            self.assertEqual(len(m.layers), n_layers)
            for path in m.layers.values():
                self.assertTrue(os.path.exists(path))
                self.assertEqual(read_png_size(path), (720, 1280))

    def test_paths_match_keyframer_convention(self):
        """Generated assets must land where the keyframer points the renderer."""
        with tempfile.TemporaryDirectory() as d:
            generate_assets(self.sb, self.backend, assets_dir=d)
            spec = compile_storyboard(self.sb, assets_dir=d)
            for clip in spec.layers:
                if clip.asset.endswith(".png"):
                    self.assertTrue(os.path.exists(clip.asset),
                                    f"renderer would miss {clip.asset}")

    def test_skip_then_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            m1 = generate_assets(self.sb, self.backend, assets_dir=d)
            self.assertEqual(len(m1.skipped), 0)
            m2 = generate_assets(self.sb, self.backend, assets_dir=d)  # all exist now
            self.assertGreater(len(m2.skipped), 0)
            m3 = generate_assets(self.sb, self.backend, assets_dir=d, overwrite=True)
            self.assertEqual(len(m3.skipped), 0)

    def test_segment_mode_falls_back_with_note(self):
        with tempfile.TemporaryDirectory() as d:
            seg = get_segmentation("stub")
            m = generate_assets(self.sb, self.backend, assets_dir=d, mode="segment",
                                segmentation=seg)
            self.assertTrue(any("falling back" in n for n in m.notes))
            # Fallback still produces all layers.
            n_layers = sum(len(s.layers) for s in self.sb.scenes
                           if s.type == SceneType.ILLUSTRATED)
            self.assertEqual(len(m.layers), n_layers)

    def test_character_layers_conditioned_on_sheet(self):
        """Character layer generation should reference the character's sheet."""
        calls = []
        base = get_backend("stub")
        orig = base.generate_layer

        def spy(req):
            calls.append(req)
            return orig(req)

        base.generate_layer = spy  # type: ignore
        with tempfile.TemporaryDirectory() as d:
            generate_assets(self.sb, base, assets_dir=d)
        # Scene character layers (not the reference sheets under _characters/)
        # must be conditioned on a reference sheet.
        scene_char_calls = [
            c for c in calls
            if c.role == "character" and f"{os.sep}_characters{os.sep}" not in c.out_path
        ]
        self.assertTrue(scene_char_calls)
        self.assertTrue(all(c.character_ref for c in scene_char_calls))


if __name__ == "__main__":
    unittest.main()
