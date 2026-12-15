"""API tests without a browser: python3 -m unittest webapp.tests.test_api"""
import base64
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from webapp.server import App, make_handler

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures"


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(tempfile.mkdtemp())
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode()

    def test_writer_flow(self):
        docx = base64.b64encode((FIX / "sample-article.docx").read_bytes()).decode()
        parsed = self.call("/api/parse", {"kind": "file", "name": "a.docx", "data": docx})
        self.assertEqual(parsed["title"], "The last ferry to Pulau Kecil")
        self.assertEqual(len(parsed["paragraphs"]), 12)
        sid = self.call("/api/storyboards", {"kind": "text", "text": parsed["text"], "locks": [1, 2], "platform": "mobile", "assets": [{"kind": "asset", "description": "portrait of Aminah Rahman"}]})["id"]
        p = self.call(f"/api/storyboards/{sid}")
        self.assertEqual(set(p["result"]["variations"]), {"A", "B", "C"})
        self.assertTrue(p["sketches"] and all(s.startswith("<svg") for s in p["sketches"].values()))
        for v in p["result"]["variations"].values():
            self.assertEqual(v["check"]["problems"], [])
        f = p["result"]["variations"]["A"]["frames"][0]
        self.assertIn("layout_note", f["visuals"][0])
        key = f"A:v:{f['visuals'][0]['id']}@{f['beat']}"
        d = self.call(f"/api/storyboards/{sid}/decisions", {"key": key, "state": "rejected"})
        self.assertEqual(d["decisions"][key]["state"], "rejected")
        tok = self.call(f"/api/storyboards/{sid}/share", {})["token"]
        shared = self.call(f"/api/share/{tok}")
        self.assertTrue(shared["shared"])
        self.assertEqual(shared["decisions"][key]["state"], "rejected")
        exp = self.call(f"/api/storyboards/{sid}/export.json")
        self.assertIn("decisions", exp)
        html = self.call(f"/api/storyboards/{sid}/export.html")
        self.assertIn("<svg", html)

    def test_style_and_queue(self):
        for name in ("house-chart-1.svg", "house-chart-2.svg", "house-chart-3.svg"):
            self.call("/api/style/uploads", {"kind": "artifact", "name": name, "data": base64.b64encode((FIX / name).read_bytes()).decode()})
        board = {e["token"]: e for e in self.call("/api/style")["board"]}
        self.assertEqual(board["color.highlight"]["suggested"], "#C8102E")
        self.assertEqual(board["color.highlight"]["state"], "proposed")
        self.call("/api/style/decide", {"token": "color.highlight", "action": "confirm", "value": "#C8102E"})
        toks = self.call("/api/tokens/export")
        self.assertEqual(toks["tokens"]["color"]["highlight"]["status"], "decided")
        self.call("/api/style/uploads", {"kind": "artifact", "name": "drift-chart.svg", "data": base64.b64encode((FIX / "drift-chart.svg").read_bytes()).decode()})
        q = self.call("/api/queue")["entries"]
        self.assertTrue(any(e["kind"] == "drift" and e["token"] == "color.highlight" for e in q))


if __name__ == "__main__":
    unittest.main()
