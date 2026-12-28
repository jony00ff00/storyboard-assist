"""Work a suggested visual from the storyboard up into a detailed mock-up.

plain() makes a whole visual description from checked facts alone, so there is
always something to show before Claude is asked, and whatever Claude is asked
for. Claude's answers (parts.py) are laid over it one at a time. Neither can
leave a description that check.py refuses.

setting: where the visual stands. {k: version, title, blocks: the version's
paragraphs in order (storyboard/reading.py), kind, scroll, own: its paragraphs,
after: the paragraph it follows, sections: C's marked sections when it leads,
shows, references}.
work: what the writer and Claude have made of it so far. {facts, words, fit}.
"""
import math
import re

from . import choices
from .check import check, plain as straight
from .draw import maps
from .draw.ink import wrap

# The storyboard's names for a visual, and the drawing that develops each.
KINDS = {"bar-chart": "bar-chart", "strip-plot": "bar-chart", "line-chart": "line-chart", "embedded-tracker": "line-chart",
         "map": "map", "dot-map": "map", "animated-map": "map", "globe": "map"}
NAMES = {"bar-chart": "bar chart", "line-chart": "line chart", "map": "map"}
MOST = 8  # Columns or points that stay readable on a phone.
FEWEST_DEGREES = 14  # A tighter map would show the base map's rough coast as if it were exact.


def _value(f):
    return isinstance(f.get("value"), (int, float))


def _on(facts, kind):
    want = "place" if kind == "map" else "number"
    return [f for f in facts if f.get("on") and f["kind"] == want]


def drawable(facts, kind):
    """The ticked facts this drawing can use."""
    return [f for f in _on(facts, kind) if (f.get("lon") is not None and f.get("lat") is not None if kind == "map" else _value(f) and f["value"] >= 0)]


def suits(facts, kind):
    """Why the ticked facts do not make this drawing: {"stop": it cannot be drawn, "say": what to do}, or None."""
    on, good = _on(facts, kind), drawable(facts, kind)
    if kind == "map":
        if len(good) < 2:
            return {"stop": True, "say": "A map needs at least two places with a position. Tick more places, or type a longitude and latitude for one that is missing."}
        lost = [f["label"] for f in on if f not in good]
        return {"stop": False, "say": f"Not on the map yet, because the base map does not know where they are: {', '.join(lost)}. Type a position, or leave them for the desk."} if lost else None
    if any(_value(f) and f["value"] < 0 for f in on):
        return {"stop": False, "say": "Figures below zero are left out: this drawing starts at zero."} if len(good) > 1 else {"stop": True, "say": "This drawing starts at zero, so it cannot show figures below zero."}
    if len(good) < 2:
        return {"stop": True, "say": f"A {NAMES[kind]} needs at least two figures that count the same thing. Tick them in the list, or add them."}
    if len(good) > MOST:
        return {"stop": True, "say": f"{len(good)} figures are ticked. More than {MOST} are hard to read on a phone, so untick some."}
    if kind == "line-chart" and len({f["label"] for f in good if re.fullmatch(r"\d{4}|Now", f["label"])}) < len(good):
        return {"stop": False, "say": "A line shows one thing changing over time. Some of these figures have no year of their own, so a bar chart may suit them better."}
    units = sorted({f.get("unit") or "no unit" for f in good})
    if len(units) > 1:
        return {"stop": False, "say": f"These figures count different things ({', '.join(units)}), so their heights cannot be compared. Keep one kind."}
    return None


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?”])\s+(?=[A-Z“\"])", text) if s.strip()]


def _measure(facts):
    units = {f.get("unit") or "" for f in facts}
    return units.pop() if len(units) == 1 else ""


def _source(facts):
    """Who the article says the figures are from."""
    for f in facts:
        m = re.search(r"(?:[Aa]ccording to|figures from|data from)\s+(?:the\s+)?([A-Z][\w’'&\-]*(?:\s+(?:of|the|and|for)?\s?[A-Z][\w’'&\-]*)*)", f.get("source", ""))
        if m:
            return f"Source: {m.group(1)}"
    return "Source: to be named by the writer"


def _say(f):
    if f["kind"] == "place":
        return f["label"]
    unit = f.get("unit") or ""
    shown = f.get("shown") or f"{f['value']:,.10g}"
    return shown + (f" {unit}" if unit and unit not in ("%",) and unit not in shown and not unit.startswith(("$", "£", "€", "in ")) else "") + f" ({f['label']})"


def _title(setting, facts, kind):
    if kind == "map":
        return "Where it happens"
    first, last, unit = facts[0], facts[-1], _measure(facts)
    shown = lambda f: f.get("shown") or f"{f['value']:,.10g}"  # noqa: E731
    what = unit[:1].upper() + unit[1:] if unit and unit[0].isalpha() else "The figures"
    if all(re.fullmatch(r"\d{4}|Now", f["label"]) for f in facts):
        when = lambda f: "now" if f["label"] == "Now" else f"in {f['label']}"  # noqa: E731
        return f"{what}: {shown(first)} {when(first)}, {shown(last)} {when(last)}"
    return f"{what}: " + ", ".join(f"{f['label']} {shown(f)}" for f in facts[:3])


def _caption(facts, kind):
    if kind == "map":
        return "The places named in the story."
    unit = _measure(facts)
    if unit == "%":
        return "Share, in per cent."
    return f"Number of {unit}." if unit and unit.endswith("s") else "The figures given in the story."


def _highlight(facts, kind):
    """The point after the biggest change, or the largest column."""
    if kind == "map":
        return []
    if all(re.fullmatch(r"\d{4}|Now", f["label"]) for f in facts):
        changes = [(abs(b["value"] - a["value"]), b["id"]) for a, b in zip(facts, facts[1:])]
        return [max(changes)[1]]
    return [max(facts, key=lambda f: f["value"])["id"]]


def _mentions(sentence, fact):
    if fact["kind"] == "place":
        return re.search(rf"\b{re.escape(fact['label'])}\b", sentence)
    return fact.get("source") and straight(sentence) == straight(fact["source"])


def _steps(setting, facts):
    """The passage a scroll steps through, whole sentences in the article's order:
    [{"n": paragraph, "text", "facts": ids that arrive}]. Empty when it has fewer than two steps."""
    if setting["sections"]:
        out = []
        for x in setting["sections"]:
            new = [f["id"] for f in facts if f["p"] in x["paragraphs"]]
            out.append({"n": None, "text": f"{x['marker']}. {x['title']}", "facts": new})
        return out if sum(bool(s["facts"]) for s in out) > 1 else []
    by_n = {b["n"]: b for b in setting["blocks"]}
    told = [n for n in setting["own"] if any(_mentions(s, f) for s in _sentences(by_n[n]["text"]) for f in facts)]
    if not told:
        return []
    passage = setting["own"][setting["own"].index(told[0]):setting["own"].index(told[-1]) + 1]
    out, seen = [], set()
    for n in passage:
        start, text, end = len(out), by_n[n]["text"], 0
        for s in _sentences(text):
            gap, end = text[end:text.index(s, end)], text.index(s, end) + len(s)  # The article's own spaces, so its words join up again.
            new = [f["id"] for f in facts if f["id"] not in seen and _mentions(s, f)]
            seen |= set(new)
            # A sentence that brings nothing new stays with the one before it.
            if len(out) > start and not new:
                out[-1]["text"] += gap + s
            elif len(out) > start and not out[-1]["facts"]:
                out[-1] = {"n": n, "text": out[-1]["text"] + gap + s, "facts": new}
            else:
                out.append({"n": n, "text": s, "facts": new})
    return out if sum(bool(s["facts"]) for s in out) > 1 else []


def _states(facts, steps, highlight):
    """{fact id: what it looks like at every step}. Blue is what the step is about."""
    if not steps:
        return {f["id"]: ["Blue" if f["id"] in highlight else "Grey"] for f in facts}
    out = {}
    for f in facts:
        at = next((i for i, s in enumerate(steps) if f["id"] in s["facts"]), None)
        # A figure from elsewhere in the article is there from the start, to compare with.
        out[f["id"]] = ["Grey"] * len(steps) if at is None else [None] * at + ["Blue"] + ["Grey"] * (len(steps) - at - 1)
    return out


def _listed(labels):
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


def _measured_parts(facts, states, kind):
    """Facts that always look alike make one part."""
    groups = {}
    for f in facts:
        groups.setdefault(tuple(states[f["id"]]), []).append(f)
    word, draw = ("Column", "bars") if kind == "bar-chart" else ("Point", "points")
    return [{"name": f"{word}{'s' * (len(g) > 1)} for {_listed([f['label'] for f in g])}", "draw": draw, "states": list(looks), "facts": [f["id"] for f in g]}
            for looks, g in groups.items()]


def _notes(words, facts, states, kind):
    """Up to two notes that do not cover each other, from Claude or the writer."""
    ids, out = [f["id"] for f in facts], []
    for note in words.get("notes", []):
        if note["fact"] not in ids or len(out) == 2:
            continue
        i = ids.index(note["fact"])
        if any(abs(i - ids.index(p["at"])) < max(2, len(ids) // 2) for p in out):
            continue
        span = max(1, min(max(2, math.ceil(len(ids) / 2.5)), len(ids)))
        at = min(i, len(ids) - span)
        shown = ["Shown" if s else None for s in states[note["fact"]]]
        part = {"name": f"Note on {facts[i]['label']}", "draw": "note", "states": shown, "at": ids[at] if kind == "bar-chart" else note["fact"], "text": note["text"], "tone": "Blue"}
        out.append(part | ({"span": span} if kind == "bar-chart" else {}))
    return out


def _frame(facts):
    """The edges of a map that holds every place with room for its name."""
    lons, lats = [f["lon"] for f in facts], [f["lat"] for f in facts]
    mid_lat = (min(lats) + max(lats)) / 2
    stretch = round(min(2.5, max(1, 1 / math.cos(math.radians(min(70, abs(mid_lat)))))), 2)
    wide = max((max(lons) - min(lons)) * 1.45, FEWEST_DEGREES)
    high = max((max(lats) - min(lats)) * 1.35, wide * .5 / stretch)
    if high * stretch > wide * .95:  # Taller than a phone shows at once: widen instead.
        wide = high * stretch / .95
    wide, high = min(wide, 360), min(high, 168)
    mid = min(max((min(lons) + max(lons)) / 2, -180 + wide / 2), 180 - wide / 2)
    low = min(max(mid_lat, -85 + high / 2), 85 - high / 2)
    return {"west": round(mid - wide / 2, 1), "east": round(mid + wide / 2, 1), "south": round(low - high / 2, 1), "north": round(low + high / 2, 1), "stretch": stretch}


def _boxes(scene, lon, lat, words, side, size, width):
    k = width / (scene["east"] - scene["west"])
    x, y = (lon - scene["west"]) * k, (scene["north"] - lat) * k * scene["stretch"]
    lines = words.split("\n")
    w, h = max(map(len, lines)) * size * .58, (size + 2) * len(lines)
    left = {"right": x + 9, "left": x - 9 - w, "above": x - w / 2, "below": x - w / 2}[side]
    top = {"right": y - 8, "left": y - 8, "above": y - 9 - h, "below": y + 9}[side]
    return (left, top, left + w, top + h), (x - 6, y - 6, x + 6, y + 6)


def _map_parts(facts, states, scene, words):
    """Places as dots and seas and countries as names, each name on a side where it covers nothing."""
    out, taken = [], {480: [], 350: []}
    height = {w: w / (scene["east"] - scene["west"]) * (scene["north"] - scene["south"]) * scene["stretch"] for w in taken}
    big = ("water", "country", "continent", "state")
    for f in facts:  # Every dot first, so that no name lands on one.
        if f.get("sort") not in big:
            for w in taken:
                taken[w].append(_boxes(scene, f["lon"], f["lat"], "", "right", 14, w)[1])
    for f in facts:
        text = "\n".join(wrap(f["label"], 14))

        def cost(side):
            total = 0
            for w, boxes in taken.items():
                (l, t, r, b), dot = _boxes(scene, f["lon"], f["lat"], text, side, 15 if w == 480 else 13, w)
                total += sum(max(0, min(r, R) - max(l, L)) * max(0, min(b, B) - max(t, T)) for L, T, R, B in boxes if (L, T, R, B) != dot)
                total += 40 * (max(0, -l) + max(0, r - w) + max(0, -t) + max(0, b - height[w]))
            return total
        side = min(("right", "left", "above", "below"), key=cost)
        for w in taken:
            taken[w].append(_boxes(scene, f["lon"], f["lat"], text, side, 15 if w == 480 else 13, w)[0])
        shown = ["Shown" if s else None for s in states[f["id"]]]
        out.append({"name": f["label"], "draw": "label" if f.get("sort") in big else "place", "states": shown, "at": [f["lon"], f["lat"]], "side": side, "text": text})
    labels = {f["label"]: f for f in facts}
    for r in words.get("routes", []):
        ends = [labels[p] for p in (r["from"], r["to"]) if p in labels]
        shown = ["Blue" if all(states[e["id"]][i] for e in ends) else None for i in range(len(next(iter(states.values()))))]
        if len(ends) == 2 and any(shown):
            out.insert(0, {"name": f"Route from {r['from']} to {r['to']}", "draw": "route", "states": shown, "paths": [r["path"]], "over_land_at": [r["path"][0], r["path"][-1], *r.get("over_land_at", [])]})
    return out


def _layout(setting, steps, fit, still):
    """(the article's lines, sentences, layout): the version's text with the visual in its place."""
    blocks = setting["blocks"]
    lines = [setting["title"], *(b["text"] for b in blocks)]
    where = {b["n"]: i for i, b in enumerate(blocks, 1)}
    passage = list(dict.fromkeys(s["n"] for s in steps if s["n"]))
    at = where[setting["after"]] if not passage else where[passage[0]]
    changed = {}
    for c in fit:
        if c.get("state") != "rejected":
            changed.setdefault(c["p"], []).append(c)
    sentences, layout, same = [], [], []

    def settle():
        """Paragraphs nothing happens to: the near ones in full, the rest folded."""
        nonlocal same
        near = [i for i in same if abs(i - at) <= 2 or (passage and 0 < i - where[passage[-1]] <= 2)]
        while same:
            if same[0] in near:
                layout.append({"text": lines[same.pop(0)]})
                continue
            far = []
            while same and same[0] not in near:
                far.append(same.pop(0))
            layout.append({"folded": "More of the article, unchanged", "from": far[0], "to": far[-1]})

    def put(step, parts, **more):
        added, cut = (any(isinstance(p, dict) and k in p for p in parts) for k in ("add", "cut"))
        sentences.append({"step": step, "edits": ["trim"] * cut + ["add"] * added or ["keep"], "purposes": [], "parts": parts or [""], **more})
        return len(sentences) - 1

    def reworded(n, s):
        """A sentence with the change proposed for it, if any."""
        for c in changed.get(n, []):
            if c["old"] in s:
                s, tail = s.split(c["old"], 1)
                return [p for p in (s, *choices.parts(c["old"], c["new"]), tail) if p]
        return [s]

    def show(after=None):
        settle()
        for i, s in enumerate(steps or [None], 1):
            if s and s["n"] is None:
                put(i, [{"add": s["text"]}], after=after)
            elif not s:
                put(i, [""], after=after)
        layout.append({"steps": list(range(1, len(steps or [1]) + 1))})

    for i, b in enumerate(blocks, 1):
        if b["n"] in passage:
            if b["n"] == passage[0]:
                settle()
            lead = b["add"]
            for j, s in enumerate(steps, 1):
                if s["n"] == b["n"]:
                    put(j, ([{"add": lead + " "}] if lead else []) + reworded(b["n"], s["text"]))
                    lead = ""
            if b["n"] == passage[-1]:
                layout.append({"steps": list(range(1, len(steps) + 1))})
            continue
        if b["add"] or b["n"] in changed:
            settle()
            first = [put(0, [{"add": b["add"] + " "}])] if b["add"] else []
            layout.append({"sentences": first + [put(0, reworded(b["n"], s)) for s in _sentences(b["text"])]})
        else:
            same.append(i)
        if not passage and b["n"] == setting["after"]:
            show(after=i)
    settle()
    return lines, sentences, layout


DESK = {
    "bar-chart": [("Columns", "They start at zero and keep their true heights.", "Width, gaps and corner shape."),
                  ("Numbers", "Every column carries its number, as the article gives it.", "Rounded or in full, if one style is used throughout."),
                  ("Colour", "Only the columns the text is about are in colour.", "Which colour.")],
    "line-chart": [("Line", "It starts at zero and passes only through the figures the article gives.", "Weight and point shape."),
                   ("Time", "Years sit at their true distance from each other.", "Which years are labelled when space is short."),
                   ("Colour", "Only the point the text is about is in colour.", "Which colour.")],
    "map": [("Places", "Every place named here stays on the map.", "Projection, crop and base map."),
            ("Names", "Spelled as the article spells them.", "Type and position."),
            ("Coastline", "The coast here is a rough guide only.", "How much detail to draw.")],
}
PHONE = {"bar-chart": "The same graphic, drawn narrower. Every column and number stays.", "line-chart": "The same graphic, drawn narrower. Every point stays; years that would touch are left off.",
         "map": "The same map, drawn narrower. Every place stays."}


def _describe(facts, visible, kind):
    if not visible:
        return "The empty chart, before the first figure." if kind != "map" else "The map, before the first place."
    if kind == "map":
        return f"A map showing {_listed([f['label'] for f in visible])}."
    return f"A {NAMES[kind]}: " + "; ".join(_say(f) for f in visible) + "."


def _questions(facts, all_facts, kind, source):
    out = []
    own = [f for f in facts if f.get("by") == "writer"]
    if own:
        out.append({"title": "Figures you gave" if kind != "map" else "Places you gave", "ask": f"These are not in the article: {', '.join(_say(f) for f in own)}. Where are they from?"})
    if "to be named" in source and kind != "map":
        out.append({"title": "Who counted?", "ask": "The article does not say in these sentences where the figures come from. Name the source."})
    lost = [f["label"] for f in _on(all_facts, kind) if f not in facts]
    if kind == "map" and lost:
        out.append({"title": "Where are these?", "ask": f"Not on the base map: {', '.join(lost)}. The desk needs their positions."})
    return out


def references(setting, steps):
    """The storyboard's own examples, at the side. Steps share them out in order."""
    refs = [r for r in setting["references"] if r.get("media")][:3]
    if not refs:
        return []
    count = max(1, steps)
    out = []
    for i in range(count):
        r = i * min(len(refs), count) // count
        out.append({"step": i + 1 if steps else None, "clip": f"example-{r + 1}", "publisher": refs[r]["publisher"], "title": refs[r]["title"], "url": refs[r]["url"],
                    "lends": refs[r].get("lesson") or refs[r].get("shows") or "How it shows the same kind of thing."})
    return out


def clips(setting):
    """Where the examples' pictures are, for pack.page."""
    refs = [r for r in setting["references"] if r.get("media")][:3]
    return {f"example-{i + 1}": {"src": r["media"]["url"], "image": ""} if r["media"]["kind"] == "clip" else {"src": None, "image": r["media"]["url"]} for i, r in enumerate(refs)}


def _build(setting, work, words, fit):
    kind, facts = setting["kind"], drawable(work["facts"], setting["kind"])
    steps = _steps(setting, facts) if setting["scroll"] else []
    highlight = [i for i in words.get("highlight", []) if i in {f["id"] for f in facts}] or _highlight(facts, kind)
    states = _states(facts, steps, highlight)
    source = words.get("source") or (_source(facts) if kind != "map" else "Base map: Natural Earth. Positions are approximate")
    scene, parts = {"source": source}, [{"name": "Axis and source line" if kind != "map" else "Base map and source line", "draw": "base", "states": ["Same"] * max(1, len(steps))}]
    if kind == "map":
        scene |= _frame(facts)
        parts += _map_parts(facts, states, scene, words)
    else:
        scene["columns" if kind == "bar-chart" else "points"] = [{"label": f["label"], "fact": f["id"]} for f in facts]
        parts += _measured_parts(facts, states, kind) + _notes(words, facts, states, kind)
    lines, sentences, layout = _layout(setting, steps, fit, not steps)
    labels = words.get("steps", {})
    all_steps = []
    for n in range(1, max(1, len(steps)) + 1):
        visible = [f for f in facts if states[f["id"]][n - 1]]
        at = steps[n - 1] if steps else None
        label = labels.get(str(n)) or ("Marker " + str(n) if at and at["n"] is None else "As written" if at else "Caption")
        all_steps.append({"n": n, "label": label, "describe": _describe(facts, visible, kind)})
    in_facts = []
    for f in facts:
        part = next(p for p in parts if (f["id"] in p.get("facts", []) if kind != "map" else p["name"] == f["label"]))
        step = next(i for i, s in enumerate(part["states"], 1) if s)
        home = {"in": "drawn", "name": part["name"], "step": step} if kind != "map" else {"in": "part", "name": part["name"], "step": step, "as": part["text"].replace("\n", " ")}
        fact = {"id": f["id"], "value": f["value"] if kind != "map" else None, "says": _say(f), "source": f.get("source") or "Added by the writer", "homes": [home]}
        if kind != "map" and f.get("shown") and f["shown"] in fact["source"]:
            fact["shown"] = f["shown"]
        if f.get("by") == "writer":
            fact["by"] = "writer"
        in_facts.append(fact)
    desk = words.get("desk") or [dict(zip(("target", "must_stay", "open"), d)) for d in DESK[kind]]
    return {
        "title": words.get("title") or _title(setting, facts, kind), "article": {"text": "\n".join(lines), "headline": lines[0]},
        "point": words.get("point") or setting["shows"] or _title(setting, facts, kind), "kind": kind, "scroll": bool(steps),
        **({} if steps else {"caption": words.get("caption") or _caption(facts, kind)}),
        "scene": scene, "steps": all_steps, "parts": parts, "facts": in_facts, "sentences": sentences,
        "changes": [{"what": f"¶{c['p']}: {c['old'][:70]}{'…' * (len(c['old']) > 70)}", "why": c["why"]} for c in fit if c.get("state") != "rejected"]
        or [{"what": "No sentence of yours was changed", "why": "The visual is drawn from the text as it stands." if setting["k"] != "A" else "Version A keeps your text."}],
        **({"markers": list(range(1, 1 + max(setting["markers"])))} if setting.get("markers") else {}),
        "layout": layout, "references": references(setting, len(steps)), "desk_notes": [{"letter": "ABCDEFGH"[i], **d} for i, d in enumerate(desk[:6])],
        "questions": (_questions(facts, work["facts"], kind, source) + words.get("questions", []))[:6], "phone": words.get("phone") or PHONE[kind],
    }


def settled(setting, work):
    """(description, what was left out and why). Whatever breaks a check is left out one piece at a time."""
    words, fit, left = dict(work.get("words") or {}), [] if setting["k"] == "A" else list(work.get("fit") or []), []
    desc = _build(setting, work, words, fit)
    if not check(desc):
        return desc, left
    for c in list(fit):
        if check(_build(setting, work, {}, [c])):
            fit.remove(c)
            left.append(f"The change to “{c['old'][:60]}…” was left out: {check(_build(setting, work, {}, [c]))[0]}")
    for key in list(words):
        problems = check(_build(setting, work, {key: words[key]}, []))
        if problems:
            del words[key]
            left.append(f"{key} was left out: {problems[0]}")
    desc = _build(setting, work, words, fit)
    return (desc, left) if not check(desc) else (_build(setting, work, {}, []), [*left, "Only the plain version is shown, because the added parts did not fit together."])


def route_ok(path, over_land_at=()):
    """Whether a route keeps to the water between its ends."""
    return not maps.land_crossings({"paths": [path], "over_land_at": [path[0], path[-1], *over_land_at]})
