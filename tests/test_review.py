"""Review-loop and orchestrator tests, offline with stub backends.

Verifies the self-correcting behaviour: failing scenes get regenerated with a
fresh seed (changing their art), retries are bounded, and the build orchestrator
runs the whole pipeline through to a RenderSpec."""

import os
import tempfile
import unittest

from sketchreel.agent import build
from sketchreel.generate import generate_assets, get_backend
from sketchreel.review import (
    Assessment,
    VisionBackend,
    available_vision,
    get_vision,
    review_and_fix,
)
from sketchreel.storyboard import load_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "street_food_story.json")


class _FailOnceVision(VisionBackend):
    """Fails one named scene on its first look, then passes everything."""

    name = "fail-once"

    def __init__(self, fail_scene: str):
        self.fail_scene = fail_scene
        self.seen: dict[str, int] = {}

    def assess(self, scene_id, image_paths, prompt, character_refs) -> Assessment:
        n = self.seen.get(scene_id, 0)
        self.seen[scene_id] = n + 1
        score = 0.4 if (scene_id == self.fail_scene and n == 0) else 0.95
        return Assessment(scene_score=score,
                          character_scores={c: 0.95 for c in character_refs})


class _AlwaysFailVision(VisionBackend):
    name = "always-fail"

    def assess(self, scene_id, image_paths, prompt, character_refs) -> Assessment:
        return Assessment(scene_score=0.1,
                          character_scores={c: 0.1 for c in character_refs})


class TestStubVision(unittest.TestCase):
    def test_registered_and_passes_clean_scene(self):
        self.assertIn("stub", available_vision())
        a = get_vision("stub").assess("s", [], "a prompt", {})
        self.assertGreaterEqual(a.scene_score, 0.75)


class TestReviewLoop(unittest.TestCase):
    def setUp(self):
        self.sb = load_storyboard(EXAMPLE, strict=True)

    def test_clean_build_passes_without_regeneration(self):
        with tempfile.TemporaryDirectory() as d:
            generate_assets(self.sb, get_backend("stub"), assets_dir=d)
            report = review_and_fix(self.sb, get_vision("stub"), get_backend("stub"),
                                    assets_dir=d)
            self.assertTrue(report.passed)
            self.assertEqual(report.regenerated, 0)
            self.assertTrue(all(s.attempts == 1 for s in report.scenes))

    def test_failing_scene_is_regenerated_and_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            generate_assets(self.sb, get_backend("stub"), assets_dir=d)
            target = os.path.join(d, "stall_pullback", "stall.png")
            with open(target, "rb") as fh:
                before = fh.read()

            vision = _FailOnceVision("stall_pullback")
            report = review_and_fix(self.sb, vision, get_backend("stub"), assets_dir=d,
                                    max_retries=2)

            sr = next(s for s in report.scenes if s.scene_id == "stall_pullback")
            self.assertTrue(sr.passed)
            self.assertEqual(sr.attempts, 2)  # failed once, then passed
            # Regeneration with a fresh seed changed the art.
            with open(target, "rb") as fh:
                after = fh.read()
            self.assertNotEqual(before, after)

    def test_retries_are_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            generate_assets(self.sb, get_backend("stub"), assets_dir=d)
            report = review_and_fix(self.sb, _AlwaysFailVision(), get_backend("stub"),
                                    assets_dir=d, max_retries=2)
            self.assertFalse(report.passed)
            # initial attempt + 2 retries = 3 assessments per scene
            self.assertTrue(all(s.attempts == 3 for s in report.scenes))


class TestBuildOrchestrator(unittest.TestCase):
    def test_dry_run_without_render(self):
        sb = load_storyboard(EXAMPLE, strict=True)
        with tempfile.TemporaryDirectory() as d:
            result = build(
                sb,
                assets_dir=os.path.join(d, "assets"),
                out_dir=d,
                render=False,
            )
            self.assertTrue(os.path.exists(result.spec_path))
            self.assertIsNone(result.video_path)
            self.assertEqual(result.voiceovers, 1)
            self.assertGreater(result.assets, 0)
            self.assertIsNotNone(result.review)
            self.assertTrue(result.review.passed)


if __name__ == "__main__":
    unittest.main()
