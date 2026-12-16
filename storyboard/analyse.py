"""Steps 2 to 4: classify the archetype, tag each paragraph, group paragraphs
into beats, and check the beat order against the archetype's template.

The rules are deterministic. Where the library can teach something (the mix
of evidence and beat functions per archetype, the order of functions, nearest
articles by subject) it does, so the result moves as records are added.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .ingest import is_significant
from .library import ARCHETYPES, TfIdf, tokenize

KEYWORDS = {
    "visual-forensic-investigation": r"footage|satellite|open-source|verif\w+|geolocat\w+|analy[sz]\w+|identified|investigat\w+|images?|imagery|evidence|facial|frames?|debris|munitions?|drones?",
    "human-impact-investigation": r"harm\w*|lost|died|death|denied|victims?|struggl\w+|afford\w*|evict\w*|outages?|residents?|families|patients?|injur\w+|suffer\w*|displaced|investigat\w+|lawsuit|compensat\w+",
    "economic-technical-explainer": r"markets?|prices?|costs?|compan(?:y|ies)|industry|supply|demand|econom\w+|billion|trade|tariffs?|invest\w+|revenue|chips?|production|manufactur\w+|profits?|sales|exports?|imports?",
    "concept-science-explainer": r"scien\w+|study|studies|research\w*|species|climate|planet|earth|natural|nature|physics|biolog\w+|light|energy|ecosystems?|wildlife|phenomen\w+|explain\w*",
    "participatory-model": r"\byou\b|\byour\b|choose|build|try|pick|guess|quiz|calculat\w+|simulat\w+|scenario|game|play|your own|options?",
    "chronology-reference": r"timeline|history|histor\w+|century|decades?|era|since 1\d\d\d|years? later|anniversar\w+|chronolog\w+|first time|milestones?",
    "character-place-feature": r"shops?|community|neighbourhood|neighborhood|estate|culture|heritage|tradition\w*|remember|family-run|owner|regulars|old|memories|landmark|building|court|street|village",
}

FEATURE_SIGNALS = {
    "visual-forensic-investigation": {"image": 1.0, "own": 3.0},
    "human-impact-investigation": {"human": 0.6, "speech": 0.6, "quote": 0.8, "policy": 0.3},
    "economic-technical-explainer": {"sig_number": 0.8, "process": 0.3},
    "concept-science-explainer": {"process": 0.5, "location": 0.15},
    "participatory-model": {"second_person": 0.6, "scenario": 2.0, "imperative": 2.0},
    "chronology-reference": {"date": 0.6},
    "character-place-feature": {"places": 0.4, "memory": 2.0, "human": 0.3},
}


CLASSIFY_WEIGHTS = {"rule": 0.45, "ev": 0.3, "fn": 0.2, "knn": 0.3}
# Some keyword lists match common words more often than others ("you" for
# participatory pieces), so each story type's hand-signal score is divided by
# its mean over the 20 tuning articles (2026-12-16) before they are compared.
RULE_BASE_RATE = {"human-impact-investigation": 0.354, "economic-technical-explainer": 0.434, "concept-science-explainer": 0.467,
                  "participatory-model": 0.437, "chronology-reference": 0.284, "character-place-feature": 0.382,
                  "visual-forensic-investigation": 0.363}


def _cos(a, b):
    keys = set(a) | set(b)
    num = sum(a.get(k, 0) * b.get(k, 0) for k in keys)
    da = math.sqrt(sum(v * v for v in a.values())) or 1
    db = math.sqrt(sum(v * v for v in b.values())) or 1
    return num / (da * db)


# --------------------------------------------------------------------- tagging
def evidence_scores(p):
    f = p.f
    per = max(p.words, 30) / 60.0  # normalise long paragraphs
    s = {
        "number": (f["number"] + f["sig_number"]) / per * 0.8,
        "date-sequence": (f["date"] * 0.9 if f["date"] >= 2 else f["date"] * 0.4) / per,
        "location-movement": (f["location"] * 0.45 + f["movement"] * 0.9) / per if (len(p.places) >= 2 or f["movement"]) else f["location"] * 0.2 / per,
        "person-speaking": ((f["quote"] * 1.6 + f["speech"] * 0.9) / per * (0.45 if f["expert"] >= max(1, f["human"]) else 1.0)) if (f["quote"] or f["speech"]) else 0.0,
        "process": f["process"] * 0.45 / per,
        "scenario": (f["scenario"] * 1.6 + f["imperative"] * 1.4 + f["second_person"] * 0.35) / per,
        "reader-memory": (f["memory"] * 1.6 + (f["second_person"] * 0.3 if f["memory"] else 0)) / per,
        "image-as-evidence": f["image"] * 0.9 / per,
        "object-with-parts": f["parts"] * 0.55 / per,
        "relationships": f["relationships"] * 0.55 / per,
        "own-measurement": f["own"] * 2.6 / per,
        "policy-at-moment": f["policy"] * 0.5 / per,
        "narrative": 0.75 + (0.4 if (p.people or f["human"]) else 0),
        "background": 0.7,
    }
    return s


def tag_evidence(p):
    s = evidence_scores(p)
    ranked = sorted(s.items(), key=lambda kv: -kv[1])
    top, top_s = ranked[0]
    out = [top]
    if top not in ("narrative", "background"):
        second, sec_s = ranked[1]
        if second not in ("narrative", "background") and sec_s >= 1.2 and sec_s >= 0.6 * top_s:
            out.append(second)
    return out, s


def tag_function(p, ev, pos, hook_terms, is_first, is_last_zone, in_method, hook_names=()):
    f = p.f
    if in_method or f["method"] >= 1 and pos > 0.7:
        return "method"
    if is_first:
        return "hook"
    if is_last_zone:
        overlap = len(hook_terms & set(tokenize(p.text)))
        if overlap >= 3 or any(n in hook_terms for n in p.people) or any(re.search(rf"\b{re.escape(w)}\b", p.text) for w in hook_names):
            return "return"
    main = ev[0]
    if main == "scenario" and (f["second_person"] or f["imperative"]):
        return "participation"
    if main == "reader-memory":
        return "participation" if f["imperative"] else "human"
    if main == "person-speaking":
        return "human" if (p.people or f["human"]) else "context"
    if main in ("number", "own-measurement", "image-as-evidence"):
        return "proof"
    if main == "location-movement":
        return "proof" if f["number"] else "context"
    if main in ("process", "object-with-parts", "relationships"):
        return "mechanism"
    if main == "policy-at-moment":
        return "policy"
    if pos > 0.75 and f["outlook"] >= 2:
        return "outlook"
    if main == "date-sequence":
        return "context"
    if main == "narrative" and (p.people or f["human"] >= 2):
        return "human"
    return "context"


@dataclass
class Beat:
    n: int
    paras: list  # paragraph numbers
    function: str
    evidence: list
    heading: str = ""
    summary: str = ""
    key_sentence: str = ""
    words: int = 0
    feats: Counter = field(default_factory=Counter)
    people: list = field(default_factory=list)
    places: list = field(default_factory=list)
    numbers: list = field(default_factory=list)
    years: list = field(default_factory=list)
    quotes: list = field(default_factory=list)
    text: str = ""

    @property
    def span(self):
        return self.paras[0], self.paras[-1]


SENT_RE = re.compile(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])")


def sentences(text):
    return [s.strip() for s in SENT_RE.split(text) if s.strip()]


def key_sentence(paras):
    """The sentence that carries the most evidence: numbers, quotes, names."""
    best, bs = "", -1
    for p in paras:
        for s in sentences(p.text):
            sc = len(re.findall(r"\d", s)) * 0.3 + (2 if re.search(r"[“\"]", s) else 0) + len(re.findall(r"\b[A-Z][a-z]+", s)) * 0.2
            sc -= abs(len(s.split()) - 22) * 0.03
            if sc > bs:
                best, bs = s, sc
    return best


def summarise(paras):
    first = sentences(paras[0].text)[0] if paras else ""
    words = first.split()
    return " ".join(words[:24]) + ("…" if len(words) > 24 else "")


def tag_and_group(paras):
    """Tag every paragraph, then group neighbouring paragraphs into section-sized
    beats. Headings are strong boundaries and are kept as the beat's title."""
    prose = [p for p in paras if not p.heading]
    n = len(prose) or 1
    hook_paras = prose[:2]
    hook_terms, hook_names = set(), set()
    for p in hook_paras:
        hook_terms |= set(tokenize(p.text))
        hook_terms |= set(p.people)
        hook_names |= {w for n in p.people for w in n.split() if len(w) > 2}
    tags = {}
    in_method = False
    k = 0
    for p in paras:
        if p.heading:
            in_method = bool(re.search(r"method|how we|about (?:the|this) (?:data|story)|sources", p.text, re.I))
            continue
        pos = k / n
        ev, s = tag_evidence(p)
        is_first = k == 0 or (k == 1 and p.words < 60)
        is_last_zone = k >= n - 2
        fn = tag_function(p, ev, pos, hook_terms, is_first, is_last_zone, in_method, hook_names)
        tags[p.i] = (fn, ev, s)
        k += 1

    # Units: maximal runs of paragraphs with the same function and main evidence.
    units, heading = [], ""
    for p in paras:
        if p.heading:
            heading = p.text
            units.append({"heading_break": True})
            continue
        fn, ev, _ = tags[p.i]
        u = units[-1] if units and "paras" in units[-1] else None
        if u and u["function"] == fn and u["ev0"] == ev[0] and fn not in ("hook", "return"):
            u["paras"].append(p)
        else:
            units.append({"paras": [p], "function": fn, "ev0": ev[0], "heading": heading, "break": bool(units) and "heading_break" in units[-1]})
            heading = ""
    units = [u for u in units if "paras" in u]
    for u in units:
        u["words"] = sum(p.words for p in u["paras"])

    # Agglomerate neighbouring units into section-sized beats, the grain the
    # library records use (roughly one beat per 300 words, 4 to 14 beats).
    total = sum(u["words"] for u in units) or 1
    target = max(5, min(14, round(total / 300)))
    avg = total / target

    def cost(a, b):
        c = 0.0
        c += 2.5 if b["break"] else 0.0
        c += 0.0 if a["function"] == b["function"] else 1.0
        c += 0.0 if a["ev0"] == b["ev0"] else 0.5
        c += ((a["words"] + b["words"]) / avg) ** 2
        if a["function"] == "hook" and a["words"] >= 50:
            c += 4
        for special in ("return", "method"):
            if (a["function"] == special) != (b["function"] == special):
                c += 4
        return c

    while len(units) > target:
        k = min(range(len(units) - 1), key=lambda j: cost(units[j], units[j + 1]))
        a, b = units[k], units[k + 1]
        a["paras"] += b["paras"]
        a["words"] += b["words"]
        if a["function"] != "hook":
            a["function"] = a["function"] if a.get("w_fn", a["words"]) >= b["words"] else b["function"]
        units.pop(k + 1)

    out = []
    for idx, u in enumerate(units, 1):
        ps = u["paras"]
        feats, evw, fnw = Counter(), Counter(), Counter()
        for p in ps:
            feats.update(p.f)
            fn, ev, _ = tags[p.i]
            fnw[fn] += p.words
            for k, e in enumerate(ev):
                evw[e] += p.words * (1.0 if k == 0 else 0.5)
        words = sum(p.words for p in ps)
        ranked = [e for e, w in evw.most_common() if e not in ("narrative", "background") and w >= 0.2 * words]
        ev = ranked[:2] or [evw.most_common(1)[0][0]]
        fns = [f for f, _ in fnw.most_common()]
        if idx == 1:
            function = "hook"
        elif "return" in fns and idx == len(units):
            function = "return"
        elif "method" in fns and fnw["method"] >= 0.5 * words:
            function = "method"
        else:
            pri = [f for f in fns if f not in ("context", "hook", "return")]
            function = pri[0] if pri and fnw[pri[0]] >= 0.3 * words else fns[0]
            if function in ("hook", "return"):
                function = "context"
        out.append(
            Beat(
                n=idx,
                paras=[p.i for p in ps],
                function=function,
                evidence=ev,
                heading=u["heading"],
                summary=summarise(ps),
                key_sentence=key_sentence(ps),
                words=words,
                feats=feats,
                people=list(dict.fromkeys(x for p in ps for x in p.people)),
                places=list(dict.fromkeys(x for p in ps for x in p.places)),
                numbers=sorted((x for p in ps for x in p.numbers), key=lambda x: not is_significant(x)),
                years=sorted(set(x for p in ps for x in p.years)),
                quotes=[x for p in ps for x in p.quotes],
                text=" ".join(p.text for p in ps),
            )
        )
    return out, tags


# ------------------------------------------------------------------ archetype
def classify(paras, beats, lib, title=""):
    text = title + "\n" + "\n".join(p.text for p in paras)
    words = max(sum(p.words for p in paras), 1)
    feats = Counter()
    for p in paras:
        feats.update(p.f)
    ev_hist, fn_hist = Counter(), Counter()
    for b in beats:
        w = b.words / words
        for e in b.evidence:
            ev_hist[e] += w / len(b.evidence)
        fn_hist[b.function] += w

    # Hand signals: keyword and feature rates per 1,000 words.
    raw = {}
    for a in ARCHETYPES:
        # An archetype added to the vocabulary later has no hand signals yet;
        # it is found through the library records that use it.
        kw = len(re.findall(KEYWORDS[a], text, re.I)) if a in KEYWORDS else 0
        fs = sum(feats[k] * w for k, w in FEATURE_SIGNALS.get(a, {}).items())
        raw[a] = (kw + fs) * 1000 / words
    top = max(raw.values()) or 1
    rule = {a: v / top for a, v in raw.items()}
    rule = {a: v / RULE_BASE_RATE.get(a, 0.4) for a, v in rule.items()}
    top = max(rule.values()) or 1
    comps_raw = dict(rule)
    rule = {a: v / top for a, v in rule.items()}

    # Library signals: evidence and function mix, and nearest records by subject.
    ev_sim = {a: _cos(ev_hist, lib.evidence_profile(a)) for a in ARCHETYPES}
    fn_sim = {a: _cos(fn_hist, lib.function_profile(a)) for a in ARCHETYPES}
    vec = lib.tfidf.vec(tokenize(text))
    sims = sorted(((TfIdf.cos(vec, v), rid) for rid, v in lib.profile_vecs.items()), reverse=True)
    knn = Counter()
    for s, rid in sims[:3]:
        r = lib.by_id[rid]
        knn[r["archetype"]["main"]] += s
        if r["archetype"].get("secondary"):
            knn[r["archetype"]["secondary"]] += 0.4 * s
    # Subject similarity counts only as far as it is real: record profiles are
    # short, so a cosine of 0.05 says little and 0.15 or more says a lot.
    knn = {a: min(1.0, knn.get(a, 0) / 0.15) for a in ARCHETYPES}

    # Hand signals lead; the library's evidence and function mix and the
    # nearest records adjust. With two or three records per archetype the
    # library terms are noisy, so they weigh less until the library grows.
    comps = {"rule_calibrated": comps_raw, "rule": rule, "ev": ev_sim, "fn": fn_sim, "knn": knn}
    w = CLASSIFY_WEIGHTS
    score = {a: w["rule"] * rule[a] + w["ev"] * ev_sim[a] + w["fn"] * fn_sim[a] + w["knn"] * knn[a] for a in ARCHETYPES}
    ranked = sorted(score.items(), key=lambda kv: -kv[1])
    main, ms = ranked[0]
    second, ss = ranked[1]
    conf = round(min(1.0, 0.5 + (ms - ss) * 3), 2)
    signals = _signals(main, feats, paras, words)
    return {
        "main": main,
        "secondary": second if ss >= 0.85 * ms else None,
        "confidence": conf,
        "scores": {a: round(v, 3) for a, v in ranked},
        "signals": signals,
        "nearest_records": [rid for _, rid in sims[:3]],
        "_components": comps,
    }


def _signals(arch, feats, paras, words):
    years = sorted({int(y) for p in paras for y in p.years})
    out = []
    if years:
        out.append(f"{len(years)} distinct years from {years[0]} to {years[-1]}")
    if feats["quote"]:
        out.append(f"{int(feats['quote'])} direct quotes")
    if feats["sig_number"]:
        out.append(f"{int(feats['sig_number'])} headline-size numbers")
    if feats["image"]:
        out.append(f"{int(feats['image'])} references to footage, photos or imagery")
    if feats["own"]:
        out.append(f"{int(feats['own'])} statements of the newsroom's own measurement")
    if feats["second_person"]:
        out.append(f"{int(feats['second_person'])} uses of 'you'")
    places = Counter(x for p in paras for x in p.places)
    if places:
        out.append("places named: " + ", ".join(x for x, _ in places.most_common(4)))
    return out[:5]


# ------------------------------------------------------------------ order check
def check_order(beats, paras, arch, lib):
    """Flag the known order problems for this archetype."""
    from .ingest import glossary

    flags = []
    n = len(beats)
    if not n:
        return flags
    by_para = {p.i: p for p in paras}
    hook = beats[0]
    hook_strength = hook.feats["people"] + hook.feats["quote"] + hook.feats["surprise"] * 0.5 + hook.feats["sig_number"] + hook.feats["scenario"] + hook.feats["memory"] + hook.feats["image"] * 0.5
    if hook_strength < 1.5:
        flags.append({"rule": "hook-weak", "beat": 1, "note": "The opening has no person, surprise number, scene evidence or question for the reader."})

    first_use, explained = glossary(paras)
    for a, i in sorted(first_use.items(), key=lambda kv: kv[1]):
        if a in explained and explained[a] > i:
            flags.append({"rule": "jargon-before-explained", "paragraph": i, "note": f"'{a}' is used in paragraph {i} but only explained in paragraph {explained[a]}."})

    tpl = lib.templates.get(arch, {})
    first_mech = next((b.n for b in beats if b.function == "mechanism"), None)
    first_proof = next((b.n for b in beats if b.function == "proof"), None)
    if first_mech and first_proof and first_proof < first_mech and tpl.get("mechanism", 0.5) < tpl.get("proof", 0.5):
        flags.append({"rule": "consequence-before-cause", "beat": first_proof, "note": f"Beat {first_proof} proves an effect before beat {first_mech} explains how it happens."})

    key = key_number_beat(beats)
    if key and (key.n - 0.5) / n > 0.5:
        flags.append({"rule": "key-number-late", "beat": key.n, "note": f"The strongest number ({key.numbers[0] if key.numbers else 'figure'}) arrives past the midpoint, in beat {key.n}."})

    last = beats[-1]
    if hook.people or hook.places:
        anchors = {w for x in set(hook.people) | set(hook.places) for w in x.split() if len(w) > 2 and w not in ("Mr", "Mrs", "Ms", "Dr")}
        tail_text = " ".join(by_para[i].text for b in beats[-2:] for i in b.paras)
        if not any(re.search(rf"\b{re.escape(a)}\b", tail_text) for a in anchors) and last.function != "return":
            flags.append({"rule": "no-return", "beat": last.n, "note": "The ending does not come back to the person or place of the opening."})
    return flags


def key_number_beat(beats):
    best, bs = None, 0
    for b in beats:
        s = b.feats["sig_number"] * 1.5 + b.feats["surprise"] * 0.5
        if s > bs:
            best, bs = b, s
    return best if bs >= 2 else None
