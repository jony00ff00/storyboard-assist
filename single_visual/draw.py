"""Draw a dot-count visual as SVG layers.

Each part is drawn once for each look it takes, and each look is a layer that
is on at the steps where the part has it. A step therefore only fades layers;
nothing can move or change size.
"""
from html import escape

COLOURS = {"ink": "#17181a", "soft": "#5b5e63", "hull": "#e6e7e8", "empty": "#a3a6ab", "hi": "#1b62d1"}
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


def _text(x, y, size, words, colour="ink", weight=400):
    return f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" fill="var(--{colour})">{escape(words)}</text>'


def _lines(words, width):
    lines = [""]
    for word in words.split():
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def _dots(first, count, state, g, columns):
    r = g["r"] - .5 if state == "Empty outline" else g["r"]
    return "".join(f'<circle cx="{g["x"] + g["dx"] * (i % columns):g}" cy="{g["y"] - g["dy"] * (i // columns):g}" '
                   f'r="{r:g}" {MARKS[state]}/>' for i in range(first, first + count))


def layers(desc, g):
    """[(part name, steps it is on, svg)], back to front. The base has steps None: always on."""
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


def drawing(desc, step, g, extra=""):
    """The whole drawing at one step, for the page. Layers that are off stay in the markup so they can fade."""
    label = escape(desc["steps"][step - 1]["describe"], quote=True)
    body = "".join(svg if steps is None else
                   f'<g class="layer{" on" if step in steps else ""}" data-steps="{" ".join(map(str, steps))}">{svg}</g>'
                   for _, steps, svg in layers(desc, g))
    return f'<svg {extra} viewBox="0 {g["top"]} {g["width"]} {g["height"]}" role="img" aria-label="{label}">{body}</svg>'


def still(desc, step, g):
    """One step as a standalone SVG file: only what is on screen, in named groups, with plain colours."""
    title = escape(desc["steps"][step - 1]["describe"])
    body = "".join(f'\n  <g id="{escape(name.lower().replace(" ", "-"), quote=True)}">{svg}</g>'
                   for name, steps, svg in layers(desc, g) if steps is None or step in steps)
    for name, value in COLOURS.items():
        body = body.replace(f"var(--{name})", value)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {g["top"]} {g["width"]} {g["height"]}" '
            f'width="{g["width"]}" height="{g["height"]}" font-family="Libre Franklin, Arial, sans-serif">'
            f'\n  <title>{title}</title>{body}\n</svg>\n')
