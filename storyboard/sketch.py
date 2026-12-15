"""Sketch renderer: one rough, hand-drawn-style SVG template per visual type.

Templates are filled with the article's own labels (years, numbers, places,
names, quotes) and drawn by plain code, so a sketch never invents data. Style
values come from the design-token file; undecided tokens use their neutral
fallback. Sketches stay deliberately rough so nobody mistakes them for
finished graphics.
"""
import hashlib
import math
import random
import re
from html import escape

W, H = 260, 170


def _tok(tokens, path, default):
    node = tokens.get("tokens", {})
    for k in path.split("."):
        node = node.get(k, {}) if isinstance(node, dict) else {}
    if isinstance(node, dict) and "status" in node:
        return node["value"] if node.get("status") == "decided" and "value" in node else node.get("fallback", default)
    return default


class Pen:
    def __init__(self, seed, tokens):
        self.r = random.Random(int(hashlib.md5(seed.encode()).hexdigest()[:8], 16))
        self.ink = _tok(tokens, "color.text", "#1F1F1F")
        self.muted = _tok(tokens, "color.text-muted", "#6B6B6B")
        self.grid = _tok(tokens, "color.gridline", "#E3E3E3")
        self.hi = _tok(tokens, "color.highlight", "#D9480F")
        self.cats = _tok(tokens, "color.categorical", ["#4E79A7", "#F28E2B", "#59A14F", "#B07AA1"])
        self.marker = _tok(tokens, "map.place-marker", self.hi)
        self.bg = _tok(tokens, "color.background", "#FFFFFF")
        self.land = _tok(tokens, "map.land", "#F2F0EB")
        self.water = _tok(tokens, "map.water", "#DCE6EE")
        sw = _tok(tokens, "sketch.stroke", "1.5px")
        self.sw = float(re.sub(r"[^\d.]", "", str(sw)) or 1.5)
        self.rough = float(_tok(tokens, "sketch.roughness", 1.2) or 1.2)
        self.font = _tok(tokens, "type.family-chart", "system-ui, sans-serif")
        self.parts = []

    def j(self, v, amt=1.0):
        return v + self.r.uniform(-1, 1) * self.rough * amt

    def line(self, x1, y1, x2, y2, color=None, w=None, dash=None):
        # Two slightly different strokes read as a hand-drawn line.
        for k in range(2):
            mx, my = (x1 + x2) / 2 + self.j(0, 1.5), (y1 + y2) / 2 + self.j(0, 1.5)
            d = f"M{self.j(x1):.1f},{self.j(y1):.1f} Q{mx:.1f},{my:.1f} {self.j(x2):.1f},{self.j(y2):.1f}"
            extra = f' stroke-dasharray="{dash}"' if dash else ""
            self.parts.append(f'<path d="{d}" fill="none" stroke="{color or self.ink}" stroke-width="{(w or self.sw) * (1 if k == 0 else 0.6):.2f}" stroke-linecap="round" opacity="{1 if k == 0 else 0.5}"{extra}/>')

    def poly(self, pts, color=None, w=None, fill="none", close=False):
        d = "M" + " L".join(f"{self.j(x):.1f},{self.j(y):.1f}" for x, y in pts) + (" Z" if close else "")
        self.parts.append(f'<path d="{d}" fill="{fill}" stroke="{color or self.ink}" stroke-width="{w or self.sw}" stroke-linejoin="round" stroke-linecap="round"/>')

    def rect(self, x, y, w, h, color=None, fill="none"):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color=color, fill=fill, close=True)

    def circle(self, cx, cy, r, color=None, fill="none", w=None):
        pts = [(cx + (r + self.j(0, 0.6)) * math.cos(a / 10 * 2 * math.pi), cy + (r + self.j(0, 0.6)) * math.sin(a / 10 * 2 * math.pi)) for a in range(11)]
        self.poly(pts, color=color, fill=fill, w=w)

    def text(self, x, y, s, size=10, color=None, anchor="start", weight="normal", italic=False):
        s = escape(str(s))
        st = ' font-style="italic"' if italic else ""
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{escape(self.font)}" font-size="{size}" fill="{color or self.ink}" text-anchor="{anchor}" font-weight="{weight}"{st}>{s}</text>')

    def photo_box(self, x, y, w, h, label):
        self.rect(x, y, w, h, color=self.muted)
        self.line(x, y, x + w, y + h, color=self.grid)
        self.line(x + w, y, x, y + h, color=self.grid)
        self.text(x + w / 2, y + h / 2 + 3, _clip(label, int(w / 5.5)), 9, self.muted, "middle")

    def svg(self, title):
        body = "".join(self.parts)
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"><title>{escape(title)}</title><rect width="{W}" height="{H}" fill="{self.bg}"/>{body}</svg>'


def _clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[: max(1, n - 1)] + "…"


def _nums(numbers):
    """Turn number strings into floats for bar and line heights (order only)."""
    out = []
    for s in numbers:
        m = re.search(r"\d[\d,]*(?:\.\d+)?", s)
        if not m:
            continue
        v = float(m.group(0).replace(",", ""))
        if re.search(r"billion|bn", s, re.I):
            v *= 1e9
        elif re.search(r"million|\bm\b", s, re.I):
            v *= 1e6
        out.append((s.strip(), v))
    return out


def render(visual, beat, tokens, title=""):
    """visual: frame visual dict; beat: beat dict from the pipeline output."""
    t = visual["type"]
    pen = Pen(visual["id"] + str(beat.get("n")) + t, tokens)
    years = beat.get("years") or []
    nums = _nums(beat.get("numbers") or [])
    places = beat.get("places") or []
    people = beat.get("people") or []
    fn = TEMPLATES.get(t, _generic)
    fn(pen, visual, beat, years, nums, places, people)
    if visual.get("steps", 1) > 1:
        pen.text(W - 6, 12, f"step {visual.get('step', 1)}/{visual['steps']}", 9, pen.muted, "end")
    return pen.svg(f"{t} sketch: {visual.get('shows', '')}")


# ------------------------------------------------------------------ templates
def _axes(pen, x0=30, y0=140, x1=245, y1=20):
    pen.line(x0, y0, x1, y0, color=pen.muted)
    pen.line(x0, y0, x0, y1, color=pen.muted)
    for k in range(1, 4):
        y = y0 - (y0 - y1) * k / 4
        pen.line(x0, y, x1, y, color=pen.grid, w=0.8)


def _line_chart(pen, v, b, years, nums, places, people):
    _axes(pen)
    n = 7
    ys = [130 - 90 * (0.15 + 0.85 * (k / (n - 1)) ** 1.6) + pen.r.uniform(-8, 8) for k in range(n)]
    pts = [(35 + k * 200 / (n - 1), y) for k, y in enumerate(ys)]
    pen.poly(pts, color=pen.cats[0], w=2.2)
    pen.circle(*pts[-1], 4, color=pen.hi, fill=pen.hi)
    if years:
        pen.text(32, 154, years[0], 9, pen.muted)
        pen.text(240, 154, years[-1], 9, pen.muted, "end")
    if nums:
        pen.line(pts[-1][0] - 4, pts[-1][1] - 4, pts[-1][0] - 30, pts[-1][1] - 18, color=pen.muted, w=0.8)
        pen.text(pts[-1][0] - 32, pts[-1][1] - 20, nums[0][0], 10, pen.hi, "end", "bold")


def _bar_chart(pen, v, b, years, nums, places, people):
    _axes(pen)
    vals = nums[:5] or [("?", 3), ("?", 5), ("?", 2)]
    top = max(x[1] for x in vals) or 1
    bw = 190 / len(vals)
    for k, (lab, val) in enumerate(vals):
        h = 100 * (val / top) if top else 20
        h = max(h, 6)
        x = 40 + k * bw
        color = pen.hi if k == 0 else pen.cats[0]
        pen.rect(x, 140 - h, bw * 0.6, h, color=color, fill=color + "55")
        pen.text(x + bw * 0.3, 135 - h, _clip(lab, 10), 9, color, "middle")


def _strip_plot(pen, v, b, years, nums, places, people):
    for row in range(2):
        y = 60 + row * 50
        pen.line(30, y, 240, y, color=pen.grid)
        pen.text(28, y + 3, ["group A", "group B"][row], 8, pen.muted, "end")
        for k in range(14):
            pen.circle(40 + pen.r.uniform(0, 190) * (0.6 + 0.4 * row), y, 3, color=pen.cats[row], fill=pen.cats[row] + "66", w=1)
    if nums:
        pen.text(240, 30, nums[0][0], 10, pen.hi, "end", "bold")


def _icon_grid(pen, v, b, years, nums, places, people):
    share = 0.3
    for s, val in nums:
        if "%" in s or "per" in s.lower():
            share = min(max(val / 100, 0.02), 1)
            break
    k = 0
    for r in range(5):
        for c in range(10):
            on = k < round(share * 50)
            pen.circle(35 + c * 20, 30 + r * 22, 6, color=pen.hi if on else pen.muted, fill=(pen.hi + "88") if on else "none", w=1)
            k += 1
    pen.text(W / 2, 160, nums[0][0] if nums else "share", 10, pen.hi, "middle", "bold")


def _map(pen, v, b, years, nums, places, people):
    pen.rect(8, 8, W - 16, H - 16, color=pen.grid, fill=pen.water)
    blob = [(40, 40), (120, 25), (200, 45), (225, 110), (160, 145), (70, 135), (30, 90)]
    pen.poly(blob, color=pen.muted, fill=pen.land, close=True)
    spots = places[:5] or ["place named in the text"]
    pts = []
    for k, p in enumerate(spots):
        x, y = 60 + (k * 53) % 150, 55 + (k * 37) % 70
        pts.append((x, y))
        pen.circle(x, y, 4 if k else 5, color=pen.marker, fill=pen.marker)
        pen.text(x + 7, y + 3, _clip(p, 18), 9)
    if v["type"] == "animated-map" and len(pts) >= 1:
        a = pts[0]
        bpt = pts[1] if len(pts) > 1 else (200, 120)
        pen.line(a[0], a[1], bpt[0], bpt[1], color=pen.hi, dash="4 3")
        pen.poly([(bpt[0] - 6, bpt[1] - 4), bpt, (bpt[0] - 6, bpt[1] + 4)], color=pen.hi)
    if v["type"] == "dot-map":
        for _ in range(40):
            pen.circle(50 + pen.r.uniform(0, 160), 40 + pen.r.uniform(0, 90), 1.5, color=pen.cats[0], fill=pen.cats[0], w=0.6)


def _satellite(pen, v, b, years, nums, places, people):
    pen.rect(8, 8, W - 16, H - 16, color=pen.ink, fill="#2b2b2b")
    for _ in range(60):
        pen.circle(20 + pen.r.uniform(0, 220), 20 + pen.r.uniform(0, 130), pen.r.uniform(0.5, 2.5), color="#f5d76e", fill="#f5d76e", w=0.4)
    if places:
        pen.text(16, 156, _clip(places[0], 30), 10, "#ffffff")


def _globe(pen, v, b, years, nums, places, people):
    pen.circle(W / 2, H / 2, 70, color=pen.muted, fill=pen.water)
    pen.poly([(100, 50), (140, 40), (165, 70), (150, 110), (110, 100)], color=pen.muted, fill=pen.land, close=True)
    pen.circle(150, 80, 5, color=pen.hi, fill=pen.hi)
    if places:
        pen.text(158, 84, places[0], 9)


def _timeline(pen, v, b, years, nums, places, people):
    pen.line(20, 90, 240, 90)
    ticks = years[:6] or ["date 1", "date 2", "date 3"]
    for k, y in enumerate(ticks):
        x = 30 + k * (200 / max(len(ticks) - 1, 1))
        pen.circle(x, 90, 4, color=pen.hi if k == len(ticks) - 1 else pen.ink, fill="#fff")
        pen.text(x, 110 + (k % 2) * 12, y, 9, pen.muted, "middle")
        pen.line(x, 84, x, 60 - (k % 2) * 15, color=pen.grid, w=0.8)


def _step_diagram(pen, v, b, years, nums, places, people):
    labels = _steps_from(b.get("key_sentence") or b.get("summary", ""))
    for k, lab in enumerate(labels):
        x = 12 + k * 84
        pen.rect(x, 55, 70, 50)
        pen.text(x + 35, 50, f"{k + 1}", 10, pen.hi, "middle", "bold")
        pen.text(x + 35, 84, _clip(lab, 13), 8.5, None, "middle")
        if k < len(labels) - 1:
            pen.line(x + 72, 80, x + 82, 80, color=pen.hi)


def _steps_from(s):
    words = [w for w in re.findall(r"[A-Za-z][a-z\-]+", s) if len(w) > 3][:9]
    if len(words) < 3:
        return ["cause", "process", "effect"]
    return [" ".join(words[i: i + 2]) for i in (0, 3, 6)][:3]


def _exploded(pen, v, b, years, nums, places, people):
    body = [(60, 85), (120, 70), (200, 80), (210, 90), (120, 100), (60, 95)]
    pen.poly(body, close=True, fill="#f4f4f4")
    parts = ["part named in text", "part", "part"]
    found = re.findall(r"\b(nose|wings?|engine|warhead|body|tail|fuselage|shelf|shelves|fridge|signboard|chip|layer|lens|frame)\b", (b.get("key_sentence") or "") + " " + b.get("summary", ""), re.I)
    for k, name in enumerate((found + parts)[:3]):
        x, y = [(70, 88), (130, 85), (200, 85)][k]
        pen.line(x, y, x - 10 + k * 20, 35 + k * 5, color=pen.muted, w=0.8)
        pen.text(x - 10 + k * 20, 30 + k * 5, name, 9, pen.hi, "middle")


def _portrait(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, 90, 120, color=pen.muted)
    pen.circle(59, 55, 20)
    pen.poly([(25, 134), (35, 95), (59, 85), (83, 95), (93, 134)])
    name = people[0] if people else "person speaking"
    pen.text(59, 150, _clip(name, 20), 9, None, "middle", "bold")
    q = (b.get("quotes") or [b.get("key_sentence", "")])[0] if (b.get("quotes") or b.get("key_sentence")) else ""
    _wrap(pen, f"“{q}”" if q else "", 114, 35, 24, 6, italic=True)


def _quote_card(pen, v, b, years, nums, places, people):
    pen.rect(10, 10, W - 20, H - 20)
    pen.text(22, 48, "“", 40, pen.hi)
    q = (b.get("quotes") or [b.get("key_sentence", "")])[0]
    _wrap(pen, q, 40, 50, 34, 5, italic=True)
    if people:
        pen.text(W - 22, H - 22, "— " + people[0], 9, pen.muted, "end")


def _wrap(pen, s, x, y, width, lines, italic=False, size=9.5):
    words, line, k = str(s).split(), "", 0
    for w in words:
        if len(line) + len(w) + 1 > width:
            pen.text(x, y + k * 13, line, size, italic=italic)
            k += 1
            line = w
            if k >= lines:
                pen.text(x, y + k * 13, "…", size)
                return
        else:
            line = (line + " " + w).strip()
    if line:
        pen.text(x, y + k * 13, line, size, italic=italic)


def _photo(pen, v, b, years, nums, places, people):
    subj = people[0] if people else (places[0] if places else "scene")
    label = {"archive-photo": f"archive photo: {subj}", "photo-grid": "photo grid", "photo-pair": "then / now"}.get(v["type"], f"photo: {subj}")
    if v["type"] == "photo-grid":
        for r in range(2):
            for c in range(3):
                pen.photo_box(12 + c * 80, 14 + r * 72, 72, 64, subj if (r, c) == (0, 0) else "")
    elif v["type"] == "photo-pair":
        pen.photo_box(10, 25, 115, 110, years[0] if years else "before")
        pen.photo_box(135, 25, 115, 110, years[-1] if len(years) > 1 else "after")
    else:
        pen.photo_box(12, 12, W - 24, H - 24, label)


def _annotated(pen, v, b, years, nums, places, people):
    pen.photo_box(12, 12, W - 24, H - 24, "")
    for k in range(2):
        x, y = 70 + k * 90, 70 + k * 15
        pen.circle(x, y, 16, color=pen.hi, w=2)
        pen.line(x + 14, y - 12, x + 30, y - 40, color=pen.hi, w=1)
    lab = people[0] if people else (nums[0][0] if nums else "what to notice")
    pen.text(110, 28, _clip(lab, 26), 10, pen.hi, "start", "bold")


def _thumbs(pen, v, b, years, nums, places, people):
    for r in range(3):
        for c in range(6):
            hi = (r * 6 + c) % 7 == 3
            pen.rect(12 + c * 40, 14 + r * 48, 34, 40, color=pen.hi if hi else pen.muted, fill=(pen.hi + "33") if hi else "none")


def _radial(pen, v, b, years, nums, places, people):
    cx, cy, r = W / 2, H / 2, 62
    n = max(6, min(10, len(places) or 8))
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    for k, p in enumerate(pts):
        for q in pts[k + 1:]:
            if pen.r.random() < 0.3:
                pen.line(p[0], p[1], q[0], q[1], color=pen.grid, w=0.8)
        pen.circle(p[0], p[1], 4, color=pen.cats[k % len(pen.cats)], fill=pen.cats[k % len(pen.cats)])
    pen.line(pts[0][0], pts[0][1], pts[n // 2][0], pts[n // 2][1], color=pen.hi, w=2)
    for k, name in enumerate(places[:n]):
        pen.text(pts[k][0], pts[k][1] - 7, _clip(name, 10), 8, None, "middle")


def _framework(pen, v, b, years, nums, places, people):
    pen.line(W / 2, 15, W / 2, 155)
    pen.line(20, H / 2, 240, H / 2)
    for k, lab in enumerate(["low / low", "high / low", "low / high", "high / high"]):
        pen.text(70 + (k % 2) * 120, 50 + (k // 2) * 70, lab, 9, pen.muted, "middle")
    pen.circle(185, 50, 6, color=pen.hi, fill=pen.hi)


def _control(pen, v, b, years, nums, places, people):
    pen.rect(10, 10, W - 20, H - 20)
    for k in range(2):
        y = 40 + k * 32
        pen.line(25, y, 150, y, color=pen.muted)
        pen.circle(55 + k * 50, y, 7, color=pen.hi, fill="#fff", w=2)
        pen.text(25, y - 10, ["your choice", "assumption"][k], 8.5, pen.muted)
    pen.rect(165, 28, 75, 60, color=pen.hi)
    pen.text(202, 62, nums[0][0] if nums else "result", 11, pen.hi, "middle", "bold")
    label = {"calculator": "calculator", "builder-game": "drag to build", "simulator": "try it"}.get(v["type"], v["type"])
    pen.text(W / 2, 140, label, 10, None, "middle", "bold")


def _cutout(pen, v, b, years, nums, places, people):
    for k in range(5):
        x = 30 + k * 46
        pen.poly([(x, 120), (x + 10, 60 + 10 * (k % 2)), (x + 28, 62), (x + 34, 120)], fill="#f4f4f4", close=True)
    pen.text(W / 2, 145, "Which of these do you remember?", 10, pen.hi, "middle", "bold")


def _audio(pen, v, b, years, nums, places, people):
    pen.circle(30, 85, 14, color=pen.hi)
    pen.poly([(25, 77), (37, 85), (25, 93)], color=pen.hi, fill=pen.hi, close=True)
    for k in range(40):
        x = 55 + k * 4.8
        h = 5 + 30 * abs(math.sin(k * 0.7)) * pen.r.uniform(0.4, 1)
        pen.line(x, 85 - h, x, 85 + h, color=pen.muted, w=1.4)


def _video(pen, v, b, years, nums, places, people):
    pen.photo_box(12, 12, W - 24, H - 24, "")
    pen.circle(W / 2, H / 2, 20, color=pen.hi, fill="#ffffffcc", w=2)
    pen.poly([(W / 2 - 6, H / 2 - 9), (W / 2 + 10, H / 2), (W / 2 - 6, H / 2 + 9)], color=pen.hi, fill=pen.hi, close=True)


def _fact_box(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, W - 28, H - 28, fill="#fafafa")
    pen.text(26, 36, "What is it?", 11, pen.hi, "start", "bold")
    _wrap(pen, b.get("key_sentence") or b.get("summary", ""), 26, 56, 38, 6)


def _scale(pen, v, b, years, nums, places, people):
    for k in range(5):
        y = 140 - k * 28
        s = 6 + k * 7
        pen.rect(30, y - s, s, s)
        pen.text(30 + s + 8, y - s / 2 + 3, ["smallest", "", "", "", "largest"][k], 8.5, pen.muted)


def _illustration(pen, v, b, years, nums, places, people):
    pen.poly([(10, 120), (60, 90), (110, 110), (170, 80), (250, 115)], color=pen.muted)
    pen.circle(200, 40, 14, color=pen.hi)
    for _ in range(14):
        pen.circle(pen.r.uniform(15, 245), pen.r.uniform(15, 70), 1.2, color=pen.ink, fill=pen.ink, w=0.5)
    if v["type"] == "title-graphic":
        pen.text(W / 2, 150, "TITLE", 14, None, "middle", "bold")


def _teaser(pen, v, b, years, nums, places, people):
    for k in range(3):
        x = 12 + k * 82
        pen.photo_box(x, 20, 74, 70, "")
        pen.line(x, 105, x + 70, 105, color=pen.muted)
        pen.line(x, 117, x + 50, 117, color=pen.grid)


def _tracker(pen, v, b, years, nums, places, people):
    _axes(pen)
    for k in range(30):
        x = 35 + k * 7
        h = pen.r.uniform(3, 70) * (0.4 + k / 40)
        pen.line(x, 140, x, 140 - h, color=pen.cats[0], w=3)
    pen.text(240, 28, "live count", 9, pen.hi, "end", "bold")


def _generic(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, W - 28, H - 28)
    pen.text(W / 2, H / 2, v["type"].replace("-", " "), 11, pen.muted, "middle")


TEMPLATES = {
    "line-chart": _line_chart,
    "bar-chart": _bar_chart,
    "strip-plot": _strip_plot,
    "icon-grid": _icon_grid,
    "map": _map,
    "animated-map": _map,
    "dot-map": _map,
    "satellite-image": _satellite,
    "globe": _globe,
    "timeline": _timeline,
    "step-diagram": _step_diagram,
    "exploded-diagram": _exploded,
    "3d-model": _exploded,
    "portrait": _portrait,
    "quote-card": _quote_card,
    "photo": _photo,
    "photo-grid": _photo,
    "photo-pair": _photo,
    "archive-photo": _photo,
    "cut-out": _cutout,
    "annotated-still": _annotated,
    "annotated-document": _annotated,
    "thumbnail-grid": _thumbs,
    "radial-chart": _radial,
    "framework-chart": _framework,
    "simulator": _control,
    "calculator": _control,
    "builder-game": _control,
    "audio-clip": _audio,
    "video-clip": _video,
    "fact-box": _fact_box,
    "scale-ladder": _scale,
    "illustration": _illustration,
    "analogy-illustration": _illustration,
    "title-graphic": _illustration,
    "teaser-cards": _teaser,
    "embedded-tracker": _tracker,
}
