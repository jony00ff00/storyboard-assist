"""HTTP server and JSON API for the web app. Standard library only.

  python3 -m webapp [--port 8765] [--host 127.0.0.1] [--data data] [--media /mnt/project-files]

--media is the folder that reference screenshots and clips live in (the
project files). When it is set, frame cards show them.
"""
import argparse
import base64
import json
import mimetypes
import re
import shutil
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from single_visual.develop import KINDS  # noqa: E402
from storyboard import hints as model_hints  # noqa: E402
from storyboard import cms_export, cms_feedback, kit  # noqa: E402
from storyboard.html import render_html, role_colours  # noqa: E402
from storyboard.ingest import ingest  # noqa: E402
from storyboard.library import Library  # noqa: E402
from storyboard.pipeline import run, tokens_needed  # noqa: E402
from storyboard.sketch import render as render_sketch  # noqa: E402

from . import libflow, style  # noqa: E402
from .develop import Developing  # noqa: E402
from .sources import read_source  # noqa: E402
from .store import Store  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = 40 * 1024 * 1024

# Which visual types each token changes, for "the sketches it would change".
TOKEN_USE = {
    "color.highlight": "every chart, map and annotated sketch",
    "color.categorical": "bar, line, strip and radial charts",
    "color.text": "labels in every sketch",
    "color.text-muted": "axis labels, captions and placeholders",
    "color.gridline": "chart gridlines",
    "color.background": "every sketch",
    "map.land": "map sketches",
    "map.water": "map sketches",
    "map.place-marker": "map sketches",
    "type.family-chart": "labels in every sketch",
}


class App:
    def __init__(self, data_dir, media_dir=None, lib_root=None, capture_pause=None):
        self.store = Store(data_dir)
        self.media = Path(media_dir) if media_dir else None
        if lib_root:
            libflow.configure(lib_root)
        self.capture_pause = capture_pause
        self.media_url = "/media/"  # the in-browser build serves media from a relative path
        self.lib_lock = threading.Lock()
        self._sample = None
        self.developing = Developing(self)
        self.refresh_lib()

    # ------------------------------------------------------------ feedback learning
    def visual_context(self, res, key, note=""):
        """What a decision key points at, for the feedback log. An accept's
        note can name the option the writer chose ("option=1")."""
        m = re.fullmatch(r"([ABC]):v:(\w+)@(\d+)", key)
        om = re.fullmatch(r"option=(\d+)", note or "")
        base = {"archetype": res["archetype"]["main"]}
        if m:
            var, vid, beat = m.group(1), m.group(2), int(m.group(3))
            for f in res["variations"][var]["frames"]:
                if f["beat"] != beat:
                    continue
                for v in f["visuals"]:
                    if v["id"] == vid:
                        opts = v.get("options") or []
                        k = int(om.group(1)) if om else 0
                        if 0 < k < len(opts):
                            v = dict(v, type=opts[k]["type"], form=opts[k]["form"], references=opts[k].get("references", []))
                        return base | {"kind": "visual", "variation": var, "option": k, "role": v["role"], "type": v["type"], "form": v["form"], "central": v.get("central", False), "function": f["function"], "evidence": f["evidence"][0] if f["evidence"] else None, "frame": f["frame"], "references": [r["record"] for r in v.get("references", [])]}
        m = re.fullmatch(r"([ABC]):t:(\d+)", key)
        if m:
            f = next((f for f in res["variations"][m.group(1)]["frames"] if f["beat"] == int(m.group(2))), None)
            return base | {"kind": "text", "variation": m.group(1), "function": f and f["function"], "guidance": f and f["text_guidance"]}
        m = re.fullmatch(r"([ABC]):([mbc]):(\d+)", key)
        if m:
            return base | {"kind": {"m": "move", "b": "bridge", "c": "caption"}[m.group(2)], "variation": m.group(1)}
        if key == "choice":
            return base | {"kind": "choice"}
        return base | {"kind": "other"}

    def shared_feedback(self):
        """Writers' decisions exported from other copies of the app (the
        Pages site) and committed to library/feedback/*.jsonl: the latest
        state per storyboard and key."""
        latest = {}
        folder = libflow.PATHS["records"].parent / "feedback"
        for f in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                    latest[(e["storyboard"], e["key"])] = e
                except (ValueError, KeyError):
                    continue
        return latest

    def feedback_counts(self):
        """Net accepts per (role, evidence) -> type and (function, evidence) ->
        role, from every storyboard's current decisions, here and shared."""
        from collections import Counter

        fb = {"type": {}, "role": {}}
        cache = {}
        local = set()
        for d in self.store.all_decisions():
            local.add((d["storyboard"], d["key"]))
        for (sid, key), e in self.shared_feedback().items():
            c = e.get("context") or {}
            if (sid, key) in local or c.get("kind") != "visual" or not c.get("evidence") or e.get("state") not in ("accepted", "rejected"):
                continue
            sign = 1 if e["state"] == "accepted" else -1
            fb["type"].setdefault((c["role"], c["evidence"]), Counter())[c["type"]] += sign
            fb["role"].setdefault((c["function"], c["evidence"]), Counter())[c["role"]] += sign
        for d in self.store.all_decisions():
            if not re.fullmatch(r"[ABC]:v:\w+@\d+", d["key"]) or d["state"] not in ("accepted", "rejected"):
                continue
            if d["storyboard"] not in cache:
                sb = self.store.storyboard(d["storyboard"])
                cache[d["storyboard"]] = sb["result"] if sb else None
            res = cache[d["storyboard"]]
            if not res:
                continue
            c = self.visual_context(res, d["key"], d.get("note"))
            if c.get("kind") != "visual" or not c.get("evidence"):
                continue
            sign = 1 if d["state"] == "accepted" else -1
            fb["type"].setdefault((c["role"], c["evidence"]), Counter())[c["type"]] += sign
            fb["role"].setdefault((c["function"], c["evidence"]), Counter())[c["role"]] += sign
        return fb

    def refresh_lib(self):
        with self.lib_lock:
            self.lib = Library(feedback=self.feedback_counts())
            self._sample = None

    def decide(self, sid, body):
        sb = self.store.storyboard(sid)
        if not sb:
            raise KeyError("storyboard not found")
        self.store.decide(sid, body["key"], body["state"], body.get("note", ""))
        self.store.log_event(sid, body["key"], body["state"], body.get("note", ""), self.visual_context(sb["result"], body["key"], body.get("note", "")))
        if body["key"] != "choice":
            self.refresh_lib()
        return {"decisions": self.store.decisions(sid)}

    def read_cms(self, sid, body):
        """A Node CMS project built from this storyboard's export, read back:
        what was built becomes accepted, what was taken out rejected, a visual
        built as another option chooses that option. Decisions that already
        say the same are left alone; each change is logged like a writer's."""
        sb = self.store.storyboard(sid)
        if not sb:
            raise KeyError("storyboard not found")
        proj = body.get("project")
        if not isinstance(proj, dict) or proj.get("format") != "node-cms-project":
            raise ValueError("not a Node CMS project file")
        rows, found = cms_feedback.read_back(sb["result"], proj, self.store.tokens())
        if not any(r["status"] != "added" for r in rows):
            raise ValueError("this project has none of this storyboard's suggestions: was it exported from another storyboard?")
        cur = self.store.decisions(sid)
        for r in rows:
            # Rejected here before the export, so never in the CMS: not news.
            if r["status"] == "removed" and (cur.get(r["key"]) or {}).get("state") == "rejected":
                r["status"] = "rejected before"
        changed = 0
        for key, d in found.items():
            if (cur.get(key) or {}).get("state") == d["state"] and ((cur.get(key) or {}).get("note") or "") == d["note"]:
                continue
            if d["state"] == "accepted" and not d["note"] and (cur.get(key) or {}).get("state") == "accepted":
                continue  # already accepted (with a note of the writer's own)
            self.store.decide(sid, key, d["state"], d["note"])
            if ":o:" not in key:
                self.store.log_event(sid, key, d["state"], d["note"], self.visual_context(sb["result"], key, d["note"]) | {"source": "node-cms"})
            changed += 1
        if changed:
            self.refresh_lib()
        return {"rows": rows, "changed": changed, "decisions": self.store.decisions(sid)}

    def feedback_jsonl(self):
        keep = ("created", "storyboard", "key", "state", "note", "context")
        return "".join(json.dumps({k: e[k] for k in keep}, ensure_ascii=False) + "\n" for e in self.store.events())

    def feedback_report(self):
        from collections import Counter, defaultdict

        cur = self.store.all_decisions()
        cache, rows = {}, []
        for d in cur:
            if d["storyboard"] not in cache:
                sb = self.store.storyboard(d["storyboard"])
                cache[d["storyboard"]] = sb["result"] if sb else None
            if cache[d["storyboard"]]:
                rows.append((d, self.visual_context(cache[d["storyboard"]], d["key"])))
        by_type = defaultdict(Counter)
        by_kind = defaultdict(Counter)
        by_var = Counter()
        reasons = Counter()
        for d, c in rows:
            if c["kind"] == "choice":
                by_var[d["note"]] += 1
                continue
            by_kind[c["kind"]][d["state"]] += 1
            if c["kind"] == "visual":
                by_type[f"{c['role']} · {c['type'].replace('-', ' ')}"][d["state"]] += 1
                if d["state"] == "rejected" and d["note"]:
                    reasons[d["note"]] += 1
        table = sorted(({"suggestion": k, "accepted": v["accepted"], "rejected": v["rejected"]} for k, v in by_type.items()), key=lambda r: -(r["accepted"] + r["rejected"]))
        fb = self.feedback_counts()
        learned = []
        for (role, ev), cnt in fb["type"].items():
            for t, net in cnt.items():
                if net:
                    learned.append({"when": f"{role} visual for {ev.replace('-', ' ')}", "type": t, "net": net})
        learned.sort(key=lambda r: -abs(r["net"]))
        return {
            "storyboards": len(self.store.storyboards()),
            "decisions": len(cur),
            "events": len(self.store.events()),
            "by_kind": {k: dict(v) for k, v in by_kind.items()},
            "by_suggestion": table,
            "chosen_variation": dict(by_var),
            "reject_reasons": dict(reasons.most_common()),
            "learned": learned[:30],
            "shared": len(self.shared_feedback()),
        }

    def history_for(self, role, vtype, sid):
        """How writers decided on this kind of suggestion in other storyboards."""
        out = {"accepted": 0, "rejected": 0}
        for d, c in getattr(self, "_hist_rows", []):
            if d["storyboard"] != sid and c.get("role") == role and c.get("type") == vtype:
                out[d["state"]] = out.get(d["state"], 0) + 1
        return out

    # ------------------------------------------------------------ storyboards
    def make(self, body):
        kind = body.get("kind", "text")
        title, text = read_source(kind, body)
        title = body.get("title") or title or None
        if not text.strip():
            raise ValueError("No article text found.")
        res = run(
            text,
            title=title,
            standfirst=body.get("standfirst") or None,
            locked=[int(x) for x in body.get("locks", [])],
            assets=body.get("assets", []),
            platform=body.get("platform") or None,
            lib=self.lib,
            hints=body.get("hints") or None,
            allowed_types=body.get("allowed_types"),
        )
        sid = self.store.add_storyboard(res["article"]["title"] or "Untitled", kind, {k: v for k, v in body.items() if k != "data"}, res)
        return {"id": sid}

    def model_request(self, body):
        """What the browser sends to Claude for the optional model pass (stage 6).
        The key never reaches this app: the browser calls the API itself."""
        spec = model_hints.prompt_spec()
        paras = [(int(p["n"]), str(p["text"])) for p in body.get("paragraphs", []) if not p.get("heading")]
        spec["user"] = model_hints.user_message(body.get("title"), paras)
        return spec

    def wording_request(self, sid):
        p = self.store.storyboard(sid)
        if not p:
            raise KeyError(sid)
        return {"spec": model_hints.wording_spec(p["result"])}

    def save_wording(self, sid, body):
        p = self.store.storyboard(sid)
        if not p:
            raise KeyError(sid)
        res = p["result"]
        n = model_hints.apply_wording(res, body.get("wording"))
        if n:
            self.store.update_result(sid, res)
        return {"changed": n}

    def parse(self, body):
        """Step one of the upload: show the numbered paragraphs so the writer
        can lock any before the storyboards are made."""
        title, text = read_source(body.get("kind", "text"), body)
        t, paras = ingest(text, title=body.get("title") or title or None)
        return {"title": t, "text": text, "paragraphs": [{"n": p.i, "heading": p.heading, "text": p.text, "words": p.words} for p in paras]}

    def payload(self, sid, shared=False):
        sb = self.store.storyboard(sid)
        if not sb:
            return None
        res = sb["result"]
        tokens = self.store.tokens()
        beats = {b["n"]: b for b in res["beats"]}
        sketches = {}
        hist = {}
        for d in self.store.all_decisions():
            if d["storyboard"] == sid or d["state"] not in ("accepted", "rejected") or ":v:" not in d["key"]:
                continue
            other = self.store.storyboard(d["storyboard"])
            if other:
                c = self.visual_context(other["result"], d["key"], d.get("note"))
                if c.get("kind") == "visual":
                    h = hist.setdefault((c["role"], c["type"]), {"accepted": 0, "rejected": 0})
                    h[d["state"]] += 1
        for var in res["variations"].values():
            for f in var["frames"]:
                for v in f["visuals"]:
                    key = f"{v['id']}@{f['beat']}"
                    if key not in sketches:
                        sketches[key] = render_sketch(v, v.get("sketch_beat") or beats[f["beat"]], tokens, res["article"]["title"])
                    for i, o in enumerate(v.get("options") or []):
                        if i and f"{key}#{i}" not in sketches:
                            sketches[f"{key}#{i}"] = render_sketch(dict(v, type=o["type"], form=o["form"], shows=o.get("shows", v["shows"])), v.get("sketch_beat") or beats[f["beat"]], tokens, res["article"]["title"])
                        for r in o.get("references", []):
                            r["media"] = self._ref_media(r)
                    for r in v.get("references", []):
                        r["media"] = self._ref_media(r)
                    v["history"] = hist.get((v["role"], v["type"]))
        vtypes = sorted({v["type"] for var in res["variations"].values() for f in var["frames"] for v in f["visuals"]})
        res["tokens_needed"] = tokens_needed(tokens, vtypes)
        return {
            "id": sid,
            "created": sb["created"],
            "input": {k: v for k, v in sb["input"].items() if k in ("kind", "url", "name", "platform", "locks", "assets", "title", "standfirst")},
            "result": res,
            "decisions": self.store.decisions(sid),
            "sketches": sketches,
            "developed": self.developing.shown(sid, res, self.store.decisions(sid)),
            "developable": KINDS,
            "role_colours": role_colours(tokens),
            "shared": shared,
        }

    def _ref_media(self, ref):
        rec = self.lib.by_id.get(ref["record"])
        if not rec:
            return None
        v = next((x for x in rec["visuals"] if x["id"] == ref["visual"]), None)
        if not v:
            return None
        for key in ("clip", "screenshot"):  # media the app captured itself
            p = v.get(key) or ""
            if p.startswith("app-data/") and (self.store.dir / p[len("app-data/"):]).is_file():
                return {"kind": key, "url": "/app-data/" + p[len("app-data/"):], "note": v.get("media_note")}
        if not self.media:
            return None
        cands = []
        for key in ("clip", "screenshot"):
            if v.get(key):
                cands.append((key, re.sub(r"^(?:/mnt/)?project-files/", "", v[key])))
        # Records captured before media links were added: look in the
        # conventional folder, reference-media/<record>/<visual>.mp4|.jpg|.png.
        for ext, key in ((".mp4", "clip"), (".jpg", "screenshot"), (".png", "screenshot")):
            cands.append((key, f"reference-media/{rec['id']}/{v['id']}{ext}"))
        for key, rel in cands:
            if (self.media / rel).is_file():
                return {"kind": key, "url": self.media_url + rel, "note": v.get("media_note")}
        return None

    # ------------------------------------------------------------ style
    def decided_at(self):
        out = {}
        for r in reversed(self.store.token_log(1000)):
            if r["status"] == "decided":
                out[r["token"]] = r["created"]
        return out

    def rejected(self):
        return {k[len("reject:"):] for k, v in self.store.queue_state().items() if k.startswith("reject:")}

    def board(self):
        tokens = self.store.tokens()
        ups = self.store.uploads()
        return {
            "board": style.combine(ups, tokens, self.rejected()),
            "uploads": [self._upload_view(u) for u in ups],
            "tokens": [{"token": p, **t} for p, t in style.walk_tokens(tokens)],
            "log": self.store.token_log(50),
        }

    def _upload_view(self, u):
        return {k: u[k] for k in ("id", "created", "kind", "name", "mime", "tags", "outlier")} | {
            "url": f"/uploads/{u['file']}" if u["file"] else None,
            "colors": u["extract"].get("colors", [])[:8],
            "fonts": u["extract"].get("fonts", [])[:3],
            "exact": u["extract"].get("exact"),
            "method": u["extract"].get("method"),
            "jobs": u["extract"].get("jobs", {}),
        }

    def add_upload(self, body):
        name = body.get("name", "upload")
        data = base64.b64decode(body["data"]) if body.get("data") else b""
        kind = body.get("kind", "artifact")
        tags = body.get("tags") or {}
        if body.get("url") and not data:  # a published story's URL
            _, text = read_source("url", {"url": body["url"]})
            data, name = text.encode(), body["url"]
        ex = style.extract(name, body.get("mime", ""), data, body.get("client"), tags)
        ex["jobs"] = style.assign_jobs(ex, tags, kind_is_guide=(kind == "guide"))
        fname = None
        if data:
            ext = Path(name).suffix.lower()[:6] if "." in name else ".txt"
            fname = self.store.new_id("f") + re.sub(r"[^.a-z0-9]", "", ext)
            (self.store.dir / "uploads" / fname).write_bytes(data)
        uid = self.store.add_upload(kind, name, body.get("mime", ""), fname, tags, ex)
        return {"id": uid, "extract": ex}

    def decide_token(self, body):
        tokens = self.store.tokens()
        path, action = body["token"], body["action"]
        if action == "reject":
            self.store.set_queue_state(f"reject:{path}={body.get('value')}", "rejected")
            self.store.log_token(path, None, body.get("value"), "rejected", "token board")
            return {"ok": True}
        value = body.get("value")
        if isinstance(value, str) and value.startswith("[") and value.endswith("]"):
            value = json.loads(value)
        evidence = body.get("evidence")
        old = style.set_token(tokens, path, value, "decided", evidence=evidence, ttype=body.get("type"), description=body.get("description"))
        tokens.setdefault("changelog", []).append({"date": _today(), "token": path, "change": f"decided: {json.dumps(value)}", "by": body.get("by", "token board")})
        self.store.save_tokens(tokens)
        self.store.log_token(path, old, value, "decided", body.get("source", "token board"))
        return {"ok": True}

    def preview(self, use_board=True):
        """Redraw a sample storyboard with the current tokens, plus every
        board suggestion as if confirmed."""
        tokens = json.loads(json.dumps(self.store.tokens()))
        if use_board:
            for e in style.combine(self.store.uploads(), tokens, self.rejected()):
                if e["state"] == "proposed":
                    style.set_token(tokens, e["token"], e["suggested"], "decided")
        res = self.sample()
        beats = {b["n"]: b for b in res["beats"]}
        out, seen = [], set()
        for var in ("A", "C"):
            for f in res["variations"][var]["frames"]:
                for v in f["visuals"]:
                    if v["type"] in seen or len(out) >= 8:
                        continue
                    seen.add(v["type"])
                    out.append({"type": v["type"], "role": v["role"], "svg": render_sketch(v, v.get("sketch_beat") or beats[f["beat"]], tokens, res["article"]["title"])})
        return {"sketches": out, "role_colours": role_colours(tokens)}

    def sample(self):
        if self._sample is None:
            text = (ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8")
            self._sample = run(text, lib=self.lib)
        return self._sample

    # ------------------------------------------------------------ library growth
    def library(self):
        from collections import Counter

        recs = self.lib.records
        main = Counter(r["archetype"]["main"] for r in recs)
        import storyboard.library as sblib

        coverage = [{"archetype": a, "main": main.get(a, 0), "short": main.get(a, 0) < 3} for a in sblib.ARCHETYPES]
        rechecks = self.store.rechecks()
        return {
            "records": [
                {"id": r["id"], "title": r["source"]["title"], "publisher": r["source"]["publisher"], "url": r["source"]["url"], "status": r["status"], "archetype": r["archetype"]["main"],
                 "beats": len(r["beats"]), "visuals": len(r["visuals"]), "house_example": r.get("house_example", False), "variation_model": r["variation_model"]}
                for r in recs
            ],
            "coverage": coverage,
            "drafts": [c for c in self.store.captures() if c["status"] != "saved"],
            "saved": [c for c in self.store.captures() if c["status"] == "saved"],
            "capture_available": self.capture_ok(),
            "vocab": libflow.vocab(),
            "vocab_log": libflow.vocab_log(),
            "rechecks": rechecks,
        }

    def capture_ok(self):
        if getattr(self, "_capavail", None) is None:
            self._capavail = libflow.capture_available()
        return self._capavail

    def start_capture(self, body):
        url = body.get("url", "").strip()
        if not re.match(r"^https?://", url):
            raise ValueError("Give a full http or https link.")
        cdir = self.store.dir / "captures" / self.store.new_id("c")
        cid = self.store.add_capture(url, "headless-chrome", cdir)
        house = bool(body.get("house_example"))

        def work():
            try:
                info = libflow.run_capture(url, cdir, self.capture_pause)
                if info.get("error") and not (cdir / "text.txt").exists():
                    raise RuntimeError(info["error"])
                if info.get("error") and info.get("status", 200) >= 400:
                    raise RuntimeError(info["error"])
                rel = f"app-data/captures/{cdir.name}/"
                rec = libflow.draft_record(cdir, url, self.lib, rel_prefix=rel)
                if house:
                    rec["house_example"] = True
                self.store.update_capture(cid, status="draft", draft=rec)
            except Exception as e:  # noqa: BLE001
                self.store.update_capture(cid, status="failed", error=str(e)[:500])

        threading.Thread(target=work, daemon=True).start()
        return {"id": cid}

    def upload_reference(self, body):
        """Fallback for sites that block capture: pasted text, a PDF and/or screenshots."""
        url = body.get("url", "").strip()
        cdir = self.store.dir / "captures" / self.store.new_id("c")
        (cdir / "crops").mkdir(parents=True, exist_ok=True)
        text = body.get("text", "")
        if body.get("pdf"):
            try:
                import io

                import pypdf

                reader = pypdf.PdfReader(io.BytesIO(base64.b64decode(body["pdf"])))
                text = text or "\n\n".join((p.extract_text() or "") for p in reader.pages)
            except ImportError:
                if not text:
                    raise ValueError("Reading PDFs needs the pypdf package; paste the text instead.")
        if not text.strip():
            raise ValueError("Paste the article text (or upload a PDF) so the beats can be drafted.")
        (cdir / "text.txt").write_text(text, encoding="utf-8")
        visuals = []
        for k, img in enumerate(body.get("images", []), 1):
            ext = Path(img.get("name", "x.jpg")).suffix.lower() or ".jpg"
            fn = f"crops/v{k}{re.sub(r'[^.a-z0-9]', '', ext)}"
            (cdir / fn).write_bytes(base64.b64decode(img["data"]))
            visuals.append({"n": k, "tag": "img", "caption": img.get("caption", ""), "alt": img.get("name", ""), "position_pct": round(100 * (k - 0.5) / max(len(body["images"]), 1), 1), "crop": fn, "after": img.get("after", "")})
        (cdir / "visuals.json").write_text(json.dumps(visuals))
        cid = self.store.add_capture(url, "upload", cdir)
        rec = libflow.draft_record(cdir, url, self.lib, title=body.get("title"), text=text, method="upload", visuals=visuals, rel_prefix=f"app-data/captures/{cdir.name}/")
        if body.get("house_example"):
            rec["house_example"] = True
        self.store.update_capture(cid, status="draft", draft=rec)
        return {"id": cid}

    def open_record(self, rid):
        rec = self.lib.by_id.get(rid)
        if not rec:
            raise KeyError("record not found")
        cid = self.store.add_capture(rec["source"]["url"], "edit", "")
        self.store.update_capture(cid, status="draft", draft=rec, record_id=rid)
        return {"id": cid}

    def draft_view(self, cid):
        c = self.store.capture(cid)
        if not c:
            return None
        out = dict(c)
        if c["draft"]:
            out["problems"] = libflow.check(c["draft"])
            for v in c["draft"]["visuals"]:
                p = v.get("screenshot") or ""
                v["_img"] = "/app-data/" + p[len("app-data/"):] if p.startswith("app-data/") else (("/media/" + re.sub(r"^(?:/mnt/)?project-files/", "", p)) if p and self.media else None)
                if not v["_img"] and self.media:
                    for ext in (".jpg", ".png"):
                        rel = f"reference-media/{c['draft']['id']}/{v['id']}{ext}"
                        if (self.media / rel).is_file():
                            v["_img"] = "/media/" + rel
        shots = sorted((Path(c["dir"]) / "shots").glob("*.jpg")) if c["dir"] else []
        out["shots"] = [f"/app-data/captures/{Path(c['dir']).name}/shots/{s.name}" for s in shots[:80]]
        out["vocab"] = libflow.vocab()
        import storyboard.library as sblib

        out["roles"] = sblib.ROLES
        out["defs"] = {k: sblib.DEFS[k]["enum"] for k in ("form",)} | {"anchor_timing": ["before", "at", "after", "standalone"], "build_size": ["photo", "simple-chart", "custom-graphic", "interactive"], "status": ["draft", "reviewed", "verified"]}
        return out

    def save_draft(self, cid, body):
        c = self.store.capture(cid)
        if not c:
            raise KeyError("draft not found")
        rec = body["record"]
        for v in rec.get("visuals", []):
            v.pop("_img", None)
        rec = libflow.normalise(rec)
        rec["id"] = libflow.slug(rec.get("id") or rec["source"]["title"])
        target = libflow.PATHS["records"] / f"{rec['id']}.json"
        if target.exists() and c.get("record_id") != rec["id"] and not body.get("overwrite"):
            return {"saved": False, "problems": [f"A record called {rec['id']} already exists. Change the id, or open that record to edit it."]}
        problems = libflow.check(rec)
        if problems:
            self.store.update_capture(cid, draft=rec)
            return {"saved": False, "problems": problems}
        # Put the visual crops where the project keeps reference media.
        if self.media and c["dir"]:
            dest = self.media / "reference-media" / rec["id"]
            for v in rec["visuals"]:
                p = v.get("screenshot") or ""
                if p.startswith("app-data/"):
                    src = self.store.dir / p[len("app-data/"):]
                    if src.is_file():
                        dest.mkdir(parents=True, exist_ok=True)
                        shutil.copy(src, dest / f"{v['id']}{src.suffix}")
                        v["screenshot"] = f"project-files/reference-media/{rec['id']}/{v['id']}{src.suffix}"
        target.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.store.update_capture(cid, status="saved", draft=rec, record_id=rec["id"])
        self.refresh_lib()
        return {"saved": True, "record": rec["id"], "path": str(target)}

    def add_vocab(self, body):
        entry = libflow.add_vocab(body["list"], body["value"], body.get("note", ""), self.lib.records)
        change_id = f"{entry['list']}:{entry['value']}"
        self.store.add_rechecks(change_id, entry["recheck"])
        self.refresh_lib()
        return {"entry": entry}

    # ------------------------------------------------------------ queue
    def queue(self):
        tokens = self.store.tokens()
        state = self.store.queue_state()
        entries = {}
        sbs = self.store.storyboards()
        for s in sbs:
            sb = self.store.storyboard(s["id"])
            res = sb["result"]
            vtypes = sorted({v["type"] for var in res["variations"].values() for f in var["frames"] for v in f["visuals"]})
            for m in tokens_needed(tokens, vtypes)["missing"]:
                key = "missing:" + m["token"]
                e = entries.setdefault(key, {"key": key, "kind": "missing", "token": m["token"], "type": m.get("type", "color"), "needed_for": m["needed_for"], "suggested": m["suggested"], "count": 0, "where": []})
                e["count"] += 1
                if len(e["where"]) < 5:
                    e["where"].append({"storyboard": s["id"], "title": s["title"]})
        titles = {s["id"]: s["title"] for s in sbs}
        for f in self.store.feedback():
            if f["status"] != "open":
                continue
            key = f"feedback:{f['id']}"
            tok = style.get_token(tokens, f["token"]) if f["token"] else None
            entries[key] = {
                "key": key, "kind": "feedback", "token": f["token"], "type": (tok or {}).get("$type", "color"), "comment": f["comment"],
                "needed_for": f"{f['vtype'].replace('-', ' ')} sketch", "suggested": (tok or {}).get("value", (tok or {}).get("fallback")),
                "count": 1, "where": [{"storyboard": f["storyboard"], "title": titles.get(f["storyboard"], f["storyboard"]), "visual": f["visual"]}], "feedback_id": f["id"],
            }
        for d in style.drift(self.store.uploads(), tokens, self.decided_at()):
            key = f"drift:{d['token']}:{d['upload']}"
            entries[key] = {"key": key, "kind": "drift", "token": d["token"], "type": (style.get_token(tokens, d["token"]) or {}).get("$type", "color"),
                            "needed_for": f"'{d['upload_name']}' uses {d['seen']} where the house value is {d['decided']}", "suggested": d["seen"], "decided": d["decided"], "count": 1, "where": []}
        out = []
        for k, e in entries.items():
            if state.get(k, {}).get("status") in ("settled", "dismissed"):
                continue
            e["changes"] = TOKEN_USE.get(e["token"], "frame role tags" if (e["token"] or "").startswith("color.role.") else "sketches that use it")
            out.append(e)
        out.sort(key=lambda e: (-e["count"], e["kind"], e["token"] or ""))
        return {"entries": out}

    def settle(self, body):
        key, action = body["key"], body["action"]
        if action == "decide":
            self.decide_token({"token": body["token"], "action": "confirm", "value": body["value"], "type": body.get("type"), "description": body.get("description"), "source": "queue"})
        self.store.set_queue_state(key, "settled" if action == "decide" else "dismissed", body.get("value"))
        if key.startswith("feedback:"):
            self.store.q("update feedback set status='closed' where id=?", (int(key.split(":")[1]),))
        return {"ok": True}


def _today():
    import datetime

    return datetime.date.today().isoformat()


# ---------------------------------------------------------------- HTTP
class Reply:
    """An API answer: status, body and content type, independent of HTTP, so the
    same routes serve the local server and the in-browser (Pyodide) build."""

    def __init__(self, code, body, ctype="application/json", headers=None):
        self.code, self.body, self.ctype, self.headers = code, body, ctype, headers or {}

    def text(self):
        if isinstance(self.body, (dict, list)):
            return json.dumps(self.body, ensure_ascii=False)
        return self.body if isinstance(self.body, str) else self.body.decode()


def _export(app, sid, fmt):
    p = app.payload(sid)
    if not p:
        return Reply(404, {"error": "not found"})
    title = re.sub(r"[^\w-]+", "-", p["result"]["article"]["title"] or "storyboard").strip("-").lower()[:60] or "storyboard"
    if fmt == "node-cms.json":
        proj = cms_export.export(p["result"], p["decisions"], app.store.tokens())
        return Reply(200, json.dumps(proj, ensure_ascii=False), "application/json", {"Content-Disposition": f"attachment; filename={title}.node-cms.json"})
    if fmt == "json":
        out = dict(p["result"], decisions=p["decisions"])
        return Reply(200, json.dumps(out, indent=1, ensure_ascii=False), "application/json", {"Content-Disposition": f"attachment; filename={title}.json"})
    html = render_html(p["result"], app.store.tokens(), p["decisions"], p["developed"])
    return Reply(200, html, "text/html", {"Content-Disposition": f"attachment; filename={title}.html"})


def api_get(app, path, qs):
    if path == "/api/visual-types":
        return Reply(200, visual_types())
    if path == "/api/storyboards":
        return Reply(200, app.store.storyboards())
    m = re.fullmatch(r"/api/storyboards/(\w+)", path)
    if m:
        p = app.payload(m.group(1))
        return Reply(200, p) if p else Reply(404, {"error": "not found"})
    m = re.fullmatch(r"/api/share/([\w-]+)", path)
    if m:
        sid = app.store.shared(m.group(1))
        p = app.payload(sid, shared=True) if sid else None
        return Reply(200, p) if p else Reply(404, {"error": "This share link is not valid."})
    m = re.fullmatch(r"/api/storyboards/(\w+)/export\.(json|html|node-cms\.json)", path)
    if m:
        return _export(app, m.group(1), m.group(2))
    if path == "/api/style":
        return Reply(200, app.board())
    if path == "/api/style/preview":
        return Reply(200, app.preview(use_board=qs.get("board", ["1"])[0] == "1"))
    if path == "/api/tokens/export":
        return Reply(200, json.dumps(app.store.tokens(), indent=2, ensure_ascii=False) + "\n", "application/json", {"Content-Disposition": "attachment; filename=design-tokens.json"})
    if path == "/api/queue":
        return Reply(200, app.queue())
    if path == "/api/library":
        return Reply(200, app.library())
    m = re.fullmatch(r"/api/library/drafts/(\w+)", path)
    if m:
        d = app.draft_view(m.group(1))
        return Reply(200, d) if d else Reply(404, {"error": "not found"})
    if path == "/api/feedback":
        return Reply(200, app.feedback_report())
    if path == "/api/feedback/export.jsonl":
        return Reply(200, app.feedback_jsonl(), "application/x-ndjson", {"Content-Disposition": "attachment; filename=storyboard-feedback.jsonl"})
    return Reply(404, {"error": "not found"})


def visual_types():
    return {"groups": [{"name": n, "types": ts} for n, ts in model_hints.TYPE_GROUPS], "defaultOff": kit.default_off()}


def api_post(app, path, body):
    if path == "/api/parse":
        return Reply(200, app.parse(body))
    if path == "/api/storyboards":
        return Reply(200, app.make(body))
    if path == "/api/model-request":
        return Reply(200, app.model_request(body))
    m = re.fullmatch(r"/api/storyboards/(\w+)/wording-request", path)
    if m:
        return Reply(200, app.wording_request(m.group(1)))
    m = re.fullmatch(r"/api/storyboards/(\w+)/wording", path)
    if m:
        return Reply(200, app.save_wording(m.group(1), body))
    m = re.fullmatch(r"/api/storyboards/(\w+)/decisions", path)
    if m:
        return Reply(200, app.decide(m.group(1), body))
    m = re.fullmatch(r"/api/storyboards/(\w+)/develop", path)
    if m:
        return Reply(200, app.developing.do(m.group(1), body))
    m = re.fullmatch(r"/api/storyboards/(\w+)/cms-built", path)
    if m:
        return Reply(200, app.read_cms(m.group(1), body))
    if path == "/api/library/capture":
        return Reply(200, app.start_capture(body))
    if path == "/api/library/upload":
        return Reply(200, app.upload_reference(body))
    m = re.fullmatch(r"/api/library/records/([\w-]+)/open", path)
    if m:
        return Reply(200, app.open_record(m.group(1)))
    m = re.fullmatch(r"/api/library/drafts/(\w+)/save", path)
    if m:
        return Reply(200, app.save_draft(m.group(1), body))
    m = re.fullmatch(r"/api/library/drafts/(\w+)/discard", path)
    if m:
        app.store.update_capture(m.group(1), status="discarded")
        return Reply(200, {"ok": True})
    if path == "/api/library/vocab":
        return Reply(200, app.add_vocab(body))
    if path == "/api/library/recheck":
        app.store.set_recheck(body["change"], body["record"], body.get("done", True))
        return Reply(200, {"ok": True})
    m = re.fullmatch(r"/api/storyboards/(\w+)/share", path)
    if m:
        return Reply(200, {"token": app.store.share(m.group(1))})
    m = re.fullmatch(r"/api/storyboards/(\w+)/delete", path)
    if m:
        app.store.delete_storyboard(m.group(1))
        return Reply(200, {"ok": True})
    m = re.fullmatch(r"/api/storyboards/(\w+)/feedback", path)
    if m:
        app.store.add_feedback(m.group(1), body.get("visual", ""), body.get("vtype", ""), body.get("token", ""), body.get("comment", ""))
        return Reply(200, {"ok": True})
    if path == "/api/style/uploads":
        return Reply(200, app.add_upload(body))
    m = re.fullmatch(r"/api/style/uploads/(\w+)/(outlier|delete)", path)
    if m:
        if m.group(2) == "outlier":
            app.store.set_outlier(m.group(1), body.get("outlier", True))
        else:
            app.store.delete_upload(m.group(1))
        return Reply(200, {"ok": True})
    if path == "/api/style/decide":
        return Reply(200, app.decide_token(body))
    if path == "/api/queue/settle":
        return Reply(200, app.settle(body))
    return Reply(404, {"error": "not found"})


def call(app, method, url, body=None):
    """One API call, for the in-browser build: returns a Reply, never raises."""
    u = urlparse(url)
    try:
        if method == "GET":
            return api_get(app, u.path, parse_qs(u.query))
        return api_post(app, u.path, body or {})
    except (ValueError, KeyError) as e:
        return Reply(400, {"error": str(e)})
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        return Reply(500, {"error": f"{type(e).__name__}: {e}"})


def make_handler(app):
    class H(BaseHTTPRequestHandler):
        server_version = "storyboard-assist/0.4"

        def log_message(self, fmt, *args):
            if "--quiet" not in sys.argv:
                sys.stderr.write("%s %s\n" % (self.command, self.path))

        def _send(self, code, body, ctype="application/json", headers=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text", "application/json")) else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _reply(self, r):
            return self._send(r.code, r.body, r.ctype, r.headers)

        def _json(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("Upload too large (40 MB limit).")
            return json.loads(self.rfile.read(n) or b"{}")

        def _file(self, base, rel):
            base = base.resolve()
            p = (base / unquote(rel)).resolve()
            if base not in p.parents or not p.is_file():
                return self._send(404, {"error": "not found"})
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            if ctype in ("text/html", "image/svg+xml") and base != STATIC.resolve():
                ctype = "text/plain"  # never serve uploaded markup as a page
            self._send(200, p.read_bytes(), ctype)

        def do_GET(self):
            u = urlparse(self.path)
            path = u.path
            if path == "/" or path == "/index.html":
                return self._file(STATIC, "index.html")
            if path.startswith("/static/"):
                return self._file(STATIC, path[len("/static/"):])
            if path.startswith("/uploads/"):
                return self._file(app.store.dir / "uploads", path[len("/uploads/"):])
            if path.startswith("/media/") and app.media:
                return self._file(app.media, path[len("/media/"):])
            if path.startswith("/app-data/captures/"):
                return self._file(app.store.dir / "captures", path[len("/app-data/captures/"):])
            return self._reply(call(app, "GET", self.path))

        def do_POST(self):
            try:
                body = self._json()
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._reply(call(app, "POST", self.path, body))

    return H


def main(argv=None):
    ap = argparse.ArgumentParser(prog="webapp")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data", default=str(ROOT / "data"), help="folder for the database, uploads and the working token file")
    ap.add_argument("--media", help="folder holding reference screenshots and clips (the project files)")
    ap.add_argument("--library", help="folder holding schema/ and library/records/ (default: this repo)")
    ap.add_argument("--capture-pause", type=int, help="ms to wait after each scroll step when capturing (default 2000)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    app = App(a.data, a.media, a.library, a.capture_pause)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(app))
    print(f"storyboard-assist on http://{a.host}:{a.port}  (data: {a.data})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
