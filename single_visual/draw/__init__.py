"""Draw a visual as SVG layers.

Each part is drawn once for each look it takes, and each look is a layer that
is on at the steps where the part has it. A step therefore only fades layers;
nothing can move or change size.

A module for each kind of drawing gives geometry(desc, view), layers(desc,
view) and words(part, state). view is "wide" or "phone".
"""
from html import escape

from . import bars, diagram, dots, lines, maps
from .ink import COLOURS

KINDS = {"dot-count": dots, "bar-chart": bars, "line-chart": lines, "map": maps, "diagram": diagram}


def layers(desc, view):
    return KINDS[desc["kind"]].layers(desc, view)


def words(desc, part, state):
    """What a part writes on screen in one state, for the checks."""
    return KINDS[desc["kind"]].words(part, state) if state is not None else ""


def _box(desc, view):
    g = KINDS[desc["kind"]].geometry(desc, view)
    return g["top"], g["width"], g["height"]


def ratio(desc):
    """Height over width of the wide drawing."""
    _, width, height = _box(desc, "wide")
    return height / width


def drawing(desc, step, view, extra=""):
    """The whole drawing at one step, for the page. Layers that are off stay in the markup so they can fade."""
    top, width, height = _box(desc, view)
    label = escape(desc["steps"][step - 1]["describe"], quote=True)
    body = "".join(svg if steps is None else
                   f'<g class="layer{" on" if step in steps else ""}" data-steps="{" ".join(map(str, steps))}" data-part="{escape(name, quote=True)}">{svg}</g>'
                   for name, steps, svg in layers(desc, view))
    return f'<svg {extra} viewBox="0 {top:g} {width:g} {height:g}" role="img" aria-label="{label}">{body}</svg>'


def still(desc, step, view):
    """One step as a standalone SVG file: only what is on screen, in named groups, with plain colours."""
    top, width, height = _box(desc, view)
    title = escape(desc["steps"][step - 1]["describe"])
    body = "".join(f'\n  <g id="{escape(name.lower().replace(" ", "-"), quote=True)}">{svg}</g>'
                   for name, steps, svg in layers(desc, view) if steps is None or step in steps)
    for name, value in COLOURS.items():
        body = body.replace(f"var(--{name})", value)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {top:g} {width:g} {height:g}" '
            f'width="{width:g}" height="{height:g}" font-family="Libre Franklin, Arial, sans-serif">'
            f'\n  <title>{title}</title>{body}\n</svg>\n')
