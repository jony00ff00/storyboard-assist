"""Measure article length, visual size/position and text between visuals, and write them into a record.

    python3 scripts/media/spacing.py <record id> <survey.json> [--dry]

Reads the survey pass (scripts/media/survey.js: text map, media boxes, full text) and the
capture plan (scripts/media/plans/<id>.json) and fills, per the schema:
  length {words, page_screens, visual_count}
  visual.position {y_px, word_offset, pct}, visual.size {height_px, screens, steps},
  visual.words_before, visual.complexity (and keeps any summary flag already set)
  beat.word_count where the beat's start can be placed on the page.
Viewport 1280x800; a screen is 800 px. Body words are <p>, <blockquote> and <li> between the
first and last paragraph; captions, buttons and credits are left out.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREEN = 800
CONTAINERS = {"section", "article", "main", "body", "html", "header", "footer", "nav"}


def words(s):
    return len(re.findall(r"\w[\w'’-]*", s))


def body_paragraphs(sv):
    paras = [p.strip() for p in re.split(r"\n\s*\n", sv.get("fullText", "")) if p.strip()]
    used, out = set(), []
    ps = [t for t in sv["text"] if t["tag"] in ("p", "blockquote")]
    if not ps:
        return []
    lo, hi = min(t["y"] for t in ps), max(t["y"] for t in ps)
    for t in sv["text"]:
        if t["tag"] not in ("p", "blockquote", "li"):
            continue
        if t["tag"] == "li" and not lo <= t["y"] <= hi:
            continue
        pre = t["t"][:60]
        i = next((i for i, p in enumerate(paras) if i not in used and p.startswith(pre)), None)
        if i is not None:
            used.add(i)
            w = words(paras[i])
        else:
            w = words(t["t"])
        if w >= 3:
            out.append((t["y"], w, t["t"]))
    return sorted(out)


def measure(v, sv, body):
    mode = v["mode"]
    if mode == "scroll":
        y0, y1 = v["y0"], v["y1"]
        h = y1 - y0 + SCREEN
        steps = max(1, sum(1 for y, _, _ in body if y0 <= y <= y1 + SCREEN))
    else:
        y0 = v.get("y", 0)
        near = [m for m in sv["media"] if abs(m["y"] - y0) < 400 and 100 < m["h"] <= max(sv["height"] / 2, SCREEN)
                and m["tag"] not in CONTAINERS]
        h = max((m["h"] for m in near), default=SCREEN)
        steps = 1
        if v.get("stops"):
            steps = len(v["stops"])
        n = len(v.get("taps", [])) + len(v.get("clicks", [])) + (1 if v.get("click") else 0) + len(v.get("drags", []))
        if n:
            steps = max(steps, 1 + n)
    return y0, h, steps


def complexity(vis, size):
    form = vis.get("form")
    if vis.get("summary") or (form in ("scroll-driven", "interactive") and (size["screens"] > 3 or size["steps"] > 3)):
        return "involved"
    if size["screens"] > 1.2 or size["steps"] > 1 or form in ("interactive", "scroll-driven", "animation", "video", "audio"):
        return "moderate"
    return "simple"


def main(rid, survey, dry=False):
    sv = json.load(open(survey))
    plan = json.load(open(ROOT / "scripts/media/plans" / f"{rid}.json"))
    rec_path = ROOT / "library/records" / f"{rid}.json"
    rec = json.load(open(rec_path))
    body = body_paragraphs(sv)
    total = sum(w for _, w, _ in body)

    def upto(y):
        return sum(w for yy, w, _ in body if yy < y)

    by_id = {v["id"]: v for v in rec["visuals"]}
    rows = []
    for v in plan["visuals"]:
        if v["id"] not in by_id:
            continue
        y0, h, steps = measure(v, sv, body)
        rows.append((y0, h, steps, by_id[v["id"]]))
    rows.sort(key=lambda r: r[0])
    prev_end = 0
    for y0, h, steps, vis in rows:
        off = upto(y0)
        vis["position"] = {"y_px": int(y0), "word_offset": off,
                           "pct": round(100 * off / total, 1) if total else 0}
        vis["size"] = {"height_px": int(h), "screens": round(h / SCREEN, 1), "steps": steps}
        vis["words_before"] = max(0, off - upto(prev_end)) if prev_end < y0 else 0
        vis["complexity"] = complexity(vis, vis["size"])
        prev_end = max(prev_end, y0 + h)

    rec["length"] = {"words": total, "page_screens": round(sv["height"] / SCREEN, 1),
                     "visual_count": len(rec["visuals"])}

    # Beat word counts: a beat starts at its first measured visual, or at its key sentence.
    starts = {}
    for b in rec["beats"]:
        ys = [by_id[i]["position"]["y_px"] for i in b.get("visual_ids", []) if "position" in by_id.get(i, {})]
        if ys:
            starts[b["n"]] = min(ys)
        elif b.get("key_sentence"):
            pre = b["key_sentence"][:40]
            hit = next((y for y, _, t in body if t.startswith(pre)), None)
            if hit is not None:
                starts[b["n"]] = hit
    ns = [b["n"] for b in rec["beats"]]
    if ns and ns[0] in starts:
        starts[ns[0]] = 0
    for k, b in enumerate(rec["beats"]):
        n = b["n"]
        if n not in starts:
            continue
        end = None if k == len(ns) - 1 else starts.get(ns[k + 1])
        if k < len(ns) - 1 and end is None:
            continue
        b["word_count"] = (total if end is None else upto(end)) - upto(starts[n])
        if b["word_count"] < 0:
            del b["word_count"]

    if not dry:
        rec_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    print(rid, total, "words;", [(v["id"], v["size"]["screens"], v["words_before"], v["complexity"])
                                  for _, _, _, v in rows])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--dry" in sys.argv)
