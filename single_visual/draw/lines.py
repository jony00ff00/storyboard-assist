"""One line on a zero baseline, drawn only through the points the article gives.

Each point sits at its true place in time when every label is a year. The line
joins the points that are on screen at a step, so it never shows a value early.
"""
from .ink import ANCHOR, HALO, by_look, fact_value, source_lines, text, tone, value_text, wrap

PLOT = {"wide": dict(width=480, base=262, tall=190, size=15, note=14, chars=8.2, edge=30),
        "phone": dict(width=350, base=222, tall=150, size=13, note=13, chars=7.4, edge=24)}


def _at(desc, view):
    """{fact id: (x, y)}, left to right."""
    p, points = PLOT[view], desc["scene"]["points"]
    years = [pt["label"] for pt in points]
    where = [float(y) for y in years] if all(y.isdigit() for y in years) else list(range(len(points)))
    first, span = where[0], (where[-1] - where[0]) or 1
    most = max(fact_value(desc, pt["fact"]) for pt in points) or 1
    return {pt["fact"]: (p["edge"] + (p["width"] - 2 * p["edge"]) * (w - first) / span, p["base"] - p["tall"] * fact_value(desc, pt["fact"]) / most)
            for pt, w in zip(points, where)}


def _spread(items, gap):
    """The items to write, dropping those that would touch: [(x, width, ...)], most important first."""
    kept = []
    for item in items:
        x, width = item[0], item[1]
        if all(abs(x - k[0]) >= (width + k[1]) / 2 + gap for k in kept):
            kept.append(item)
    return kept


def _note(desc, part, view):
    """(x, anchor, y of the first line, lines): above the plot, with a thin line down to its point."""
    p, at = PLOT[view], _at(desc, view)
    x = at[part["at"]][0]
    anchor = "start" if x < p["width"] / 3 else "end" if x > p["width"] * 2 / 3 else "middle"
    lines = wrap(part["text"], int(p["width"] * .48 / p["chars"]))
    return x, anchor, p["base"] - p["tall"] - 34 - 17 * (len(lines) - 1), lines


def geometry(desc, view):
    p = PLOT[view]
    _, end = source_lines(desc, p["base"] + 50, view)
    top = min([p["base"] - p["tall"] - 26] + [_note(desc, part, view)[2] - 17 for part in desc["parts"] if part["draw"] == "note"])
    return dict(top=top, width=p["width"], height=end + 6 - top)


def layers(desc, view):
    p, at = PLOT[view], _at(desc, view)
    ends = [desc["scene"]["points"][0], desc["scene"]["points"][-1]]
    points = ends + [pt for pt in desc["scene"]["points"] if pt not in ends]
    ticks = _spread([(at[pt["fact"]][0], len(pt["label"]) * p["chars"], pt["label"]) for pt in points], 8)
    base = "".join(text(x, p["base"] + 20, p["size"], label, "soft", extra=ANCHOR["middle"]) for x, _, label in ticks)
    base += source_lines(desc, p["base"] + 50, view)[0]
    out = [("base", None, base + f'<path d="M0 {p["base"]}H{p["width"]}" stroke="var(--ink)"/>')]
    shown = {}  # The line through each set of points that is ever on screen together.
    for step in range(len(desc["steps"])):
        on = tuple(pt["fact"] for pt in desc["scene"]["points"] if any(part["draw"] == "points" and pt["fact"] in part["facts"] and part["states"][step] for part in desc["parts"]))
        shown.setdefault(on, []).append(step + 1)
    for on, steps in shown.items():
        if len(on) > 1:
            d = "M" + "L".join(f"{at[f][0]:.1f} {at[f][1]:.1f}" for f in on)
            out.append(("Line", steps, f'<path d="{d}" fill="none" stroke="var(--soft)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'))
    order = list(at)
    for part in desc["parts"]:
        for state, steps in by_look(part).items():
            svg = ""
            if part["draw"] == "points":
                for f in part["facts"]:
                    (x, y), i, blue = at[f], order.index(f), state == "Blue"
                    svg += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{6 if blue else 4.5}" fill="{tone(state)}" stroke="var(--bg)" stroke-width="2"/>'
                    # A number goes under its point when the line comes down to it from above.
                    words = value_text(desc, f)
                    half = len(words) * p["chars"] / 2
                    rise = [(y - at[order[j]][1]) * half / abs(at[order[j]][0] - x) for j in (i - 1, i + 1) if 0 <= j < len(order)]
                    under = any(r > 11 for r in rise) and not any(r < -11 for r in rise) and y < p["base"] - 26
                    svg += text(min(max(x, half), p["width"] - half), y + 22 if under else y - 12, p["size"], words, weight=700 if blue else 400, extra=HALO + ANCHOR["middle"])
            elif part["draw"] == "note":
                x, anchor, y, lines = _note(desc, part, view)
                svg = f'<path d="M{x:.1f} {y + 17 * (len(lines) - 1) + 6:g}V{at[part["at"]][1] - 30:.1f}" stroke="var(--empty)"/>' if at[part["at"]][1] - 30 > y + 17 * len(lines) else ""
                svg += "".join(text(x, y + 17 * i, p["note"], line, "hi" if part.get("tone") == "Blue" else "soft", extra=ANCHOR[anchor]) for i, line in enumerate(lines))
            if svg:
                out.append((part["name"], steps, svg))
    return out


def words(part, state):
    return part.get("text", "")
