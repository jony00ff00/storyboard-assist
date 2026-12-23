"""A count drawn as dots, one for each person or thing."""
from .ink import text as _text, wrap as _lines

WIDE = dict(width=480, top=48, height=242, x=37, y=177, dx=15, dy=15, r=5, hull="M16 190H464L434 222H46Z",
            number_y=98, label=17, callout_y=254, source_y=280, source=13, wrap=80)
PHONE = dict(width=350, top=44, height=197, x=26.5, y=142, dx=11, dy=11, r=3.9, hull="M8 152H342L318 176H32Z",
             number_y=86, label=16, callout_y=200, source_y=218, source=12, wrap=48)
MARKS = {
    "Filled": 'fill="var(--ink)"',
    "Blue": 'fill="var(--hi)"',
    "Pale blue": 'fill="var(--hi)" fill-opacity=".38"',
    "Empty outline": 'fill="none" stroke="var(--empty)"',
}


def _dots(first, count, state, g, columns):
    r = g["r"] - .5 if state == "Empty outline" else g["r"]
    return "".join(f'<circle cx="{g["x"] + g["dx"] * (i % columns):g}" cy="{g["y"] - g["dy"] * (i // columns):g}" '
                   f'r="{r:g}" {MARKS[state]}/>' for i in range(first, first + count))


def geometry(desc, view):
    return WIDE if view == "wide" else PHONE


def layers(desc, view):
    """[(part name, steps it is on, svg)], back to front. The base has steps None: always on."""
    g = geometry(desc, view)
    base = f'<path d="{g["hull"]}" fill="var(--hull)"/>' if desc["scene"]["container"] == "boat" else ""
    for i, line in enumerate(_lines(desc["scene"]["source"], g["wrap"])):
        base += _text(28, g["source_y"] + 15 * i, g["source"], line, "soft")
    out, first = [("base", None, base)], 0
    number = next((p["states"] for p in desc["parts"] if p["draw"] == "number"), [None] * len(desc["steps"]))
    for part in desc["parts"]:
        looks = {}
        for step, state in enumerate(part["states"], 1):
            if state is not None:
                # A label moves over when the number beside it is wider, so its place is part of its look.
                beside = number[step - 1] if part["draw"] == "label" else None
                key = (state, len(beside) if beside else 0) if part["draw"] == "label" else (state, 0)
                looks.setdefault(key, []).append(step)
        for (state, digits), steps in looks.items():
            if part["draw"] == "marks":
                svg = _dots(first, part["count"], state, g, desc["scene"]["columns"])
            elif part["draw"] == "number":
                colour = "hi" if any(p["draw"] == "marks" and p["states"][steps[0] - 1] == "Blue" for p in desc["parts"]) else "ink"
                svg = _text(28, g["number_y"], 46, state, colour, 700)
            elif part["draw"] == "label" and digits:
                svg = _text(40 + 26 * digits, g["number_y"], g["label"], state, "soft")
            elif part["draw"] == "label":
                svg = _text(g["x"] + 13, g["y"] + 5, 15, state)
            elif part["draw"] == "callout":
                x, y, end = g["x"], g["y"], g["callout_y"]
                svg = (f'<circle cx="{x:g}" cy="{y}" r="{g["r"] + 4:g}" fill="none" stroke="var(--hi)" stroke-width="2"/>'
                       f'<path d="M{x:g} {y + g["r"] + 4:g}V{end - 16}" stroke="var(--hi)" stroke-width="1.5"/>'
                       + _text(x - 7, end, 16, part["text"], "hi", 700))
            else:
                continue
            out.append((part["name"], steps, svg))
        first += part.get("count", 0)
    return out


def words(part, state):
    """The words a part puts on screen."""
    return {"number": state, "label": state, "callout": part.get("text")}.get(part["draw"]) or ""
