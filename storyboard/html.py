"""The HTML export: the same inline view as the app. Each version is one
article column with its proposed visuals as figures at their spot and the
text changes marked (green added, red cut). The writer's decisions, when
given, are applied: rejected suggestions drop out, the chosen option is
drawn, and each figure says whether it was accepted."""
from html import escape

from .library import load_tokens
from .sketch import _tok, render

ROLE_FALLBACK_COLOURS = {"scene": 4, "humanise": 1, "explain": 0, "prove": 2, "participate": 3}
VAR_NAMES = {"A": "A: keep your text, add visuals", "B": "B: re-order", "C": "C: rebuild around one central visual"}


def role_colours(tokens):
    """Role tag colours: color.role.<role> when the house has set them,
    otherwise the categorical colours in a fixed order."""
    cats = _tok(tokens, "color.categorical", ["#4E79A7", "#F28E2B", "#59A14F", "#B07AA1", "#9C755F"])
    return {r: _tok(tokens, f"color.role.{r}", cats[i % len(cats)]) for r, i in ROLE_FALLBACK_COLOURS.items()}


CSS = """
*{box-sizing:border-box}
body{font-family:%(head)s;color:%(text)s;margin:0;background:#f4f3ef}
header{max-width:760px;margin:0 auto;padding:24px 20px 4px}
header h1{font-size:15px;font-weight:600;margin:0 0 4px;color:%(muted)s}
.meta{color:%(muted)s;font-size:13px;margin:2px 0}
nav.vers{max-width:760px;margin:8px auto 0;padding:0 20px;display:flex;gap:8px;flex-wrap:wrap}
nav.vers a{border:1px solid #ccc;border-radius:16px;padding:3px 12px;font-size:13px;color:inherit;text-decoration:none;background:#fff}
section.version{max-width:760px;margin:22px auto 34px;padding:0 20px;page-break-before:always}
section.version:first-of-type{page-break-before:auto}
h2.vname{font-size:20px;margin:0 0 4px}
.reason{font-size:14px;color:%(muted)s;margin:0 0 6px}
.counts{font-size:13px;margin:0 0 10px}
.paper{background:#fff;border:1px solid #e2e0da;border-radius:6px;padding:28px 36px}
.atitle{font-family:%(body)s;font-size:28px;line-height:1.2;margin:0 0 8px}
.stand{font-family:%(body)s;font-size:17px;color:%(muted)s;margin:0 0 18px}
.ap{font-family:%(body)s;font-size:17px;line-height:1.6;margin:0 0 14px}
.ah{font-family:%(head)s;font-size:19px;margin:22px 0 8px}
.plabel{font-size:12px;color:%(muted)s;margin:10px 0 2px}
.ins{background:#e3f6e5;color:#1e6b2a;text-decoration:none}
.del{background:#fde8e8;color:#9b1c1c;text-decoration:line-through}
.hcut{font-family:%(head)s;font-size:16px;margin:12px 0 6px}
figure.fig{margin:16px -12px 22px;border:1px solid #e2e0da;border-radius:6px;background:#fbfaf7;break-inside:avoid}
figure.fig.central{border:2px solid %(hi)s}
.fighead{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:8px 12px;font-size:13px;border-bottom:1px solid #eee}
.num{display:inline-block;min-width:20px;height:20px;border-radius:10px;background:%(text)s;color:#fff;font-size:11px;text-align:center;line-height:20px}
.tag{display:inline-block;color:#fff;border-radius:3px;padding:1px 6px;font-size:11px}
.claude{background:#6b4fbb}.overview{background:#0b7285}
.st{margin-left:auto;font-size:12px;color:%(muted)s}.st.acc{color:#2b8a3e;font-weight:600}
.opts{font-size:12px;color:%(muted)s;padding:6px 12px 0}
.sk{padding:8px 12px;text-align:center}.sk svg{max-width:100%%;height:auto}
.figbody{padding:0 12px 10px;font-size:13px;line-height:1.45}
.figbody p{margin:4px 0}
.refs{font-size:12px;color:%(muted)s}.refs a{color:inherit}
.step{display:flex;gap:14px;margin:10px 0 16px;align-items:flex-start;break-inside:avoid}
.stepsk{flex:0 0 220px}.stepsk svg{width:100%%;height:auto;border:1px solid #eee;border-radius:4px}
.steph{font-size:12px;color:%(muted)s;margin-bottom:4px}
.stepcap{font-family:%(body)s;font-size:16px;line-height:1.5;margin:0}
.stepsrc{font-family:%(body)s;font-size:14px;line-height:1.5;margin-top:4px}
.ghost{border:1px dashed #ccc;border-radius:4px;padding:6px 10px;font-size:13px;color:%(muted)s;margin:8px 0 14px}
.rej{font-size:12px;color:%(muted)s;margin:6px 0 12px;font-style:italic}
.about{max-width:760px;margin:0 auto 40px;padding:0 20px;font-size:13px}
table{border-collapse:collapse;font-size:13px}td,th{border-bottom:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}
.small{font-size:12px;color:%(muted)s}
@media print{body{background:#fff}nav.vers{display:none}.paper{border:0;padding:0}}
"""


def render_html(result, tokens=None, decisions=None):
    tokens = tokens or load_tokens()
    dec = decisions or {}
    rc = role_colours(tokens)
    css = CSS % {
        "body": _tok(tokens, "type.family-body", "Georgia, serif"),
        "head": _tok(tokens, "type.family-headline", "system-ui, sans-serif"),
        "text": _tok(tokens, "color.text", "#1F1F1F"),
        "muted": _tok(tokens, "color.text-muted", "#6B6B6B"),
        "hi": _tok(tokens, "color.highlight", "#D9480F"),
    }
    a = result["article"]
    title = a["title"] or "Untitled article"
    h = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Storyboards: {escape(title)}</title><style>{css}</style></head><body>"]
    h.append(f"<header><h1>Storyboards for “{escape(title)}”</h1>{_meta(result)}")
    h.append("<div class='meta'>Roles: " + " ".join(f"<span class='tag' style='background:{c}'>{r}</span>" for r, c in rc.items()) + " · <span class='ins'>added text</span> <span class='del'>cut text</span> · Sketches are rough on purpose and invent no data.</div></header>")
    h.append("<nav class='vers'>" + "".join(f"<a href='#v{k}'>{escape(VAR_NAMES[k])}</a>" for k in "ABC") + "</nav>")
    for k in "ABC":
        h.append(_Version(result, k, dec, tokens, rc).html())
    h.append(_about(result))
    h.append("</body></html>")
    return "".join(h)


def _meta(result):
    a, arch = result["article"], result["archetype"]
    st = arch["main"].replace("-", " ")
    if arch.get("source") == "model":
        how = f"chosen by Claude (the rules said {arch['rules_main'].replace('-', ' ')})"
    elif arch.get("source"):
        how = "Claude and the rules agree"
    else:
        how = f"confidence {arch['confidence']}"
    return f"<div class='meta'>{a['words']} words · {len(a['paragraphs'])} paragraphs · {len(result['beats'])} sections · story type <b>{escape(st)}</b>, {escape(how)}</div>"


class _Version:
    def __init__(self, result, k, dec, tokens, rc):
        self.R, self.k, self.dec, self.tokens, self.rc = result, k, dec, tokens, rc
        self.a = result["article"]
        self.V = result["variations"][k]
        self.paras = {p["n"]: p for p in self.a["paragraphs"]}
        self.beats = {b["n"]: b for b in result["beats"]}
        self.counter = 0

    def state(self, key):
        return (self.dec.get(key) or {}).get("state", "open")

    def chosen(self, f, v):
        try:
            n = int((self.dec.get(f"{self.k}:o:{v['id']}@{f['beat']}") or {}).get("note") or 0)
        except ValueError:
            n = 0
        return n if 0 < n < len(v.get("options") or []) else 0

    def para(self, n, pre="", label=""):
        x = self.paras.get(n)
        if not x:
            return ""
        if x["heading"]:
            return f"<h3 class='ah'>{escape(x['text'])}</h3>"
        lab = f"<div class='plabel'>{label}</div>" if label else ""
        return f"{lab}<p class='ap'>{pre}{escape(x['text'])}</p>"

    def figure(self, f, v, central=False):
        key = f"{self.k}:v:{v['id']}@{f['beat']}"
        st = self.state(key)
        self.counter += 1
        n = self.counter
        if st == "rejected":
            return f"<div class='rej'>{n}. Rejected: {escape(v['type'].replace('-', ' '))}{escape((': ' + self.dec[key]['note']) if self.dec[key].get('note') else '')}.</div>"
        oi = self.chosen(f, v)
        o = (v.get("options") or [{}])[oi] if v.get("options") else {}
        vis = dict(v, type=o.get("type", v["type"]), form=o.get("form", v["form"]), shows=o.get("shows", v["shows"]))
        nd = o.get("needs") or v["needs"]
        refs = o.get("references") or v["references"]
        col = self.rc.get(v["role"], "#777")
        steps = f", {v['steps']} steps" if v.get("steps", 1) > 1 and not central else ""
        spine = ", the spine of the story" if central else ""
        claude = ("<span class='tag claude'>Claude</span>" if v.get("model") else "") + ("<span class='tag overview'>Overview</span>" if v.get("summary") else "")
        status = "<span class='st acc'>Accepted</span>" if st == "accepted" else "<span class='st'>Suggested</span>"
        out = [f"<figure class='fig{' central' if central else ''}'><div class='fighead'><span class='num'>{n}</span><span class='tag' style='background:{col}'>{escape(v['role'])}</span>{claude}<b>{escape(vis['type'].replace('-', ' ').capitalize())}</b><span class='small'>{escape(vis['form'])}{steps}{spine}</span>{status}</div>"]
        if len(v.get("options") or []) > 1:
            names = [x["type"].replace("-", " ") + (" (chosen)" if i == oi else "") for i, x in enumerate(v["options"])]
            out.append(f"<div class='opts'>Options that fit here: {escape(', '.join(names))}</div>")
        out.append(f"<div class='sk'>{render(vis, self.beats[f['beat']], self.tokens, self.a['title'])}</div><div class='figbody'>")
        out.append(f"<p><b>Shows:</b> {escape(vis['shows'])}</p>")
        have = f" <b>On hand:</b> {escape(nd['on_hand'])}" if nd.get("on_hand") else ""
        out.append(f"<p><b>Needs:</b> {escape(nd.get('detail', ''))}.{have}</p>")
        if v.get("model_why"):
            out.append(f"<p><b>Claude suggested it.</b> {escape(v['model_why'])}</p>")
        if refs:
            out.append("<p class='refs'>Done well in: " + "; ".join(f"<a href='{escape(r['url'])}'>{escape(r['publisher'])}</a> ({escape(r['shows'][:90])})" for r in refs[:3]) + "</p>")
        out.append("</div></figure>")
        return "".join(out)

    def article_ab(self):
        k, R = self.k, self.R
        frames = self.V["frames"]
        original = [b["n"] for b in R["beats"]]
        moves = []
        if k == "B":
            for i, m in enumerate(self.V.get("diff", {}).get("moved", [])):
                b = next((x["n"] for x in R["beats"] if x["paragraphs"][0] == m["paragraphs"][0]), None)
                if b is not None:
                    moves.append((b, m, f"B:m:{i}"))
        live = {b: (m, key) for b, m, key in moves if self.state(key) != "rejected"}
        order = [f["beat"] for f in frames]
        for b, m, key in moves:  # a rejected move goes back to where it was
            if b in live:
                continue
            order.remove(b)
            prev = original[original.index(b) - 1] if original.index(b) else None
            order.insert(0 if prev is None else order.index(prev) + 1, b)
        by_beat = {f["beat"]: f for f in frames}
        bridges = (self.V.get("diff") or {}).get("bridges", []) if k == "B" else []
        out, last_heading = [], None
        for b in order:
            f = by_beat[b]
            mv = live.get(b)
            first = f["paragraphs"][0]
            heads = [p["n"] for p in self.a["paragraphs"] if p["heading"] and p["n"] < first and not any(not y["heading"] and p["n"] < y["n"] < first for y in self.a["paragraphs"])]
            for hn in heads:
                if hn != last_heading and not mv:
                    out.append(self.para(hn))
                    last_heading = hn
            for j, n in enumerate(f["paragraphs"]):
                pre, label = "", ""
                if mv and j == 0:
                    br = next((x for x in bridges if x.get("before_paragraph") == n and x.get("draft")), None)
                    if br:
                        pre = f"<span class='ins'>{escape(br['draft'])}</span> "
                    label = f"Moved: {escape(mv[0]['why'])}"
                out.append(self.para(n, pre, label))
            for v in f["visuals"]:
                if not v["continues"]:
                    out.append(self.figure(f, v))
            if k == "B":
                for mb, m, key in moves:
                    if mb in live and original.index(mb) and original[original.index(mb) - 1] == b:
                        out.append(f"<div class='ghost'>¶{m['paragraphs'][0]}{'–' + str(m['paragraphs'][-1]) if len(m['paragraphs']) > 1 else ''} was here. {escape(m['why'])}.</div>")
        return "".join(out)

    def article_c(self):
        C, a = self.V, self.a
        everything = "".join(self.para(p["n"]) for p in a["paragraphs"])
        if C.get("offered") is False:
            return f"<div class='ghost'><b>C isn't offered for this article.</b> {escape(C['reason'])}</div>{everything}"
        cf = next((f for f in C["frames"] if any(v["central"] for v in f["visuals"])), None)
        if cf is None:
            return everything
        cv = next(v for v in cf["visuals"] if v["central"])
        if self.state(f"C:v:{cv['id']}@{cf['beat']}") == "rejected":
            return self.figure(cf, cv, central=True) + everything
        P = C["plan"]
        out = ["<div class='plabel'>Your opening, kept as written</div>"] + [self.para(n) for n in P["opening"]]

        def extras(beat):
            return [self.figure(f, v) for f in C["frames"] if f["beat"] == beat for v in f["visuals"] if not v["central"] and not v["continues"]]

        first_beat = self.R["beats"][0]["n"]
        if not any(s["beat"] == first_beat for s in P["steps"]):
            out += extras(first_beat)
        out.append(self.figure(cf, cv, central=True))
        oi = self.chosen(cf, cv)
        o = (cv.get("options") or [{}])[oi] if cv.get("options") else {}
        for s in P["steps"]:
            heads = [h for h in P["headings_cut"] if s["replaces"] and s["replaces"][0] - 3 < h < s["replaces"][0] and not any(not y["heading"] and h < y["n"] < s["replaces"][0] for y in a["paragraphs"])]
            out += [f"<div class='hcut del'>{escape(self.paras[h]['text'])}</div>" for h in heads]
            sf = next((f for f in C["frames"] if f["beat"] == s["beat"]), cf)
            sv = next((v for v in sf["visuals"] if v["central"]), cv)
            vis = dict(sv, type=o.get("type", sv["type"]), form=o.get("form", sv["form"]))
            sk = render(vis, self.beats[s["beat"]], self.tokens, a["title"])
            src = ""
            if s["replaces"]:
                what = "paragraph" if len(s["replaces"]) == 1 else f"{len(s['replaces'])} paragraphs"
                src = f"<div class='small'>Replaces your {what}:</div><div class='stepsrc'>" + " ".join(f"<span class='del'>{escape(self.paras[n]['text'])}</span>" for n in s["replaces"]) + "</div>"
            out.append(f"<div class='step'><div class='stepsk'>{sk}</div><div><div class='steph'>Step {s['step']} of {len(P['steps'])} · {escape(s['title'])}</div><p class='stepcap'><span class='ins'>{escape(s['caption'])}</span></p>{src}</div></div>")
            out += extras(s["beat"])
        if P["ending"]:
            heads = [x for x in P["headings_cut"] if x < P["ending"][0] and not any(not y["heading"] and x < y["n"] < P["ending"][0] for y in a["paragraphs"])]
            out += [f"<div class='hcut del'>{escape(self.paras[x]['text'])}</div>" for x in heads]
            out.append("<div class='plabel'>Your ending, kept as written</div>")
            out += [self.para(n) for n in P["ending"]]
        return "".join(out)

    def text_line(self):
        if self.k == "A":
            return "No changes to your text"
        if self.k == "B":
            d = self.V.get("diff") or {}
            m, b = len(d.get("moved", [])), len([x for x in d.get("bridges", []) if x.get("draft")])
            return f"{m} move{'s' if m != 1 else ''}{f' and {b} drafted bridge sentence' + ('s' if b != 1 else '') if b else ''}; no other changes" if m else "No changes: B found no better order for this article"
        if self.V.get("offered") is False:
            return "C isn't offered for this article"
        P = self.V["plan"]
        return f"{len(P['steps'])} sections become step captions (drafts), {len(P['headings_cut'])} heading{'s' if len(P['headings_cut']) != 1 else ''} cut, opening{' and ending' if P['ending'] else ''} kept"

    def html(self):
        a = self.a
        body = self.article_c() if self.k == "C" else self.article_ab()
        ids = {v["id"] for f in self.V["frames"] for v in f["visuals"]}
        lim = self.V.get("limit") or {}
        vl = f"{len(ids)} visual{'s' if len(ids) != 1 else ''}." if ids else "No visuals: nothing in this text needs one."
        if lim.get("dropped"):
            vl += f" {len(lim['dropped'])} weaker one{'s were' if len(lim['dropped']) != 1 else ' was'} left out (the limit is {lim['max']})."
        stand = f"<p class='stand'>{escape(a['standfirst'])}</p>" if a.get("standfirst") else ""
        return (f"<section class='version' id='v{self.k}'><h2 class='vname'>{escape(VAR_NAMES[self.k])}</h2>"
                f"<p class='reason'>{escape(self.V['reason'])} {escape(vl)}</p><div class='counts'><b>Your text:</b> {escape(self.text_line())}</div>"
                f"<article class='paper'><h1 class='atitle'>{escape(a['title'] or 'Untitled article')}</h1>{stand}{body}</article></section>")


def _about(result):
    h = ["<div class='about'><h3>Audit</h3>"]
    if result["audit"]:
        h.append("<table><tr><th>Issue</th><th>Note</th></tr>" + "".join(f"<tr><td>{escape(it['tag'])}</td><td>{escape(it['note'])}</td></tr>" for it in result["audit"]) + "</table>")
    else:
        h.append("<p class='small'>No issues.</p>")
    h.append("<h3>Closest reference articles</h3><table><tr><th>Article</th><th>Models</th><th>Lesson</th></tr>")
    h += [f"<tr><td><a href='{escape(r['url'])}'>{escape(r['publisher'])}: {escape(r['title'])}</a></td><td>{escape(str(r['models_variation']))}</td><td>{escape(r['lesson'])}</td></tr>" for r in result["references"]]
    h.append("</table>")
    tn = result["tokens_needed"]
    h.append(f"<p class='small'>{len(tn['missing'])} style tokens need a decision; {len(tn['undecided_used_with_fallback'])} are undecided and drew with neutral fallbacks. Engine {escape(result['engine']['version'])}, {escape(result['engine']['mode'])}.</p></div>")
    return "".join(h)
