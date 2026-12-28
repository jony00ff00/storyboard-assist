"""Routes and places on a plain base map, with a ruler of true lengths under it."""
from functools import lru_cache

from ..model import ROOT, load
from .ink import ANCHOR, HALO, by_look, fact_value, source_lines, text, tone, wrap

WIDTH = {"wide": 480, "phone": 350}
SIZE = {"wide": 15, "phone": 13}
ROW = 38


@lru_cache
def _land():
    return load(ROOT / "library/basemap/land-110m.json")["polygons"]


def _clip(ring, box):
    """The part of a ring inside a box (Sutherland-Hodgman)."""
    west, east, south, north = box
    for axis, edge, sign in ((0, west, 1), (0, east, -1), (1, south, 1), (1, north, -1)):
        out = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            a_in, b_in = (a[axis] - edge) * sign >= 0, (b[axis] - edge) * sign >= 0
            if a_in != b_in:
                t = (edge - a[axis]) / (b[axis] - a[axis])
                cut = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
                cut[axis] = edge
                out.append(cut)
            if b_in:
                out.append(b)
        ring = out
        if not ring:
            return []
    return ring


def on_land(lon, lat):
    """Whether a point is on the base map's land."""
    def inside(ring):
        hit = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                hit = not hit
        return hit
    return any(inside(rings[0]) and not any(map(inside, rings[1:])) for rings in _land())


def land_crossings(part):
    """Points where a route runs over land, other than near the canals and narrow straits it names."""
    allowed, out = part.get("over_land_at", []), []
    for path in part["paths"]:
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            n = max(1, int(max(abs(x2 - x1), abs(y2 - y1)) * 4))
            for i in range(n + 1):
                lon, lat = x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n
                if on_land(lon, lat) and not any(abs(lon - a) <= 2.5 and abs(lat - b) <= 2.5 for a, b in allowed):
                    out.append((round(lon, 1), round(lat, 1)))
    return out


def _projection(desc, view):
    s = desc["scene"]
    k = WIDTH[view] / (s["east"] - s["west"])
    return lambda point: ((point[0] - s["west"]) * k, (s["north"] - point[1]) * k * s.get("stretch", 1))


def _rows(desc):
    return [p for p in desc["parts"] if p["draw"] == "length"]


def _foot(desc, view):
    s = desc["scene"]
    return _projection(desc, view)((s["west"], s["south"]))[1]


def _source_y(desc, view):
    notes = max((len(_note_lines(p, view)) for p in desc["parts"] if p["draw"] == "total"), default=0)
    return _foot(desc, view) + 14 + ROW * len(_rows(desc)) + 20 * notes + 20


def _note_lines(part, view):
    return wrap(part["text"], 58 if view == "wide" else 46)


def geometry(desc, view):
    return dict(top=0, width=WIDTH[view], height=source_lines(desc, _source_y(desc, view), view)[1] + 6)


def _line(points, width, colour, extra=""):
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"{extra}/>'


SIDES = {"right": (9, 5, "start"), "left": (-9, 5, "end"), "above": (0, -11, "middle"), "below": (0, 21, "middle")}


def _named(x, y, side, size, words, colour="ink", weight=600):
    dx, dy, anchor = SIDES[side]
    lines = words.split("\n")
    y += dy - (17 * (len(lines) - 1) if side == "above" else 0)
    return "".join(text(x + dx, y + (size + 2) * i, size, line, colour, weight, HALO + ANCHOR[anchor]) for i, line in enumerate(lines))


def layers(desc, view):
    s, to, size = desc["scene"], _projection(desc, view), SIZE[view]
    box = (s["west"], s["east"], s["south"], s["north"])
    land = ""
    for rings in _land():
        for ring in filter(None, (_clip(r, box) for r in rings)):
            land += "M" + "L".join("{:.1f} {:.1f}".format(*to(p)) for p in ring) + "Z"
    base = f'<path d="{land}" fill="var(--hull)" fill-rule="evenodd"/>' + source_lines(desc, _source_y(desc, view), view)[0]
    out = {k: [] for k in ("route", "place", "label", "length", "total")}
    most = max((fact_value(desc, p["fact"]) for p in _rows(desc)), default=1)
    for part in desc["parts"]:
        for state, steps in by_look(part).items():
            kind = part["draw"]
            if kind == "route":
                lines = [[to(p) for p in path] for path in part["paths"]]
                svg = "".join(_line(line, 6, "var(--bg)") for line in lines) + "".join(_line(line, 2.5, tone(state)) for line in lines)
            elif kind == "place":
                x, y = to(part["at"])
                ring = ' stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="2 2" fill="none"' if part.get("approximate") else ' fill="var(--ink)" stroke="var(--bg)" stroke-width="2"'
                svg = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{8 if part.get("approximate") else 5}"{ring}/>' + _named(x, y, part["side"], size, part["text"])
            elif kind == "label":
                x, y = to(part["at"])
                svg = _named(x, y, part["side"], size - 1, part["text"], "soft", 400)
            elif kind == "length":
                y = _foot(desc, view) + 28 + ROW * _rows(desc).index(part)
                svg = text(0, y, size, part["text"]) + f'<path d="M0 {y + 10:g}H{WIDTH[view] * fact_value(desc, part["fact"]) / most:.1f}" stroke="{tone(state)}" stroke-width="7"/>'
            elif kind == "total":
                y = _foot(desc, view) + 30 + ROW * len(_rows(desc))
                svg = "".join(text(0, y + 20 * i, size, line, weight=700) for i, line in enumerate(_note_lines(part, view)))
            else:
                continue
            out[kind].append((part["name"], steps, svg))
    return [("base", None, base), *(layer for kind in out.values() for layer in kind)]


def words(part, state):
    return part.get("text", "").replace("\n", " ")
