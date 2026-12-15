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
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard.html import render_html, role_colours  # noqa: E402
from storyboard.ingest import ingest  # noqa: E402
from storyboard.library import Library  # noqa: E402
from storyboard.pipeline import run, tokens_needed  # noqa: E402
from storyboard.sketch import render as render_sketch  # noqa: E402

from . import style  # noqa: E402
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
    def __init__(self, data_dir, media_dir=None):
        self.store = Store(data_dir)
        self.media = Path(media_dir) if media_dir else None
        self.lib = Library()
        self.lib_lock = threading.Lock()
        self._sample = None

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
        )
        sid = self.store.add_storyboard(res["article"]["title"] or "Untitled", kind, {k: v for k, v in body.items() if k != "data"}, res)
        return {"id": sid}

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
        for var in res["variations"].values():
            for f in var["frames"]:
                for v in f["visuals"]:
                    key = f"{v['id']}@{f['beat']}"
                    if key not in sketches:
                        sketches[key] = render_sketch(v, beats[f["beat"]], tokens, res["article"]["title"])
                    for r in v.get("references", []):
                        r["media"] = self._ref_media(r)
        vtypes = sorted({v["type"] for var in res["variations"].values() for f in var["frames"] for v in f["visuals"]})
        res["tokens_needed"] = tokens_needed(tokens, vtypes)
        return {
            "id": sid,
            "created": sb["created"],
            "input": {k: v for k, v in sb["input"].items() if k in ("kind", "url", "name", "platform", "locks", "assets", "title", "standfirst")},
            "result": res,
            "decisions": self.store.decisions(sid),
            "sketches": sketches,
            "role_colours": role_colours(tokens),
            "shared": shared,
        }

    def _ref_media(self, ref):
        rec = self.lib.by_id.get(ref["record"])
        if not rec or not self.media:
            return None
        v = next((x for x in rec["visuals"] if x["id"] == ref["visual"]), None)
        if not v:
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
                return {"kind": key, "url": "/media/" + rel, "note": v.get("media_note")}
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
                    out.append({"type": v["type"], "role": v["role"], "svg": render_sketch(v, beats[f["beat"]], tokens, res["article"]["title"])})
        return {"sketches": out, "role_colours": role_colours(tokens)}

    def sample(self):
        if self._sample is None:
            text = (ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8")
            self._sample = run(text, lib=self.lib)
        return self._sample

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
def make_handler(app):
    class H(BaseHTTPRequestHandler):
        server_version = "storyboard-assist/0.3"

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
            try:
                u = urlparse(self.path)
                path, qs = u.path, parse_qs(u.query)
                if path == "/" or path == "/index.html":
                    return self._file(STATIC, "index.html")
                if path.startswith("/static/"):
                    return self._file(STATIC, path[len("/static/"):])
                if path.startswith("/uploads/"):
                    return self._file(app.store.dir / "uploads", path[len("/uploads/"):])
                if path.startswith("/media/") and app.media:
                    return self._file(app.media, path[len("/media/"):])
                if path == "/api/storyboards":
                    return self._send(200, app.store.storyboards())
                m = re.fullmatch(r"/api/storyboards/(\w+)", path)
                if m:
                    p = app.payload(m.group(1))
                    return self._send(200, p) if p else self._send(404, {"error": "not found"})
                m = re.fullmatch(r"/api/share/([\w-]+)", path)
                if m:
                    sid = app.store.shared(m.group(1))
                    p = app.payload(sid, shared=True) if sid else None
                    return self._send(200, p) if p else self._send(404, {"error": "This share link is not valid."})
                m = re.fullmatch(r"/api/storyboards/(\w+)/export\.(json|html)", path)
                if m:
                    return self._export(m.group(1), m.group(2))
                if path == "/api/style":
                    return self._send(200, app.board())
                if path == "/api/style/preview":
                    return self._send(200, app.preview(use_board=qs.get("board", ["1"])[0] == "1"))
                if path == "/api/tokens/export":
                    return self._send(200, json.dumps(app.store.tokens(), indent=2, ensure_ascii=False) + "\n", "application/json", {"Content-Disposition": "attachment; filename=design-tokens.json"})
                if path == "/api/queue":
                    return self._send(200, app.queue())
                return self._send(404, {"error": "not found"})
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                return self._send(500, {"error": str(e)})

        def _export(self, sid, fmt):
            p = app.payload(sid)
            if not p:
                return self._send(404, {"error": "not found"})
            title = re.sub(r"[^\w-]+", "-", p["result"]["article"]["title"] or "storyboard").strip("-").lower()[:60] or "storyboard"
            if fmt == "json":
                out = dict(p["result"], decisions=p["decisions"])
                return self._send(200, json.dumps(out, indent=1, ensure_ascii=False), "application/json", {"Content-Disposition": f"attachment; filename={title}.json"})
            html = render_html(p["result"], app.store.tokens())
            return self._send(200, html, "text/html", {"Content-Disposition": f"attachment; filename={title}.html"})

        def do_POST(self):
            try:
                path = urlparse(self.path).path
                body = self._json()
                if path == "/api/parse":
                    return self._send(200, app.parse(body))
                if path == "/api/storyboards":
                    return self._send(200, app.make(body))
                m = re.fullmatch(r"/api/storyboards/(\w+)/decisions", path)
                if m:
                    app.store.decide(m.group(1), body["key"], body["state"], body.get("note", ""))
                    return self._send(200, {"decisions": app.store.decisions(m.group(1))})
                m = re.fullmatch(r"/api/storyboards/(\w+)/share", path)
                if m:
                    return self._send(200, {"token": app.store.share(m.group(1))})
                m = re.fullmatch(r"/api/storyboards/(\w+)/delete", path)
                if m:
                    app.store.delete_storyboard(m.group(1))
                    return self._send(200, {"ok": True})
                m = re.fullmatch(r"/api/storyboards/(\w+)/feedback", path)
                if m:
                    app.store.add_feedback(m.group(1), body.get("visual", ""), body.get("vtype", ""), body.get("token", ""), body.get("comment", ""))
                    return self._send(200, {"ok": True})
                if path == "/api/style/uploads":
                    return self._send(200, app.add_upload(body))
                m = re.fullmatch(r"/api/style/uploads/(\w+)/(outlier|delete)", path)
                if m:
                    if m.group(2) == "outlier":
                        app.store.set_outlier(m.group(1), body.get("outlier", True))
                    else:
                        app.store.delete_upload(m.group(1))
                    return self._send(200, {"ok": True})
                if path == "/api/style/decide":
                    return self._send(200, app.decide_token(body))
                if path == "/api/queue/settle":
                    return self._send(200, app.settle(body))
                return self._send(404, {"error": "not found"})
            except (ValueError, KeyError) as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

    return H


def main(argv=None):
    ap = argparse.ArgumentParser(prog="webapp")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data", default=str(ROOT / "data"), help="folder for the database, uploads and the working token file")
    ap.add_argument("--media", help="folder holding reference screenshots and clips (the project files)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    app = App(a.data, a.media)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(app))
    print(f"storyboard-assist on http://{a.host}:{a.port}  (data: {a.data})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
