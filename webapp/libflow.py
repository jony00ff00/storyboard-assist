"""Library growth (plan phase 4): capture a reference article, draft its
record, let a person review it, and save it to the library.

Capture runs webapp/capture.js (headless Chromium via Playwright). When Node or
Playwright is missing, or the site blocks automated browsers, a person can
upload the text, a PDF or screenshots instead. Drafting uses the engine's own
rules; the plan's model pass can replace draft_record() later.
"""
import json
import os
import re
import shutil
import subprocess
import urllib.parse
from collections import Counter
from datetime import date
from pathlib import Path

from storyboard.evaluate import locate
import storyboard.library as sblib
from storyboard.library import ROOT, reload_vocab, tokenize
from storyboard.pipeline import run
from storyboard.strip import strip_capture

CAPTURE_JS = Path(__file__).resolve().parent / "capture.js"
PATHS = {"schema": sblib.SCHEMA_PATH, "records": sblib.RECORDS_DIR, "vocab_log": ROOT / "library" / "vocabulary-log.json"}


def configure(lib_root):
    """Point the engine and this module at a library folder holding schema/
    and library/records/ (the repo by default; a copy in tests)."""
    lib_root = Path(lib_root)
    sblib.SCHEMA_PATH = PATHS["schema"] = lib_root / "schema" / "reference-record.schema.json"
    sblib.RECORDS_DIR = PATHS["records"] = lib_root / "library" / "records"
    PATHS["vocab_log"] = lib_root / "library" / "vocabulary-log.json"
    reload_vocab()

# Lists a person can add a value to. The five roles stay fixed: the plan builds on them.
VOCAB_LISTS = {
    "archetype": "Archetype",
    "format": "Format",
    "beat_function": "Beat function",
    "evidence_type": "Evidence type",
    "device": "Device",
    "visual_type": "Visual type",
    "pattern": "Pattern tag",
    "weakness": "Weakness tag",
}


# ------------------------------------------------------------------ capture
def node_env():
    env = dict(os.environ)
    if "NODE_PATH" not in env:
        try:
            root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, timeout=20).stdout.strip()
            if root:
                env["NODE_PATH"] = root
        except Exception:  # noqa: BLE001
            pass
    return env


def capture_available():
    try:
        r = subprocess.run(["node", "-e", "require('playwright')"], env=node_env(), capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def run_capture(url, out_dir, pause_ms=None):
    env = node_env()
    if pause_ms is not None:
        env["CAPTURE_PAUSE"] = str(pause_ms)
    r = subprocess.run(["node", str(CAPTURE_JS), url, str(out_dir)], env=env, capture_output=True, text=True, timeout=900)
    try:
        info = json.loads((Path(out_dir) / "capture.json").read_text())
    except Exception:  # noqa: BLE001
        info = {"error": (r.stderr or r.stdout or "capture failed").strip().splitlines()[-1][:300]}
    return info


# ------------------------------------------------------------------ drafting
def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    if len(s) > 60:
        s = s[:61].rsplit("-", 1)[0] if "-" in s[:61] else s[:60]
    return s or "record"


def publisher_of(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not host or host == "localhost" or re.fullmatch(r"[\d.:]+", host):
        return "Local file"
    host = re.sub(r"^(www|asia|graphics|multimedia|interactive|projects)\.", "", host)
    name = host.split(".")[0]
    return {"straitstimes": "The Straits Times", "theguardian": "The Guardian", "nytimes": "The New York Times", "ft": "Financial Times", "bloomberg": "Bloomberg", "reuters": "Reuters"}.get(name, name.capitalize())


def guess_visual(v, beat, lib):
    """Role, type and form for a found element, from its tag, caption and the
    beat it sits in."""
    from storyboard.analyse import Beat  # noqa: F401  (type only)
    from storyboard.visuals import choose_visual

    tag = v.get("tag", "img")
    words = " ".join([v.get("caption", ""), v.get("alt", ""), v.get("label", ""), v.get("src", "")]).lower()
    form = "static"
    if tag == "audio":
        return "humanise", "audio-clip", "audio"
    if tag == "video":
        role = "humanise" if beat and beat.people else "scene"
        return role, "video-clip", "video"
    if tag == "iframe":
        if re.search(r"datawrapper|flourish|infogram|chart", words):
            return "prove", "bar-chart", "interactive"
        if re.search(r"youtube|vimeo", words):
            return "scene", "video-clip", "video"
        return "prove", "embedded-tracker", "interactive"
    if v.get("sticky"):
        form = "scroll-driven"
    if re.search(r"satellite|from space|maxar|planet labs", words):
        return "prove", "satellite-image", form
    if re.search(r"\bmap\b|mapbox|maptiler|openstreetmap", words):
        return "prove", "map", form
    if re.search(r"\btimeline\b", words):
        return "explain", "timeline", form
    if re.search(r"cutaway|exploded|inside the|anatomy of", words):
        return "explain", "exploded-diagram", form
    if re.search(r"diagram|how (?:the |it |they |\w+ )?(?:works?|rises?|moves?|spreads?)|step[- ]by[- ]step|explainer", words):
        return "explain", "step-diagram", form
    if re.search(r"chart|graph|graphic", words) or tag in ("svg", "canvas"):
        if beat is not None:
            ch = choose_visual(beat, lib)
            if ch["type"] not in ("photo", "portrait", "photo-grid", "archive-photo", "video-clip", "audio-clip", "quote-card"):
                return ch["role"], ch["type"], ("interactive" if tag == "canvas" else form)
        return "prove", "bar-chart", form
    if re.search(r"\b(1[89]\d\d|19[0-8]\d)\b|archive|file photo", words):
        return "scene", "archive-photo", "static"
    if beat is not None and beat.people and any(p.split()[-1].lower() in words for p in beat.people):
        return "humanise", "portrait", "static"
    return ("humanise" if beat is not None and beat.feats.get("human", 0) >= 2 else "scene"), "photo", "static"


BUILD = {"photo": "photo", "portrait": "photo", "archive-photo": "photo", "photo-grid": "photo", "photo-pair": "photo", "video-clip": "photo", "audio-clip": "photo", "quote-card": "photo",
         "bar-chart": "simple-chart", "line-chart": "simple-chart", "strip-plot": "simple-chart", "icon-grid": "simple-chart"}


def draft_record(cap_dir, url, lib, title=None, text=None, method="headless-chrome", visuals=None, rel_prefix=""):
    """A schema-shaped draft record from a capture folder (or uploaded text)."""
    cap_dir = Path(cap_dir)
    if text is None:
        raw = (cap_dir / "text.txt").read_text(encoding="utf-8", errors="replace")
        text = strip_capture(raw)
    if visuals is None:
        vf = cap_dir / "visuals.json"
        visuals = json.loads(vf.read_text()) if vf.exists() else []
    info = {}
    if (cap_dir / "capture.json").exists():
        info = json.loads((cap_dir / "capture.json").read_text())
    title = title or info.get("title") or "Untitled"
    title = re.split(r"\s+[|\-–]\s+", title)[0].strip() or title

    res = run(text, title=title, lib=lib)
    paras = res["article"]["paragraphs"]
    beats_out = res["beats"]
    beat_of_para = {p: b["n"] for b in beats_out for p in b["paragraphs"]}
    from storyboard.analyse import tag_and_group
    from storyboard.ingest import ingest

    _, pobjs = ingest(text, title=title)
    beat_objs, _ = tag_and_group(pobjs)
    by_n = {b.n: b for b in beat_objs}

    # Place each found visual on a beat: by the paragraph just after or before
    # it, else by its position on the page.
    recs_vis = []
    total_words = sum(p["words"] for p in paras) or 1
    for k, v in enumerate(visuals, 1):
        pn = locate(v.get("after", ""), paras) or locate(v.get("before", ""), paras)
        if pn is None:
            frac = (v.get("position_pct") or 0) / 100
            acc = 0
            pn = paras[-1]["n"] if paras else 1
            for p in paras:
                acc += p["words"]
                if acc / total_words >= frac:
                    pn = p["n"]
                    break
        bn = beat_of_para.get(pn, 1)
        role, vtype, form = guess_visual(v, by_n.get(bn), lib)
        shows = v.get("caption") or v.get("alt") or f"{v.get('tag', 'element')} found in the page"
        rv = {
            "id": f"v{k}",
            "beat": bn,
            "role": role,
            "type": vtype,
            "form": form,
            "shows": shows[:300],
            "anchor_timing": "before" if locate(v.get("after", ""), paras) else ("after" if locate(v.get("before", ""), paras) else "at"),
            "build_size": BUILD.get(vtype, "interactive" if form == "interactive" else "custom-graphic"),
        }
        after = v.get("after") or ""
        if after:
            rv["anchor_sentence"] = re.split(r"(?<=[.!?])\s", after)[0][:300]
        if v.get("crop"):
            rv["screenshot"] = rel_prefix + v["crop"]
        recs_vis.append(rv)

    beats = []
    for b in beats_out:
        beats.append({
            "n": b["n"],
            "function": b["function"],
            "evidence": b["evidence"],
            "summary": b["summary"],
            "key_sentence": b["key_sentence"][:400] if b["key_sentence"] else b["summary"],
            "word_count": b["words"],
            "visual_ids": [v["id"] for v in recs_vis if v["beat"] == b["n"]],
        })
    while len(beats) < 3:  # the schema needs three beats; a person splits them properly in review
        beats.append({"n": len(beats) + 1, "function": "context", "evidence": ["background"], "summary": "(added to meet the three-beat minimum; merge or fill in review)", "visual_ids": []})

    tok = Counter(t for b in beats_out for t in tokenize(b["summary"] + " " + (b["key_sentence"] or "")) if len(t) > 4)
    subject = [w for w, _ in tok.most_common(5)] or ["untagged"]
    types = Counter(v["type"] for v in recs_vis)
    spans = Counter(v["type"] for v in recs_vis)
    variation = "C" if (spans and spans.most_common(1)[0][1] >= 3) or any(v["form"] == "scroll-driven" for v in recs_vis) else "A"
    fmt = "scrollytelling" if any(v["form"] == "scroll-driven" for v in recs_vis) else ("interactive-tool" if any(v["form"] == "interactive" for v in recs_vis) else "longform")
    weakness = []
    for a in res["audit"]:
        if a["tag"] in sblib.DEFS["weakness"]["enum"]:
            weakness.append({"tag": a["tag"], "beat": beat_of_para.get(a.get("paragraph"), 1), "note": a["note"]})
    arch = res["archetype"]
    record = {
        "id": slug(f"{publisher_of(url)}-{title}") if url else slug(title),
        "status": "draft",
        "source": {"url": url or "https://example.invalid/uploaded", "publisher": publisher_of(url) if url else "Unknown", "title": title},
        "capture": {
            "method": method,
            "captured": date.today().isoformat(),
            "confidence": "medium",
            "files": [rel_prefix + f for f in ("text.txt", "page.html", "visuals.json") if (cap_dir / f).exists()],
            "notes": f"Drafted by the app from {len(visuals)} visuals found in the page and {len(paras)} paragraphs. Roles, types and beats are guesses until reviewed.",
        },
        "archetype": {"main": arch["main"], **({"secondary": arch["secondary"]} if arch.get("secondary") else {})},
        "subject_tags": subject,
        "reader_question": f"(draft) What does the reader learn about {subject[0]}?",
        "format": fmt,
        "variation_model": variation,
        "beats": beats,
        "visuals": recs_vis,
        "patterns": [],
        "weaknesses": weakness[:6],
        "lesson": "(draft) Write what the storyboarding tool should learn from this piece.",
    }
    return record


# ------------------------------------------------------------------ checking
def check(record):
    """Schema check (when jsonschema is installed) plus the cross-reference
    checks in scripts/validate.py. Returns a list of problems."""
    errors = []
    try:
        from jsonschema import Draft202012Validator

        schema = json.loads(PATHS["schema"].read_text())
        errors += [f"{e.json_path}: {e.message}" for e in Draft202012Validator(schema).iter_errors(record)]
    except ImportError:
        pass
    nums = [b["n"] for b in record.get("beats", [])]
    if nums != list(range(1, len(nums) + 1)):
        errors.append(f"beats must be numbered 1..{len(nums)} in order")
    vids = [v["id"] for v in record.get("visuals", [])]
    if len(vids) != len(set(vids)):
        errors.append("duplicate visual ids")
    for v in record.get("visuals", []):
        if v.get("beat") not in nums:
            errors.append(f"{v['id']} points at missing beat {v.get('beat')}")
        elif v["id"] not in record["beats"][v["beat"] - 1]["visual_ids"]:
            errors.append(f"{v['id']} is not listed in beat {v['beat']}")
    if record.get("status") in ("reviewed", "verified"):
        for f in ("reader_question", "lesson"):
            if str(record.get(f, "")).startswith("(draft)"):
                errors.append(f"{f} is still the draft placeholder")
    return errors


def normalise(record):
    """Renumber beats 1..n in the order given, move each visual with its
    beat, and rebuild every beat's visual list from the visuals."""
    beats = record.get("beats", [])
    mapping = {b["n"]: i for i, b in enumerate(beats, 1)}
    for i, b in enumerate(beats, 1):
        b["n"] = i
    for v in record.get("visuals", []):
        v["beat"] = mapping.get(v.get("beat"), 1)
    for b in beats:
        b["visual_ids"] = [v["id"] for v in record.get("visuals", []) if v["beat"] == b["n"]]
    return record


# ------------------------------------------------------------------ vocabulary
def vocab():
    schema = json.loads(PATHS["schema"].read_text())
    return {k: {"label": lbl, "values": schema["$defs"][k]["enum"]} for k, lbl in VOCAB_LISTS.items()}


def add_vocab(list_key, value, note, records):
    """Add a value to a vocabulary list once; return the records to re-check."""
    if list_key not in VOCAB_LISTS:
        raise ValueError("That list can't be extended here.")
    value = slug(value)
    if not value:
        raise ValueError("Give the new value.")
    schema = json.loads(PATHS["schema"].read_text())
    enum = schema["$defs"][list_key]["enum"]
    if value in enum:
        raise ValueError(f"'{value}' is already in the list.")
    enum.append(value)
    PATHS["schema"].write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
    log = json.loads(PATHS["vocab_log"].read_text()) if PATHS["vocab_log"].exists() else {"description": "Vocabulary values added after phase 1, with the records that were re-checked against each.", "changes": []}
    entry = {"date": date.today().isoformat(), "list": list_key, "value": value, "note": note or "", "recheck": [r["id"] for r in records]}
    log["changes"].append(entry)
    PATHS["vocab_log"].write_text(json.dumps(log, indent=2, ensure_ascii=False) + "\n")
    reload_vocab()
    return entry


def vocab_log():
    return json.loads(PATHS["vocab_log"].read_text())["changes"] if PATHS["vocab_log"].exists() else []


def copy_media(cap_dir, dest_dir):
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    for sub in ("crops",):
        src = Path(cap_dir) / sub
        if src.exists():
            shutil.copytree(src, dest / sub, dirs_exist_ok=True)
