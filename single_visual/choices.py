"""The writer's decisions: accept, reject or reword a sentence, and what that does to the rest."""
import copy
import difflib
import re

from .model import text_view


def group(desc, i):
    """The sentences that stand or fall with sentence i: the pieces of one sentence the draft split."""
    def runs_on(n):
        return bool(re.search(r"[^\s.!?”\"]\s*$", text_view(desc["sentences"][n]["parts"], "original")))
    first = last = i
    while first > 0 and runs_on(first - 1):
        first -= 1
    while last < len(desc["sentences"]) - 1 and runs_on(last):
        last += 1
    return list(range(first, last + 1))


def decide(desc, i, decision):
    """A copy with sentence i, and the pieces split off with it, accepted, rejected or undecided (None)."""
    desc = copy.deepcopy(desc)
    for n in group(desc, i):
        desc["sentences"][n].pop("decision", None)
        if decision and changed(desc["sentences"][n]):
            desc["sentences"][n]["decision"] = decision
    return desc


def changed(sentence):
    return text_view(sentence["parts"], "original") != text_view(sentence["parts"], "proposed")


def parts(original, proposed):
    """One sentence marked against another: what stays, what is cut, what is added."""
    old, new = re.findall(r"\s+|[^\s]+", original), re.findall(r"\s+|[^\s]+", proposed)
    out = []
    match = difflib.SequenceMatcher(None, [w for w in old if w.strip()], [w for w in new if w.strip()], autojunk=False)
    # A sentence with little left of the original reads better as one cut and one addition.
    spans = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if match.ratio() > 0.5 else [("replace", 0, len(old), 0, len(new))]
    for what, a, b, c, d in spans:
        if what == "equal":
            out.append("".join(old[a:b]))
        else:
            out += [{"cut": "".join(old[a:b])}] if b > a else []
            out += [{"add": "".join(new[c:d])}] if d > c else []
    return out


def reword(desc, i, words):
    """A copy with the writer's own wording for sentence i, marked against the original."""
    desc = copy.deepcopy(desc)
    sentence = desc["sentences"][i]
    original = text_view(sentence["parts"], "original")
    words = " ".join(words.split())
    lead, tail = original[:len(original) - len(original.lstrip())], original[len(original.rstrip()):]
    marked = parts(original, lead + words + tail if words else "")
    sentence["parts"] = marked or [""]
    added, cut = (any(isinstance(p, dict) and k in p for p in marked) for k in ("add", "cut"))
    sentence["edits"] = ["trim"] * cut * bool(words) + ["add"] * added + ["cut"] * (cut and not words) or ["keep"]
    sentence["decision"] = "accepted"
    if not (added or cut):
        del sentence["decision"]
    if sentence["step"]:
        desc["steps"][sentence["step"] - 1]["label"] = "In your words"
    # The reasons given were for Claude's wording of this sentence.
    for change in desc["changes"]:
        if "sentences" in change:
            change["sentences"] = [n for n in change["sentences"] if n != i]
    desc["changes"] = [c for c in desc["changes"] if c.get("sentences") != []]
    return desc


def settled(desc):
    """(the description with rejected changes undone, what the visual still expects of them)."""
    desc, notes = copy.deepcopy(desc), []
    for i, s in enumerate(desc["sentences"]):
        if s.get("decision") != "rejected":
            continue
        s["parts"], s["edits"] = [text_view(s["parts"], "original")], ["keep"]
        if s["step"]:
            desc["steps"][s["step"] - 1]["label"] = "As you wrote it" if s["parts"][0].strip() else "No sentence"
            if not s["parts"][0].strip():
                notes.append(f"Step {s['step']} has no sentence beside it now." if desc["scroll"] else "The visual has no caption now.")
    gone = {i for i, s in enumerate(desc["sentences"]) if s.get("decision") == "rejected"}
    desc["changes"] = [c for c in desc["changes"] if not c.get("sentences") or set(c["sentences"]) - gone]
    for fact in desc["facts"]:
        homes = [h for h in fact["homes"] if h["in"] != "sentence" or h["as"] in _said(desc, h["step"])]
        if len(homes) < len(fact["homes"]):
            # The article's own words are back, so the fact may simply have gone home.
            back = next((s for s in desc["sentences"] if fact["source"] in text_view(s["parts"], "proposed")), None)
            if back:
                homes.append({"in": "sentence", "step": back["step"], "as": fact["source"]})
            if not homes:
                notes.append(f"“{fact['says']}” is not in the text or the visual now.")
        fact["homes"] = homes or fact["homes"]
    return desc, notes


def _said(desc, step):
    return " ".join(text_view(s["parts"], "proposed") for s in desc["sentences"] if s["step"] == step)


def linked_parts(desc, i):
    """The parts of the drawing sentence i is about: what arrives or changes with it, and what shows the same facts."""
    sentence, names = desc["sentences"][i], set()
    step = sentence["step"]
    for part in desc["parts"]:
        states = part["states"]
        # Everything arrives at step 1, so there only the facts below say what the sentence is about.
        if step > 1 and part["draw"] != "base" and states[step - 1] not in (None, states[step - 2]):
            names.add(part["name"])
    said = text_view(sentence["parts"], "proposed")
    for fact in desc["facts"]:
        still_said = any(h["in"] == "sentence" and h["step"] == step and h["as"] in said for h in fact["homes"])
        if not still_said and fact["source"] not in text_view(sentence["parts"], "original"):
            continue
        for h in fact["homes"]:
            if h["in"] in ("part", "drawn"):
                names.add(h["name"])
            elif h["in"] == "marks":
                names |= {p["name"] for p in desc["parts"] if p["draw"] == "marks" and p["states"][h["step"] - 1] in h["states"]}
    on = {p["name"] for p in desc["parts"] if p["states"][max(step, 1) - 1] is not None}
    if step == 1 and not names & on:
        names = {p["name"] for p in desc["parts"] if p["draw"] != "base"}
    return [p["name"] for p in desc["parts"] if p["name"] in names & on]


