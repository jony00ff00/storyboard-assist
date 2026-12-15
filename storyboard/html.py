"""The HTML strip: one row of frames per variation, each frame with its
sketch, role tag, paragraph numbers, text guidance and reference examples."""
from html import escape

from .library import load_tokens
from .sketch import _tok, render

ROLE_FALLBACK_COLOURS = {"scene": 4, "humanise": 1, "explain": 0, "prove": 2, "participate": 3}


def role_colours(tokens):
    """Role tag colours: color.role.<role> when the house has set them,
    otherwise the categorical colours in a fixed order."""
    cats = _tok(tokens, "color.categorical", ["#4E79A7", "#F28E2B", "#59A14F", "#B07AA1", "#9C755F"])
    return {r: _tok(tokens, f"color.role.{r}", cats[i % len(cats)]) for r, i in ROLE_FALLBACK_COLOURS.items()}


CSS = """
body{font-family:%(body)s;color:%(text)s;margin:0;background:#f6f6f4}
header{padding:24px 32px 8px}h1{font-family:%(head)s;font-size:24px;margin:0 0 4px}
.meta{color:%(muted)s;font-size:14px}
section{padding:8px 32px 24px}h2{font-family:%(head)s;font-size:19px;margin:18px 0 4px}
.reason{font-size:14px;color:%(muted)s;margin:0 0 10px}
.strip{display:flex;gap:14px;overflow-x:auto;padding-bottom:10px}
.frame{flex:0 0 280px;background:#fff;border:1px solid #ddd;border-radius:6px;padding:10px;font-size:13px;line-height:1.35}
.frame svg{width:100%%;height:auto;border:1px solid #eee;border-radius:3px;margin:4px 0}
.n{font-weight:600}.paras{color:%(muted)s;font-size:12px}
.tag{display:inline-block;color:#fff;border-radius:3px;padding:1px 6px;font-size:11px;margin-right:4px}
.fn{display:inline-block;border:1px solid #bbb;border-radius:3px;padding:0 5px;font-size:11px;color:%(muted)s}
.guide{background:#fff8e6;border-left:3px solid %(hi)s;padding:4px 6px;margin:6px 0}
.refs{font-size:12px;color:%(muted)s}.refs a{color:inherit}
.needs{font-size:12px}.excerpt{font-family:%(body)s;font-size:12.5px;color:#333;margin:4px 0}
.nov{color:%(muted)s;font-style:italic;font-size:12px;padding:30px 0;text-align:center;border:1px dashed #ddd;border-radius:3px;margin:4px 0}
table{border-collapse:collapse;font-size:13px}td,th{border-bottom:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}
.small{font-size:12px;color:%(muted)s}
.legend span{margin-right:10px}
"""


def render_html(result, tokens=None):
    tokens = tokens or load_tokens()
    rc = role_colours(tokens)
    css = CSS % {
        "body": _tok(tokens, "type.family-body", "Georgia, serif"),
        "head": _tok(tokens, "type.family-headline", "system-ui, sans-serif"),
        "text": _tok(tokens, "color.text", "#1F1F1F"),
        "muted": _tok(tokens, "color.text-muted", "#6B6B6B"),
        "hi": _tok(tokens, "color.highlight", "#D9480F"),
    }
    a = result["article"]
    arch = result["archetype"]
    beats = {b["n"]: b for b in result["beats"]}
    paras = {p["n"]: p for p in a["paragraphs"]}
    h = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Storyboards: {escape(a['title'] or 'article')}</title><style>{css}</style></head><body>"]
    h.append(f"<header><h1>{escape(a['title'] or 'Untitled article')}</h1>")
    sec = f" (secondary: {arch['secondary'].replace('-', ' ')})" if arch.get("secondary") else ""
    h.append(f"<div class='meta'>{a['words']} words, {len(a['paragraphs'])} paragraphs, {len(result['beats'])} beats. Archetype: <b>{arch['main'].replace('-', ' ')}</b>{sec}, confidence {arch['confidence']}. Signals: {escape('; '.join(arch['signals']))}.</div>")
    h.append("<div class='meta legend'>Roles: " + "".join(f"<span><span class='tag' style='background:{c}'>{r}</span></span>" for r, c in rc.items()) + " Sketches are rough on purpose; they use the article's own labels and invent no data.</div></header>")
    for key in ("A", "B", "C"):
        v = result["variations"][key]
        name = {"A": "A: keep the text as written", "B": "B: re-order", "C": "C: rebuild around one central visual"}[key]
        h.append(f"<section><h2>{name}</h2><p class='reason'>{escape(v['reason'])}</p><div class='strip'>")
        for f in v["frames"]:
            b = beats[f["beat"]]
            first = paras[f["paragraphs"][0]]["text"]
            excerpt = first if len(first) < 220 else first[:220].rsplit(" ", 1)[0] + "…"
            pr = f"¶{f['paragraphs'][0]}" + (f"–{f['paragraphs'][-1]}" if len(f["paragraphs"]) > 1 else "")
            h.append(f"<div class='frame'><div><span class='n'>Frame {f['frame']}</span> <span class='paras'>{pr}</span> <span class='fn'>{f['function']}</span></div>")
            if f.get("heading"):
                h.append(f"<div class='small'><b>{escape(f['heading'])}</b></div>")
            if not f["visuals"]:
                h.append("<div class='nov'>text only</div>")
            for vis in f["visuals"]:
                col = rc.get(vis["role"], "#777")
                cont = " (continues)" if vis["continues"] else ""
                central = " · central visual" if vis.get("central") else ""
                h.append(f"<div><span class='tag' style='background:{col}'>{vis['role']}</span><b>{vis['type'].replace('-', ' ')}</b> <span class='small'>{vis['form']}{cont}{central}</span></div>")
                h.append(render(vis, b, tokens, a["title"]))
                h.append(f"<div class='small'>{escape(vis['shows'])}</div>")
                nd = vis["needs"]
                have = f" <b>On hand:</b> {escape(nd['on_hand'])}" if nd.get("on_hand") else ""
                h.append(f"<div class='needs'><b>Needs ({nd['kind']}):</b> {escape(nd['detail'])}.{have}</div>")
                if vis["references"]:
                    refs = "; ".join(f"<a href='{escape(r['url'])}'>{escape(r['publisher'])}</a>: {escape(r['shows'][:80])}" for r in vis["references"])
                    h.append(f"<div class='refs'>Done well in: {refs}</div>")
            h.append(f"<div class='excerpt'>{escape(excerpt)}</div>")
            h.append(f"<div class='guide'><b>Text:</b> {escape(f['text_guidance'])}</div></div>")
        h.append("</div>")
        d = v.get("diff")
        if d and (d["moved"] or d["bridges"] or d["cut_to_caption"]):
            h.append("<h3 style='font-size:15px;margin:10px 0 4px'>Text-order diff</h3><table><tr><th>Change</th><th>Detail</th></tr>")
            for m in d["moved"]:
                h.append(f"<tr><td>Moved ¶{m['paragraphs'][0]}–{m['paragraphs'][-1]}</td><td>frame {m['from_frame']} → {m['to_frame']}: {escape(m['why'])}</td></tr>")
            for br in d["bridges"]:
                h.append(f"<tr><td>Bridge after ¶{br['between_paragraphs'][0]}</td><td>{escape(br['draft'])} <span class='small'>({br['status']})</span></td></tr>")
            for c in d["cut_to_caption"][:12]:
                h.append(f"<tr><td>Cut ¶{c['paragraphs'][0]}–{c['paragraphs'][-1]} to a caption</td><td>{escape(c['caption_from'])}</td></tr>")
            h.append("</table>")
        if v["check"]["repairs"] or v["check"]["problems"]:
            h.append("<p class='small'>Rule check: " + escape("; ".join([r["fix"] + f" (¶{r['paragraph']})" for r in v["check"]["repairs"]] + [p["note"] for p in v["check"]["problems"]])) + "</p>")
        h.append("</section>")
    h.append("<section><h2>Audit (shared by all three)</h2><table><tr><th>Issue</th><th>Note</th></tr>")
    for it in result["audit"]:
        h.append(f"<tr><td>{escape(it['tag'])}</td><td>{escape(it['note'])}</td></tr>")
    h.append("</table><h2>Closest reference articles</h2><table><tr><th>Article</th><th>Models</th><th>Lesson</th></tr>")
    for r in result["references"]:
        h.append(f"<tr><td><a href='{escape(r['url'])}'>{escape(r['publisher'])}: {escape(r['title'])}</a></td><td>{r['models_variation']}</td><td>{escape(r['lesson'])}</td></tr>")
    h.append("</table>")
    tn = result["tokens_needed"]
    if tn["missing"]:
        h.append("<h2>Tokens needing a decision</h2><table><tr><th>Token</th><th>Needed for</th><th>Suggested</th></tr>")
        for t in tn["missing"]:
            h.append(f"<tr><td>{escape(t['token'])}</td><td>{escape(t['needed_for'])}</td><td>{escape(t['suggested'])}</td></tr>")
        h.append("</table>")
    h.append(f"<p class='small'>{len(tn['undecided_used_with_fallback'])} style tokens are undecided and drew with their neutral fallback. Engine {escape(result['engine']['version'])}, {escape(result['engine']['mode'])}.</p></section></body></html>")
    return "".join(h)
