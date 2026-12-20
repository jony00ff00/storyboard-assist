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

from . import pictograms as pic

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
        self.light = "#F4F2EE"
        self.water_ink = "#7FA7C4"
        self.green = "#5B8C51"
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
        k = min(1.0, r / 10)  # small circles wobble less, or they read as blobs
        pts = [(cx + (r + self.j(0, 0.6 * k)) * math.cos(a / 16 * 2 * math.pi), cy + (r + self.j(0, 0.6)) * math.sin(a / 16 * 2 * math.pi)) for a in range(17)]
        d = "M" + " L".join(f"{x + self.j(0, k):.1f},{y + self.j(0, k):.1f}" for x, y in pts)
        self.parts.append(f'<path d="{d}" fill="{fill}" stroke="{color or self.ink}" stroke-width="{w or self.sw}" stroke-linejoin="round" stroke-linecap="round"/>')

    def ellipse(self, cx, cy, rx, ry, color=None, fill="none", w=None):
        pts = [(cx + (rx + self.j(0, 0.5)) * math.cos(a / 12 * 2 * math.pi), cy + (ry + self.j(0, 0.4)) * math.sin(a / 12 * 2 * math.pi)) for a in range(13)]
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
    """visual: frame visual dict; beat: beat dict from the pipeline output.
    beat["data"] (series, bars, share, events, steps, objects, setting) lets
    the sketch follow the article's own numbers and subjects; storyboards
    saved before it existed still draw, with generic shapes."""
    t = visual["type"]
    pen = Pen(visual["id"] + str(beat.get("n")) + t, tokens)
    years = beat.get("years") or []
    nums = _nums(beat.get("numbers") or [])
    places = beat.get("places") or []
    people = beat.get("people") or []
    data = beat.get("data") or {}
    fn = TEMPLATES.get(t, _generic)
    fn(pen, visual, dict(beat, data=data), years, nums, places, people)
    if visual.get("steps", 1) > 1:
        pen.text(W - 6, 12, f"step {visual.get('step', 1)}/{visual['steps']}", 9, pen.muted, "end")
    if visual.get("marker"):
        # C: a section's detail carries the number of its marker on the summary.
        pen.parts.append(f'<rect x="3" y="3" width="128" height="22" rx="11" fill="{pen.bg}" opacity="0.92"/>')
        _badge(pen, 14, 14, visual["marker"])
        pen.text(27, 18, "detail of the summary", 9, pen.muted)
    elif visual.get("lead") and visual.get("markers"):
        n = len(visual["markers"])
        for k in range(n):
            _badge(pen, W - 12 - 18 * (n - 1 - k), H - 12, k + 1)
    return pen.svg(f"{t} sketch: {visual.get('shows', '')}")


# ------------------------------------------------------------------ helpers
def _badge(pen, x, y, k):
    pen.parts.append(f'<circle cx="{x}" cy="{y}" r="8" fill="{pen.hi}"/>')
    pen.text(x, y + 3.5, k, 10, "#FFFFFF", "middle", "bold")


def _short(v):
    """12500000 -> 12.5m, 41000 -> 41k: labels that fit a small sketch."""
    a = abs(v)
    for div, suf in ((1e9, "bn"), (1e6, "m"), (1e3, "k")):
        if a >= div:
            x = v / div
            return f"{x:.0f}{suf}" if x >= 10 else f"{x:.1f}".rstrip("0").rstrip(".") + suf
    return f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}"


def _label(text, value, unit):
    if text and text.isalpha():
        text = ""  # "nine" reads better as 9 on a chart
    if text and len(text) <= 9:
        return text if unit != "%" or "%" in text or "cent" in text else text + "%"
    return _short(value) + ("%" if unit == "%" else "")


def _xpos(labels, x0, x1):
    """Space years by how far apart they are; 'now' sits one step after the last."""
    ys = [int(l) for l in labels if str(l).isdigit()]
    if len(ys) >= 2 and len(ys) == len([l for l in labels if l != "now"]):
        lo, hi = min(ys), max(ys)
        gap = max((hi - lo) / max(len(ys), 2), 1)
        top = hi + gap if "now" in labels else hi
        span = (top - lo) or 1
        return [x0 + (x1 - x0) * (((int(l) if l != "now" else top) - lo) / span) for l in labels]
    n = len(labels)
    return [x0 + (x1 - x0) * k / max(n - 1, 1) for k in range(n)]


def _axes(pen, x0=36, y0=138, x1=245, y1=24):
    pen.line(x0, y0, x1, y0, color=pen.muted)
    pen.line(x0, y0, x0, y1, color=pen.muted)
    for k in range(1, 4):
        y = y0 - (y0 - y1) * k / 4
        pen.line(x0, y, x1, y, color=pen.grid, w=0.8)


def _unit_note(pen, unit, x=38, y=16):
    if unit and unit != "%":
        pen.text(x, y, _clip(unit, 22), 8.5, pen.muted)


def _shape_only(pen):
    pen.text(W - 8, H - 4, "shape only: numbers to come", 7.5, pen.muted, "end", italic=True)


def _scene(pen, objs, setting, box=(14, 20, W - 14, 140), scale=1.0):
    """Draw up to three of the beat's subjects standing on water or ground."""
    x0, y0, x1, y1 = box
    wet = "island" in setting or "coast" in setting or "river" in setting or "boat" in objs or "fish" in objs
    if wet:
        pen.rect(x0, y1 - 24, x1 - x0, 24, color=pen.water_ink, fill=pen.water)
    else:
        pen.line(x0, y1, x1, y1, color=pen.muted)
    objs = [o for o in objs if o != "person"][:3] + (["person"] if "person" in objs else [])
    objs = objs[:3] or ["person"]
    width = x1 - x0
    for k, o in enumerate(objs):
        cx = x0 + width * (k + 1) / (len(objs) + 1)
        on_water = o in ("boat", "fish", "island")
        base = (y1 - 10) if (wet and on_water) else (y1 - 24 if wet else y1)
        if wet and not on_water and o != "island":
            # land things stand on a strip of shore
            pen.poly([(cx - 34, y1 - 24), (cx - 26, y1 - 30), (cx + 26, y1 - 30), (cx + 34, y1 - 24)], color=pen.muted, fill=pen.land, close=True)
            base = y1 - 29
        size = {"island": 46, "boat": 40, "person": 44, "bird": 30, "fish": 30, "coins": 40}.get(o, 46) * scale
        pic.draw(pen, o, cx, base, size)
    return objs


# ------------------------------------------------------------------ charts
def _line_chart(pen, v, b, years, nums, places, people):
    d = b["data"]
    ser = d.get("series")
    _axes(pen)
    if ser and len(ser["points"]) >= 2:
        labels = [p[0] for p in ser["points"]]
        vals = [p[1] for p in ser["points"]]
        top = max(vals) * 1.15 or 1
        xs = _xpos(labels, 50, 232)
        pts = [(x, 138 - 110 * (val / top)) for x, val in zip(xs, vals)]
        pen.poly(pts, color=pen.cats[0], w=2.4)
        for k, ((x, y), p) in enumerate(zip(pts, ser["points"])):
            last = k == len(pts) - 1
            pen.circle(x, y, 3.5 if not last else 4.5, color=pen.hi if last else pen.cats[0], fill=pen.hi if last else pen.bg)
            pen.text(x + (-8 if last else 6), y - (12 if last else 7), _label(p[2], p[1], ser["unit"]), 9.5, pen.hi if last else pen.ink, "end" if last else "start", "bold" if last else "normal")
            pen.text(x, 152, p[0], 8.5, pen.muted, "middle")
        _unit_note(pen, ser["unit"])
        return
    # No series in the text: the shape follows the words (fell / rose), or
    # stays level when the text does not say which way it went.
    trend = d.get("trend") or ""
    n = 7
    if trend == "down":
        ys = [0.85 - 0.6 * (k / (n - 1)) ** 1.3 for k in range(n)]
    elif trend == "up":
        ys = [0.2 + 0.65 * (k / (n - 1)) ** 1.6 for k in range(n)]
    else:
        ys = [0.5 + 0.08 * math.sin(k * 1.3) for k in range(n)]
    pts = [(45 + k * 190 / (n - 1), 138 - 110 * y + pen.r.uniform(-4, 4)) for k, y in enumerate(ys)]
    pen.poly(pts, color=pen.cats[0], w=2.2)
    pen.circle(*pts[-1], 4, color=pen.hi, fill=pen.hi)
    if len(set(years)) >= 2:
        pen.text(45, 152, years[0], 8.5, pen.muted, "middle")
        pen.text(235, 152, years[-1], 8.5, pen.muted, "middle")
    if nums and trend:
        pen.text(pts[-1][0] - 8, pts[-1][1] - 12, nums[0][0], 9.5, pen.hi, "end", "bold")
    _shape_only(pen)


def _bar_values(b, nums):
    d = b["data"]
    if d.get("bars"):
        return [(lab, val, txt) for lab, val, txt in d["bars"]], ""
    ser = d.get("series")
    if ser:
        return [(p[0], p[1], p[2]) for p in ser["points"]], ser["unit"]
    return [], ""


def _bar_chart(pen, v, b, years, nums, places, people):
    vals, unit = _bar_values(b, nums)
    _axes(pen)
    if len(vals) < 2:
        if True:
            for k, h in enumerate((40, 70, 55)):
                pen.rect(60 + k * 60, 138 - h, 34, h, color=pen.cats[0], fill=pen.cats[0] + "33")
            _shape_only(pen)
            return
    vals = vals[:6]
    top = max(x[1] for x in vals) * 1.1 or 1
    bw = 196 / len(vals)
    hi = max(range(len(vals)), key=lambda k: vals[k][1]) if len(vals) > 2 else len(vals) - 1
    for k, (lab, val, txt) in enumerate(vals):
        h = max(110 * val / top, 3)
        x = 44 + k * bw + bw * 0.15
        color = pen.hi if k == hi else pen.cats[0]
        pen.rect(x, 138 - h, bw * 0.62, h, color=color, fill=color + "44")
        pen.text(x + bw * 0.31, 133 - h, _label(txt, val, unit), 9, color, "middle", "bold" if k == hi else "normal")
        pen.text(x + bw * 0.31, 151, _clip(lab, max(6, int(bw / 5))), 8, pen.muted, "middle")
    _unit_note(pen, unit)


def _strip_plot(pen, v, b, years, nums, places, people):
    vals, unit = _bar_values(b, nums)
    pen.line(30, 100, 240, 100, color=pen.muted)
    if len(vals) >= 2:
        lo, hi = min(x[1] for x in vals), max(x[1] for x in vals)
        span = (hi - lo) or 1
        for k, (lab, val, txt) in enumerate(vals[:6]):
            x = 40 + 190 * (val - lo) / span
            c = pen.hi if val == hi else pen.cats[0]
            pen.circle(x, 100, 5, color=c, fill=c + "88")
            pen.text(x, 88 - (k % 2) * 12, _label(txt, val, unit), 8.5, c, "middle")
            pen.text(x, 118 + (k % 2) * 11, _clip(lab, 12), 8, pen.muted, "middle")
        _unit_note(pen, unit)
        return
    for k in range(14):
        pen.circle(40 + pen.r.uniform(0, 190), 100, 3, color=pen.cats[0], fill=pen.cats[0] + "66", w=1)
    _shape_only(pen)


def _scatter(pen, v, b, years, nums, places, people):
    vals, unit = _bar_values(b, nums)
    _axes(pen)
    if len(vals) >= 2:
        vals = vals[:8]
        lo, hi = min(x[1] for x in vals), max(x[1] for x in vals)
        span = (hi - lo) or 1
        top = max(range(len(vals)), key=lambda k: vals[k][1])
        for k, (lab, val, txt) in enumerate(vals):
            x = 52 + 180 * k / max(len(vals) - 1, 1) + pen.r.uniform(-8, 8)
            y = 130 - 100 * (val - lo) / span
            c = pen.hi if k == top else pen.cats[0]
            pen.circle(x, y, 5, color=c, fill=c + "88")
            if k == top or len(vals) <= 4:
                pen.text(x, y - 9, _clip(lab, 12), 8, c, "middle", "bold" if k == top else "normal")
        _unit_note(pen, unit)
        return
    for k in range(16):
        x = 52 + pen.r.uniform(0, 180)
        y = 128 - (x - 52) * 0.5 + pen.r.uniform(-18, 18)
        pen.circle(x, max(24, min(134, y)), 3.5, color=pen.cats[0], fill=pen.cats[0] + "66", w=1)
    pen.line(52, 128, 232, 38, color=pen.hi, w=1.2, dash="4 3")
    _shape_only(pen)


def _treemap(pen, v, b, years, nums, places, people):
    vals, unit = _bar_values(b, nums)
    vals = [x for x in vals if x[1] > 0][:6]
    if len(vals) < 2:
        vals = [("", w, "") for w in (45, 25, 15, 10, 5)]
    vals.sort(key=lambda x: -x[1])
    total = sum(x[1] for x in vals) or 1
    x0, y0, w, h = 16.0, 16.0, W - 32.0, H - 32.0
    for k, (lab, val, txt) in enumerate(vals):
        frac = val / total
        rest = sum(x[1] for x in vals[k:]) or 1
        share = val / rest
        last = k == len(vals) - 1
        if w >= h:
            cw = w if last else w * share
            box = (x0, y0, cw, h)
            x0, w = x0 + cw, w - cw
        else:
            ch = h if last else h * share
            box = (x0, y0, w, ch)
            y0, h = y0 + ch, h - ch
        c = pen.hi if k == 0 else pen.cats[k % len(pen.cats)]
        pen.rect(box[0] + 1.5, box[1] + 1.5, max(box[2] - 3, 2), max(box[3] - 3, 2), color=c, fill=c + ("55" if k == 0 else "33"))
        if box[2] > 36 and box[3] > 22 and (lab or txt):
            pen.text(box[0] + 6, box[1] + 15, _clip(lab, max(4, int(box[2] / 6))), 8.5, c, "start", "bold" if k == 0 else "normal")
            pen.text(box[0] + 6, box[1] + 27, _label(txt, val, unit) if txt else f"{frac:.0%}", 8, pen.muted, "start")
    if not any(x[0] for x in vals):
        _shape_only(pen)


def _icon_grid(pen, v, b, years, nums, places, people):
    sh = b["data"].get("share")
    if not sh:
        for s, val in nums:
            if "%" in s or "per" in s.lower():
                sh = {"value": min(max(val / 100, 0.01), 1), "text": s, "of": 100}
                break
    if not sh:
        sh = {"value": 0.3, "text": "", "of": 10}
    objs = b["data"].get("objects") or []
    if sh["of"] <= 20:
        n = sh["of"]
        on = round(sh["value"] * n)
        icon = "house" if "house" in objs else "person"
        cols = n if n <= 10 else (n + 1) // 2
        size = min(40, 200 / max(cols - 1, 1) * 1.25)
        for k in range(n):
            r, c = divmod(k, cols)
            x = 30 + c * (200 / max(cols - 1, 1))
            col = pen.hi if k < on else pen.muted
            if icon == "person":
                pic.person(pen, x, 92 + r * 55, size, color=col, fill=(pen.hi + "55") if k < on else None)
            else:
                pic.house(pen, x, 92 + r * 55, 30, color=col)
    else:
        on = round(sh["value"] * 100)
        for k in range(100):
            r, c = divmod(k, 20)
            x, y = 22 + c * 11.5, 30 + r * 19
            col = pen.hi if k < on else pen.grid
            pen.rect(x, y, 8, 12, color=col, fill=(pen.hi + "AA") if k < on else "none")
    if sh["text"]:
        pen.text(W / 2, 156, sh["text"], 11, pen.hi, "middle", "bold")
    else:
        _shape_only(pen)


def _tracker(pen, v, b, years, nums, places, people):
    ser = b["data"].get("series")
    if ser:
        _bar_chart(pen, v, b, years, nums, places, people)
        pen.text(240, 28, "live count", 9, pen.hi, "end", "bold")
        return
    _axes(pen)
    for k in range(30):
        x = 40 + k * 6.8
        h = pen.r.uniform(3, 70) * (0.4 + k / 40)
        pen.line(x, 138, x, 138 - h, color=pen.cats[0], w=3)
    pen.text(240, 28, "live count", 9, pen.hi, "end", "bold")
    _shape_only(pen)


def _scale(pen, v, b, years, nums, places, people):
    vals, unit = _bar_values(b, nums)
    if len(vals) >= 2:
        vals = sorted(vals[:5], key=lambda x: x[1])
        top = vals[-1][1] or 1
        for k, (lab, val, txt) in enumerate(vals):
            s = 8 + 60 * math.sqrt(val / top)
            x = 20 + k * (230 / len(vals))
            pen.rect(x, 140 - s, s, s, color=pen.hi if k == len(vals) - 1 else pen.cats[0], fill=pen.light)
            pen.text(x, 152, _label(txt, val, unit), 8.5, None)
            pen.text(x, 162, _clip(lab, 10), 7.5, pen.muted)
        return
    for k in range(5):
        y = 140 - k * 28
        s = 6 + k * 7
        pen.rect(30, y - s, s, s)
        pen.text(30 + s + 8, y - s / 2 + 3, ["smallest", "", "", "", "largest"][k], 8.5, pen.muted)
    _shape_only(pen)


# ------------------------------------------------------------------ maps
def _map(pen, v, b, years, nums, places, people):
    d = b["data"]
    setting = d.get("setting") or d.get("article_setting") or []
    places = places or d.get("article_places") or []
    objs = (d.get("objects") or []) + (d.get("article_objects") or [])
    vehicle = next((o for o in objs if o in ("boat", "bus", "train", "car", "plane")), None)
    sea = ("island" in setting or "coast" in setting) and vehicle in ("boat", None) and "city" not in (d.get("setting") or [])
    pen.rect(8, 8, W - 16, H - 16, color=pen.grid, fill=pen.water if sea else pen.land)
    route = v["type"] == "animated-map" or vehicle == "boat"
    if sea:
        # mainland down the left, the island out to sea on the right
        coast = [(8, 8), (70, 8), (62, 40), (78, 70), (64, 105), (74, 135), (60, 162), (8, 162)]
        pen.poly(coast, color=pen.muted, fill=pen.land, close=True)
        pen.text(16, 26, "mainland", 8.5, pen.muted)
        a = (72, 88)
        if "island" in setting:
            isl = [(176, 70), (200, 58), (226, 66), (232, 88), (212, 104), (184, 98)]
            pen.poly(isl, color=pen.muted, fill=pen.land, close=True)
            name = next((p for p in places if re.search(r"pulau|island|isle", p, re.I)), "island")
            pen.text(204, 120, _clip(name, 18), 9, None, "middle", "bold")
            z = (180, 84)
            others = [p for p in places if p != name][:1]
        else:
            z = (220, 60)  # out at sea
            others = places[:2]
        for k, p in enumerate(others):
            pt = a if k == 0 else z
            pen.text(pt[0] + (6 if k == 0 else -4), pt[1] - 8, _clip(p, 16), 9, None, "start" if k == 0 else "end")
        pen.circle(*a, 3.5, color=pen.marker, fill=pen.marker)
        pen.circle(*z, 3.5, color=pen.marker, fill=pen.marker)
        if route:
            pen.poly([a, (110, 100), (150, 96), z], color=pen.hi, w=1.8)
            pic.draw(pen, vehicle or "boat", 126, 94, 18, color=pen.hi)
        return
    if "city" in setting:
        for k in range(6):
            pen.line(20 + k * 42, 14, 14 + k * 44, 156, color=pen.grid, w=2)
            pen.line(14, 22 + k * 26, 246, 18 + k * 27, color=pen.grid, w=2)
    elif "river" in setting:
        pen.poly([(8, 60), (60, 80), (120, 70), (180, 100), (252, 95)], color=pen.water_ink, w=6)
    else:
        blob = [(40, 40), (120, 25), (200, 45), (225, 110), (160, 145), (70, 135), (30, 90)]
        pen.poly(blob, color=pen.muted, fill=pen.bg, close=True)
    if "border" in setting:
        pen.line(130, 14, 140, 156, color=pen.ink, dash="5 3")
    spots = places[:5] or ["place named in the text"]
    pts = []
    for k, p in enumerate(spots):
        x, y = 50 + (k * 53) % 160, 50 + (k * 41) % 80
        pts.append((x, y))
        pen.circle(x, y, 4 if k else 5, color=pen.marker, fill=pen.marker)
        pen.text(x + 7, y + 3, _clip(p, 18), 9)
    if route and len(pts) >= 2:
        pen.poly(pts, color=pen.hi, w=1.6)
    if route and vehicle:
        a, z = pts[0], (pts[1] if len(pts) > 1 else (pts[0][0] + 60, pts[0][1] + 30))
        if len(pts) == 1:
            pen.line(a[0], a[1], z[0], z[1], color=pen.hi, dash="4 3")
        pic.draw(pen, vehicle, (a[0] + z[0]) / 2, (a[1] + z[1]) / 2 + 4, 18, color=pen.hi)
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


# ------------------------------------------------------------------ explainers
def _timeline(pen, v, b, years, nums, places, people):
    ev = b["data"].get("events") or [[y, ""] for y in years]
    ev = ev[:5] or [["date 1", ""], ["date 2", ""], ["date 3", ""]]
    pen.line(16, 84, 244, 84)
    xs = _xpos([e[0] for e in ev], 30, 230)
    for k, ((yr, what), x) in enumerate(zip(ev, xs)):
        up = k % 2 == 0
        last = k == len(ev) - 1
        pen.circle(x, 84, 4.5, color=pen.hi if last else pen.ink, fill=pen.hi if last else pen.bg)
        pen.line(x, 78 if up else 90, x, 56 if up else 112, color=pen.grid, w=0.8)
        pen.text(x, 50 if up else 124, yr, 9.5, pen.hi if last else pen.ink, "middle", "bold")
        if what:
            _wrap_c(pen, what, x, 38 if up else 136, 14, 2, size=8, up=up)


def _wrap_c(pen, s, x, y, width, lines, size=8, up=False):
    words, rows, line = str(s).split(), [], ""
    for w in words:
        if len(line) + len(w) + 1 > width and line:
            rows.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        rows.append(line)
    rows = rows[:lines]
    if up:
        rows = rows[::-1]
    for k, r in enumerate(rows):
        pen.text(x, y + (-k if up else k) * 10, r, size, pen.muted, "middle")


def _step_diagram(pen, v, b, years, nums, places, people):
    labels = (b["data"].get("steps") or [])[:4] or _steps_from(b.get("key_sentence") or b.get("summary", ""))
    n = len(labels)
    bw = (236 - (n - 1) * 10) / n
    for k, lab in enumerate(labels):
        x = 12 + k * (bw + 10)
        pen.rect(x, 52, bw, 62, fill=pen.light)
        pen.circle(x + 12, 52, 8, color=pen.hi, fill=pen.bg)
        pen.text(x + 12, 55.5, f"{k + 1}", 9, pen.hi, "middle", "bold")
        _wrap_c(pen, lab, x + bw / 2, 76, max(8, int(bw / 5.2)), 3, size=8.5)
        if k < n - 1:
            pen.line(x + bw + 1, 83, x + bw + 9, 83, color=pen.hi)
            pen.poly([(x + bw + 6, 80), (x + bw + 9, 83), (x + bw + 6, 86)], color=pen.hi)


def _steps_from(s):
    words = [w for w in re.findall(r"[A-Za-z][a-z\-]+", s) if len(w) > 3][:9]
    if len(words) < 3:
        return ["cause", "process", "effect"]
    return [" ".join(words[i: i + 2]) for i in (0, 3, 6)][:3]


PARTS = r"\b(nose|wings?|engines?|warheads?|body|tail|fuselage|shel(?:f|ves)|fridge|signboards?|chips?|layers?|lens|frame|hull|cabin|deck|propellers?|battery|batteries|motor|wheels?|roof|walls?|doors?|windows?|cables?|screen)\b"


def _exploded(pen, v, b, years, nums, places, people):
    objs = b["data"].get("objects") or []
    obj = next((o for o in objs if o in pic.DRAW and o not in ("person", "coins", "island", "mountain")), None)
    if obj:
        pic.draw(pen, obj, W / 2, 125, 70)
    else:
        pen.poly([(60, 85), (120, 70), (200, 80), (210, 90), (120, 100), (60, 95)], close=True, fill=pen.light)
    found = b["data"].get("parts") or list(dict.fromkeys(m.lower() for m in re.findall(PARTS, (b.get("key_sentence") or "") + " " + b.get("summary", ""), re.I)))
    labels = (found + ["part named in text", "part", "part"])[:3]
    for k, name in enumerate(labels):
        x, y = [(100, 100), (130, 80), (165, 100)][k]
        tx, ty = [(40, 32), (130, 24), (220, 32)][k]
        pen.line(x, y, tx, ty + 4, color=pen.muted, w=0.8, dash="3 2")
        pen.text(tx, ty, name, 9, pen.hi, "middle")


def _framework(pen, v, b, years, nums, places, people):
    pen.line(W / 2, 15, W / 2, 155)
    pen.line(20, H / 2, 240, H / 2)
    for k, lab in enumerate(["low / low", "high / low", "low / high", "high / high"]):
        pen.text(70 + (k % 2) * 120, 50 + (k // 2) * 70, lab, 9, pen.muted, "middle")
    pen.circle(185, 50, 6, color=pen.hi, fill=pen.hi)


def _radial(pen, v, b, years, nums, places, people):
    cx, cy, r = W / 2, H / 2 + 4, 60
    names = (people + places)[:8]
    n = max(6, min(8, len(names) or 8))
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * 0.85 * math.sin(2 * math.pi * k / n)) for k in range(n)]
    for k, p in enumerate(pts):
        pen.line(cx, cy, p[0], p[1], color=pen.grid, w=0.8)
        pen.circle(p[0], p[1], 4, color=pen.cats[k % len(pen.cats)], fill=pen.cats[k % len(pen.cats)])
    pen.circle(cx, cy, 7, color=pen.hi, fill=pen.hi)
    pen.line(pts[0][0], pts[0][1], pts[n // 2][0], pts[n // 2][1], color=pen.hi, w=2)
    for k, name in enumerate(names[:n]):
        pen.text(pts[k][0], pts[k][1] - 7, _clip(name, 12), 8, None, "middle")


# ------------------------------------------------------------------ people
def _portrait(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, 92, 122, color=pen.muted, fill=pen.light)
    age = (b["data"] or {}).get("age")
    pic.head_and_shoulders(pen, 14, 22, 92, 114, older=bool(age and age >= 60))
    name = people[0] if people else "person speaking"
    pen.text(60, 150, _clip(name, 20), 9, None, "middle", "bold")
    if age:
        pen.text(60, 162, f"{age}", 8.5, pen.muted, "middle")
    q = (b.get("quotes") or [b.get("key_sentence", "")])[0] if (b.get("quotes") or b.get("key_sentence")) else ""
    _wrap(pen, f"“{q}”" if q else "", 116, 35, 24, 7, italic=True)


def _quote_card(pen, v, b, years, nums, places, people):
    pen.rect(10, 10, W - 20, H - 20)
    pen.text(22, 48, "“", 40, pen.hi)
    q = (b.get("quotes") or [b.get("key_sentence", "")])[0]
    _wrap(pen, q, 40, 50, 34, 5, italic=True)
    if people:
        pic.head_and_shoulders(pen, W - 62, H - 66, 30, 32)
        pen.text(W - 66, H - 22, "— " + people[0], 9, pen.muted, "end")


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


# ------------------------------------------------------------------ images
def _frame(pen, x, y, w, h):
    pen.rect(x, y, w, h, color=pen.muted, fill=pen.bg)


def _photo(pen, v, b, years, nums, places, people):
    d = b["data"]
    objs = d.get("objects") or []
    subj = people[0] if people else (places[0] if places else "")
    if v["type"] == "photo-grid":
        for r in range(2):
            for c in range(3):
                x, y = 12 + c * 80, 14 + r * 72
                _frame(pen, x, y, 72, 64)
                o = (objs or ["person"])[(r * 3 + c) % max(len(objs), 1)]
                pic.draw(pen, o, x + 36, y + 56, 34)
        return
    if v["type"] == "photo-pair":
        for k, lab in enumerate((years[0] if years else "before", years[-1] if len(years) > 1 else "now")):
            x = 10 + k * 125
            _frame(pen, x, 22, 115, 112)
            _scene(pen, objs[:2] if k == 0 else objs[:1], d.get("setting") or [], box=(x + 4, 30, x + 111, 128), scale=0.7)
            pen.text(x + 57, 150, lab, 10, pen.hi if k else pen.ink, "middle", "bold")
        return
    _frame(pen, 12, 12, W - 24, H - 34)
    if v["type"] == "archive-photo":
        pen.rect(12, 12, W - 24, H - 34, color=pen.muted, fill="#EFE8DA")
    _scene(pen, ([o for o in objs if o != "person"][:1] + ["person"]) if people else objs, d.get("setting") or [], box=(16, 18, W - 16, H - 26))
    label = {"archive-photo": "archive photo"}.get(v["type"], "photo")
    pen.text(14, H - 8, f"{label}{': ' + _clip(subj, 30) if subj else ''}", 9, pen.muted)


def _illustration(pen, v, b, years, nums, places, people):
    d = b["data"]
    objs = d.get("objects") or []
    pen.circle(222, 34, 12, color=pen.hi)
    _scene(pen, objs, d.get("setting") or [], box=(10, 20, W - 10, 140))
    if v["type"] == "title-graphic":
        pen.text(W / 2, 160, "TITLE", 14, None, "middle", "bold")
    elif v["type"] == "analogy-illustration":
        pen.text(W / 2, 160, "is like…", 10, pen.muted, "middle", italic=True)


def _annotated(pen, v, b, years, nums, places, people):
    d = b["data"]
    _frame(pen, 12, 12, W - 24, H - 24)
    drawn = _scene(pen, d.get("objects") or [], d.get("setting") or [], box=(16, 18, W - 16, H - 16), scale=0.9)
    n = len(drawn)
    for k in range(min(2, n)):
        x = 16 + (W - 32) * (k + 1) / (n + 1)
        pen.circle(x, 105, 24, color=pen.hi, w=2)
        pen.circle(x + 20, 72, 7, color=pen.hi, fill=pen.bg)
        pen.text(x + 20, 75, f"{k + 1}", 8.5, pen.hi, "middle", "bold")
    lab = people[0] if people else (nums[0][0] if nums else "what to notice")
    pen.text(20, 30, _clip(lab, 30), 10, pen.hi, "start", "bold")


def _thumbs(pen, v, b, years, nums, places, people):
    objs = b["data"].get("objects") or ["person"]
    for r in range(3):
        for c in range(6):
            hi = (r * 6 + c) % 7 == 3
            x, y = 12 + c * 40, 14 + r * 48
            pen.rect(x, y, 34, 40, color=pen.hi if hi else pen.muted, fill=(pen.hi + "22") if hi else "none")
            pic.draw(pen, objs[(r * 6 + c) % len(objs)], x + 17, y + 34, 22, color=pen.hi if hi else pen.muted)


def _cutout(pen, v, b, years, nums, places, people):
    objs = [o for o in (b["data"].get("objects") or []) if o in pic.DRAW] or ["phone", "car", "house", "bus"]
    for k, o in enumerate((objs * 3)[:4]):
        x = 38 + k * 62
        pen.circle(x, 85, 27, color=pen.muted, fill=pen.light)
        pic.draw(pen, o, x, 102, 32)
    pen.text(W / 2, 145, "Which of these do you remember?", 10, pen.hi, "middle", "bold")


def _audio(pen, v, b, years, nums, places, people):
    pen.circle(30, 85, 14, color=pen.hi)
    pen.poly([(25, 77), (37, 85), (25, 93)], color=pen.hi, fill=pen.hi, close=True)
    for k in range(40):
        x = 55 + k * 4.8
        h = 5 + 30 * abs(math.sin(k * 0.7)) * pen.r.uniform(0.4, 1)
        pen.line(x, 85 - h, x, 85 + h, color=pen.muted, w=1.4)
    src = people[0] if people else ((b["data"].get("objects") or [""])[0])
    if src:
        pen.text(55, 140, f"sound: {src}", 9, pen.muted)


def _video(pen, v, b, years, nums, places, people):
    d = b["data"]
    _frame(pen, 12, 12, W - 24, H - 24)
    _scene(pen, d.get("objects") or [], d.get("setting") or [], box=(16, 18, W - 16, H - 16), scale=0.9)
    pen.circle(W / 2, H / 2 - 10, 18, color=pen.hi, fill="#ffffffcc", w=2)
    pen.poly([(W / 2 - 5, H / 2 - 18), (W / 2 + 9, H / 2 - 10), (W / 2 - 5, H / 2 - 2)], color=pen.hi, fill=pen.hi, close=True)


def _fact_box(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, W - 28, H - 28, fill="#fafafa")
    pen.text(26, 36, "What is it?", 11, pen.hi, "start", "bold")
    _wrap(pen, b.get("key_sentence") or b.get("summary", ""), 26, 56, 38, 6)


def _control(pen, v, b, years, nums, places, people):
    d = b["data"]
    pen.rect(10, 10, W - 20, H - 20)
    ser = d.get("series")
    labels = ["your choice", "assumption"]
    if d.get("steps"):
        labels = [_clip(s, 22) for s in d["steps"][:2]] + labels[len(d["steps"][:2]):]
    for k in range(2):
        y = 40 + k * 32
        pen.line(25, y, 150, y, color=pen.muted)
        pen.circle(55 + k * 50, y, 7, color=pen.hi, fill="#fff", w=2)
        pen.text(25, y - 10, labels[k], 8.5, pen.muted)
    pen.rect(165, 28, 75, 60, color=pen.hi)
    res = (ser["points"][-1][2] if ser else (nums[0][0] if nums else "result"))
    pen.text(202, 62, _clip(res, 10), 11, pen.hi, "middle", "bold")
    label = {"calculator": "calculator", "builder-game": "drag to build", "simulator": "try it"}.get(v["type"], v["type"])
    pen.text(W / 2, 140, label, 10, None, "middle", "bold")


def _teaser(pen, v, b, years, nums, places, people):
    objs = b["data"].get("objects") or ["person", "house", "boat"]
    for k in range(3):
        x = 12 + k * 82
        _frame(pen, x, 20, 74, 70)
        pic.draw(pen, objs[k % len(objs)], x + 37, 82, 40)
        pen.line(x, 105, x + 70, 105, color=pen.muted)
        pen.line(x, 117, x + 50, 117, color=pen.grid)


def _generic(pen, v, b, years, nums, places, people):
    pen.rect(14, 14, W - 28, H - 28)
    pen.text(W / 2, H / 2, v["type"].replace("-", " "), 11, pen.muted, "middle")


TEMPLATES = {
    "line-chart": _line_chart,
    "bar-chart": _bar_chart,
    "strip-plot": _strip_plot,
    "scatter-plot": _scatter,
    "treemap": _treemap,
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
