"""Leave-one-out reconstruction test (plan doc, 'Build phases and how we test it').

For each reference article with a capture: strip the capture to plain text,
remove the article's record from the library, run the engine, and compare its
storyboard with what the publisher did:

  1. archetype: does the engine's main archetype equal the record's?
  2. visual recall: for each real visual, is there a suggested visual with the
     same role within one beat of the same place? Matching is one to one.
  3. extras: suggestions with no real counterpart (reported, not scored).

The variation compared is the one the record says the publisher's piece best
models (A, B or C); all three are reported.
"""
import json
import re
from pathlib import Path

from .library import Library, tokenize
from .pipeline import run
from .strip import strip_capture

PASS_RECALL = 0.6
PASS_PRECISION = 0.5
TOP_N = 5  # the engine proposes at most 5 visuals, so only the publisher's 5 most prominent are expected
COMPLEXITY_RANK = {"involved": 3, "moderate": 2, "simple": 1}


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("’", "'"))


def para_fractions(paragraphs):
    """Fraction of the way through the text at the start and end of each paragraph."""
    words = [p["words"] for p in paragraphs]
    tot = sum(words) or 1
    out, acc = {}, 0
    for p, w in zip(paragraphs, words):
        out[p["n"]] = (acc / tot, (acc + w) / tot)
        acc += w
    return out


def locate(sentence, paragraphs):
    """Paragraph number holding the sentence (fuzzy: best token overlap >= 60%)."""
    if not sentence:
        return None
    target = set(tokenize(sentence))
    if len(target) < 3:
        ns = _norm(sentence)
        for p in paragraphs:
            if ns and ns in _norm(p["text"]):
                return p["n"]
        return None
    best, bs = None, 0.0
    for p in paragraphs:
        toks = set(tokenize(p["text"]))
        s = len(target & toks) / len(target)
        if s > bs:
            best, bs = p["n"], s
    return best if bs >= 0.6 else None


def record_beat_windows(record, paragraphs):
    """Start and end fraction of each record beat in the stripped text. A beat
    whose key sentence is found has its centre there; the others are spread
    evenly between found neighbours. Boundaries sit halfway between centres."""
    fr = para_fractions(paragraphs)
    nb = len(record["beats"])
    anchors = {}
    for b in record["beats"]:
        i = locate(b.get("key_sentence"), paragraphs)
        if i is not None:
            anchors[b["n"]] = sum(fr[i]) / 2
    last = -1
    for n in sorted(anchors):  # keep anchors in reading order
        if anchors[n] <= last:
            del anchors[n]
        else:
            last = anchors[n]
    pts = {0.5: 0.0, nb + 0.5: 1.0}
    pts.update(anchors)
    keys = sorted(pts)
    centre = {}
    for n in range(1, nb + 1):
        if n in anchors:
            centre[n] = anchors[n]
            continue
        lo = max(k for k in keys if k < n)
        hi = min(k for k in keys if k > n)
        centre[n] = pts[lo] + (pts[hi] - pts[lo]) * (n - lo) / (hi - lo)
    windows = {}
    for n in range(1, nb + 1):
        a = 0.0 if n == 1 else (centre[n - 1] + centre[n]) / 2
        b = 1.0 if n == nb else (centre[n] + centre[n + 1]) / 2
        windows[n] = (a, b)
    return windows, sorted(anchors)


def frame_positions(variation, beats, paragraphs):
    """Midpoint fraction of each frame in the variation's reading order."""
    words = {p["n"]: p["words"] for p in paragraphs}
    lens = [sum(words[i] for i in f["paragraphs"]) for f in variation["frames"]]
    tot = sum(lens) or 1
    out, acc = {}, 0
    for f, w in zip(variation["frames"], lens):
        out[f["frame"]] = (acc + w / 2) / tot
        acc += w
    return out


def score_variation(record, variation, beats, paragraphs):
    windows, anchored = record_beat_windows(record, paragraphs)
    pos = frame_positions(variation, beats, paragraphs)
    items = []  # (visual id, frame, role, position)
    for f in variation["frames"]:
        for v in f["visuals"]:
            items.append((v["id"], f["frame"], v["role"], pos[f["frame"]]))
    suggested_ids = {i[0] for i in items}
    nb = len(record["beats"])
    real = []
    for rv in record["visuals"]:
        b = rv["beat"]
        lo = windows[max(1, b - 1)][0]
        hi = windows[min(nb, b + 1)][1]
        mid = sum(windows[b]) / 2
        real.append((rv, lo, hi, mid))
    # Greedy one-to-one matching by distance.
    pairs = []
    for ri, (rv, lo, hi, mid) in enumerate(real):
        for si, (vid, fr, role, p) in enumerate(items):
            if role == rv["role"] and lo - 1e-9 <= p <= hi + 1e-9:
                pairs.append((abs(p - mid), ri, si))
    pairs.sort()
    used_r, used_s, matches = set(), set(), []
    for d, ri, si in pairs:
        if ri in used_r or si in used_s:
            continue
        used_r.add(ri)
        used_s.add(si)
        matches.append((ri, si))
    matched_ids = {items[si][0] for _, si in matches}
    recall = len(used_r) / len(real) if real else 1.0
    return {
        "recall": round(recall, 2),
        "matched": len(used_r),
        "real_visuals": len(real),
        "suggested_visuals": len(suggested_ids),
        "suggestions_without_counterpart": len(suggested_ids - matched_ids),
        "anchored_beats": anchored,
        "missed": [{"id": real[ri][0]["id"], "beat": real[ri][0]["beat"], "role": real[ri][0]["role"], "type": real[ri][0]["type"]} for ri in range(len(real)) if ri not in used_r],
        "matches": [{"real": real[ri][0]["id"], "real_type": real[ri][0]["type"], "suggested": items[si][0], "frame": items[si][1]} for ri, si in matches],
    }


def prominence(v, first=False):
    """How much a visual weighs in the publisher's piece: its size on the page
    (when measured), how involved it is, whether it is scroll-driven or
    interactive, whether it sums up the story, and whether it opens the piece."""
    sz = (v.get("size") or {}).get("screens") or 0
    form = {"scroll-driven": 1.0, "interactive": 1.0, "animated": 0.6, "video": 0.6}.get(v.get("form"), 0.0)
    return min(sz, 6) / 2 + COMPLEXITY_RANK.get(v.get("complexity"), 1.5) + form + (1.5 if v.get("summary") else 0) + (0.8 if first else 0)


def longest_bare(variation, paragraphs):
    """Longest run of words with no visual, as a share of the article: a
    visual sits at the start of the first frame that carries it."""
    words = {p["n"]: p["words"] for p in paragraphs}
    tot = sum(words.values()) or 1
    run, best = 0, 0
    for f in variation["frames"]:
        if any(not v.get("continues") or v.get("central") for v in f["visuals"]):
            best = max(best, run)
            run = 0
        run += sum(words.get(i, 0) for i in f["paragraphs"])
    return max(best, run) / tot


def publisher_bare(record):
    """The same share for the publisher's piece, from the measured positions."""
    L = (record.get("length") or {}).get("words")
    vs = [v for v in record["visuals"] if (v.get("position") or {}).get("word_offset") is not None]
    if not L or not vs:
        return None
    offs = sorted(v["position"]["word_offset"] for v in vs)
    gaps = [offs[0]] + [b - a for a, b in zip(offs, offs[1:])] + [L - offs[-1]]
    return max(gaps) / L


def score_v2(record, variation, beats, paragraphs):
    """The scores the accuracy plan asks for: one match per suggested visual
    (a central visual over many sections counts once), recall over the
    publisher's 5 most prominent visuals, precision of the suggestions, whether
    the publisher's kind of visual is among the options, and spacing."""
    windows, anchored = record_beat_windows(record, paragraphs)
    pos = frame_positions(variation, beats, paragraphs)
    sugg = {}  # id -> {"role", "positions", "types"}
    for f in variation["frames"]:
        for v in f["visuals"]:
            s = sugg.setdefault(v["id"], {"role": v["role"], "positions": [], "types": set()})
            s["positions"].append((pos[f["frame"]], v["role"]))
            s["types"].update(o["type"] for o in (v.get("options") or [{"type": v["type"]}]))
            s["types"].add(v["type"])
    nb = len(record["beats"])
    real = []
    for k, rv in enumerate(record["visuals"]):
        b = min(max(rv["beat"], 1), nb)
        lo, hi = windows[max(1, b - 1)][0], windows[min(nb, b + 1)][1]
        real.append((rv, lo, hi, sum(windows[b]) / 2, prominence(rv, first=k == 0)))
    ranked = sorted(range(len(real)), key=lambda i: -real[i][4])
    top = set(ranked[:TOP_N])

    def match(cands):
        pairs = []
        for ri in cands:
            rv, lo, hi, mid, _ = real[ri]
            for sid, s in sugg.items():
                for p, role in s["positions"]:
                    if role == rv["role"] and lo - 1e-9 <= p <= hi + 1e-9:
                        pairs.append((abs(p - mid), ri, sid))
        pairs.sort()
        ur, us, m = set(), set(), []
        for d, ri, sid in pairs:
            if ri in ur or sid in us:
                continue
            ur.add(ri)
            us.add(sid)
            m.append((ri, sid))
        return m

    m_top = match(sorted(top))
    m_all = match(range(len(real)))
    kind_ok = sum(real[ri][0]["type"] in sugg[sid]["types"] for ri, sid in m_all)
    pb = publisher_bare(record)
    eb = longest_bare(variation, paragraphs)
    return {
        "top_recall": round(len(m_top) / len(top), 2) if top else 1.0,
        "precision": round(len({sid for _, sid in m_all}) / len(sugg), 2) if sugg else (1.0 if not real else 0.0),
        "kind_in_options": round(kind_ok / len(m_all), 2) if m_all else None,
        "suggested": len(sugg),
        "real": len(real),
        "top": [real[i][0]["id"] for i in sorted(top)],
        "missed_top": [{"id": real[i][0]["id"], "role": real[i][0]["role"], "type": real[i][0]["type"]} for i in sorted(top) if i not in {ri for ri, _ in m_top}],
        "unmatched_suggestions": sorted(set(sugg) - {sid for _, sid in m_all}),
        "bare_engine": round(eb, 2),
        "bare_publisher": round(pb, 2) if pb is not None else None,
        "spacing_ok": (eb <= 1.5 * pb + 0.05) if pb is not None else None,
    }


def evaluate(captures_dir, manifest_path, only=None, out_dir=None, hints_dir=None):
    manifest = json.loads(Path(manifest_path).read_text())
    full = Library()
    results = []
    for rid, cap in manifest["captures"].items():
        if only and rid not in only:
            continue
        p = Path(captures_dir) / cap["path"]
        if not p.exists():
            results.append({"record": rid, "set": cap["set"], "error": f"capture not found: {p}"})
            continue
        record = full.by_id[rid]
        text = strip_capture(p.read_text(encoding="utf-8"))
        lib = Library(exclude=[rid])
        hints = None
        if hints_dir:  # stage 6: Claude's hints for this article, saved by scripts/model_eval.py
            hp = Path(hints_dir) / f"{rid}.json"
            hints = json.loads(hp.read_text()) if hp.exists() else None
        out = run(text, title=record["source"]["title"], lib=lib, exclude=[rid], hints=hints)
        if out_dir:
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / f"{rid}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        paragraphs = out["article"]["paragraphs"]
        per_var = {k: score_variation(record, v, out["beats"], paragraphs) for k, v in out["variations"].items()}
        v2 = {k: score_v2(record, v, out["beats"], paragraphs) for k, v in out["variations"].items()}
        model = record["variation_model"]
        arch_ok = out["archetype"]["main"] == record["archetype"]["main"]
        arch_partial = record["archetype"]["main"] in (out["archetype"]["main"], out["archetype"].get("secondary")) or out["archetype"]["main"] == record["archetype"].get("secondary")
        res = {
            "record": rid,
            "set": cap["set"],
            "words": out["article"]["words"],
            "archetype_expected": record["archetype"]["main"],
            "archetype_got": out["archetype"]["main"],
            "archetype_secondary_got": out["archetype"].get("secondary"),
            "archetype_ok": arch_ok,
            "archetype_partial": arch_partial,
            "variation_compared": model,
            "recall": per_var[model]["recall"],
            "pass_old": arch_ok and per_var[model]["recall"] >= PASS_RECALL,
            "pass": arch_ok and v2[model]["top_recall"] >= PASS_RECALL and v2[model]["precision"] >= PASS_PRECISION,
            "v2": v2[model],
            "v2_by_variation": v2,
            "by_variation": per_var,
        }
        results.append(res)
    return results
