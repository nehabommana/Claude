"""Keyframer tests: verify camera/parallax, entrance, prop motion, text/audio
and transitions compile correctly. Stdlib only, runs offline."""

import math
import os
import unittest

from sketchreel.animate import compile_storyboard
from sketchreel.animate.keyframer import _camera_base, _prop
from sketchreel.models import (
    Anim,
    AudioSpec,
    CameraMove,
    CameraSpec,
    Character,
    Layer,
    LayerRole,
    Project,
    PropAnim,
    Scene,
    SceneType,
    Storyboard,
    TextOverlay,
    TextStyle,
    Transition,
    TransitionType,
)
from sketchreel.storyboard import load_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "street_food_story.json")


def _clip(spec, layer_id):
    return next(c for c in spec.layers if c.layer_id == layer_id)


class TestExampleCompiles(unittest.TestCase):
    def setUp(self):
        self.sb = load_storyboard(EXAMPLE, strict=True)
        self.spec = compile_storyboard(self.sb)

    def test_duration_and_format_preserved(self):
        self.assertEqual(self.spec.duration, 76)
        self.assertEqual((self.spec.width, self.spec.height, self.spec.fps), (720, 1280, 30))

    def test_every_layer_has_a_clip(self):
        expected = sum(
            1 for s in self.sb.scenes for _ in (s.layers or [None])
        )
        # live_action contributes one clip; illustrated contributes len(layers).
        n = 0
        for s in self.sb.scenes:
            n += 1 if s.type == SceneType.LIVE_ACTION else len(s.layers)
        self.assertEqual(len(self.spec.layers), n)

    def test_paint_order_far_to_near(self):
        zs = [c.z_index for c in self.spec.layers]
        self.assertEqual(zs, sorted(zs))

    def test_asset_paths_filled_for_prompt_layers(self):
        c = _clip(self.spec, "mountains_reveal:far_mountains")
        self.assertEqual(c.asset, os.path.join("out/assets", "mountains_reveal", "far_mountains.png"))

    def test_voiceover_clip_planned(self):
        vo = [a for a in self.spec.audio if a.is_voiceover]
        self.assertTrue(any("characters_eat" in a.src for a in vo))

    def test_text_timing_is_absolute(self):
        # "best noodles" lives in stall_pullback which starts at 20s; text start 4s -> 24s.
        t = next(t for t in self.spec.texts if "noodles" in t.text)
        self.assertAlmostEqual(t.start, 24.0, places=3)
        self.assertEqual(t.style, "script")

    def test_live_action_captions_become_sans_text(self):
        caps = [t for t in self.spec.texts if t.style == "sans"]
        self.assertTrue(any("old town" in t.text for t in caps))


class TestParallax(unittest.TestCase):
    def test_near_layer_drifts_more_than_far(self):
        W, H = 720, 1280
        far = _camera_base(CameraMove.PARALLAX_DRIFT, 0.0, 0.1, W, H, 0.14)[0]
        near = _camera_base(CameraMove.PARALLAX_DRIFT, 0.0, 0.9, W, H, 0.14)[0]
        self.assertGreater(abs(near), abs(far))

    def test_drift_reverses_across_scene(self):
        W, H = 720, 1280
        start = _camera_base(CameraMove.PARALLAX_DRIFT, 0.0, 0.5, W, H, 0.14)[0]
        end = _camera_base(CameraMove.PARALLAX_DRIFT, 1.0, 0.5, W, H, 0.14)[0]
        self.assertAlmostEqual(start, -end, places=3)

    def test_pull_back_scale_decreases_to_one(self):
        W, H = 720, 1280
        s_start = _camera_base(CameraMove.PULL_BACK, 0.0, 0.8, W, H, 0.22)[2]
        s_end = _camera_base(CameraMove.PULL_BACK, 1.0, 0.8, W, H, 0.22)[2]
        self.assertGreater(s_start, 1.0)
        self.assertAlmostEqual(s_end, 1.0, places=6)

    def test_hold_is_identity(self):
        self.assertEqual(_camera_base(CameraMove.HOLD, 0.5, 0.5, 720, 1280, 0.2), (0.0, 0.0, 1.0))


class TestPropMotion(unittest.TestCase):
    def test_lift_bowl_is_always_upward(self):
        anim = PropAnim(type="lift_bowl", amount=0.06, period=2.5)
        ys = [_prop(anim, t)[1] for t in [0.0, 0.3, 0.6, 1.25, 2.5]]
        self.assertTrue(all(y <= 1e-9 for y in ys))  # y <= 0 (up)
        self.assertLess(min(ys), 0.0)  # it actually moves

    def test_steam_pulses_opacity(self):
        anim = PropAnim(type="steam", amount=0.05, period=3.0)
        ops = [_prop(anim, t)[3] for t in [0.0, 0.75, 1.5, 2.25]]
        self.assertTrue(max(ops) > min(ops))

    def test_none_is_identity(self):
        self.assertEqual(_prop(None, 1.0), (0.0, 0.0, 1.0, 1.0))


class TestEntranceAndStructure(unittest.TestCase):
    def _single_scene_spec(self, layer, camera=None, duration=4.0):
        sb = Storyboard(
            project=Project(title="t"),
            characters=[],
            scenes=[Scene(id="s", type=SceneType.ILLUSTRATED, duration=duration,
                          camera=camera or CameraSpec(), layers=[layer])],
        )
        return compile_storyboard(sb)

    def test_fade_entrance_starts_transparent(self):
        spec = self._single_scene_spec(
            Layer(id="bg", role=LayerRole.BACKGROUND, prompt="x", enter=Anim.FADE)
        )
        kf = _clip(spec, "s:bg").keyframes
        self.assertLess(kf[0].opacity, 0.2)
        self.assertAlmostEqual(kf[-1].opacity, 1.0, places=3)

    def test_slide_up_starts_below(self):
        spec = self._single_scene_spec(
            Layer(id="bg", role=LayerRole.BACKGROUND, prompt="x", enter=Anim.SLIDE_UP)
        )
        kf = _clip(spec, "s:bg").keyframes
        self.assertGreater(kf[0].y, 0.0)
        self.assertAlmostEqual(kf[-1].y, 0.0, places=2)

    def test_hold_static_layer_is_minimal(self):
        spec = self._single_scene_spec(
            Layer(id="bg", role=LayerRole.BACKGROUND, prompt="x", enter=Anim.NONE),
            camera=CameraSpec(move=CameraMove.HOLD),
        )
        # No camera move, no entrance, no prop: just the two bounding keyframes.
        self.assertEqual(len(_clip(spec, "s:bg").keyframes), 2)

    def test_cyclic_layer_is_densely_sampled(self):
        spec = self._single_scene_spec(
            Layer(id="p", role=LayerRole.PROP, prompt="x",
                  anim=PropAnim(type="bob", amount=0.05, period=2.0)),
            duration=4.0,
        )
        # ~10 fps over 4s -> plenty of keyframes.
        self.assertGreater(len(_clip(spec, "s:p").keyframes), 20)


class TestTransitions(unittest.TestCase):
    def test_wipe_emitted_at_boundary(self):
        sb = load_storyboard(EXAMPLE, strict=True)
        spec = compile_storyboard(sb)
        # intro_live ends at 8s with a left wipe.
        wipes = [x for x in spec.transitions if x.type == "wipe"]
        self.assertTrue(any(abs(x.at - 8.0) < 1e-6 for x in wipes))
        # cut transitions are never emitted (they're the implicit default).
        self.assertFalse(any(x.type == "cut" for x in spec.transitions))


if __name__ == "__main__":
    unittest.main()
