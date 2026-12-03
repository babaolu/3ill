"""Nested /data/ paths: work/*.json artifacts serve, traversal rejected.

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

PORT = 8131
BASE = "http://127.0.0.1:%d" % PORT


def get(path):
    try:
        with urllib.request.urlopen(BASE + path) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class DataPathsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = srv.ThreadingHTTPServer(("127.0.0.1", PORT), srv.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_nested_artifact_serves(self):
        r = urllib.request.Request(BASE + "/api/sessions", data=b"",
                                   method="POST")
        with urllib.request.urlopen(r) as resp:
            sid = json.load(resp)["id"]
        self.addCleanup(shutil.rmtree, os.path.join(srv.DATA, sid), True)
        wdir = os.path.join(srv.DATA, sid, "work", "loc")
        os.makedirs(wdir)
        with open(os.path.join(wdir, "s0001.json"), "w") as f:
            json.dump({"slice": "s0001"}, f)
        s, b = get("/api/sessions/%s/guide" % sid)  # no cover.json here
        self.assertEqual(s, 404)
        s, b = get("/data/%s/work/loc/s0001.json" % sid)
        self.assertEqual(s, 200)
        self.assertEqual(json.loads(b)["slice"], "s0001")
        s, _ = get("/data/%s/work/loc/missing.json" % sid)
        self.assertEqual(s, 404)
        s, _ = get("/data/%s/../app.py" % sid)
        self.assertIn(s, (400, 404))  # rejected either way; never served


if __name__ == "__main__":
    unittest.main()
