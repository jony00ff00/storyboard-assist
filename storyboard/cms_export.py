"""Export a storyboard as a Node CMS project (docs/node-cms-integration-plan.md,
phases 3 and 4): the writer's article as the Document Source, and for each version
exported (A, B and C) a row of Selector + Snippet nodes that put the kit's
placeholder figures, and C's signposts, at the paragraphs the storyboard
chose, ending in an Output per version.

Placement follows the storyboard's HTML export (storyboard/html.py): a frame's
visuals go after its last paragraph; C's summary visual goes after the
opening, and each marked section's signpost before its first paragraph.
Version B first moves text (phase 4): each kept move takes its paragraphs
out and puts them before the first paragraph of the frame that follows in B's
order, then the drafted bridge goes before the moved text. Section headings
stay where they were, as in the HTML export.
Rejected suggestions and moves are left out, and a chosen option replaces the
suggestion's kind. A rejected C summary means no summary and no signposts.
"""
import base64
import re
from html import escape

from . import cms_project, kit
from .sketch import render

VERSIONS = ("A", "B", "C")


def article_html(article):
    """The article as the CMS reads it: a headline, standfirst, section headings and paragraphs."""
    out = []
    if article.get("title"):
        out.append(f"<h1>{escape(article['title'])}</h1>")
    if article.get("standfirst"):
        out.append(f"<p class=\"standfirst\">{escape(article['standfirst'])}</p>")
    for p in article["paragraphs"]:
        tag = "h2" if p["heading"] else "p"
        out.append(f"<{tag} id=\"sb-p{p['n']}\">{escape(p['text'])}</{tag}>")
    return "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>" + escape(article.get("title") or "Article") + "</title></head><body>\n" + "\n".join(out) + "\n</body></html>\n"


def patterns(article):
    """How to find each paragraph: a text pattern that matches it alone (its
    first words, more of them when another paragraph starts the same way), so
    it still finds the paragraph when the writer's new file replaces the
    exported one. A paragraph that repeats another word for word gets its id
    instead (sb-p<n>, a CSS selector), since no text can tell them apart."""
    texts = {p["n"]: p["text"] for p in article["paragraphs"]}
    norm = {n: " ".join(re.findall(r"\w+", t)).lower() for n, t in texts.items()}
    out = {}
    for n, t in texts.items():
        words = 12
        while True:
            pat = cms_project.paragraph_pattern(t, words)
            rx = re.compile(pat.replace(r"^\W*", "").replace(r"\W+", " "), re.I)
            hits = [m for m, s in norm.items() if rx.match(s)]
            if hits == [n] or words >= 80 or len(re.findall(r"\w+", t)) <= words:
                break
            words += 8
        out[n] = pat if hits == [n] else {"css": f"#sb-p{n}"}
    return out


def _state(dec, key):
    return (dec.get(key) or {}).get("state", "open")


def _option(dec, k, f, v):
    try:
        i = int((dec.get(f"{k}:o:{v['id']}@{f['beat']}") or {}).get("note") or 0)
    except ValueError:
        i = 0
    opts = v.get("options") or []
    return opts[i] if 0 < i < len(opts) else (opts[0] if opts else {})


def _sketch(vis, beat, tokens, title):
    try:
        svg = render(vis, beat, tokens, title)
    except Exception:  # a sketch is a nicety; the figure still says what it shows
        return ""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()


def _params(k, f, v, o, beat, tokens, title, sketches):
    vis = dict(v, type=o.get("type", v["type"]), form=o.get("form", v["form"]), shows=o.get("shows", v["shows"]))
    needs = o.get("needs") or v.get("needs") or {}
    refs = o.get("references") or v.get("references") or []
    return vis["type"], {
        "kind": vis["type"].replace("-", " ") + ("" if vis["form"] == "static" else f" ({vis['form']})"),
        "role": v["role"],
        "shows": vis["shows"],
        "claim": v.get("claim") or "",
        "needs": needs.get("detail", "") + (f" On hand: {needs['on_hand']}." if needs.get("on_hand") else ""),
        "refs": "; ".join(f"{r['publisher']}, {r['title']}" for r in refs[:3]),
        "sketch": _sketch(vis, beat, tokens, title) if sketches else "",
        "suggestion": f"{k}:v:{v['id']}@{f['beat']}",
    }


def placements(result, k, dec=None, tokens=None, sketches=True):
    """The placements for version k, in the order the CMS applies them."""
    dec = dec or {}
    a, V = result["article"], result["variations"][k]
    pat = patterns(a)
    beats = {b["n"]: b for b in result["beats"]}
    snip = kit.cms_snippets()
    title = a.get("title") or ""
    lead = None
    if k == "C":
        if V.get("offered") is False:
            return []
        cf = next((f for f in V["frames"] if any(v.get("lead") or v["central"] for v in f["visuals"])), None)
        if cf:
            cv = next(v for v in cf["visuals"] if v.get("lead") or v["central"])
            if _state(dec, f"C:v:{cv['id']}@{cf['beat']}") != "rejected":
                lead = (cf, cv)
    after, before = {}, {}  # paragraph -> placements
    if lead:
        cf, cv = lead
        P = V["plan"]
        kind, prm = _params(k, cf, cv, _option(dec, k, cf, cv), cv.get("sketch_beat") or beats[cf["beat"]], tokens, title, sketches)
        prm.update(summary=P["summary"].get("caption", ""), markers=", ".join(f"{x['marker']} {x['title']}" for x in P["sections"]))
        after.setdefault(P["opening"][-1], []).append({"name": f"Summary visual: {kind.replace('-', ' ')}", "snippet": "sb-summary@1", "params": prm})
        for x in P["sections"]:
            before.setdefault(x["before_paragraph"], []).append({"name": f"Signpost {x['marker']}", "snippet": "sb-signpost@1",
                                                                 "params": {"text": x["signpost"], "suggestion": f"C:s:{x['marker']}"}})
    for f in V["frames"]:
        last = f["paragraphs"][-1]
        for v in f["visuals"]:
            if v["continues"] or (k == "C" and (v.get("lead") or v["central"])):
                continue
            if _state(dec, f"{k}:v:{v['id']}@{f['beat']}") == "rejected":
                continue
            kind, prm = _params(k, f, v, _option(dec, k, f, v), beats[f["beat"]], tokens, title, sketches)
            if v.get("callback") and lead:
                prm["marker"] = str(v.get("marker") or "")
                ref = "sb-detail@1"
                name = f"Detail {v.get('marker')}: {kind.replace('-', ' ')}"
            else:
                ref = snip.get(kind, "sb-diagram@1")
                name = f"{v['role'].capitalize()}: {kind.replace('-', ' ')}"
            after.setdefault(last, []).append({"name": name, "snippet": ref, "params": prm})
    out = _moves(result, dec, pat, before) if k == "B" else []
    for p in a["paragraphs"]:
        n = p["n"]
        # Each node adds right next to the paragraph, so several after one paragraph go in reverse to keep their order.
        for x in before.get(n, []):
            out.append(dict(x, pattern=pat[n], name=f"{x['name']} (before ¶{n})"))
        for x in reversed(after.get(n, [])):
            out.append(dict(x, pattern=pat[n], name=f"{x['name']} (after ¶{n})"))
    return out


def _moves(result, dec, pat, before):
    """Version B's moves, as move steps, and its drafted bridges (added to
    `before`). Moves run from the last in B's order to the first, so each new
    place is found next to text that is already where B puts it."""
    B = result["variations"]["B"]
    original = [b["n"] for b in result["beats"]]
    by_beat = {f["beat"]: f for f in B["frames"]}
    order = [f["beat"] for f in B["frames"]]
    for i, m in enumerate((B.get("diff") or {}).get("moved", [])):
        if _state(dec, f"B:m:{i}") != "rejected":
            continue
        b = next((f["beat"] for f in B["frames"] if f["paragraphs"][0] == m["paragraphs"][0]), None)
        if b is None or b not in original:
            continue
        order.remove(b)  # a rejected move goes back to where it was, as in the HTML export
        k = original.index(b)
        order.insert(0 if k == 0 else order.index(original[k - 1]) + 1, b)
    frames = [by_beat[b] for b in order]
    bridges = (B.get("diff") or {}).get("bridges", [])
    steps = []
    for i, m in enumerate((B.get("diff") or {}).get("moved", [])):
        if _state(dec, f"B:m:{i}") == "rejected":
            continue
        ps = m["paragraphs"]
        at = next((j for j, f in enumerate(frames) if f["paragraphs"][0] == ps[0]), None)
        if at is None:
            continue
        if at + 1 < len(frames):
            to, place = frames[at + 1]["paragraphs"][0], "before"
        elif at > 0:
            to, place = frames[at - 1]["paragraphs"][-1], "after"
        else:
            continue
        pats = [pat[n] for n in ps]
        mixed = any(isinstance(x, dict) for x in pats)
        steps.append((at, {"name": f"¶{ps[0]}{'–' + str(ps[-1]) if len(ps) > 1 else ''} ({m.get('why', 'moved')})",
                           "move": [{"css": f"#sb-p{n}"} for n in ps] if mixed else pats, "to": pat[to], "to_name": f"¶{to}", "place": place,
                           "paragraphs": ps, "anchor": to, "key": f"B:m:{i}"}))
        br = next((x for x in bridges if x.get("before_paragraph") == ps[0] and x.get("draft")), None)
        if br:
            before.setdefault(ps[0], []).append({"name": "Bridge", "snippet": "sb-bridge@1", "params": {"text": br["draft"], "suggestion": f"B:b:{i}"}})
    return [st for _, st in sorted(steps, key=lambda t: -t[0])]


def export(result, decisions=None, tokens=None, versions=VERSIONS, sketches=True):
    """The project file (a dict) for the given versions; a version C that
    isn't offered is left out."""
    a = result["article"]
    chains = []
    for k in versions:
        if k == "C" and result["variations"]["C"].get("offered") is False:
            continue
        name = {"A": "Version A: your text, visuals added", "B": "Version B: re-ordered", "C": "Version C: lead with one summary visual"}[k]
        chains.append({"name": name, "prefix": f"{k.lower()}-", "placements": placements(result, k, decisions, tokens, sketches)})
    slug = re.sub(r"[^\w-]+", "-", a.get("title") or "article").strip("-").lower()[:60] or "article"
    return cms_project.project({"id": "article", "name": f"{slug}.html", "data": article_html(a)}, chains, cms_project.library())
