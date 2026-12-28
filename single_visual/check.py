"""Check a visual description: nothing invented, nothing lost, nothing drawn wrong."""
import re

from . import draw
from .draw import maps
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
    problems = _shape(desc)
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
    if not desc["scroll"] and n_steps != 1:
        problems.append("a still has one step")
    outside = [i for i, s in enumerate(desc["sentences"]) if s["step"] == 0]
    if [i for b in desc["layout"] for i in b.get("sentences", [])] != outside:
        problems.append(f"the layout must show every step 0 sentence once, in order: {outside}")
    if problems:
        return problems
    problems = _drawing(desc)
    return problems or _text(desc) + _facts(desc, parts) + _links(desc, folder)


def _shape(desc):
    """What the schema finds. Storyboard assist has no jsonschema in the browser; what it
    checks is put together by develop.py, and the tests hold that to the schema."""
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        return []
    schema = Draft202012Validator(load(ROOT / "schema/visual-description.schema.json"))
    return [f"{e.json_path}: {e.message}" for e in schema.iter_errors(desc)]


def _measured(desc):
    """The columns of a bar chart or the points of a line, left to right."""
    return desc["scene"].get({"bar-chart": "columns", "line-chart": "points"}.get(desc["kind"]), [])


def _drawing(desc):
    """What each kind of drawing needs before it can be drawn."""
    values = {f["id"]: f["value"] for f in desc["facts"]}
    columns = [c["fact"] for c in _measured(desc)]
    problems = [f"column {f} has no fact with a value" for f in columns if values.get(f) is None]
    drawn = [f for p in desc["parts"] if p["draw"] in ("bars", "points") for f in p["facts"]]
    if columns and sorted(drawn) != sorted(columns):
        problems.append("each column must be drawn by one bars part")
    for part in desc["parts"]:
        if part["draw"] == "note" and (part["at"] not in columns or columns.index(part["at"]) + part.get("span", 1) > len(columns)):
            problems.append(f"{part['name']}: does not sit above the columns")
        if part["draw"] == "length" and values.get(part["fact"]) is None:
            problems.append(f"{part['name']}: no fact {part['fact']} with a value")
        if part["draw"] == "shapes":
            problems += [f"{part['name']}: no look for '{s}'" for s in set(filter(None, part["states"])) - set(part["looks"])]
        if part["draw"] == "route":
            land = maps.land_crossings(part)
            if land:
                problems.append(f"{part['name']}: runs over land near {land[0]}, at {len(land)} points")
        if part.get("approximate") and not any(part["text"] in q["ask"] for q in desc["questions"]):
            problems.append(f"{part['name']}: its position is approximate, so a question must ask about it")
        if part["draw"] in ("place", "label") and desc["kind"] == "map":
            s, (lon, lat) = desc["scene"], part["at"]
            if not (s["west"] <= lon <= s["east"] and s["south"] <= lat <= s["north"]):
                problems.append(f"{part['name']}: is off the map")
    return problems


def _on_screen(desc):
    """Every word and number the drawing shows at some step."""
    values, shown = {f["id"]: f["value"] for f in desc["facts"]}, {f["id"]: f["shown"] for f in desc["facts"] if "shown" in f}
    out = []
    for part in desc["parts"]:
        out += [draw.words(desc, part, state) for state in part["states"] if state]
        if part["draw"] in ("bars", "points"):
            out += [f"{values[f]:.10g} {shown.get(f, '')}" for f in part["facts"]]
    return out + [c["label"] for c in _measured(desc)]


def _text(desc):
    article = plain(" ".join(article_lines(desc)))
    moves = load(ROOT / "library/prose-moves.json")
    edits, purposes = ({m["id"] for m in moves[k]} for k in ("edits", "purposes"))
    # A figure the writer added is theirs to answer for: a question to them says so.
    known = numbers(article) | {f["value"] for f in desc["facts"] if f.get("by") == "writer" and f["value"] is not None} | set(desc.get("markers", []))
    problems = [f"fact '{f['says']}': {f['value']:g} is not in the article" for f in desc["facts"]
                if f["value"] is not None and f["value"] not in known and not ("shown" in f and f["shown"] in f["source"])]
    for s in desc["sentences"]:
        where = f"sentence at step {s['step']}"
        problems += [f"{where}: unknown move {m}" for m in s["edits"] if m not in edits]
        problems += [f"{where}: unknown purpose {m}" for m in s["purposes"] if m not in purposes]
        original, proposed = (text_view(s["parts"], v) for v in ("original", "proposed"))
        if plain(original) not in article:
            problems.append(f"{where}: the original is not in the article: {original}")
        if desc.get("depth") == "light" and not set(s["edits"]) <= {"keep", "add"}:
            problems.append(f"{where}: at the light depth the writer's sentences stay as they are")
        if (s["edits"] == ["keep"]) != (original == proposed):
            problems.append(f"{where}: 'keep' and the words disagree")
        # Quotes are never reworded: any quote touched by an edit is a problem.
        for quote in re.findall(r"“[^”]*”", original):
            if quote not in proposed:
                problems.append(f"{where}: a quote was changed: {quote}")
        problems += [f"{where}: {n:g} is not in the article" for n in numbers(proposed) - known]
    for part in desc["parts"]:
        for state in filter(None, part["states"]):
            problems += [f"{part['name']}: {n:g} is not in the article" for n in numbers(draw.words(desc, part, state)) - known]
    problems += [f"layout text is not in the article: {b['text'][:50]}" for b in desc["layout"]
                 if "text" in b and plain(b["text"]) not in article]
    lines = article_lines(desc)
    problems += [f"layout: no article line starts with '{b[k]}'" for b in desc["layout"] if "folded" in b and isinstance(b["from"], str)
                 for k in ("from", "to") if not any(line.startswith(b[k]) for line in lines)]
    return problems


def _facts(desc, parts):
    article = plain(" ".join(article_lines(desc)))
    proposed = {}
    for s in desc["sentences"]:
        proposed[s["step"]] = f"{proposed.get(s['step'], '')} {text_view(s['parts'], 'proposed')}".strip()
    problems = []
    for fact in desc["facts"]:
        name = f"fact '{fact['says']}'"
        if fact.get("by") != "writer" and plain(fact["source"]) not in article:
            problems.append(f"{name}: source words are not in the article")
        for h in fact["homes"]:
            if h["in"] == "sentence":
                there = h["as"] in proposed.get(h["step"], "")
            elif h["in"] == "source-line":
                there = h["as"] in desc["scene"]["source"]
            elif h["step"] > len(desc["steps"]):
                there = False
            elif h["in"] == "part":
                part = parts.get(h["name"])
                there = part and h["as"] in draw.words(desc, part, part["states"][h["step"] - 1])
            elif h["in"] == "drawn":
                part = parts.get(h["name"])
                if not (part and part["states"][h["step"] - 1] and fact["id"] in (part.get("facts") or [part.get("fact")])):
                    problems.append(f"{name}: is not drawn by {h['name']} at step {h['step']}")
                continue
            else:
                drawn = sum(p["count"] for p in desc["parts"]
                            if p["draw"] == "marks" and p["states"][h["step"] - 1] in h["states"])
                if drawn != fact["value"]:
                    problems.append(f"{name}: step {h['step']} draws {drawn} marks, not {fact['value']}")
                continue
            if not there:
                problems.append(f"{name}: '{h.get('as')}' is not in the {h.get('name', h['in'])} at step {h.get('step')}")
    # A cut number must still have a home somewhere.
    shown = " ".join([*(text_view(s["parts"], "proposed") for s in desc["sentences"]), *_on_screen(desc)])
    for s in desc["sentences"]:
        lost = numbers(text_view(s["parts"], "original")) - numbers(shown)
        problems += [f"step {s['step']}: {n:g} was cut and is not shown anywhere" for n in lost]
    return problems


def _links(desc, folder):
    problems = []
    for ref in desc["references"]:
        if "study" not in ref:
            continue
        if not (ROOT / f"library/studies/{ref['study']}.json").exists():
            problems.append(f"no study {ref['study']}")
        elif "moment" in ref and ref["moment"] not in [m["step"] for m in load(ROOT / f"library/studies/{ref['study']}.json")["clip_moments"]]:
            problems.append(f"study {ref['study']} has no clip moment at step {ref['moment']}")
        if ref["step"] is not None and ref["step"] > len(desc["steps"]):
            problems.append(f"reference at step {ref['step']}, which does not exist")
        if folder and "clip" in ref:
            if not (folder / f"refs/{ref['clip']}.jpg").exists():
                problems.append(f"missing refs/{ref['clip']}.jpg")
    letters = [d["letter"] for d in desc["desk_notes"]]
    if len(letters) != len(set(letters)):
        problems.append("two desk notes share a letter")
    return problems
