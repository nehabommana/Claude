"""Hybrid workflow tests: AI draws backgrounds/props, hand-drawn character poses
are used as-is. Offline, stub backend."""

import os
import tempfile
import unittest

from sketchreel.animate import compile_storyboard
from sketchreel.generate import generate_assets, get_backend
from sketchreel.generate.png import solid_png
from sketchreel.models import Layer, LayerRole
from sketchreel.paths import is_provided_art, resolve_layer_asset
from sketchreel.storyboard import load_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "save_the_date.json")


class TestResolver(unittest.TestCase):
    def test_explicit_asset_wins(self):
        ly = Layer(id="x", role=LayerRole.BACKGROUND, asset="/my/art.png")
        self.assertEqual(resolve_layer_asset(ly, "s", "out/assets", "art/characters"), "/my/art.png")

    def test_character_pose_path(self):
        ly = Layer(id="p", role=LayerRole.CHARACTER, character_id="priyanshu", pose="driving")
        got = resolve_layer_asset(ly, "s", "out/assets", "art/characters")
        self.assertEqual(got, os.path.join("art/characters", "priyanshu", "driving.png"))

    def test_generated_fallback(self):
        ly = Layer(id="sky", role=LayerRole.BACKGROUND, prompt="sky")
        got = resolve_layer_asset(ly, "car_drive", "out/assets", "art/characters")
        self.assertEqual(got, os.path.join("out/assets", "car_drive", "sky.png"))

    def test_is_provided_art(self):
        self.assertTrue(is_provided_art(Layer(id="a", role=LayerRole.FOREGROUND, asset="a.png")))
        self.assertTrue(is_provided_art(
            Layer(id="p", role=LayerRole.CHARACTER, character_id="c", pose="x")))
        self.assertFalse(is_provided_art(Layer(id="s", role=LayerRole.BACKGROUND, prompt="sky")))
        # A character with no pose/asset is AI-generated, not provided.
        self.assertFalse(is_provided_art(Layer(id="c", role=LayerRole.CHARACTER, character_id="c")))


class TestExampleCompiles(unittest.TestCase):
    def test_loads_and_points_characters_at_poses(self):
        sb = load_storyboard(EXAMPLE, strict=True)
        self.assertEqual(sb.total_duration, 76)
        spec = compile_storyboard(sb, assets_dir="out/assets", poses_dir="art/characters")
        drv = next(c for c in spec.layers if c.layer_id == "car_drive:priyanshu")
        self.assertEqual(drv.asset, os.path.join("art/characters", "priyanshu", "driving.png"))
        # A background still points at the generated location.
        sky = next(c for c in spec.layers if c.layer_id == "car_drive:sky")
        self.assertEqual(sky.asset, os.path.join("out/assets", "car_drive", "sky.png"))


class TestProvidedArtProtected(unittest.TestCase):
    def setUp(self):
        self.sb = load_storyboard(EXAMPLE, strict=True)

    def test_existing_pose_is_used_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            assets = os.path.join(d, "assets")
            poses = os.path.join(d, "poses")
            # Pretend the user dropped in a real hand-drawn pose.
            pose_path = os.path.join(poses, "priyanshu", "driving.png")
            os.makedirs(os.path.dirname(pose_path))
            solid_png(pose_path, 720, 1280, (1, 2, 3, 255))
            with open(pose_path, "rb") as fh:
                original = fh.read()

            # Even with overwrite=True (as the review loop uses), it stays.
            generate_assets(self.sb, get_backend("stub"), assets_dir=assets,
                            poses_dir=poses, overwrite=True)
            with open(pose_path, "rb") as fh:
                self.assertEqual(fh.read(), original)

    def test_missing_pose_gets_placeholder_with_note(self):
        with tempfile.TemporaryDirectory() as d:
            assets = os.path.join(d, "assets")
            poses = os.path.join(d, "poses")
            m = generate_assets(self.sb, get_backend("stub"), assets_dir=assets, poses_dir=poses)
            # A placeholder was written to the pose path...
            pose_path = os.path.join(poses, "priyanshu", "driving.png")
            self.assertTrue(os.path.exists(pose_path))
            # ...and the user was told to replace it.
            self.assertTrue(any("provided art missing" in n for n in m.notes))

    def test_backgrounds_are_generated_normally(self):
        with tempfile.TemporaryDirectory() as d:
            assets = os.path.join(d, "assets")
            poses = os.path.join(d, "poses")
            generate_assets(self.sb, get_backend("stub"), assets_dir=assets, poses_dir=poses)
            self.assertTrue(os.path.exists(os.path.join(assets, "car_drive", "sky.png")))


if __name__ == "__main__":
    unittest.main()
