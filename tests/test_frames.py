"""frames.py ingest test (needs ffmpeg; skipped otherwise).

Run:  python3 -m unittest discover tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import frames


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class FramesTest(unittest.TestCase):
    def test_extract_and_manifest(self):
        tmp = tempfile.mkdtemp(prefix="3ill-frames-")
        self.addCleanup(shutil.rmtree, tmp, True)
        clip = os.path.join(tmp, "clip.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc=duration=2:size=320x240:rate=10",
             "-pix_fmt", "yuv420p", clip], check=True)
        old = list(sys.argv)
        sys.argv = ["frames.py", "--session", tmp, "--fps", "2"]
        try:
            frames.main()
        finally:
            sys.argv = old
        man = json.load(open(os.path.join(tmp, "work", "frames.json")))
        self.assertEqual([m["t_ms"] for m in man], [0, 500, 1000, 1500])
        self.assertTrue(all(
            os.path.isfile(os.path.join(tmp, "work", "frames", m["frame"]))
            for m in man))


if __name__ == "__main__":
    unittest.main()
