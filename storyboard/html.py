"""The HTML export: the same inline view as the app. Each version is one
article column with its proposed visuals as figures at their spot and the
text changes marked (green added, red cut). The writer's decisions, when
given, are applied: rejected suggestions drop out, the chosen option is
drawn, and each figure says whether it was accepted."""
from html import escape

from .library import load_tokens
from .sketch import _tok, render

ROLE_FALLBACK_COLOURS = {"scene": 4, "humanise": 1, "explain": 0, "prove": 2, "participate": 3}
VAR_NAMES = {"A": "A: keep your text, add visuals", "B": "B: re-order", "C": "C: lead with one summary visual"}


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
.mk{display:inline-block;min-width:18px;height:18px;border-radius:9px;background:%(hi)s;color:#fff;font:700 11px/18px system-ui,sans-serif;text-align:center;margin-right:2px}
.leadcap{font-family:%(body)s;font-size:15px;line-height:1.5}
.markers{font-size:13px;margin:4px 0 6px;padding-left:22px}
.ghost{border:1px dashed #ccc;border-radius:4px;padding:6px 10px;font-size:13px;color:%(muted)s;margin:8px 0 14px}
.rej{font-size:12px;color:%(muted)s;margin:6px 0 12px;font-style:italic}
.about{max-width:760px;margin:0 auto 40px;padding:0 20px;font-size:13px}
table{border-collapse:collapse;font-size:13px}td,th{border-bottom:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}
.small{font-size:12px;color:%(muted)s}
.dev{--ink:#17181a;--soft:#5b5e63;--hull:#e6e7e8;--empty:#a3a6ab;--hi:#1b62d1;--water:#cfe0f7;--bg:#fff;background:#fff;border-bottom:1px solid #eee;padding:14px}
.dev h3{font-size:18px;margin:0 0 10px}.dev svg{display:block;width:100%%;max-width:560px;height:auto;margin:0 auto}
.dev .layer{opacity:0;transition:opacity .6s ease}.dev .layer.on{opacity:1}.dev svg.phone,.printstep{display:none}.devcap{font-size:14px;margin:10px 0 0}
.devstage{position:sticky;top:0;background:#fff;z-index:2;padding:10px 0 12px;border-bottom:1px solid #eee}
.devstep{min-height:58vh;padding-top:24px}.devstep:last-child{min-height:34vh}.devstep p{font-family:%(body)s;font-size:17px;line-height:1.6;margin:0}
.devstep small{display:block;font:600 13px/1.5 system-ui,sans-serif;color:var(--hi)}
@media(max-width:699px){.dev svg.wide{display:none}.dev svg.phone{display:block}.devstage svg{max-height:46vh}}
@media print{.devstage{position:static;border:0}.devscroll .devart{display:none}.printstep{display:block}.printstep svg{max-width:380px;margin:0}.devstep{min-height:0!important;break-inside:avoid}}
@media print{body{background:#fff}nav.vers{display:none}.paper{border:0;padding:0}}
"""


def render_html(result, tokens=None, decisions=None, developed=None):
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
        h.append(_Version(result, k, dec, tokens, rc, developed or {}).html())
    h.append(_about(result))
    if any(d["scroll"] for d in (developed or {}).values()):
        h.append(f"<script>{SCROLL_JS}</script>")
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


SCROLL_JS = """
const steps = () => { for (const el of document.querySelectorAll('.devscroll')) {
  const line = el.querySelector('.devstage').getBoundingClientRect().bottom + innerHeight * .22;
  let now = 1;
  for (const s of el.querySelectorAll('.devstep')) if (s.querySelector('p').getBoundingClientRect().top < line) now = +s.dataset.step;
  for (const g of el.querySelectorAll('.devart .layer')) g.classList.toggle('on', g.dataset.steps.split(' ').includes(String(now)));
} };
addEventListener('scroll', steps, {passive: true}); addEventListener('resize', steps); steps();
"""


def _marked(parts):
    return "".join(escape(p) if isinstance(p, str) else f"<span class='ins'>{escape(p['add'])}</span>" if "add" in p else f"<span class='del'>{escape(p['cut'])}</span>" for p in parts)


def _developed(d):
    """A developed visual in place of its sketch. A scroll really scrolls; on paper it is a drawing for each step."""
    art = f"<div class='devart'>{d['wide']}{d['phone']}</div>"
    if not d["scroll"]:
        return f"<div class='dev'><h3>{escape(d['title'])}</h3>{art}<p class='devcap'>{escape(d['caption'])}</p></div>"
    steps = "".join(f"<div class='devstep' data-step='{s['n']}'><div class='printstep'>{s['drawing']}</div><p><small>Step {s['n']}. {escape(s['label'])}</small>{_marked(s['parts'])}</p></div>" for s in d["steps"])
    return f"<div class='dev devscroll'><div class='devstage'><h3>{escape(d['title'])}</h3>{art}</div>{steps}</div>"


class _Version:
    def __init__(self, result, k, dec, tokens, rc, developed):
        self.R, self.k, self.dec, self.tokens, self.rc = result, k, dec, tokens, rc
        self.a = result["article"]
        self.V = result["variations"][k]
        self.paras = {p["n"]: p for p in self.a["paragraphs"]}
        self.beats = {b["n"]: b for b in result["beats"]}
        self.counter = 0
        self.fits, self.over = {}, {}  # Text changes, and paragraphs a developed scroll reads out: {n: figure or ""}.
        self.made = {}
        for f in self.V["frames"]:
            for v in f["visuals"]:
                d = None if v["continues"] or self.state(f"{k}:v:{v['id']}@{f['beat']}") == "rejected" else developed.get(f"{k}:v:{v['id']}@{f['beat']}#{self.chosen(f, v)}")
                if d:
                    self.made[v["id"], f["beat"]] = d
                    if k != "A":
                        self.fits.update(d["fit"])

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
        return f"{lab}<p class='ap'>{pre}{_marked(self.fits.get(str(n), [x['text']]))}</p>"

    def section(self, f):
        """(a developed scroll that stands in place of some paragraphs, those paragraphs)"""
        for v in f["visuals"]:
            d = self.made.get((v["id"], f["beat"]))
            if d and d["covered"] and not v["continues"] and not v.get("central"):
                return v, d["covered"]
        return None, []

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
        spine = ", the summary the story flows from" if central else (f", detail of marker {v['marker']}" if v.get("marker") else "")
        claude = ("<span class='tag claude'>Claude</span>" if v.get("model") else "") + ("<span class='tag overview'>Overview</span>" if v.get("summary") else "")
        status = "<span class='st acc'>Accepted</span>" if st == "accepted" else "<span class='st'>Suggested</span>"
        out = [f"<figure class='fig{' central' if central else ''}'><div class='fighead'><span class='num'>{n}</span><span class='tag' style='background:{col}'>{escape(v['role'])}</span>{claude}<b>{escape(vis['type'].replace('-', ' ').capitalize())}</b><span class='small'>{escape(vis['form'])}{steps}{spine}</span>{status}</div>"]
        if len(v.get("options") or []) > 1:
            names = [x["type"].replace("-", " ") + (" (chosen)" if i == oi else "") for i, x in enumerate(v["options"])]
            out.append(f"<div class='opts'>Options that fit here: {escape(', '.join(names))}</div>")
        dev = self.made.get((v["id"], f["beat"]))
        out.append((_developed(dev) + "<div class='figbody'>") if dev else f"<div class='sk'>{render(vis, v.get('sketch_beat') or self.beats[f['beat']], self.tokens, self.a['title'])}</div><div class='figbody'>")
        out.append(f"<p><b>Shows:</b> {escape(vis['shows'])}</p>")
        if central and self.V.get("plan", {}).get("summary"):
            P = self.V["plan"]
            out.append(f"<p class='leadcap'><span class='ins'>{escape(P['summary']['caption'])}</span></p>")
            out.append("<ol class='markers'>" + "".join(f"<li>{escape(x['title'])}</li>" for x in P["sections"]) + "</ol>")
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
            scroll, covered = self.section(f)
            for j, n in enumerate(f["paragraphs"]):
                if n in covered:
                    out += [self.figure(f, scroll)] if n == covered[0] else []
                    continue
                pre, label = "", ""
                if mv and j == 0:
                    br = next((x for x in bridges if x.get("before_paragraph") == n and x.get("draft")), None)
                    if br:
                        pre = f"<span class='ins'>{escape(br['draft'])}</span> "
                    label = f"Moved: {escape(mv[0]['why'])}"
                out.append(self.para(n, pre, label))
            for v in f["visuals"]:
                if not v["continues"] and v is not scroll:
                    out.append(self.figure(f, v))
            if k == "B":
                for mb, m, key in moves:
                    if mb in live and original.index(mb) and original[original.index(mb) - 1] == b:
                        out.append(f"<div class='ghost'>¶{m['paragraphs'][0]}{'–' + str(m['paragraphs'][-1]) if len(m['paragraphs']) > 1 else ''} was here. {escape(m['why'])}.</div>")
        return "".join(out)

    def article_c(self):
        """The article in its own order and words: the summary visual straight
        after the opening, a signpost at the start of each marked section."""
        C, a = self.V, self.a
        everything = "".join(self.para(p["n"]) for p in a["paragraphs"])
        if C.get("offered") is False:
            return f"<div class='ghost'><b>C isn't offered for this article.</b> {escape(C['reason'])}</div>{everything}"
        cf = next((f for f in C["frames"] if any(v.get("lead") or v["central"] for v in f["visuals"])), None)
        if cf is None:
            return everything
        cv = next(v for v in cf["visuals"] if v.get("lead") or v["central"])
        P = C["plan"]
        lead_on = self.state(f"C:v:{cv['id']}@{cf['beat']}") != "rejected"
        signs = {x["before_paragraph"]: x for x in P["sections"]} if lead_on else {}
        last_open = P["opening"][-1]
        out, last_heading = [], None
        for f in C["frames"]:
            first = f["paragraphs"][0]
            heads = [p["n"] for p in a["paragraphs"] if p["heading"] and p["n"] < first and not any(not y["heading"] and p["n"] < y["n"] < first for y in a["paragraphs"])]
            for hn in heads:
                if hn != last_heading:
                    out.append(self.para(hn))
                    last_heading = hn
            scroll, covered = self.section(f)
            for n in f["paragraphs"]:
                if n in covered:
                    out += [self.figure(f, scroll)] if n == covered[0] else []
                    continue
                sg = signs.get(n)
                pre = f"<span class='mk'>{sg['marker']}</span> <span class='ins'>{escape(sg['signpost'])}</span> " if sg else ""
                out.append(self.para(n, pre))
                if n == last_open:
                    out.append(self.figure(cf, cv, central=True))
            for v in f["visuals"]:
                if not v["continues"] and v is not cv and v is not scroll:
                    out.append(self.figure(f, v))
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
        n = len(P["sections"])
        return f"Your words and order kept; one drafted summary line under the lead visual and {n} drafted signpost{'s' if n != 1 else ''}, one per marked section"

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
