"""Every fact an article holds that a visual could be drawn from.

gather() reads the whole article, not one section: each number with what it
counts and the year or name it belongs to, and each place with its position.
Every fact keeps the sentence and paragraph it came from, so the writer can
check it against their own words. choose() ticks the ones that suit a visual.
Plain rules, so it works without Claude; the writer corrects what they miss.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from . import sketchdata as sd

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"[A-Z][\w’'\-]*[^\W_](?:\s+(?:of(?:\s+the)?\s+)?[A-Z][\w’'\-]*[^\W_])*")
MEASURE = re.compile(r"\s?(km|kg|mph|kph|km/h|cm|mm|ft|MW|GW|kWh)\b")
# Words that start sentences or name people and things, and are also small towns somewhere.
NOT_PLACES = set("""many most real even take then those three four five six one two back other others each last what when why how who where next both some
march may april june august monday sunday saturday friday captain lim nice of union central man mobile bath reading orange victoria split police media
sandy bear liberal progress enterprise independence price hope and but the this that these from around through through with without""".split())
WATERS = ("Sea", "Ocean")
MOST = {"map": 10, "chart": 8}


@lru_cache
def _gazetteer():
    """{name: [longitude, latitude, kind, country]}, the largest place of each name."""
    out = {}
    for name, country, lon, lat, kind, others in json.loads((ROOT / "library/basemap/places.json").read_text(encoding="utf-8"))["places"]:
        for n in (name, *others):
            out.setdefault(n, [lon, lat, kind, country])
    return out


def locate(name):
    """Where a place is, or None when the base map does not know it."""
    known = _gazetteer()
    return next((known[n] for n in (name, *(f"{name} {w}" for w in WATERS)) if n in known), None)


def _unit(sentence, v):
    """What a number counts, with its adjective when that is part of it: "nautical miles"."""
    after = sentence[v["pos"] + len(v["text"]):]
    m = MEASURE.match(after)
    if m:
        return m.group(1)
    if v["unit"]:
        return v["unit"]
    m = re.match(r"\s+([a-z\-]+)\s+([a-z\-]+)", after)
    if m and m.group(1) not in sd.SKIP_UNIT and not m.group(1).endswith("ed") and m.group(2) in sd.UNIT_WORDS:
        return f"{m.group(1)} {m.group(2)}"
    return ""


def _name(words):
    """A name without the word that only opens its sentence: "The Panama Canal", "Through Suez"."""
    words = re.sub(r"[’']s$", "", words).split()
    while len(words) > 1 and words[0].lower() in NOT_PLACES:
        words = words[1:]
    return " ".join(words)


def _label(sentence, start, pos):
    """(what a number without a year belongs to, whether that is a name): the first name
    since the number before it, or else the words in front of it."""
    names = [_name(m.group(0)) for m in NAME.finditer(sentence[start:pos])]
    names = [n for n in names if n.lower() not in NOT_PLACES and (not sentence.startswith(n) or " " in n or locate(n))]
    if names:
        return names[0], True
    words = sd._label_before(sentence[start:], pos - start)
    return words[:1].upper() + words[1:], False


def _numbers(paragraphs):
    out = []
    flat = [(n, s) for n, text in paragraphs for s in sd._sentences(text)]
    lifted = {}
    for i, s in enumerate(flat):  # Units the sketches do not read, such as nautical miles.
        for v in sd._values(s[1]):
            lifted[i, v["pos"]] = _unit(s[1], v)
    last = (None, 0, "", False)  # The sentence, end, label and kind of label of the number before.
    for i, v in sd.counted([s for _, s in flat]):
        n, sentence = flat[i]
        if v["text"].lower() == "one":
            continue
        end = v["pos"] + len(v["text"])
        label, named = _label(sentence, last[1] if last[0] == i else 0, v["pos"])
        if last[0] == i and last[2] and not named:
            label, named = last[2], last[3]
        last = (i, end, label, named)
        share = re.match(r"\s+(?:in|out of)\s+(\d{1,3})\b(?!,\d)(?:\s+([a-z]+))?", sentence[end:])
        if share:  # "7 in 10 households" is one figure.
            v = dict(v, text=f"{v['text']} in {share.group(1)}", unit=f"in {share.group(1)} {share.group(2) or ''}".strip())
        elif re.search(r"\b\d{1,3}\s+(?:in|out of)\s+$", sentence[:v["pos"]]):
            continue
        year = v["year"] or ("Now" if sd.NOW.search(sentence) else None)
        out.append({"id": f"n{n}-{len(out)}", "kind": "number", "label": year or label or v["text"], "value": v["value"], "shown": v["text"] if re.search(r"\d", v["text"]) else f"{v['value']:g}",
                    "unit": v["unit"] if share else lifted.get((i, v["pos"])) or v["unit"], "p": n, "source": sentence, "year": year, "named": named})
    return out


def _places(paragraphs, people=()):
    out, text = {}, " ".join(t for _, t in paragraphs)
    for n, para in paragraphs:
        for sentence in sd._sentences(para):
            for m in NAME.finditer(sentence):
                name = _name(m.group(0))
                if name in out or name.lower() in NOT_PLACES:
                    continue
                if m.start() == 0 and " " not in name and re.search(rf"\b{re.escape(name.lower())}\b", text):
                    continue
                at = locate(name)
                if at and at[2] == "city" and (name in people or any(name in p.split() for p in people) or not re.search(rf"\b(?:in|at|to|from|near|of|around|outside|between|and|through|via|off) {re.escape(name)}\b", text)):
                    continue  # More likely a person: Mary, David and Young are also towns.
                if at and any(at[:2] == [p["lon"], p["lat"]] for p in out.values()):
                    continue
                if at:
                    out[name] = {"id": f"p{n}-{len(out)}", "kind": "place", "label": name, "lon": at[0], "lat": at[1], "sort": at[2], "within": at[3], "p": n, "source": sentence}
    return list(out.values())


def gather(paragraphs, people=(), named=()):
    """Every number and place in [(paragraph number, text)]. named are places the storyboard found that may not be on the base map."""
    places = _places(paragraphs, people)
    have = {p["label"] for p in places}
    for name in dict.fromkeys(named):
        if name in have or any(name in h or h in name for h in have) or name in people:
            continue
        if locate(name):
            continue
        spot = next(((n, s) for n, t in paragraphs for s in sd._sentences(t) if name in s), None)
        if spot:
            places.append({"id": f"p{spot[0]}-{len(places)}", "kind": "place", "label": name, "lon": None, "lat": None, "sort": "place", "within": "", "p": spot[0], "source": spot[1]})
    return _numbers(paragraphs) + places


def _group(facts, near, kind):
    """The numbers that count the same thing and suit the visual best: those it stands beside, then the longest set."""
    groups = {}
    for f in facts:
        if f["kind"] == "number":
            g = groups.setdefault((f["unit"], bool(f["year"])), {})
            g.setdefault(f["label"], f)
    best, top = [], (False, 0)
    for (unit, by_year), g in groups.items():
        found = list(g.values())
        if not by_year:
            found = [f for f in found if not re.match(r"(?i)difference|gap|total", f["label"])]
            found = [f for f in found if f["named"]] if sum(f["named"] for f in found) > 1 else found
        if not unit or len(found) < 2 or (kind == "line-chart" and not by_year):
            continue
        here = sum(f["p"] in near for f in found)
        # Two of them beside the visual settle it; otherwise the longest set in the article.
        score = (here > 1, here + min(len(found), 6) + 2 * by_year)
        if score > top:
            best, top = found, score
    if best and best[0]["year"]:
        best = sorted(best, key=lambda f: (f["label"] == "Now", f["label"]))
    return best[:MOST["chart"]]


def choose(facts, kind, near):
    """The facts to start from, for a visual that stands at the paragraphs in near: each gets "on"."""
    if kind == "map":
        placed = [f for f in facts if f["kind"] == "place"]
        ranked = sorted(placed, key=lambda f: (f["p"] not in near, f["lon"] is None, f["sort"] in ("continent", "country")))
        picked = {f["id"] for f in ranked[:MOST["map"]] if f["sort"] != "continent"}
        order = facts
    else:
        group = _group(facts, set(near), kind)
        picked = {f["id"] for f in group}
        order = group + [f for f in facts if f["id"] not in picked]
    return [dict(f, on=f["id"] in picked) for f in order]
