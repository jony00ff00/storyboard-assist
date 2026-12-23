"""A composition in simple shapes for an illustrator to work from.

Shapes are placed on a 480-wide grid. On a phone the grid shrinks to 350 but
the type keeps a readable size.
"""
from .ink import ANCHOR, HALO, TONES, by_look, source_lines, text, tone

VIEWS = {"wide": (1, 15, 24), "phone": (350 / 480, 13, 20)}


def geometry(desc, view):
    k = VIEWS[view][0]
    _, end = source_lines(desc, desc["scene"]["height"] * k + 22, view)
    return dict(top=0, width=480 * k, height=end + 6)


def _shape(s, k, size, big):
    at = lambda points: " ".join(f"{x * k:.1f},{y * k:.1f}" for x, y in points)  # noqa: E731
    colour = tone(s["tone"])
    if s["shape"] == "area":
        return f'<polygon points="{at(s["points"])}" fill="{colour}"/>'
    if s["shape"] == "text":
        x, y = s["points"][0]
        step = (big if s.get("big") else size) + 2
        return "".join(text(round(x * k, 1), round(y * k + step * i, 1), step - 2, line, TONES[s["tone"]], 700 if s.get("big") else 400, HALO + ANCHOR[s.get("anchor", "start")])
                       for i, line in enumerate(s["words"].split("\n")))
    dash = ' stroke-dasharray="4 4"' if s.get("dashed") else ""
    svg = f'<polyline points="{at(s["points"])}" fill="none" stroke="{colour}" stroke-width="{s.get("width", 2)}" stroke-linejoin="round"{dash}/>'
    if s["shape"] == "arrow":
        (x0, y0), (x1, y1) = s["points"][-2:]
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5
        ux, uy, x1, y1 = (x1 - x0) / length, (y1 - y0) / length, x1 * k, y1 * k
        svg += (f'<polygon points="{x1 + 5 * ux:.1f},{y1 + 5 * uy:.1f} {x1 - 5 * ux - 5 * uy:.1f},{y1 - 5 * uy + 5 * ux:.1f} '
                f'{x1 - 5 * ux + 5 * uy:.1f},{y1 - 5 * uy - 5 * ux:.1f}" fill="{colour}"/>')
    return svg


def layers(desc, view):
    k, size, big = VIEWS[view]
    out = [("base", None, source_lines(desc, desc["scene"]["height"] * k + 22, view)[0])]
    for part in desc["parts"]:
        out += [(part["name"], steps, "".join(_shape(s, k, size, big) for s in part["looks"][state])) for state, steps in by_look(part).items()]
    return out


def words(part, state):
    return " ".join(s["words"].replace("\n", " ") for s in part["looks"][state] if s["shape"] == "text")
