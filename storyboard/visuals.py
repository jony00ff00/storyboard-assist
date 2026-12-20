"""Step 5, audit visual coverage: decide which beats need a visual, which of the
five roles it plays and which visual type fits, using what the library shows
for the same beat function and evidence type."""
import re
from collections import Counter

from . import kit

ROLE_FALLBACK = {
    "number": "prove",
    "date-sequence": "explain",
    "location-movement": "prove",
    "person-speaking": "humanise",
    "process": "explain",
    "scenario": "participate",
    "reader-memory": "participate",
    "image-as-evidence": "prove",
    "object-with-parts": "explain",
    "relationships": "explain",
    "own-measurement": "prove",
    "policy-at-moment": "explain",
    "narrative": "scene",
    "background": "explain",
}

# Evidence that, when present, almost always earns a visual in the library.
STRONG = {"number", "location-movement", "image-as-evidence", "object-with-parts", "own-measurement", "scenario", "reader-memory", "relationships", "process", "date-sequence", "person-speaking"}


def _type_candidates(role, ev, b):
    f = b.feats
    yrs = len(b.years)
    text_sound = f.get("sound", 0) >= 3
    if role == "scene":
        c = []
        if b.years and min(int(y) for y in b.years) < 1990:
            c.append("archive-photo")
        if f["image"] >= 2 and ev == "image-as-evidence":
            c.append("thumbnail-grid")
        if b.n == 1 and f["people"] == 0:
            c += ["illustration", "title-graphic"]
        if ev == "location-movement":
            c.append("satellite-image")
        c += ["photo", "video-clip"]
        return c
    if role == "humanise":
        c = []
        if text_sound:
            c.append("audio-clip")
        if len(b.people) >= 3:
            c.append("photo-grid")
        if b.people and b.quotes:
            c.append("portrait")
        if b.quotes:
            c.append("quote-card")
        c += ["portrait" if b.people else "photo", "photo"]
        return c
    if role == "participate":
        if ev == "reader-memory":
            return ["cut-out", "thumbnail-grid"]
        if ev == "relationships":
            return ["radial-chart", "simulator"]
        if re.search(r"\$|£|€|cost|price|afford|pay|budget|rent|income", " ".join(b.numbers) + b.key_sentence, re.I):
            return ["calculator", "simulator"]
        if f["scenario"] and re.search(r"build|choose|pick|coalition|team", b.key_sentence, re.I):
            return ["builder-game", "simulator"]
        return ["simulator", "calculator"]
    # explain and prove
    if ev in ("number",):
        c = []
        if yrs >= 2:
            c.append("line-chart")
        if re.search(r"one in|out of|\d+%|per ?cent|\b(?:\d{1,2}|two|three|four|five|six|seven|eight|nine) in (?:\d{1,3}|ten|a hundred)\b", " ".join(b.numbers) + " " + (getattr(b, "text", "") or b.key_sentence), re.I) and role == "prove":
            c.append("icon-grid")
        if role == "explain" and re.search(r"times|nanomet|micro|scale|size|smaller|larger|bigger", b.key_sentence, re.I):
            c.append("scale-ladder")
        txt = " ".join([b.key_sentence, b.summary, getattr(b, "text", "") or ""])
        if re.search(r"share of|split between|breakdown|made up of|of the total|portion of|accounts? for", txt, re.I) and len(b.numbers) >= 3:
            c.append("treemap")
        c += ["bar-chart", "line-chart" if yrs else "strip-plot"]
        if re.search(r"\bthe (?:more|higher|bigger|larger)\b.*\bthe (?:more|less|higher|lower)\b|correlat|relationship between|against|versus|vs\.?", txt, re.I) and len(b.numbers) >= 2:
            c.append("scatter-plot")
        return c
    if ev == "date-sequence":
        return (["line-chart"] if (yrs >= 2 and f["sig_number"] >= 2) else []) + ["timeline"]
    if ev == "location-movement":
        c = []
        if f["movement"] >= 2:
            c.append("animated-map")
        if f["image"] and re.search(r"satellite|from space|aerial", " ".join([b.key_sentence, b.summary]), re.I):
            c.append("satellite-image")
        if f["sig_number"] >= 1 and role == "prove":
            c.append("dot-map")
        c.append("map")
        return c
    if ev in ("image-as-evidence", "own-measurement"):
        c = ["annotated-still"]
        if f["image"] >= 3:
            c.append("photo-pair")
        c.append("photo-grid")
        return c
    if ev == "object-with-parts":
        return ["exploded-diagram", "3d-model", "annotated-still"]
    if ev == "relationships":
        return ["radial-chart", "framework-chart"] + (["scatter-plot"] if f["sig_number"] >= 2 else [])
    if ev == "process":
        return ["step-diagram", "analogy-illustration", "framework-chart"]
    if ev == "person-speaking":
        return ["quote-card", "portrait"]
    if ev == "policy-at-moment":
        return ["fact-box", "step-diagram"]
    if ev == "scenario":
        return ["simulator"]
    return ["fact-box", "photo"]


def choose_visual(b, lib, force_role=None):
    """Return a visual proposal dict for beat b, or None if it needs none."""
    ev_list = b.evidence
    role_votes = Counter()
    support = 0
    for e in ev_list:
        rs, sup = lib.role_scores(b.function, e)
        support += sup
        for r, s in rs.items():
            role_votes[r] += s
        role_votes[ROLE_FALLBACK.get(e, "explain")] += 0.35  # rule prior
    if b.function == "human":
        role_votes["humanise"] += 0.4
    if b.function == "hook":
        role_votes["scene"] += 0.3
    if b.function == "participation":
        role_votes["participate"] += 0.6
    if b.function == "mechanism":
        role_votes["explain"] += 0.3
    if b.function == "proof":
        role_votes["prove"] += 0.3
    # Writers' decisions nudge the choice: each net accept adds a little.
    fb_role = getattr(lib, "feedback", {}).get("role", {})
    for e in ev_list:
        for r, net in fb_role.get((b.function, e), {}).items():
            role_votes[r] += 0.08 * max(-3, min(3, net))
    role = force_role or role_votes.most_common(1)[0][0]
    ev = next((e for e in ev_list if ROLE_FALLBACK.get(e) == role), ev_list[0])
    cands = _type_candidates(role, ev, b)
    seen = lib.types_for(role, ev)
    # Rules give the order; the library breaks near-ties toward what it has seen work.
    fb = getattr(lib, "feedback", {}).get("type", {}).get((role, ev), {})
    scored = [(2.0 - 0.35 * k + 0.15 * min(seen.get(t, 0), 3) + 0.2 * max(-3, min(3, fb.get(t, 0))), t) for k, t in enumerate(dict.fromkeys(cands))]
    scored.sort(key=lambda x: -x[0])
    vtype = scored[0][1]
    # Other kinds of visual that fit the same spot almost as well become
    # options the writer can switch to; the first is the recommendation.
    options = [t for sc, t in scored if sc >= scored[0][0] - OPTION_MARGIN][:MAX_OPTIONS]
    return {
        "role": role,
        "type": vtype,
        "form": lib.form_for(vtype),
        "evidence": ev,
        "library_support": support,
        "options": [{"type": t, "form": lib.form_for(t)} for t in options],
    }


# How close (in score) another kind of visual must be to be offered as an
# option, and how many options a visual shows at most.
OPTION_MARGIN = kit.value("option_margin")
MAX_OPTIONS = kit.value("max_options")


def needs_visual(b, lib):
    if b.n == 1 and (b.people or b.places or b.quotes or any(e in STRONG for e in b.evidence)):
        return True  # an opening with something to show gets a visual
    ps = [lib.p_has_visual(b.function, e) for e in b.evidence]
    p = max(ps) if ps else 0.0
    strong = any(e in STRONG for e in b.evidence)
    if b.function in ("method",):
        return False
    if b.evidence[0] == "number" and b.feats["sig_number"] < 1 and b.feats["number"] < 3:
        return False
    if b.evidence[0] == "person-speaking" and not b.quotes and not b.people:
        return False
    return strong and p >= 0.5


def audit_numbers(beats, paras):
    """Paragraphs with a headline-size number: these must get a visual or a reason."""
    out = []
    by_i = {p.i: p for p in paras}
    for b in beats:
        for i in b.paras:
            p = by_i[i]
            if p.f["sig_number"] >= 1:
                out.append({"paragraph": i, "beat": b.n, "numbers": p.numbers[:4]})
    return out


def what_it_shows(v, b, title):
    t = v["type"]
    places = ", ".join(b.places[:4])
    people = ", ".join(b.people[:2])
    yrs = f"{b.years[0]} to {b.years[-1]}" if len(b.years) >= 2 else (b.years[0] if b.years else "")
    num = b.numbers[0] if b.numbers else ""
    if t in ("line-chart",):
        return f"How the figure changes {('from ' + yrs) if yrs else 'over time'}, with {num or 'the quoted value'} marked where the text cites it"
    if t in ("bar-chart", "strip-plot"):
        return f"The figures this beat compares ({', '.join(b.numbers[:3]) or 'see text'}), with the one the text stresses highlighted"
    if t == "scatter-plot":
        return f"Each item as a dot placed by two measures ({', '.join(b.numbers[:2]) or 'see text'}), with the one the text discusses labelled"
    if t == "treemap":
        return f"The whole split into blocks sized by share ({', '.join(b.numbers[:3]) or 'see text'}), the biggest part labelled"
    if t == "icon-grid":
        return f"The share in the text ({num}) as a grid of icons the reader can count"
    if t == "scale-ladder":
        return "A ladder of sizes from the familiar to the thing explained"
    if t in ("map", "dot-map", "animated-map", "satellite-image", "globe"):
        return f"{'Movement across' if t == 'animated-map' else 'Where it happens:'} {places or 'the places in this beat'}"
    if t == "timeline":
        return f"The dates in this beat in order{(' (' + yrs + ')') if yrs else ''}"
    if t in ("portrait", "quote-card"):
        q = b.quotes[0][:90] + ("…" if b.quotes and len(b.quotes[0]) > 90 else "") if b.quotes else ""
        return f"{people or 'The person speaking'}{': “' + q + '”' if q else ''}"
    if t == "step-diagram":
        return "The process in this beat as numbered steps"
    if t == "exploded-diagram":
        return "The object pulled apart, each part labelled with the sentence that explains it"
    if t in ("annotated-still", "photo-pair", "photo-grid", "thumbnail-grid"):
        return "The visual evidence itself, marked up so the reader sees what the text claims"
    if t in ("simulator", "calculator", "builder-game"):
        return "A control the reader moves to try the scenario, with the result the text describes"
    if t == "radial-chart":
        return "Who is connected to whom, with the one the text discusses highlighted"
    if t in ("cut-out",):
        return "Familiar objects the reader picks out from memory"
    if t == "fact-box":
        return "A short box defining the term the beat depends on"
    if t == "audio-clip":
        return "The sound of the subject"
    if t in ("illustration", "title-graphic"):
        return f"An opening image that sets the scene for '{title[:60]}'"
    return f"{t.replace('-', ' ').capitalize()} of {places or people or 'the scene in this beat'}"
