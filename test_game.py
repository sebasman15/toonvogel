"""Tests without a microphone or window: python -m unittest"""
import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

from audio import PitchTracker, Reading, detect_pitch, note_name, pitch_to_height
from main import App
from settings import LIMITS, Settings
from world import BOTTOM_Y, TOP_Y, World

RATE = 48000


def voice(hz, seconds=0.046, harmonics=(0.5, 1.0, 0.7, 0.4, 0.3), noise=0.02, volume=0.1):
    """Voice-like sound: the second harmonic is louder than the fundamental."""
    t = np.arange(int(RATE * seconds)) / RATE
    wave = sum(a * np.sin(2 * np.pi * hz * (i + 1) * t + i) for i, a in enumerate(harmonics)
               if hz * (i + 1) < RATE / 2)
    return volume * (wave + np.random.default_rng(1).normal(0, noise, len(t)))


class FakeMic:
    gate_db = -48
    active_name = "Test"

    def __init__(self):
        self.reading = Reading()

    def read(self):
        return self.reading

    def problem(self):
        return ""

    def device_names(self):
        return ["Test"]

    def close(self):
        pass


class PitchTests(unittest.TestCase):
    def test_voice_range_within_quarter_tone(self):
        for harmonics in ((1.0,), (0.5, 1.0, 0.7, 0.4, 0.3)):
            for hz in np.geomspace(75, 2000, 60):
                found, _ = detect_pitch(voice(hz, harmonics=harmonics), RATE)
                self.assertIsNotNone(found, hz)
                self.assertLess(abs(1200 * math.log2(found / hz)), 50, hz)

    def test_noise_and_silence_have_no_pitch(self):
        rng = np.random.default_rng(2)
        self.assertIsNone(detect_pitch(np.zeros(2208), RATE)[0])
        for _ in range(50):
            self.assertIsNone(detect_pitch(rng.normal(0, 0.1, 2208), RATE)[0])

    def test_gate_ignores_quiet_sound(self):
        tracker = PitchTracker(RATE, -48)
        for block in np.array_split(voice(220, 0.3, volume=0.0005), 27):
            self.assertIsNone(tracker.feed(block).hz)

    def test_tracker_follows_a_glide(self):
        t = np.arange(RATE) / RATE
        hz = 150 * 2 ** (1.5 * t)
        wave = 0.1 * np.sin(2 * np.pi * np.cumsum(hz) / RATE)
        tracker = PitchTracker(RATE, -48)
        size = 528
        for start in range(0, RATE - size, size):
            found = tracker.feed(wave[start:start + size]).hz
            if start > RATE * 0.1:
                self.assertLess(abs(12 * math.log2(found / hz[start])), 1.5)

    def test_mapping_and_names(self):
        self.assertEqual(pitch_to_height(100, 100, 400), 0)
        self.assertAlmostEqual(pitch_to_height(200, 100, 400), 0.5)
        self.assertEqual(pitch_to_height(900, 100, 400), 1)
        self.assertEqual((note_name(440), note_name(261.6)), ("A4", "C4"))


class WorldTests(unittest.TestCase):
    def test_pitch_sets_bird_height(self):
        for height, expected in ((1, TOP_Y), (0.5, (TOP_Y + BOTTOM_Y) / 2), (0, BOTTOM_Y)):
            world = World(Settings(), seed=1)
            for _ in range(120):
                world.update(1 / 60, height)
            self.assertAlmostEqual(world.y, expected, delta=2)

    def test_silence_sinks_or_hovers(self):
        for sink in (True, False):
            world = World(Settings(sink=sink), seed=1)
            start = world.y
            for _ in range(60):
                world.update(1 / 60, None)
            self.assertEqual(world.y > start + 50, sink)

    def test_default_is_playable(self):
        for seed in range(10):
            world = World(Settings(), seed=seed)
            for _ in range(60 * 60):
                world.update(1 / 60, world.demo_height())
            self.assertFalse(world.dead)
            self.assertGreater(world.score, 20)

    def test_every_slider_extreme_keeps_openings_on_screen(self):
        for spacing in LIMITS["spacing"]:
            for gap in LIMITS["gap"]:
                for speed in LIMITS["speed"]:
                    world = World(Settings(spacing=spacing, gap=gap, speed=speed,
                                           variation=100), seed=3)
                    for _ in range(1200):
                        world.update(1 / 60, 0.5, solid=False)
                        for _, top, bottom in world.visible_pipes():
                            self.assertGreaterEqual(top, 44)
                            self.assertLessEqual(bottom, 596)
                            self.assertAlmostEqual(bottom - top, gap)

    def test_wrong_pitch_crashes_and_spacing_moves_pipes(self):
        world = World(Settings(variation=0), seed=1)
        for _ in range(600):
            world.update(1 / 60, 1.0)
        self.assertTrue(world.dead)
        world = World(Settings(), seed=1, first_x=500)
        before = world.pipe_x(1)
        world.settings.spacing += 100
        self.assertEqual(world.pipe_x(1), before + 100)


class AppTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        self.mic = FakeMic()
        self.app = App(pygame.display.set_mode((1280, 720)), Settings(), self.mic, persist=False)

    def run_for(self, seconds, hz=None):
        self.mic.reading = Reading(hz, -20 if hz else -80)
        for _ in range(round(seconds * 60)):
            self.app.update(1 / 60)
            self.app.draw()

    def test_whole_session_by_voice_only(self):
        self.run_for(0.5)
        self.run_for(1, 200)
        self.assertEqual(self.app.state, "calibrate")
        self.run_for(0.6)
        self.run_for(1.7, 110)
        self.run_for(0.6)
        self.run_for(1.6, 440)
        self.assertEqual(self.app.state, "play")
        self.assertAlmostEqual(self.app.settings.low_hz, 110)
        self.app.settings.variation = 0
        self.run_for(8, 440)
        self.assertEqual(self.app.state, "over")
        self.run_for(1.5)
        self.run_for(1, 200)
        self.assertEqual(self.app.state, "play")

    def test_calibration_rejects_equal_tones(self):
        self.app.calibrate()
        for _ in range(2):
            self.run_for(0.6)
            self.run_for(1.6, 200)
        self.assertEqual((self.app.state, self.app.calibration.step), ("calibrate", 0))
        self.assertTrue(self.app.calibration.message)

    def test_drag_sliders(self):
        self.app.go("settings")
        self.app.draw()
        for name, track in self.app._tracks():
            for x, limit in ((track.x, 0), (track.right, 1)):
                self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                   pos=(x, track.centery)))
                self.assertEqual(getattr(self.app.settings, name), LIMITS[name][limit])
                self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(x, 0)))
                self.run_for(0.1)

    def test_settings_survive_bad_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(gap=300, best={"x": 4}).save(path)
            self.assertEqual(Settings.load(path), Settings(gap=300, best={"x": 4}))
            path.write_text('{"gap": 9999, "speed": "fast", "best": 3}')
            self.assertEqual(Settings.load(path), Settings(gap=400))
            path.write_text("broken")
            self.assertEqual(Settings.load(path), Settings())


if __name__ == "__main__":
    unittest.main()
