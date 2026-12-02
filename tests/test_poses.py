"""Poses endpoint test: POST/GET pings, ?since= filter, session_info shape.

Spins the real aggregator on localhost (stdlib only).

Run:  python3 -m unittest discover tests
"""
import json
import os
import shutil
import sys
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import app as srv  # noqa: E402

PORT = 8129
BASE = "http://127.0.0.1:%d" % PORT


def req(method, path, body=None, ctype=None):
    r = urllib.request.Request(BASE + path, data=body, method=method)
    if ctype:
        r.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class PosesTest(unittest.TestCase):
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
        self.addCleanup(shutil.rmtree,
                        os.path.join(srv.DATA, self.sid), True)

    def post_pose(self, obj):
        return req("POST", "/api/sessions/%s/poses" % self.sid,
                   body=json.dumps(obj).encode(),
                   ctype="application/json")

    def test_post_then_get_roundtrip(self):
        s, b = self.post_pose({"device": "cam-a", "heading": 140.5})
        self.assertEqual(s, 201)
        rec = json.loads(b)
        self.assertEqual(rec["device"], "cam-a")
        self.assertEqual(rec["heading"], 140.5)
        self.assertIn("t", rec)
        s, b = req("GET", "/api/sessions/%s/poses" % self.sid)
        self.assertEqual(s, 200)
        poses = json.loads(b)["poses"]
        self.assertEqual(len(poses), 1)
        self.assertEqual(poses[0]["device"], "cam-a")

    def test_since_filter_and_count(self):
        self.post_pose({"device": "cam-a"})
        s, b = req("GET", "/api/sessions/%s/poses" % self.sid)
        t0 = json.loads(b)["poses"][0]["t"]
        self.post_pose({"device": "cam-b", "x": 1.0, "y": 2.0, "z": 3.0})
        s, b = req("GET", "/api/sessions/%s/poses?since=%s" % (self.sid, t0))
        poses = json.loads(b)["poses"]
        self.assertEqual([p["device"] for p in poses], ["cam-b"])
        self.assertEqual(poses[0]["x"], 1.0)
        # Unknown numeric-ish keys are dropped, junk types ignored.
        self.post_pose({"device": "cam-a", "heading": "north", "foo": [1]})
        s, b = req("GET", "/api/sessions/%s/poses" % self.sid)
        last = json.loads(b)["poses"][-1]
        self.assertNotIn("heading", last)
        self.assertNotIn("foo", last)
        # poses.jsonl stays out of photos[]; count is reported instead.
        s, b = req("GET", "/api/sessions/%s" % self.sid)
        info = json.loads(b)
        self.assertEqual(info["poses_count"], 3)
        self.assertEqual(info["photos"], [])

    def test_rejects_bad_bodies(self):
        s, _ = req("POST", "/api/sessions/%s/poses" % self.sid,
                   body=b"not json", ctype="application/json")
        self.assertEqual(s, 400)
        s, _ = req("POST", "/api/sessions/%s/poses" % self.sid,
                   body=b"[1,2]", ctype="application/json")
        self.assertEqual(s, 400)
        s, _ = req("POST", "/api/sessions/%s/poses" % self.sid,
                   body=b"x" * (65 * 1024), ctype="application/json")
        self.assertEqual(s, 413)
        s, _ = req("POST", "/api/sessions/nonexistent/poses",
                   body=b"{}", ctype="application/json")
        self.assertEqual(s, 404)


if __name__ == "__main__":
    unittest.main()
