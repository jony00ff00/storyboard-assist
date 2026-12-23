#!/usr/bin/env python3
"""Test the single-visual app: the four examples pass, each kind of mistake is
caught, the packs in the repo are up to date, and a bad draft goes back to
Claude (a stand-in, so no key is needed and nothing is billed).

Usage: python3 scripts/test_single_visual.py
"""
import copy
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from single_visual import draft, draw, pack  # noqa: E402
from single_visual.check import check  # noqa: E402
from single_visual.model import full_text, load, text_view  # noqa: E402

PACKS = ROOT / "docs/single-visual"
FERRY = PACKS / "ferry"


def edit(desc, *path, value):
    """A copy with one value changed."""
    new = copy.deepcopy(desc)
    spot = new
    for key in path[:-1]:
        spot = spot[key]
    spot[path[-1]] = value
    return new


class Reply:
    """What the Anthropic SDK gives back, as far as draft.py looks."""
    stop_reason = "end_turn"

    def __init__(self, text):
        self.content = [SimpleNamespace(type="text", text=text)]


class FakeClaude:
    """Answers with the given texts in turn and keeps what it was sent."""

    def __init__(self, *texts):
        self.texts, self.sent = list(texts), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self.stream))

    @contextmanager
    def stream(self, **request):
        self.sent.append(copy.deepcopy(request["messages"]))
        yield SimpleNamespace(get_final_message=lambda: Reply(self.texts.pop(0)))


def drafting(good, fails):
    """A draft with a mistake goes back to Claude with the problem named, and is given up after ROUNDS tries."""
    right = json.dumps(good, ensure_ascii=False)
    wrong = right.replace("13,800 nautical miles and takes", "14,800 nautical miles and takes")
    claude = FakeClaude("Here it is: " + wrong, right)
    desc, problems, rounds = draft.draft(claude, good["article"], "Take one ship")
    if problems or rounds != 2 or desc != good:
        fails.append(f"a corrected draft should pass in round 2, got round {rounds}: {problems}")
    if "14800 is not in the article" not in claude.sent[1][-1]["content"]:
        fails.append("the second request should name the problem")
    _, problems, rounds = draft.draft(FakeClaude(*[wrong] * draft.ROUNDS), good["article"], "Take one ship")
    if not problems or rounds != draft.ROUNDS:
        fails.append("a draft that stays wrong should be handed back with its problems")
    _, problems, _ = draft.draft(FakeClaude(*["Sorry"] * draft.ROUNDS), good["article"], "Take one ship")
    if not any("not one JSON object" in p for p in problems):
        fails.append("a reply without JSON should be a problem, not a crash")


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

    chart, route_map, diagram = (load(PACKS / f"{n}/description.json") for n in ("suez-ships", "two-routes", "gatun-locks"))
    expect("a column nobody draws", edit(chart, "parts", 1, "facts", value=["ships-2020"]), "each column must be drawn by one bars part")
    expect("a column with an invented height", edit(chart, "facts", 4, "value", value=15000), "15000 is not in the article")
    expect("a route over land", edit(route_map, "parts", 1, "over_land_at", value=[[-5.5, 36]]), "runs over land")
    expect("a ruler with an invented number", edit(route_map, "parts", 13, "text", value="Through Suez: 9,000 nautical miles"), "9000 is not in the article")
    expect("a guessed place nobody asks about", edit(route_map, "parts", 4, "approximate", value=True), "a question must ask about it")
    expect("a state with no look", edit(diagram, "parts", 9, "states", value=["At sea", "Sunk", None, None, None]), "no look for 'Sunk'")
    expect("a still with steps", edit(route_map, "scroll", value=False), "a still has one step")
    expect("a clip moment that does not exist", edit(route_map, "references", 0, "moment", value=9), "no clip moment at step 9")

    for folder in sorted(p.parent for p in PACKS.glob("*/description.json")):
        desc = load(folder / "description.json")
        if check(desc, folder):
            fails.append(f"{folder.name} should pass: {check(desc, folder)}")
            continue
        whole = full_text(desc)
        steps = [step for block in whole for step, _ in block["lines"] if step]
        if steps != [s["n"] for s in desc["steps"]]:
            fails.append(f"{folder.name}: the full text should hold every step once, in order, got {steps}")
        for block in whole:
            original = " ".join(" ".join(text_view(parts, "original") for _, parts in block["lines"]).split())
            if original != block["original"]:
                fails.append(f"{folder.name}: the full text lost words: {block['original'][:50]}")
        made = {"index.html": pack.page(desc), "passage.md": pack.passage(desc), "data.csv": pack.data(desc)}
        for step in steps:
            made |= {f"step-{step}.svg": draw.still(desc, step, "wide"), f"step-{step}-phone.svg": draw.still(desc, step, "phone")}
        for name, text in made.items():
            if (folder / name).read_text(encoding="utf-8") != text:
                fails.append(f"{folder.name}/{name} is out of date: run python3 -m single_visual docs/single-visual/{folder.name}")

    drafting(route_map, fails)
    if draw.still(good, 3, "wide").count("<circle") != 112:
        fails.append("step 3 should draw 112 places")

    for f in fails:
        print("FAIL", f)
    print("single visual: " + (f"{len(fails)} failed" if fails else "all checks passed"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
