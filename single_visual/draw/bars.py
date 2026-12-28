"""Columns on one zero baseline. Every height and every number comes from a fact."""
from .ink import ANCHOR, by_look, fact_value, source_lines, text, tone, value_text, wrap

PLOT = {"wide": dict(width=480, base=262, tall=200, bar=44, size=15, note=14, chars=8.2),
        "phone": dict(width=350, base=222, tall=164, bar=34, size=13, note=13, chars=7.4)}


def _columns(desc, view):
    """{fact id: (left edge of its slot, slot width, top of its bar)}"""
    p, columns = PLOT[view], desc["scene"]["columns"]
    slot = p["width"] / len(columns)
    most = max(fact_value(desc, c["fact"]) for c in columns)
    return {c["fact"]: (slot * i, slot, p["base"] - p["tall"] * fact_value(desc, c["fact"]) / most) for i, c in enumerate(columns)}


def _labels(desc, view):
    """The words under each column, on as many lines as they need."""
    p, columns = PLOT[view], desc["scene"]["columns"]
    return [wrap(c["label"], max(6, int(p["width"] / len(columns) / p["chars"]))) for c in columns]


def _foot(desc, view):
    """Where the source line starts, under the labels."""
    return PLOT[view]["base"] + 50 + 17 * (max(map(len, _labels(desc, view))) - 1)


def _note(desc, part, view):
    """Where a note goes: on top of the columns it spans, clear of their numbers. (x, y of the last line, lines)"""
    p, at, facts = PLOT[view], _columns(desc, view), [c["fact"] for c in desc["scene"]["columns"]]
    first = facts.index(part["at"])
    spanned = [at[f] for f in facts[first:first + part["span"]]]
    lines = wrap(part["text"], int(sum(s[1] for s in spanned) / p["chars"]))
    return spanned[0][0] + (spanned[0][1] - p["bar"]) / 2, min(s[2] for s in spanned) - 34, lines


def geometry(desc, view):
    p = PLOT[view]
    _, end = source_lines(desc, _foot(desc, view), view)
    top = p["base"] - p["tall"] - 26
    for part in desc["parts"]:
        if part["draw"] == "note":
            _, low, lines = _note(desc, part, view)
            top = min(top, low - 17 * len(lines))
    return dict(top=top, width=p["width"], height=end + 6 - top)


def _bar(left, slot, top, p, colour):
    x, w, r = left + (slot - p["bar"]) / 2, p["bar"], 4
    return (f'<path d="M{x:g} {p["base"]}V{top + r:g}Q{x:g} {top:g} {x + r:g} {top:g}H{x + w - r:g}'
            f'Q{x + w:g} {top:g} {x + w:g} {top + r:g}V{p["base"]}Z" fill="{colour}"/>')


def layers(desc, view):
    p, at = PLOT[view], _columns(desc, view)
    base = "".join(text(at[c["fact"]][0] + at[c["fact"]][1] / 2, p["base"] + 20 + 17 * i, p["size"], line, "soft", extra=ANCHOR["middle"])
                   for c, lines in zip(desc["scene"]["columns"], _labels(desc, view)) for i, line in enumerate(lines))
    base += source_lines(desc, _foot(desc, view), view)[0]
    out = [("base", None, base)]
    for part in desc["parts"]:
        for state, steps in by_look(part).items():
            svg = ""
            if part["draw"] == "bars":
                for fact in part["facts"]:
                    left, slot, top = at[fact]
                    svg += _bar(left, slot, top, p, tone(state))
                    svg += text(left + slot / 2, top - 8, p["size"], value_text(desc, fact), weight=700 if state == "Blue" else 400, extra=ANCHOR["middle"])
            elif part["draw"] == "note":
                x, low, lines = _note(desc, part, view)
                svg = "".join(text(x, low - 17 * (len(lines) - 1 - i), p["note"], line, "hi" if part.get("tone") == "Blue" else "soft") for i, line in enumerate(lines))
            if svg:
                out.append((part["name"], steps, svg))
    # The baseline is drawn over the feet of the columns.
    return out + [("baseline", None, f'<path d="M0 {p["base"]}H{p["width"]}" stroke="var(--ink)"/>')]


def words(part, state):
    return part.get("text", "")
