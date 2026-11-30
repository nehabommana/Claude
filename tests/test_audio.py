"""TTS tests against the silent stub backend. Stdlib only (uses `wave`)."""

import os
import tempfile
import unittest
import wave

from sketchreel.animate import compile_storyboard
from sketchreel.audio import (
    available_tts,
    estimate_speech_seconds,
    generate_voiceovers,
    get_tts,
)
from sketchreel.audio.base import TTSRequest
from sketchreel.storyboard import load_storyboard

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "street_food_story.json")


def _wav_duration(path: str) -> float:
    with wave.open(path, "rb") as w:
        return w.getnframes() / w.getframerate()


class TestEstimate(unittest.TestCase):
    def test_scales_with_word_count(self):
        self.assertLess(estimate_speech_seconds("one two"),
                        estimate_speech_seconds("one two three four five six seven eight"))

    def test_has_floor(self):
        self.assertGreaterEqual(estimate_speech_seconds(""), 0.8)


class TestStubBackend(unittest.TestCase):
    def test_registered(self):
        self.assertIn("stub", available_tts())

    def test_writes_wav_of_target_duration(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "vo.wav")
            res = get_tts("stub").synthesize(
                TTSRequest(text="hello there friend", out_path=out, target_duration=3.0)
            )
            self.assertEqual(res.path, out)
            self.assertAlmostEqual(_wav_duration(out), 3.0, places=1)


class TestVoiceoverPipeline(unittest.TestCase):
    def setUp(self):
        self.sb = load_storyboard(EXAMPLE, strict=True)

    def test_only_voiceover_scenes_get_tracks(self):
        # Only 'characters_eat' has a voiceover in the example.
        with tempfile.TemporaryDirectory() as d:
            m = generate_voiceovers(self.sb, get_tts("stub"), assets_dir=d)
            self.assertEqual(list(m.tracks), ["characters_eat"])
            self.assertTrue(os.path.exists(m.tracks["characters_eat"]))
            self.assertAlmostEqual(_wav_duration(m.tracks["characters_eat"]), 16.0, places=0)

    def test_path_matches_keyframer_audio_src(self):
        with tempfile.TemporaryDirectory() as d:
            m = generate_voiceovers(self.sb, get_tts("stub"), assets_dir=d)
            spec = compile_storyboard(self.sb, assets_dir=d)
            vo_clip = next(a for a in spec.audio if a.is_voiceover)
            self.assertEqual(os.path.normpath(vo_clip.src),
                             os.path.normpath(m.tracks["characters_eat"]))

    def test_skip_then_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            generate_voiceovers(self.sb, get_tts("stub"), assets_dir=d)
            m2 = generate_voiceovers(self.sb, get_tts("stub"), assets_dir=d)
            self.assertTrue(m2.skipped)
            m3 = generate_voiceovers(self.sb, get_tts("stub"), assets_dir=d, overwrite=True)
            self.assertFalse(m3.skipped)


if __name__ == "__main__":
    unittest.main()
