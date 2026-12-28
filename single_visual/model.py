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
    """Lower the first letter, unless it starts a name."""
    return text if text.startswith(tuple(keep)) else text[0].lower() + text[1:]


def proper(desc):
    """Words that keep their capital wherever they stand."""
    return tuple(p["text"].split("\n")[0] for p in desc["parts"]
                 if p["draw"] in ("callout", "place") or p["draw"] == "label" and p.get("text")) + tuple(desc.get("names", []))


def step_notes(desc, step):
    """[(kind, words)] for one step, such as ("Stays", "boat and source line, first dot")."""
    names = proper(desc)
    out = []
    for kind in KINDS:
        hits = []
        for part in desc["parts"]:
            if change_kind(part["states"], step) != kind:
                continue
            name, now = _lower(part["name"], names), part["states"][step - 1]
            if kind == "Changes":
                name += f" ({_lower(part['states'][step - 2])} → {_lower(now)})"
            elif kind == "Fades in" and now not in ("Shown", "Same") and part["draw"] not in ("base", "callout"):
                name += f" ({_lower(now)})"
            hits.append(name)
        if hits:
            out.append((kind, ", ".join(hits)))
    return out


def shows(desc):
    """The parts of a still, in words."""
    text = ", ".join(_lower(p["name"], proper(desc)) for p in desc["parts"])
    return text[0].upper() + text[1:]


def sentence(desc, step):
    return next(s for s in desc["sentences"] if s["step"] == step)


def homes(desc, fact):
    """Where a fact can be found, in words."""
    out = []
    for h in fact["homes"]:
        if h["in"] == "sentence":
            out.append("sentence outside the graphic" if h["step"] == 0 else f"step {h['step']} sentence" if desc["scroll"] else "caption")
        elif h["in"] in ("part", "drawn"):
            out.append(_lower(h["name"], proper(desc)))
        else:
            out.append({"marks": "dots", "source-line": "source line"}[h["in"]])
    text = ", ".join(dict.fromkeys(out))
    return text[0].upper() + text[1:]


def article_lines(desc):
    text = desc["article"].get("text") or (ROOT / desc["article"]["file"]).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def is_heading(line):
    return not re.search(r"[.!?”\"]$", line)


def folded_lines(desc, block):
    """The article lines from one that starts with block['from'] to one that starts with block['to']."""
    lines = article_lines(desc)
    if isinstance(block["from"], int):  # Places in the article, for one whose paragraphs may repeat.
        return lines[block["from"]:block["to"] + 1]
    start = next(i for i, line in enumerate(lines) if line.startswith(block["from"]))
    end = next(i for i, line in enumerate(lines) if line.startswith(block["to"]))
    return lines[start:end + 1]


def _joined(lines):
    """Text that no visual separates runs on as one line."""
    out = []
    for step, parts in lines:
        if out and step is None and out[-1][0] is None:
            out[-1] = (None, [*out[-1][1], " ", *parts])
        else:
            out.append((step, list(parts)))
    return out


def full_text(desc):
    """The whole article, a paragraph at a time: [{heading, original, lines}].

    lines are [(step, parts)], in the proposed order. step is None for text the
    visual does not touch, so a new line starts wherever the visual separates
    two sentences. A sentence with "after" is new and stands under that line of
    the article, such as the words of a visual that sits between two paragraphs.
    """
    same = str.maketrans("‘’“”", "''\"\"")
    waiting = [s for s in desc["sentences"] if "after" not in s]
    out = []
    for at_line, line in enumerate(article_lines(desc)):
        lines, done = [], 0
        while waiting:
            # A new sentence has no original, so it goes in with the next one that has.
            n = next((i for i, s in enumerate(waiting) if text_view(s["parts"], "original").strip()), None)
            if n is None:
                break
            original = text_view(waiting[n]["parts"], "original").strip()
            at = line.translate(same).find(original.translate(same), done)
            if at < 0:
                break
            if line[done:at].strip():
                lines.append((None, [line[done:at].strip()]))
            lines += [(s["step"] or None, s["parts"]) for s in waiting[:n + 1]]
            waiting, done = waiting[n + 1:], at + len(original)
        if line[done:].strip():
            lines.append((None, [line[done:].strip()]))
        lines += [(s["step"] or None, s["parts"]) for s in desc["sentences"] if s.get("after") == at_line]
        out.append({"heading": is_heading(line), "original": line, "lines": _joined(lines)})
    if waiting:  # New sentences at the very end.
        out[-1]["lines"] += [(s["step"] or None, s["parts"]) for s in waiting]
    return out[1:] if out[0]["original"] == desc["article"]["headline"] else out


def reference(ref):
    """A reference with its publisher, title and link from the library. One without a study brings its own."""
    if "study" not in ref:
        return ref
    study = load(ROOT / f"library/studies/{ref['study']}.json")
    source = load(ROOT / f"library/records/{study['record']}.json")["source"]
    return {**ref, "publisher": source["publisher"], "title": source["title"], "url": source["url"]}
