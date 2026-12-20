"""API tests without a browser: python3 -m unittest webapp.tests.test_api"""
import base64
import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from webapp import libflow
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
        kinds = self.call("/api/visual-types")
        self.assertEqual(len([t for g in kinds["groups"] for t in g["types"]]), 39)
        self.assertEqual(kinds["defaultOff"], [])  # the kit has every kind on by default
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

    def test_cms_read_back(self):
        """A Node CMS project built from the export, read back as decisions."""
        text = (ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8")
        sid = self.call("/api/storyboards", {"kind": "text", "text": text})["id"]
        R = self.call(f"/api/storyboards/{sid}")["result"]
        proj = self.call(f"/api/storyboards/{sid}/export.node-cms.json")
        snips = {n["config"]["params"]["suggestion"]: n for n in proj["graph"]["nodes"] if n["type"] == "snippet"}
        f, v = next((f, v) for f in R["variations"]["A"]["frames"] for v in f["visuals"] if len(v.get("options") or []) > 1 and not v["continues"])
        opt_key = f"A:v:{v['id']}@{f['beat']}"
        o = v["options"][1]
        snips[opt_key]["config"]["params"]["kind"] = o["type"].replace("-", " ") + ("" if o["form"] == "static" else f" ({o['form']})")
        gone = next(k for k in snips if k.startswith("A:v:") and k != opt_key)
        proj["graph"]["nodes"].remove(snips[gone])
        r = self.call(f"/api/storyboards/{sid}/cms-built", {"project": proj})
        status = {x["key"]: x["status"] for x in r["rows"] if x["key"]}
        self.assertEqual(status[gone], "removed")
        self.assertEqual(status[opt_key], "changed")
        self.assertEqual(r["decisions"][gone], {"state": "rejected", "note": "Taken out in Node CMS"})
        self.assertEqual(r["decisions"][opt_key], {"state": "accepted", "note": "option=1"})
        self.assertEqual(r["decisions"][opt_key.replace(":v:", ":o:")]["note"], "1")
        self.assertTrue(all(r["decisions"][k]["state"] == "accepted" for k, s in status.items() if s == "built" and ":s:" not in k))
        self.assertEqual(self.call(f"/api/storyboards/{sid}/cms-built", {"project": proj})["changed"], 0)
        jl = self.call("/api/feedback/export.jsonl")
        self.assertIn('"source": "node-cms"', jl)
        with self.assertRaises(urllib.error.HTTPError):
            self.call(f"/api/storyboards/{sid}/cms-built", {"project": {"format": "other"}})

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


class LibraryTest(ApiTest):
    """Phase 4 without a browser: upload a reference (the fallback for blocked
    sites), review and save it, add a vocabulary value, and learn from
    accept/reject. Works on a temporary copy of schema/ and library/ so the
    repo's files never change."""

    @classmethod
    def setUpClass(cls):
        cls.lib_root = Path(tempfile.mkdtemp())
        for d in ("schema", "library"):
            shutil.copytree(ROOT / d, cls.lib_root / d)
        cls.app = App(tempfile.mkdtemp(), lib_root=cls.lib_root)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        libflow.configure(ROOT)

    def test_writer_flow(self):  # covered by ApiTest
        pass

    def test_style_and_queue(self):  # covered by ApiTest
        pass

    def test_cms_read_back(self):  # covered by ApiTest
        pass

    def test_upload_review_save(self):
        n0 = len(self.call("/api/library")["records"])
        text = (FIX / "ref-article" / "index.html").read_text()
        import re
        paras = "\n\n".join(re.sub(r"<[^>]+>", "", p) for p in re.findall(r"<p>(.*?)</p>", text))
        img = base64.b64encode((FIX / "house-chart-1.png").read_bytes()).decode()
        cid = self.call("/api/library/upload", {"url": "https://example.org/news/flood-wall", "title": "The river that rose twice", "text": paras,
                                                "images": [{"name": "chart.png", "data": img, "caption": "Chart of peak river levels, 1990 to 2024"}]})["id"]
        d = self.call(f"/api/library/drafts/{cid}")
        rec = d["draft"]
        self.assertEqual(rec["status"], "draft")
        self.assertGreaterEqual(len(rec["beats"]), 3)
        self.assertEqual(len(rec["visuals"]), 1)
        self.assertEqual(rec["visuals"][0]["role"], "prove")
        rec["status"] = "reviewed"
        res = self.call(f"/api/library/drafts/{cid}/save", {"record": rec})
        self.assertFalse(res["saved"])
        self.assertTrue(any("placeholder" in p for p in res["problems"]))
        rec["reader_question"] = "Will the new wall keep the town dry?"
        rec["lesson"] = "Lead with the person, then prove the trend."
        res = self.call(f"/api/library/drafts/{cid}/save", {"record": rec})
        self.assertTrue(res["saved"], res)
        saved = json.loads((self.lib_root / "library" / "records" / f"{res['record']}.json").read_text())
        self.assertEqual(saved["status"], "reviewed")
        self.assertEqual(len(self.call("/api/library")["records"]), n0 + 1)
        # A second draft may not overwrite it by accident.
        cid2 = self.call("/api/library/upload", {"url": "https://example.org/x", "title": "Other", "text": paras})["id"]
        rec2 = self.call(f"/api/library/drafts/{cid2}")["draft"]
        rec2["id"] = res["record"]
        self.assertFalse(self.call(f"/api/library/drafts/{cid2}/save", {"record": rec2})["saved"])

    def test_vocab_and_feedback(self):
        before = (ROOT / "schema" / "reference-record.schema.json").read_text()
        e = self.call("/api/library/vocab", {"list": "visual_type", "value": "cross-section", "note": "test"})["entry"]
        self.assertTrue(e["recheck"])
        lib = self.call("/api/library")
        self.assertTrue(any(x["value"] == "cross-section" for x in lib["vocab_log"]))
        self.assertIn("cross-section", json.loads((self.lib_root / "schema" / "reference-record.schema.json").read_text())["$defs"]["visual_type"]["enum"])
        self.assertEqual(before, (ROOT / "schema" / "reference-record.schema.json").read_text(), "repo schema must not change")
        # Accept/reject feeds the feedback report and the JSONL export.
        sid = self.call("/api/storyboards", {"kind": "text", "text": (ROOT / "examples" / "sample-article.txt").read_text()})["id"]
        p = self.call(f"/api/storyboards/{sid}")
        f = p["result"]["variations"]["A"]["frames"][0]
        key = f"A:v:{f['visuals'][0]['id']}@{f['beat']}"
        self.call(f"/api/storyboards/{sid}/decisions", {"key": key, "state": "rejected", "note": "Too much work for the reader"})
        fb = self.call("/api/feedback")
        self.assertEqual(fb["by_kind"]["visual"]["rejected"], 1)
        self.assertTrue(fb["learned"])
        self.assertTrue(fb["reject_reasons"])
        jl = self.call("/api/feedback/export.jsonl")
        self.assertIn("rejected", jl)

    def test_shared_feedback(self):
        """Feedback exported from the Pages site and imported into
        library/feedback/ nudges the engine for everyone."""
        import subprocess
        import sys

        ctx = {"kind": "visual", "role": "prove", "type": "dot-map", "evidence": "number", "function": "proof", "archetype": "x"}
        f = Path(tempfile.mkdtemp()) / "storyboard-feedback.jsonl"
        f.write_text("".join(json.dumps({"created": 1.0 + i, "storyboard": f"sbx{i}", "key": f"A:v:v1@{i}", "state": "accepted", "note": "", "context": ctx}) + "\n" for i in range(3)))
        script = ROOT / "scripts" / "import_feedback.py"
        env_root = self.lib_root
        # Run the importer against the temp library copy.
        code = script.read_text().replace('ROOT = Path(__file__).resolve().parent.parent', f'ROOT = Path({str(env_root)!r})')
        tmp_script = env_root / "import_feedback.py"
        tmp_script.write_text(code)
        out = subprocess.run([sys.executable, str(tmp_script), str(f)], capture_output=True, text=True, check=True).stdout
        self.assertIn("added 3", out)
        out = subprocess.run([sys.executable, str(tmp_script), str(f)], capture_output=True, text=True, check=True).stdout
        self.assertIn("added 0, already there 3", out)
        self.assertEqual(self.app.feedback_counts()["type"][("prove", "number")]["dot-map"], 3)
        self.assertEqual(self.call("/api/feedback")["shared"], 3)


if __name__ == "__main__":
    unittest.main()
