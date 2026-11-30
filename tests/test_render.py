"""Tests for the pure rendering math and renderer import-safety.

These run offline with no MoviePy/Pillow/FFmpeg: the animation math is pure,
and the renderer module must import without its heavy deps (they load lazily
inside render())."""

import unittest

from sketchreel.models.renderspec import Keyframe, TransitionClip
from sketchreel.render import available_renderers, get_renderer
from sketchreel.render.interpolate import (
    Transform,
    placement,
    sample_transform,
    transition_state,
)


class TestSampleTransform(unittest.TestCase):
    def test_clamps_before_and_after(self):
        kfs = [Keyframe(t=1.0, x=10.0), Keyframe(t=3.0, x=30.0)]
        self.assertEqual(sample_transform(kfs, 0.0).x, 10.0)
        self.assertEqual(sample_transform(kfs, 9.0).x, 30.0)

    def test_linear_midpoint(self):
        kfs = [Keyframe(t=0.0, x=0.0, scale=1.0), Keyframe(t=2.0, x=20.0, scale=2.0, ease="linear")]
        tr = sample_transform(kfs, 1.0)
        self.assertAlmostEqual(tr.x, 10.0)
        self.assertAlmostEqual(tr.scale, 1.5)

    def test_easing_is_honoured(self):
        # ease_in should sit below the linear midpoint at the halfway time.
        kfs = [Keyframe(t=0.0, x=0.0), Keyframe(t=2.0, x=100.0, ease="ease_in")]
        self.assertLess(sample_transform(kfs, 1.0).x, 50.0)

    def test_empty_is_identity(self):
        tr = sample_transform([], 1.0)
        self.assertEqual((tr.x, tr.y, tr.scale, tr.opacity), (0.0, 0.0, 1.0, 1.0))


class TestPlacement(unittest.TestCase):
    def test_centered_identity(self):
        box = placement(720, 1280, 720, 1280, Transform())
        self.assertAlmostEqual(box.left, 0.0)
        self.assertAlmostEqual(box.top, 0.0)

    def test_scale_grows_from_center(self):
        box = placement(720, 1280, 720, 1280, Transform(scale=2.0))
        self.assertAlmostEqual(box.left, -360.0)  # (720 - 1440)/2
        self.assertAlmostEqual(box.width, 1440.0)

    def test_offset_applied(self):
        box = placement(720, 1280, 100, 100, Transform(x=10.0, y=-5.0))
        self.assertAlmostEqual(box.left, (720 - 100) / 2 + 10.0)
        self.assertAlmostEqual(box.top, (1280 - 100) / 2 - 5.0)


class TestTransitionState(unittest.TestCase):
    def test_peaks_at_center(self):
        tc = TransitionClip(at=8.0, type="fade", duration=0.4)
        self.assertAlmostEqual(transition_state(tc, 8.0).alpha, 1.0)

    def test_inactive_outside_window(self):
        tc = TransitionClip(at=8.0, type="wipe", duration=0.4)
        self.assertFalse(transition_state(tc, 7.0).active)
        self.assertFalse(transition_state(tc, 9.0).active)

    def test_progress_runs_zero_to_one(self):
        tc = TransitionClip(at=8.0, type="wipe", duration=0.4)
        self.assertAlmostEqual(transition_state(tc, 7.8).progress, 0.0, places=5)
        self.assertAlmostEqual(transition_state(tc, 8.2).progress, 1.0, places=5)


class TestRegistry(unittest.TestCase):
    def test_moviepy_registered_without_import_error(self):
        # Importing the package must not require moviepy/Pillow.
        self.assertIn("moviepy", available_renderers())
        r = get_renderer("moviepy", codec="libx264", crf=20)
        self.assertEqual(r.name, "moviepy")
        self.assertEqual(r.crf, 20)

    def test_unknown_renderer_raises(self):
        with self.assertRaises(ValueError):
            get_renderer("does-not-exist")


if __name__ == "__main__":
    unittest.main()
