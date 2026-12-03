"""Sync tests: lag sign/convention, weak-noise path, ffmpeg clip alignment.

Run:  python3 -m unittest discover tests
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import sync  # noqa: E402


def impulse(n, at):
    return [1.0 if i == at else 0.0 for i in range(n)]


class LagTest(unittest.TestCase):
    def test_sign_convention(self):
        # Same event at 100 in a, 150 in b: b's clock reads late, so
        # b times map to a times with offset -50 windows (frames.py adds it).
        lag, conf = sync.best_lag(impulse(300, 100), impulse(300, 150))
        self.assertEqual(lag, -50)
        self.assertAlmostEqual(conf, 1.0, delta=0.01)
        lag, _ = sync.best_lag(impulse(300, 150), impulse(300, 100))
        self.assertEqual(lag, 50)

    def test_independent_noise_is_weak(self):
        rng = random.Random(42)
        a = [rng.gauss(0, 1) for _ in range(1500)]
        b = [rng.gauss(0, 1) for _ in range(1500)]
        _, conf = sync.best_lag(a, b)
        self.assertLess(conf, 0.5)


def click_clip(path, at, dur=8):
    expr = "aevalsrc=between(t\\,%.2f\\,%.2f):s=16000:d=%d" % (at, at + 0.05, dur)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "testsrc=duration=%d:size=320x240:rate=10" % dur,
         "-f", "lavfi", "-i", expr,
         "-pix_fmt", "yuv420p", "-acodec", "aac", "-shortest", path],
        check=True)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class FfmpegSyncTest(unittest.TestCase):
    def test_two_clips_align(self):
        tmp = tempfile.mkdtemp(prefix="3ill-sync-")
        self.addCleanup(shutil.rmtree, tmp, True)
        click_clip(os.path.join(tmp, "a.mp4"), 2.0)
        click_clip(os.path.join(tmp, "b.mp4"), 5.0)
        old = list(sys.argv)
        sys.argv = ["sync.py", "--session", tmp]
        try:
            sync.main()
        finally:
            sys.argv = old
        offs = json.load(open(os.path.join(tmp, "work", "offsets-auto.json")))
        self.assertEqual(offs["a.mp4"], 0)  # first sorted = reference
        # Event later in b => b started earlier => negative offset ~-3000 ms.
        self.assertAlmostEqual(offs["b.mp4"], -3000, delta=300)

    def test_video_without_audio_fails_cleanly(self):
        tmp = tempfile.mkdtemp(prefix="3ill-sync-")
        self.addCleanup(shutil.rmtree, tmp, True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc=duration=2:size=320x240:rate=10",
             "-pix_fmt", "yuv420p", os.path.join(tmp, "a.mp4")], check=True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc=duration=2:size=320x240:rate=10",
             "-pix_fmt", "yuv420p", os.path.join(tmp, "b.mp4")], check=True)
        old = list(sys.argv)
        sys.argv = ["sync.py", "--session", tmp]
        try:
            with self.assertRaisesRegex(SystemExit, "no audio stream"):
                sync.main()
        finally:
            sys.argv = old


if __name__ == "__main__":
    unittest.main()
