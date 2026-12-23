"""Check a visual description: nothing invented, nothing lost, nothing drawn wrong."""
import re

from jsonschema import Draft202012Validator

from .model import ROOT, article_lines, load, text_view

NUMBER_WORDS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"[‘’“”\"']", "'", text))


def numbers(text):
    """Every number in a text, as digits or words. 'one' is left out: it is rarely a count."""
    found = {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
    return found | {float(NUMBER_WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in NUMBER_WORDS and w != "one"}


def check(desc, folder=None):
    """A list of problems; empty when the description holds together."""
    schema = Draft202012Validator(load(ROOT / "schema/visual-description.schema.json"))
    problems = [f"{e.json_path}: {e.message}" for e in schema.iter_errors(desc)]
    if problems:
        return problems
    n_steps = len(desc["steps"])
    if [s["n"] for s in desc["steps"]] != list(range(1, n_steps + 1)):
        problems.append("steps must be numbered from 1 in order")
    if sorted(s["step"] for s in desc["sentences"] if s["step"]) != list(range(1, n_steps + 1)):
        problems.append("each step needs exactly one sentence entry")
    parts = {p["name"]: p for p in desc["parts"]}
    problems += [f"{p['name']}: needs {n_steps} states" for p in desc["parts"] if len(p["states"]) != n_steps]
    if [s for b in desc["layout"] for s in b.get("steps", [])] != list(range(1, n_steps + 1)):
        problems.append("the layout must show every step once, in order")
    if problems:
        return problems
    return problems + _text(desc) + _facts(desc, parts) + _links(desc, folder)


def _text(desc):
    article = plain(" ".join(article_lines(desc)))
    moves = load(ROOT / "library/prose-moves.json")
    edits, purposes = ({m["id"] for m in moves[k]} for k in ("edits", "purposes"))
    known = numbers(article) | {float(f["value"]) for f in desc["facts"] if f["value"] is not None}
    problems = []
    for s in desc["sentences"]:
        where = f"sentence at step {s['step']}"
        problems += [f"{where}: unknown move {m}" for m in s["edits"] if m not in edits]
        problems += [f"{where}: unknown purpose {m}" for m in s["purposes"] if m not in purposes]
        original, proposed = (text_view(s["parts"], v) for v in ("original", "proposed"))
        if plain(original) not in article:
            problems.append(f"{where}: the original is not in the article: {original}")
        if (s["edits"] == ["keep"]) != (original == proposed):
            problems.append(f"{where}: 'keep' and the words disagree")
        # Quotes are never reworded: any quote touched by an edit is a problem.
        for quote in re.findall(r"“[^”]*”", original):
            if quote not in proposed:
                problems.append(f"{where}: a quote was changed: {quote}")
        problems += [f"{where}: {n:g} is not in the article" for n in numbers(proposed) - known]
    for part in desc["parts"]:
        for state in filter(None, part["states"]):
            problems += [f"{part['name']}: {n:g} is not in the article" for n in numbers(state) - known]
    problems += [f"layout text is not in the article: {b['text'][:50]}" for b in desc["layout"]
                 if "text" in b and plain(b["text"]) not in article]
    lines = article_lines(desc)
    problems += [f"layout: no article line starts with '{b[k]}'" for b in desc["layout"] if "folded" in b
                 for k in ("from", "to") if not any(line.startswith(b[k]) for line in lines)]
    return problems


def _facts(desc, parts):
    article = plain(" ".join(article_lines(desc)))
    proposed = {s["step"]: text_view(s["parts"], "proposed") for s in desc["sentences"]}
    problems = []
    for fact in desc["facts"]:
        name = f"fact '{fact['says']}'"
        if plain(fact["source"]) not in article:
            problems.append(f"{name}: source words are not in the article")
        for h in fact["homes"]:
            if h["in"] == "sentence":
                there = h["as"] in proposed.get(h["step"], "")
            elif h["in"] == "source-line":
                there = h["as"] in desc["scene"]["source"]
            elif h["step"] > len(desc["steps"]):
                there = False
            elif h["in"] == "part":
                there = h["name"] in parts and h["as"] in (parts[h["name"]]["states"][h["step"] - 1] or "")
            else:
                drawn = sum(p["count"] for p in desc["parts"]
                            if p["draw"] == "marks" and p["states"][h["step"] - 1] in h["states"])
                if drawn != fact["value"]:
                    problems.append(f"{name}: step {h['step']} draws {drawn} marks, not {fact['value']}")
                continue
            if not there:
                problems.append(f"{name}: '{h.get('as')}' is not in the {h.get('name', h['in'])} at step {h.get('step')}")
    # A cut number must still have a home somewhere.
    shown = " ".join([*proposed.values(), *(s for p in desc["parts"] for s in p["states"] if s)])
    for s in desc["sentences"]:
        lost = numbers(text_view(s["parts"], "original")) - numbers(shown)
        problems += [f"step {s['step']}: {n:g} was cut and is not shown anywhere" for n in lost]
    return problems


def _links(desc, folder):
    problems = []
    for ref in desc["references"]:
        if not (ROOT / f"library/studies/{ref['study']}.json").exists():
            problems.append(f"no study {ref['study']}")
        if ref["step"] is not None and ref["step"] > len(desc["steps"]):
            problems.append(f"reference at step {ref['step']}, which does not exist")
        if folder and "clip" in ref:
            problems += [f"missing refs/{ref['clip']}.{ext}" for ext in ("mp4", "jpg")
                         if not (folder / f"refs/{ref['clip']}.{ext}").exists()]
    letters = [d["letter"] for d in desc["desk_notes"]]
    if len(letters) != len(set(letters)):
        problems.append("two desk notes share a letter")
    return problems
