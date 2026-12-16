"""Small hand-drawn pictograms for sketches: a boat, a bus, a person, a house
and so on, drawn with the same rough pen as the rest of the sketch so they
stay recognisable but never look finished.

Each function draws one thing standing on (x, y), its bottom centre, about
`s` pixels tall.
"""
import math


def _p(x, y, s):
    return lambda u, v: (x + u * s, y + v * s)


def boat(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.75, -0.32), P(0.8, -0.32), P(0.55, 0), P(-0.6, 0)], color=c, fill=pen.light, close=True)
    pen.poly([P(-0.4, -0.32), P(-0.4, -0.62), P(0.3, -0.62), P(0.42, -0.32)], color=c, close=True)
    for k in range(3):
        pen.circle(*P(-0.25 + k * 0.2, -0.47), max(1.2, s * 0.045), color=c, w=0.8)
    pen.line(*P(0.0, -0.62), *P(0.0, -0.9), color=c)
    pen.poly([P(0.0, -0.9), P(0.18, -0.84), P(0.0, -0.78)], color=pen.hi, fill=pen.hi, close=True)
    waves(pen, x, y + s * 0.06, s * 1.7)


def waves(pen, x, y, width):
    n = 4
    seg = width / n
    pts = [(x - width / 2 + k * seg / 2, y + (2 if k % 2 else -1)) for k in range(2 * n + 1)]
    pen.poly(pts, color=pen.water_ink, w=1)


def bus(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.8, -0.18), P(-0.8, -0.85), P(0.75, -0.85), P(0.82, -0.6), P(0.82, -0.18)], color=c, fill=pen.light, close=True)
    for k in range(4):
        pen.rect(*P(-0.7 + k * 0.33, -0.75), s * 0.26, s * 0.22, color=c)
    pen.rect(*P(0.62, -0.75), s * 0.14, s * 0.5, color=c)
    for u in (-0.5, 0.5):
        pen.circle(*P(u, -0.14), s * 0.13, color=c, fill=pen.bg)


def train(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.9, -0.15), P(-0.9, -0.8), P(0.6, -0.8), P(0.9, -0.45), P(0.9, -0.15)], color=c, fill=pen.light, close=True)
    for k in range(3):
        pen.rect(*P(-0.8 + k * 0.42, -0.7), s * 0.32, s * 0.22, color=c)
    pen.line(*P(-1.0, 0), *P(1.0, 0), color=c)
    for u in (-0.6, -0.3, 0.3, 0.6):
        pen.circle(*P(u, -0.08), s * 0.08, color=c)


def car(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.8, -0.18), P(-0.8, -0.45), P(-0.45, -0.5), P(-0.25, -0.8), P(0.35, -0.8), P(0.55, -0.5), P(0.8, -0.45), P(0.8, -0.18)], color=c, fill=pen.light, close=True)
    pen.line(*P(0.05, -0.78), *P(0.05, -0.5), color=c, w=1)
    for u in (-0.45, 0.45):
        pen.circle(*P(u, -0.15), s * 0.15, color=c, fill=pen.bg)


def plane(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.9, -0.5), P(0.75, -0.55), P(0.95, -0.5), P(0.75, -0.42), P(-0.85, -0.42)], color=c, fill=pen.light, close=True)
    pen.poly([P(-0.05, -0.47), P(-0.35, -0.05), P(-0.15, -0.05), P(0.25, -0.47)], color=c, fill=pen.light, close=True)
    pen.poly([P(-0.05, -0.5), P(-0.3, -0.9), P(-0.12, -0.9), P(0.2, -0.52)], color=c, close=True)
    pen.poly([P(-0.8, -0.47), P(-0.95, -0.78), P(-0.82, -0.78), P(-0.65, -0.48)], color=c, close=True)


def house(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.rect(*P(-0.5, -0.6), s, s * 0.6, color=c, fill=pen.light)
    pen.poly([P(-0.62, -0.58), P(0, -1.0), P(0.62, -0.58)], color=c, fill=pen.light, close=True)
    pen.rect(*P(-0.12, -0.32), s * 0.24, s * 0.32, color=c)
    pen.rect(*P(0.22, -0.5), s * 0.18, s * 0.16, color=c)


def hospital(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.rect(*P(-0.6, -0.85), s * 1.2, s * 0.85, color=c, fill=pen.light)
    pen.rect(*P(-0.14, -0.75), s * 0.28, s * 0.28, color=pen.hi, fill=pen.bg)
    pen.line(*P(0, -0.71), *P(0, -0.51), color=pen.hi, w=2.2)
    pen.line(*P(-0.1, -0.61), *P(0.1, -0.61), color=pen.hi, w=2.2)
    pen.rect(*P(-0.12, -0.3), s * 0.24, s * 0.3, color=c)
    for u in (-0.45, 0.3):
        pen.rect(*P(u, -0.42), s * 0.15, s * 0.14, color=c)


def school(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.rect(*P(-0.65, -0.55), s * 1.3, s * 0.55, color=c, fill=pen.light)
    pen.poly([P(-0.7, -0.53), P(0, -0.85), P(0.7, -0.53)], color=c, fill=pen.light, close=True)
    pen.line(*P(0, -0.85), *P(0, -1.15), color=c, w=1)
    pen.poly([P(0, -1.15), P(0.25, -1.08), P(0, -1.0)], color=pen.hi, fill=pen.hi, close=True)
    pen.circle(*P(0, -0.65), s * 0.07, color=c)
    for u in (-0.5, -0.25, 0.1, 0.35):
        pen.rect(*P(u, -0.4), s * 0.14, s * 0.18, color=c)


def shop(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.rect(*P(-0.6, -0.65), s * 1.2, s * 0.65, color=c, fill=pen.light)
    pts = [P(-0.7 + k * 0.175, -0.65 if k % 2 else -0.85) for k in range(9)]
    pen.poly(pts, color=pen.hi, w=1.6)
    pen.line(*P(-0.7, -0.85), *P(0.7, -0.85), color=c)
    pen.rect(*P(-0.45, -0.45), s * 0.5, s * 0.25, color=c)
    pen.rect(*P(0.2, -0.45), s * 0.22, s * 0.45, color=c)


def factory(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.poly([P(-0.8, 0), P(-0.8, -0.5), P(-0.5, -0.7), P(-0.5, -0.5), P(-0.2, -0.7), P(-0.2, -0.5), P(0.1, -0.7), P(0.1, -0.5), P(0.4, -0.5), P(0.4, 0)], color=c, fill=pen.light, close=True)
    pen.rect(*P(0.45, -1.0), s * 0.18, s * 1.0, color=c, fill=pen.light)
    for k in range(3):
        pen.circle(*P(0.6 + k * 0.12, -1.1 - k * 0.12), s * (0.06 + k * 0.03), color=pen.muted, w=0.8)


def coins(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    for k in range(4):
        pen.ellipse(*P(0, -0.12 - k * 0.15), s * 0.42, s * 0.12, color=c, fill=pen.light)
    pen.text(*P(0, -0.67), "$", s * 0.45, pen.hi, "middle", "bold")


def phone(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.rect(*P(-0.3, -1.0), s * 0.6, s, color=c, fill=pen.light)
    pen.rect(*P(-0.23, -0.9), s * 0.46, s * 0.72, color=c, fill=pen.bg)
    pen.circle(*P(0, -0.09), s * 0.04, color=c)


def tree(pen, x, y, s, color=None):
    P = _p(x, y, s)
    pen.line(*P(0, 0), *P(0, -0.5), color=pen.ink, w=2)
    for u, v, r in ((0, -0.75, 0.28), (-0.22, -0.6, 0.22), (0.22, -0.6, 0.22)):
        pen.circle(*P(u, v), s * r, color=pen.green, fill=pen.green + "44")


def palm(pen, x, y, s):
    P = _p(x, y, s)
    pen.poly([P(0, 0), P(0.05, -0.4), P(0.12, -0.8)], color=pen.ink, w=1.8)
    top = P(0.12, -0.8)
    for a in (-160, -120, -60, -20, 20):
        r = math.radians(a)
        pen.poly([top, (top[0] + math.cos(r) * s * 0.22, top[1] + math.sin(r) * s * 0.18 - 2), (top[0] + math.cos(r) * s * 0.4, top[1] + math.sin(r) * s * 0.2 + 3)], color=pen.green, w=1.4)


def island(pen, x, y, s, color=None):
    P = _p(x, y, s)
    pen.poly([P(-0.9, 0), P(-0.6, -0.25), P(-0.1, -0.35), P(0.4, -0.3), P(0.9, 0)], color=pen.muted, fill=pen.land, close=True)
    palm(pen, x + s * 0.05, y - s * 0.3, s * 0.75)
    waves(pen, x, y + 3, s * 2)


def mountain(pen, x, y, s, color=None):
    P = _p(x, y, s)
    pen.poly([P(-0.9, 0), P(-0.3, -0.9), P(0.1, -0.4), P(0.35, -0.7), P(0.9, 0)], color=pen.ink, fill=pen.land, close=True)
    pen.poly([P(-0.42, -0.72), P(-0.3, -0.9), P(-0.18, -0.72)], color=pen.ink, fill=pen.bg, close=True)


def bird(pen, x, y, s, color=None):
    P = _p(x, y, s)
    pen.poly([P(-0.5, -0.6), P(-0.25, -0.75), P(0, -0.55), P(0.25, -0.75), P(0.5, -0.6)], color=color or pen.ink, w=1.8)


def fish(pen, x, y, s, color=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.ellipse(*P(0, -0.4), s * 0.45, s * 0.22, color=c, fill=pen.light)
    pen.poly([P(0.42, -0.4), P(0.7, -0.6), P(0.7, -0.2)], color=c, fill=pen.light, close=True)
    pen.circle(*P(-0.25, -0.45), max(1.2, s * 0.04), color=c, fill=c)


def person(pen, x, y, s, color=None, fill=None):
    P = _p(x, y, s)
    c = color or pen.ink
    pen.circle(*P(0, -0.82), s * 0.16, color=c, fill=fill or "none")
    pen.poly([P(-0.32, 0), P(-0.3, -0.42), P(-0.14, -0.6), P(0.14, -0.6), P(0.3, -0.42), P(0.32, 0)], color=c, fill=fill or "none")


def head_and_shoulders(pen, x, y, w, h, older=False):
    """A portrait silhouette in a w x h box whose top-left is (x, y)."""
    cx = x + w / 2
    pen.poly([(x + w * 0.08, y + h), (x + w * 0.14, y + h * 0.78), (cx - w * 0.16, y + h * 0.66), (cx, y + h * 0.72), (cx + w * 0.16, y + h * 0.66), (x + w * 0.86, y + h * 0.78), (x + w * 0.92, y + h)], fill=pen.light)
    pen.line(cx - w * 0.07, y + h * 0.6, cx - w * 0.07, y + h * 0.68)
    pen.line(cx + w * 0.07, y + h * 0.6, cx + w * 0.07, y + h * 0.68)
    pen.ellipse(cx, y + h * 0.4, w * 0.2, h * 0.22, fill=pen.bg)
    # hair: a cap over the top of the head
    pen.poly([(cx - w * 0.21, y + h * 0.42), (cx - w * 0.2, y + h * 0.24), (cx, y + h * 0.15), (cx + w * 0.2, y + h * 0.24), (cx + w * 0.21, y + h * 0.42), (cx + w * 0.12, y + h * 0.28), (cx - w * 0.12, y + h * 0.27)], fill=pen.muted if older else pen.ink, color=pen.ink, close=True)
    pen.circle(cx - w * 0.07, y + h * 0.42, 1.2, fill=pen.ink, w=0.6)
    pen.circle(cx + w * 0.07, y + h * 0.42, 1.2, fill=pen.ink, w=0.6)
    pen.poly([(cx - w * 0.06, y + h * 0.52), (cx, y + h * 0.54), (cx + w * 0.06, y + h * 0.52)], w=1)


DRAW = {
    "boat": boat, "bus": bus, "train": train, "car": car, "plane": plane, "house": house, "hospital": hospital,
    "school": school, "shop": shop, "factory": factory, "coins": coins, "phone": phone, "tree": tree, "bird": bird,
    "fish": fish, "island": island, "mountain": mountain, "person": person,
}


def draw(pen, name, x, y, s, color=None):
    fn = DRAW.get(name)
    if fn:
        fn(pen, x, y, s, color)
        return True
    return False
