#!/usr/bin/env python3
"""Test the single-visual checks: the ferry example passes, and each kind of
mistake is caught. Also checks that the pack in the repo is up to date.

Usage: python3 scripts/test_single_visual.py
"""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from single_visual import draw, pack  # noqa: E402
from single_visual.check import check  # noqa: E402
from single_visual.model import full_text, load, text_view  # noqa: E402

FERRY = ROOT / "docs/single-visual/ferry"


def edit(desc, *path, value):
    """A copy with one value changed."""
    new = copy.deepcopy(desc)
    spot = new
    for key in path[:-1]:
        spot = spot[key]
    spot[path[-1]] = value
    return new


def main():
    good, fails = load(FERRY / "description.json"), []

    def expect(name, desc, words):
        found = check(desc, FERRY)
        if not any(words in p for p in found):
            fails.append(f"{name}: expected a problem with '{words}', got {found}")

    if check(good, FERRY):
        fails.append(f"the ferry example should pass: {check(good, FERRY)}")
    expect("a dot missing", edit(good, "parts", 3, "count", value=102), "draws 111 marks, not 112")
    expect("a wrong big number", edit(good, "parts", 4, "states", value=[None, "120", "9", "9"]), "120 is not in the article")
    expect("an invented number", edit(good, "sentences", 1, "parts", value=[{"add": "Each dot is a passenger, 300 in all."}]), "300 is not in the article")
    expect("a misquoted original", edit(good, "sentences", 3, "parts", value=["Last Saturday it carried ten."]), "the original is not in the article")
    expect("a lost number", edit(edit(good, "sentences", 0, "parts", value=[{"cut": good["sentences"][0]["parts"][0]}]), "sentences", 0, "edits", value=["cut"]), "1988 was cut")
    expect("a missing home", edit(good, "facts", 4, "homes", value=[{"in": "source-line", "as": "logbook"}]), "'logbook' is not in the source-line")
    expect("an edit called keep", edit(good, "sentences", 2, "edits", value=["keep"]), "'keep' and the words disagree")
    expect("an unknown study", edit(good, "references", 0, "study", value="nobody--v1"), "no study nobody--v1")
    quote = {"step": 0, "edits": ["trim"], "purposes": [], "parts": ["“The boat is our road,”", {"cut": " says Siti"}]}
    trimmed_quote = {**quote, "parts": ["“The boat is ", {"cut": "our "}, "road,”"]}
    if any("quote" in p for p in check(edit(good, "sentences", 0, value=quote), FERRY)):
        fails.append("trimming around a quote should be allowed")
    expect("a reworded quote", edit(good, "sentences", 0, value=trimmed_quote), "a quote was changed")

    whole = full_text(good)
    steps = [step for block in whole for step, _ in block["lines"] if step]
    if steps != [1, 2, 3, 4]:
        fails.append(f"the full text should hold every step once, in order, got {steps}")
    for block in whole:
        original = " ".join(filter(None, (text_view(parts, "original") for _, parts in block["lines"])))
        if original != block["original"]:
            fails.append(f"the full text lost words: {block['original'][:50]}")

    for name, made in {"index.html": pack.page(good), "passage.md": pack.passage(good), "data.csv": pack.data(good),
                       "step-3.svg": draw.still(good, 3, draw.WIDE)}.items():
        if (FERRY / name).read_text(encoding="utf-8") != made:
            fails.append(f"{name} is out of date: run python3 -m single_visual docs/single-visual/ferry")
    if draw.still(good, 3, draw.WIDE).count("<circle") != 112:
        fails.append("step 3 should draw 112 places")

    for f in fails:
        print("FAIL", f)
    print("single visual: " + (f"{len(fails)} failed" if fails else "all checks passed"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
