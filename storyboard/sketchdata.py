"""Pull the data a sketch needs out of a beat's own sentences.

Sketches should look like the visual they stand for: a line chart that rises
or falls the way the article's numbers do, a bar chart with the article's
values, a timeline with what happened in each year, an illustration of the
things the text is about. Everything here is read from the text with plain
rules; nothing is invented. When the text does not hold enough, the field is
left empty and the sketch falls back to a generic, clearly labelled shape.
"""
import re

MONTH = r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*"
YEAR = r"(?:1[6-9]\d\d|20\d\d)"
WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
}
NUM = re.compile(
    r"(?<![\w.:])(?P<cur>US\$|S\$|\$|£|€|¥)?(?P<n>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|" + "|".join(WORDS) + r")"
    r"(?P<mult>\s?(?:%|per\s?cent|percent|million|billion|trillion|bn|m\b|k\b))?"
    r"(?:\s+(?P<unit>(?:[a-z][a-z\-]+\s){0,2}[a-z][a-z\-]+))?",
    re.I,
)
SHARE = re.compile(r"\b(\d+|" + "|".join(WORDS) + r")\s+(?:in|out of)\s+(\d+|" + "|".join(WORDS) + r")\b", re.I)
HALF = re.compile(r"\b(half|a third|one-third|two-thirds|a quarter|three-quarters)\b", re.I)
HALF_V = {"half": 0.5, "a third": 1 / 3, "one-third": 1 / 3, "two-thirds": 2 / 3, "a quarter": 0.25, "three-quarters": 0.75}
NOW = re.compile(r"\b(?:last (?:week|month|year|saturday|sunday|monday|tuesday|wednesday|thursday|friday)|now|today|this year|currently|these days)\b", re.I)
SKIP_UNIT = {"a", "an", "the", "of", "to", "and", "or", "in", "on", "at", "by", "for", "from", "with", "per", "such", "more", "than", "still",
             "about", "around", "nearly", "almost", "only", "other", "every", "each", "a", "year", "years", "old", "times", "is", "was", "were",
             "are", "had", "has", "have", "who", "that", "which", "it", "its", "his", "her", "their", "remaining", "typical", "same", "new"}
TREND_DOWN = re.compile(r"\b(?:fell|fallen|falls?|drop(?:ped|s)?|declin\w+|shr[ua]nk|down from|halved|lower|cut|los[ts]|disappear\w*|dwindl\w+|fewer)\b", re.I)
TREND_UP = re.compile(r"\b(?:rose|risen|rises?|grew|grown|grows?|increas\w+|doubled|tripled|soar\w*|jump\w*|up from|higher|more than doubled|surg\w+|climb\w*)\b", re.I)
STOP = set("""a an the of to and or in on at by for from with as is was were are be been being that which who whom whose this these those
it its his her their our your my there here then than so but if when while because after before since until into onto over under about
also just only still even very more most less least much many some any each every other such own same not no nor can could would should
will may might must do does did has have had says said say according one two three four five six seven eight nine ten""".split())

# Things a sketch can draw as a small pictogram, and the words that name them.
OBJECTS = [
    ("boat", r"ferr(?:y|ies)|boats?|ships?|vessels?|tankers?|sail\w*|crossings?|jett(?:y|ies)|piers?"),
    ("bus", r"bus(?:es)?\b|coach(?:es)?"),
    ("train", r"trains?|rail\w*|mrt|metro|subway"),
    ("car", r"cars?\b|taxis?|vehicles?|traffic"),
    ("plane", r"planes?|flights?|aircraft|airports?|jets?|drones?|missiles?"),
    ("house", r"houses?|homes?|flats?|housing|apartments?|rent\w*|household\w*|villag\w+"),
    ("hospital", r"clinics?|hospitals?|medical|doctors?|patients?|health"),
    ("school", r"schools?|students?|classrooms?|universit\w+|teachers?"),
    ("shop", r"shops?|stores?|stalls?|hawkers?|markets?|provision\w*|retail\w*"),
    ("factory", r"factor(?:y|ies)|plants?|mines?|coal|power station|refiner\w+"),
    ("coins", r"subsid\w+|fuel cost|costs?|income|money|budget|prices?|tax\w*|wages?|\$\d|funds?"),
    ("phone", r"phones?|apps?|online|social media|screens?"),
    ("tree", r"trees?|forests?|plants\b|crops?|farm\w*"),
    ("bird", r"birds?|insects?|bees?"),
    ("fish", r"fish\w*"),
    ("island", r"islands?|pulau"),
    ("mountain", r"mountains?|hills?"),
    ("person", r"residents?|people|passengers?|workers?|families|voters?|women|men|children|islanders?"),
]
SETTING = {
    "island": r"islands?|pulau",
    "coast": r"coast\w*|mainland|shore|sea|strait|harbour|port",
    "river": r"rivers?",
    "border": r"borders?|frontier",
    "city": r"city|cities|town|downtown|urban",
}


def _num(s):
    s = s.lower().replace(",", "")
    return float(WORDS[s]) if s in WORDS else float(s)


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?”])\s+(?=[A-Z“\"])", text) if s.strip()]


def _clauses(sentence):
    return [c for c in re.split(r",\s+|;\s+|\s+—\s+|\s+–\s+", sentence) if c.strip()]


UNIT_WORDS = {"people", "per", "km", "kg", "tonnes", "hours", "days", "weeks", "months", "minutes", "miles", "metres", "children", "women", "men", "staff"}


def _unit(raw):
    """What a number counts: the first plural noun after it ("23 such routes")."""
    if not raw:
        return ""
    for w in raw.split():
        if w[0].isupper():
            return ""  # a name: "two at Miraflores"
        if w in SKIP_UNIT:
            continue
        if w in UNIT_WORDS or (w.endswith("s") and not w.endswith("ss") and len(w) > 3):
            return w
        return ""
    return ""


def _is_year(m, sentence):
    n = m.group("n")
    return bool(re.fullmatch(YEAR, n)) and not m.group("mult") and not m.group("cur")


def _values(clause):
    """Non-year numbers in a clause: (value, unit, text)."""
    out = []
    for m in NUM.finditer(clause):
        n = m.group("n")
        if _is_year(m, clause):
            continue
        if re.fullmatch(r"\d{1,2}\.\d\d", n):  # a time of day, 6.40
            continue
        if n.lower() in WORDS and not (_unit(m.group("unit")) or re.search(r"\b(?:carried|carries|carry|saw|sold|had|has|were)\s+" + n + r"\b", clause, re.I)):
            continue  # "one of the" and similar are not data
        if re.match(r"0\d", n) or re.search(MONTH + r"\.?\s$", clause[:m.start()]) or re.match(r"\s" + MONTH, clause[m.end("n"):]):
            continue  # a code or a date
        if n.isdigit() and len(n) < 4 and not m.group("mult") and not m.group("cur") and not _unit(m.group("unit")) and re.search(r"[a-z,;] [A-Z][A-Za-z]*\s$", clause[:m.start()]):
            continue  # part of a name: "the Geran 2"
        before = clause[max(0, m.start() - 3): m.start()]
        if re.search(r",\s?$", before) and re.match(r"\s?\d{2},(?!\d)", clause[m.start():m.start() + 5]):
            continue  # an age: "Aminah Rahman, 71,"
        v = _num(n)
        mult = (m.group("mult") or "").strip().lower()
        if mult in ("million", "m"):
            v *= 1e6
        elif mult in ("billion", "bn"):
            v *= 1e9
        elif mult == "trillion":
            v *= 1e12
        elif mult == "k":
            v *= 1e3
        unit = "%" if mult in ("%", "per cent", "percent", "percent") else _unit(m.group("unit"))
        if m.group("cur"):
            unit = m.group("cur") + (" " + unit if unit else "")
        text = m.group(0)[: m.end("mult") - m.start() if m.group("mult") else m.end("n") - m.start()].strip()
        out.append({"value": v, "unit": unit, "text": text, "pos": m.start()})
    return out


def _years(clause):
    return re.findall(r"\b(" + YEAR + r")\b", clause)


def _label_before(clause, pos):
    """A short label for a compared value: the noun phrase just before it."""
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", clause[:pos]) if w.lower() not in STOP]
    return " ".join(words[-2:]) if words else ""


def dated(sentence):
    """The values in a sentence, each with the year it belongs to, or None.

    A sentence can list several ("20,694 in 2021, 23,851 in 2022 and a record
    26,434 in 2023"), so each value takes the nearest year, and a comma, an
    "and" or another value in between counts as distance.
    """
    vals = _values(sentence)
    years = [(m.start(), m.end(), m.group(1)) for m in re.finditer(r"\b(" + YEAR + r")\b", sentence)]
    at = {v["pos"]: v["pos"] + len(v["text"]) for v in vals}
    pairs = []
    for i, v in enumerate(vals):
        for start, end, y in years:
            lo, hi = (at[v["pos"]], start) if start > v["pos"] else (end, v["pos"])
            gap = sentence[lo:hi]
            breaks = len(re.findall(r"[,;—–]|\b(?:and|but|while|from)\b", gap)) + 3 * len(re.findall(r"[,;—–]\s+(?:and|but|while)\s+(?!in\b|by\b)", gap))
            between = sum(lo <= p < hi for p in at if p != v["pos"])
            pairs.append((max(0, hi - lo) + 30 * breaks, between, i, y))
    pairs = [(d + 200 * between, i, y) for d, between, i, y in pairs if d <= 130]
    out = [dict(v, year=None) for v in vals]
    taken = set()
    for _, i, y in sorted(pairs):  # The closest pairs first; a year goes to one value while others are free.
        if out[i]["year"] is None and y not in taken:
            out[i]["year"] = y
            taken.add(y)
    for _, i, y in sorted(pairs):
        if out[i]["year"] is None:
            out[i]["year"] = y
    return out


def counted(sentences):
    """[(sentence index, value)] for a run of sentences, with a unit for each
    value that has none of its own: "the count fell to 13,213" goes on counting
    the ships of the sentence before, not the days of the one between."""
    seen, out = [], []
    for i, s in enumerate(sentences):
        for v in dated(s):
            if not v["unit"] and not re.search(r"\d.*[a-z]$", v["text"]):
                like = next((u for at, u, was in reversed(seen) if i - at <= 3 and u != "%" and was and v["value"] and 0.05 <= v["value"] / was <= 20), "")
                v["unit"] = like
            if v["unit"] == "%" and v["value"] > 100:
                continue
            if v["unit"]:
                seen.append((i, v["unit"], v["value"]))
            out.append((i, v))
    return out


def series(text):
    """Values tied to years, grouped by what they count; the longest group wins."""
    sentences = _sentences(text)
    groups = {}
    for i, v in counted(sentences):
        label = v["year"] or ("now" if NOW.search(sentences[i]) else None)
        if label:
            groups.setdefault(v["unit"], {}).setdefault(label, dict(v, label=label))
    best = max(groups.items(), key=lambda kv: (len(kv[1]), kv[0] != ""), default=(None, {}))
    if len(best[1]) < 2:
        return None
    pts = sorted(best[1].values(), key=lambda p: (p["label"] == "now", p["label"]))
    return {"unit": best[0], "points": [[p["label"], p["value"], p["text"]] for p in pts]}


def bars(text):
    """Values of the same kind in one sentence, labelled by what precedes them."""
    best = []
    for s in _sentences(text):
        vals = [dict(v, label=_label_before(s, v["pos"])) for v in _values(s)]
        by_unit = {}
        for v in vals:
            by_unit.setdefault(v["unit"], []).append(v)
        for unit, vs in by_unit.items():
            if unit and len(vs) >= 2 and len(vs) > len(best):
                best = vs
    return [[v["label"] or v["text"], v["value"], v["text"]] for v in best[:6]]


def share(text):
    m = SHARE.search(text)
    if m:
        a, b = _num(m.group(1)), _num(m.group(2))
        if 0 < a <= b <= 100:
            return {"value": a / b, "text": m.group(0), "of": int(b)}
    for v in _values(text):
        if v["unit"] == "%" and 0 < v["value"] <= 100:
            return {"value": v["value"] / 100, "text": v["text"], "of": 100}
    m = HALF.search(text)
    if m:
        return {"value": HALF_V[m.group(1).lower()], "text": m.group(1), "of": 4}
    return None


def events(text, limit=6):
    """Each year with the few words that say what happened then."""
    out = {}
    content = lambda c: [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", c) if w.lower() not in STOP]
    for s in _sentences(text):
        cs = _clauses(s)
        for k, c in enumerate(cs):
            for y in _years(c):
                if y in out:
                    continue
                words = content(c)
                if len(words) < 2 and k + 1 < len(cs):
                    words += content(cs[k + 1])
                out[y] = " ".join(words[:3]).lower() or "event"
    return [[y, out[y]] for y in sorted(out)][:limit]


def steps(text, limit=4):
    """Short labels for a process: one per clause that does something."""
    out = []
    for s in _sentences(text):
        for c in re.split(r",\s+(?:and\s+|then\s+|which\s+|so\s+)?|;\s+|\s+then\s+|\s+and\s+(?=in\s|then\s)", s):
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]+|\d+", c) if w.lower() not in STOP]
            if len(words) >= 2:
                out.append(" ".join(words[:3]).lower())
    return out[:limit]


def objects(text, limit=4):
    found = []
    low = text.lower()
    for name, pat in OBJECTS:
        hits = list(re.finditer(r"\b(?:" + pat + r")\b", low))
        if hits:
            found.append((hits[0].start() - 40 * len(hits), name))
    found.sort()
    return [n for _, n in found][:limit]


def setting(text):
    low = text.lower()
    return [k for k, pat in SETTING.items() if re.search(r"\b(?:" + pat + r")\b", low)]


def trend(text):
    d, u = len(TREND_DOWN.findall(text)), len(TREND_UP.findall(text))
    return "down" if d > u else "up" if u > d else ""


def age(text, name):
    if not name:
        return None
    m = re.search(re.escape(name) + r",\s?(\d{2,3}),", text)
    return int(m.group(1)) if m else None


PARTS = re.compile(r"\b(nose|wings?|engines?|warheads?|tail|fuselage|shel(?:f|ves)|signboards?|chips?|layers?|lens|hull|cabin|deck|propellers?|battery|batteries|motor|wheels?|roof|cables?|screen|sensors?|antennas?|blades?|rotors?|turbines?|valves?|pipes?)\b", re.I)


def parts(text, limit=3):
    return list(dict.fromkeys(m.lower() for m in PARTS.findall(text)))[:limit]


def beat_data(text, people=()):
    return {
        "parts": parts(text),
        "series": series(text),
        "bars": bars(text),
        "share": share(text),
        "events": events(text),
        "steps": steps(text),
        "objects": objects(text),
        "setting": setting(text),
        "trend": trend(text),
        "age": age(text, people[0] if people else None),
    }
