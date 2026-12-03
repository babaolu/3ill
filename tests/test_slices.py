"""Slices tests: grouping, stills manifest, dry-run report (no COLMAP).

Run:  python3 -m unittest discover tests
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import slices  # noqa: E402


def run_main(argv):
    old = list(sys.argv)
    sys.argv = argv
    try:
        slices.main()
    finally:
        sys.argv = old


class GroupingTest(unittest.TestCase):
    def test_window_groups_and_minimums(self):
        items = [("a0.jpg", 0, "cam-a"), ("b0.jpg", 100, "cam-b"),
                 ("a1.jpg", 2000, "cam-a"), ("b1.jpg", 2100, "cam-b"),
                 ("solo.jpg", 9000, "cam-a")]
        out = slices.group_slices(items, 500, 2, 2)
        self.assertEqual(len(out), 3)
        self.assertTrue(out[0]["ok"])
        self.assertEqual(out[0]["views"], ["cam-a", "cam-b"])
        self.assertTrue(out[1]["ok"])
        self.assertFalse(out[2]["ok"])  # lone frame below minimums

    def test_single_view_slice_rejected(self):
        items = [("a%d.jpg" % i, i * 100, "cam-a") for i in range(4)]
        out = slices.group_slices(items, 500, 2, 2)
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["ok"])


class PhotosManifestTest(unittest.TestCase):
    def test_sidecar_preferred_filename_fallback(self):
        tmp = tempfile.mkdtemp(prefix="3ill-slices-")
        self.addCleanup(shutil.rmtree, tmp, True)
        open(os.path.join(tmp, "shot.jpg"), "w").write("x")
        json.dump({"device": "cam-x", "captured_at": 100.5},
                  open(os.path.join(tmp, "shot.jpg.json"), "w"))
        open(os.path.join(tmp, "phone-b-152211.jpg"), "w").write("x")
        open(os.path.join(tmp, "note.txt"), "w").write("x")
        items = {os.path.basename(p): (t, v)
                 for p, t, v in slices.load_photos_manifest(tmp)}
        self.assertEqual(items["shot.jpg"], (100500.0, "cam-x"))
        self.assertEqual(items["phone-b-152211.jpg"],
                         ((15 * 3600 + 22 * 60 + 11) * 1000.0, "phone-b"))
        self.assertNotIn("note.txt", items)


class DryRunTest(unittest.TestCase):
    def test_dry_run_writes_report(self):
        tmp = tempfile.mkdtemp(prefix="3ill-slices-")
        self.addCleanup(shutil.rmtree, tmp, True)
        for i, t in enumerate([10.0, 10.2, 30.0, 30.1]):
            name = "p%d.jpg" % i
            open(os.path.join(tmp, name), "w").write("x")
            json.dump({"device": "cam-%s" % ("ab"[i % 2]), "captured_at": t},
                      open(os.path.join(tmp, name + ".json"), "w"))
        run_main(["slices.py", "--session", tmp, "--photos",
                  "--window-ms", "1000", "--min-frames", "2",
                  "--dry-run"])
        rep = json.load(open(os.path.join(tmp, "work", "slices.json")))
        self.assertEqual(rep["summary"]["n_slices"], 2)
        self.assertEqual(rep["summary"]["n_ok"], 2)
        self.assertIsNone(rep["slices"][0]["registered"])


if __name__ == "__main__":
    unittest.main()
