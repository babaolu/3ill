"""Guide tests: synthetic rings for the NBV hint + the GET endpoint.

Run:  python3 -m unittest discover tests
"""
import json
import math
import os
import shutil
import sys
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import guide  # noqa: E402
import app as srv  # noqa: E402

PORT = 8130
BASE = "http://127.0.0.1:%d" % PORT


def ring(n, start=0.0, span=360.0):
    cams = []
    for i in range(n):
        a = math.radians(start + span * i / max(n - (span < 360), 1))
        cams.append({"name": "cam-%d" % i,
                     "pos": [math.cos(a), 0.0, math.sin(a)]})
    return cams


class SuggestTest(unittest.TestCase):
    def test_half_ring_says_walk_into_gap(self):
        out = guide.suggest(ring(7, span=180.0))
        self.assertEqual(out["kind"], "walk")
        self.assertEqual(out["verdict"], "sparse")
        self.assertGreater(out["gap_walk_deg"], 50)
        self.assertLess(out["dir"][2], -0.3)  # away from the covered half
        self.assertEqual(len(out["nearest"]), 2)

    def test_full_ring_suggests_side_view(self):
        out = guide.suggest(ring(24))
        self.assertEqual(out["verdict"], "well covered")
        self.assertLessEqual(out["gap_walk_deg"], 15)
        self.assertGreater(out["gap_3d_deg"], 70)  # overhead genuinely open
        self.assertEqual(out["kind"], "side")

    def test_two_opposite_views_find_side_gap(self):
        out = guide.suggest([{"name": "a", "pos": [1, 0, 0]},
                             {"name": "b", "pos": [-1, 0, 0]}])
        self.assertEqual(out["kind"], "side")
        self.assertGreater(out["gap_3d_deg"], 75)

    def test_needs_two_distinct_viewpoints(self):
        self.assertIsNone(guide.suggest([]))
        self.assertIsNone(guide.suggest([{"name": "a", "pos": [0, 0, 0]}]))
        self.assertIsNone(guide.suggest([{"name": "a", "pos": [1, 2, 3]},
                                         {"name": "b", "pos": [1, 2, 3]}]))


def req(method, path, body=None):
    r = urllib.request.Request(BASE + path, data=body, method=method)
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class GuideEndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = srv.ThreadingHTTPServer(("127.0.0.1", PORT), srv.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        _, b = req("POST", "/api/sessions", body=b"")
        self.sid = json.loads(b)["id"]
        self.sdir = os.path.join(srv.DATA, self.sid)
        self.addCleanup(shutil.rmtree, self.sdir, True)

    def test_guide_roundtrip(self):
        with open(os.path.join(self.sdir, "cover.json"), "w") as f:
            json.dump({"cameras": ring(7, span=180.0), "points": []}, f)
        s, b = req("GET", "/api/sessions/%s/guide" % self.sid)
        self.assertEqual(s, 200)
        out = json.loads(b)
        self.assertEqual(out["kind"], "walk")
        self.assertEqual(out["n_cameras"], 7)

    def test_guide_missing_cover_and_single_view(self):
        s, b = req("GET", "/api/sessions/%s/guide" % self.sid)
        self.assertEqual(s, 404)
        with open(os.path.join(self.sdir, "cover.json"), "w") as f:
            json.dump({"cameras": [{"name": "a", "pos": [0, 0, 0]}], "points": []}, f)
        s, _ = req("GET", "/api/sessions/%s/guide" % self.sid)
        self.assertEqual(s, 422)


if __name__ == "__main__":
    unittest.main()
