"""Read a visual description and work out what follows from it."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KINDS = ["Stays", "Changes", "Fades in", "Fades out"]


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def text_view(parts, view):
    """One sentence in one view: original, proposed, or a list of (what, words) for changes."""
    pieces = [("keep", p) if isinstance(p, str) else next(iter(p.items())) for p in parts]
    if view == "changes":
        return pieces
    hidden = "add" if view == "original" else "cut"
    return "".join(words for what, words in pieces if what != hidden)


def change_kind(states, step):
    """What happens to a part when a step arrives; None when it is off screen."""
    now, before = states[step - 1], states[step - 2] if step > 1 else None
    if now is None:
        return None if before is None else "Fades out"
    if before is None:
        return "Fades in"
    return "Stays" if now == before else "Changes"


def _lower(text, keep=()):
    return text if text.startswith(tuple(keep)) else text[0].lower() + text[1:]


def step_notes(desc, step):
    """[(kind, words)] for one step, such as ("Stays", "boat and source line, first dot")."""
    names = tuple(p["text"] for p in desc["parts"] if p.get("text"))
    out = []
    for kind in KINDS:
        hits = []
        for part in desc["parts"]:
            if change_kind(part["states"], step) != kind:
                continue
            name, now = _lower(part["name"], names), part["states"][step - 1]
            if kind == "Changes":
                name += f" ({_lower(part['states'][step - 2])} → {_lower(now)})"
            elif kind == "Fades in" and part["draw"] not in ("base", "callout"):
                name += f" ({_lower(now)})"
            hits.append(name)
        if hits:
            out.append((kind, ", ".join(hits)))
    return out


def sentence(desc, step):
    return next(s for s in desc["sentences"] if s["step"] == step)


def homes(desc, fact):
    """Where a fact can be found, in words."""
    out = []
    for h in fact["homes"]:
        if h["in"] == "sentence":
            out.append("sentence before the graphic" if h["step"] == 0 else f"step {h['step']} sentence")
        elif h["in"] == "part":
            out.append(_lower(h["name"]))
        else:
            out.append({"marks": "dots", "source-line": "source line"}[h["in"]])
    text = ", ".join(dict.fromkeys(out))
    return text[0].upper() + text[1:]


def article_lines(desc):
    text = (ROOT / desc["article"]["file"]).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def is_heading(line):
    return not re.search(r"[.!?”\"]$", line)


def folded_lines(desc, block):
    """The article lines from one that starts with block['from'] to one that starts with block['to']."""
    lines = article_lines(desc)
    start = next(i for i, line in enumerate(lines) if line.startswith(block["from"]))
    end = next(i for i, line in enumerate(lines) if line.startswith(block["to"]))
    return lines[start:end + 1]


def reference(ref):
    """A reference with its publisher, title and link from the library."""
    study = load(ROOT / f"library/studies/{ref['study']}.json")
    source = load(ROOT / f"library/records/{study['record']}.json")["source"]
    return {**ref, "publisher": source["publisher"], "title": source["title"], "url": source["url"]}
