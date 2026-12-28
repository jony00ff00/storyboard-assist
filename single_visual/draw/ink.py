"""Colours and text shared by every kind of drawing."""
from html import escape

COLOURS = {"ink": "#17181a", "soft": "#5b5e63", "hull": "#e6e7e8", "empty": "#a3a6ab", "hi": "#1b62d1", "water": "#cfe0f7", "bg": "#ffffff"}
# The words a description uses for a colour, and the colour each stands for.
TONES = {"Dark": "ink", "Blue": "hi", "Grey": "empty", "Soft": "soft", "Pale grey": "hull", "Pale blue": "water", "White": "bg"}


def tone(name):
    return f"var(--{TONES[name]})"


def text(x, y, size, words, colour="ink", weight=400, extra=""):
    return f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" fill="var(--{colour})"{extra}>{escape(words)}</text>'


HALO = ' stroke="var(--bg)" stroke-width="4" stroke-linejoin="round" paint-order="stroke"'
ANCHOR = {"start": "", "middle": ' text-anchor="middle"', "end": ' text-anchor="end"'}


def wrap(words, width):
    """Lines of at most width characters."""
    lines = [""]
    for word in words.split():
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def source_lines(desc, y, view, x=0):
    """The source line under a drawing, and where it ends."""
    size, width = (13, 72) if view == "wide" else (12, 56)
    lines = wrap(desc["scene"]["source"], width)
    return "".join(text(x, y + 16 * i, size, line, "soft") for i, line in enumerate(lines)), y + 16 * len(lines) - 8


def by_look(part):
    """{state: steps it is on}, for a part whose look depends only on its state."""
    looks = {}
    for step, state in enumerate(part["states"], 1):
        if state is not None:
            looks.setdefault(state, []).append(step)
    return looks


def fact_value(desc, fact_id):
    return next(f["value"] for f in desc["facts"] if f["id"] == fact_id)


def value_text(desc, fact_id):
    """A value as the article writes it ("$1.2 million"), or in plain figures."""
    fact = next(f for f in desc["facts"] if f["id"] == fact_id)
    return fact.get("shown") or shown_number(fact["value"])


def shown_number(value):
    return f"{value:,.10g}" if value >= 10000 else f"{value:g}"
