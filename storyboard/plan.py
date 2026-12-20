"""Steps 5 to 7: place visuals, retrieve reference examples, write the three
variations and check them with plain rules.

A keeps the text order. B re-orders beats to fix the order problems found in
step 4. C leads with one summary visual straight after the opening; the rest of
the piece keeps its words and order and flows from it.
"""
import copy
import re
from collections import Counter

from .analyse import key_number_beat, sentences
from . import sketchdata as sd
from .library import TfIdf, tokenize
from .hints import MODEL_BONUS
from . import kit
from .visuals import audit_numbers, choose_visual, needs_visual, what_it_shows

# Central-visual families for variation C: evidence type -> visual type.
SPINES = {
    "location-movement": ("animated-map", "map"),
    "date-sequence": ("timeline", "timeline"),
    "number": ("line-chart", "bar-chart"),
    "image-as-evidence": ("annotated-still", "annotated-still"),
    "own-measurement": ("annotated-still", "annotated-still"),
    "object-with-parts": ("exploded-diagram", "3d-model"),
    "scenario": ("simulator", "simulator"),
    "relationships": ("radial-chart", "radial-chart"),
    "process": ("step-diagram", "step-diagram"),
    "reader-memory": ("cut-out", "cut-out"),
}
SPINE_ROLE = {"scenario": "participate", "reader-memory": "participate", "relationships": "explain", "process": "explain", "object-with-parts": "explain"}


# ------------------------------------------------------------------ visuals
def place_visuals(beats, lib, title):
    """Up to two proposals per beat (one per distinct role its evidence asks
    for); runs of beats asking for the same role and type share one visual
    that updates step by step."""
    plan = {}
    for b in beats:
        if not needs_visual(b, lib):
            continue
        first = choose_visual(b, lib)
        plan[b.n] = [first]
        if len(b.evidence) > 1:
            alt = Beat2(b, [b.evidence[1]])
            second = choose_visual(alt, lib)
            if second["role"] != first["role"] and second["type"] != first["type"] and lib.p_has_visual(b.function, b.evidence[1]) >= 0.5:
                plan[b.n].append(second)
        # A person who speaks in a beat about something else still gets a face.
        if first["role"] != "humanise" and b.quotes and b.people and b.feats["human"] >= 2 and b.feats["expert"] < b.feats["human"]:
            plan[b.n].append(choose_visual(b, lib, force_role="humanise"))
    # An opening that asks the reader something ("Which of these do you
    # remember?", "What would you do?") is an invitation to take part.
    if beats and beats[0].n in plan:
        b = beats[0]
        lead = b.feats  # beat-level counts are enough to see the invitation
        if (lead["memory"] or lead["scenario"]) and lead["second_person"] and lead["question"] and all(v["role"] != "participate" for v in plan[b.n]):
            alt = Beat2(b, ["reader-memory" if lead["memory"] else "scenario"])
            plan[b.n].insert(0, choose_visual(alt, lib, force_role="participate"))
    # Pacing: no long stretch without a visual (the 'section-without-visual' weakness).
    words_since = 0
    for b in beats:
        if b.n in plan:
            words_since = 0
            continue
        words_since += b.words
        if words_since > 500 and b.function not in ("method",):
            v = choose_visual(b, lib, force_role="scene" if not b.people else "humanise")
            v["filler"] = True
            plan[b.n] = [v]
            words_since = 0
    visuals, vid = [], 0
    open_runs = {}
    for b in beats:
        nxt = {}
        for v in plan.get(b.n, []):
            key = (v["role"], v["type"])
            prev = open_runs.get(key)
            # Runs of proof: back-to-back sections that each prove the point
            # with a different chart or still become one stepped visual.
            if MERGE_PROOF and prev is None and v["role"] == "prove" and not v.get("filler"):
                prev = next((r for (role, t), r in open_runs.items() if role == "prove" and not r.get("filler")), None)
                if prev is not None and v["type"] not in [o["type"] for o in prev.get("options") or []]:
                    prev.setdefault("options", []).append({"type": v["type"], "form": v["form"]})
                    prev["options"] = prev["options"][:MAX_OPTIONS_RUN]
                if prev is not None:
                    prev["proof_run"] = True
            if prev and len(prev["beats"]) < 4:
                prev["beats"].append(b.n)
                if prev["form"] == "static":
                    prev["form"] = "scroll-driven"
                nxt[key] = prev
                continue
            vid += 1
            v = dict(v, id=f"v{vid}", beats=[b.n])
            v["shows"] = what_it_shows(v, b, title)
            v["options"] = [dict(o, shows=what_it_shows(dict(v, **o), b, title)) for o in (v.get("options") or [])] or [{"type": v["type"], "form": v["form"], "shows": v["shows"]}]
            panels = proof_panels(b) if v["role"] == "prove" else 1
            if panels > 1:
                v["panels"], v["proof_run"] = panels, True
                if v["form"] == "static":
                    v["form"] = "scroll-driven"
            visuals.append(v)
            nxt[key] = v
        open_runs = nxt
    return visuals


MAX_OPTIONS_RUN = kit.value("max_options_run")
SUMMARY_BONUS = kit.value("summary_bonus")
# Merging back-to-back proving sections into one stepped visual was tried
# (2026-12-16): it cost unseen recall with Claude hints (0.52 -> 0.48), so it
# stays off; the per-section stepped chart (proof_panels) is kept.
MERGE_PROOF = False


def proof_panels(b):
    """A section that makes its claim with three or more figures gets one
    stepped chart (a panel per figure, up to 4) instead of one static chart."""
    sig = b.feats["sig_number"]
    n = sig + (1 if len(b.years) >= 3 else 0)
    return min(n, 4) if n >= 3 else 1


class Beat2:
    """A view of a beat with a different evidence list, for second proposals."""

    def __init__(self, b, evidence):
        self._b, self.evidence = b, evidence

    def __getattr__(self, k):
        return getattr(self._b, k)


# Examples must look like the suggestion: the same kind of visual (or, when
# the library has too few, a kind from the same family), shown the same way.
# A scroll-driven suggestion gets scroll-driven or animated examples, an
# interactive one gets interactive examples, never a still graphic.
MOTION_FORMS = tuple(kit.value("motion_forms"))


def _family(t):
    from .hints import TYPE_GROUPS
    return next((name for name, ts in TYPE_GROUPS if t in ts), None)


def form_fit(want, have):
    """How well an example's form fits the suggestion's: None means it doesn't."""
    want, have = want or "static", have or "static"
    if want == have:
        return 2.5
    if want in MOTION_FORMS and have in MOTION_FORMS:
        return 1.5
    if want in MOTION_FORMS + ("interactive",):
        return 0.8 if have in MOTION_FORMS + ("interactive",) else None
    if want == "static":
        return -0.5  # a moving example of a still suggestion still teaches the kind
    return None


def references_for(visual, beat, arch, lib, art_vec, k=3):
    scored = []
    fam = _family(visual["type"])
    for r in lib.records:
        best = None
        beats = {b["n"]: b for b in r["beats"]}
        sim = TfIdf.cos(art_vec, lib.profile_vecs[r["id"]])
        for rv in r["visuals"]:
            same = rv["type"] == visual["type"]
            if not same and (fam is None or _family(rv["type"]) != fam):
                continue
            ff = form_fit(visual.get("form"), rv.get("form"))
            if ff is None:
                if not same:
                    continue
                ff = -1.0  # the same kind shown still: kept, but after examples that move the same way
            s = (5.0 if same else 1.5) + ff + 1.0 * (rv["role"] == visual["role"])
            if visual.get("form") in MOTION_FORMS and rv.get("clip"):
                s += 0.5  # a moving example should come with its clip
            rb = beats.get(rv["beat"], {})
            s += 1.0 * (visual["evidence"] in rb.get("evidence", []))
            s += 0.8 * (r["archetype"]["main"] == arch) + 0.3 * (r["archetype"].get("secondary") == arch)
            s += 2.0 * sim
            s += 0.3 * (r.get("house_example", False))
            if best is None or s > best[0]:
                best = (s, rv)
        if best and best[0] >= 4.0:
            scored.append((best[0], r, best[1]))
    # Say why each example was picked, so the writer can judge it.
    scored.sort(key=lambda x: -x[0])
    out = []
    for s, r, rv in scored[:k]:
        rb = next((b for b in r["beats"] if b["n"] == rv["beat"]), {})
        why = []
        if rv["type"] == visual["type"]:
            why.append(f"same visual type ({rv['type'].replace('-', ' ')})")
        else:
            why.append(f"a related kind ({rv['type'].replace('-', ' ')})")
        if (rv.get("form") or "static") == (visual.get("form") or "static"):
            why.append(f"same form ({rv.get('form') or 'static'})")
        if rv["role"] == visual["role"]:
            why.append(f"same role ({rv['role']})")
        if visual["evidence"] in rb.get("evidence", []):
            why.append(f"same kind of evidence ({visual['evidence'].replace('-', ' ')})")
        if r["archetype"]["main"] == arch:
            why.append("same kind of story")
        out.append(
            {
                "record": r["id"],
                "publisher": r["source"]["publisher"],
                "title": r["source"]["title"],
                "url": r["source"]["url"],
                "visual": rv["id"],
                "type": rv["type"],
                "form": rv.get("form"),
                "role": rv["role"],
                "shows": rv["shows"],
                "screenshot": rv.get("screenshot"),
                "clip": rv.get("clip"),
                "anchor_timing": rv.get("anchor_timing"),
                "beat_summary": rb.get("summary"),
                "lesson": r["lesson"],
                "why": why,
                "score": round(s, 2),
            }
        )
    return out


# ------------------------------------------------------------------ guidance
def text_guidance(frame_visual, beat, variation, central=False):
    # A never changes the writer's words; B only moves them (its bridges are
    # separate suggestions). C keeps the words too and adds only a summary
    # line under its lead visual and a signpost at each marked section.
    if variation == "C":
        if frame_visual is not None and frame_visual.get("lead"):
            return "Keep your opening as written. Under the summary visual, add the one-line summary drafted for it; every marked section below points back to it."
        if central:
            return "Keep your text. Open the section with the drafted signpost back to its marker on the summary, and call places, people and figures by the same names as the summary's labels."
        return "No change to your text."
    if variation in ("A", "B") and not central:
        return "No change to your text."
    if frame_visual is None:
        if beat.function == "method":
            return "Keep as is, or move to a methodology note at the end."
        return "Keep the paragraph as it is; no visual needed here."
    t, role = frame_visual["type"], frame_visual["role"]
    num = beat.numbers[0] if beat.numbers else None
    if role == "prove" and t in ("line-chart", "bar-chart", "strip-plot", "scatter-plot", "treemap", "icon-grid", "dot-map"):
        extra = " Keep the one figure the reader must remember in the text and move the others into the chart's labels." if len(beat.numbers) >= 3 else ""
        return f"Keep the paragraph and add one sentence telling the reader what to notice{(': the ' + num + ' the chart marks') if num else ''}.{extra}"
    if role == "prove" and t in ("annotated-still", "photo-pair", "photo-grid", "satellite-image", "annotated-document"):
        return "Rewrite the claim so it points at the image (\"in the frame on the left…\"), and move descriptive detail into the annotations."
    if role == "prove" and t in ("map", "animated-map"):
        return "Name the places in the same order the map reveals them; move coordinates and lists into the map labels."
    if role == "explain" and t in ("step-diagram", "exploded-diagram", "3d-model", "framework-chart"):
        return "Cut the step-by-step sentences into numbered labels on the diagram; keep one sentence on why it matters."
    if role == "explain":
        return "Put the visual just before the sentence it explains, and cut the paragraph to what the visual cannot show."
    if role == "humanise":
        q = " Move the quote next to the portrait." if beat.quotes else ""
        who = beat.people[0] if beat.people else "the person"
        return f"Caption with {who}'s name, age and role.{q} Keep the paragraph; the image only illustrates it."
    if role == "participate":
        return "Hand the reader the control: rewrite the set-up as a prompt (\"Try…\"), and move the result sentence after the tool."
    if role == "scene":
        return "Keep as is; the image only sets the scene. The caption should say where and when."
    return "Keep as is."


def needs_for(visual, beat):
    t = visual["type"]
    if t in ("line-chart", "bar-chart", "strip-plot", "scatter-plot", "treemap", "icon-grid", "scale-ladder", "dot-map"):
        yrs = f", {beat.years[0]}–{beat.years[-1]}" if len(beat.years) >= 2 else ""
        return {"kind": "data", "detail": f"The series behind {', '.join(beat.numbers[:3]) or 'the figures in this beat'}{yrs}, with its source"}
    if t in ("map", "animated-map", "satellite-image", "globe"):
        return {"kind": "data", "detail": f"Locations or tracks for {', '.join(beat.places[:4]) or 'the places in this beat'}"}
    if t in ("timeline",):
        return {"kind": "data", "detail": "Dated list of the events in this beat"}
    if t in ("portrait", "photo", "photo-grid", "photo-pair", "archive-photo", "audio-clip", "video-clip", "quote-card", "cut-out", "thumbnail-grid"):
        subj = ", ".join(beat.people[:2] or beat.places[:2]) or "the scene"
        return {"kind": "asset", "detail": f"{t.replace('-', ' ')} of {subj}"}
    if t in ("annotated-still", "annotated-document"):
        return {"kind": "asset", "detail": "The source image or document the claim rests on"}
    if t in ("simulator", "calculator", "builder-game", "radial-chart"):
        return {"kind": "data", "detail": "The model's inputs and the rule that turns them into the result"}
    return {"kind": "reporting", "detail": "Sketch from the text; no data needed"}


# ------------------------------------------------------------------ variations
def _frame_visual(vv, n, b, arch, lib, art_vec, assets):
    fv = {
        "id": vv["id"],
        "role": vv["role"],
        "type": vv["type"],
        "form": vv["form"],
        "shows": vv["shows"],
        "step": vv["beats"].index(n) + 1 if n in vv["beats"] else 1,
        "steps": len(vv["beats"]) if len(vv["beats"]) > 1 else vv.get("panels", 1),
        "proof_run": vv.get("proof_run", False),
        "summary": vv.get("summary", False),
        "continues": vv["beats"][0] != n,
        "central": vv.get("central", False),
        "lead": vv.get("lead", False),
        "callback": vv.get("callback", False),
        "marker": vv.get("marker"),
        "markers": vv.get("markers"),
        "filler": vv.get("filler", False),
        "cue": vv.get("cue"),
        "model": vv.get("model", False),
        "model_why": vv.get("model_why"),
        "model_rank": vv.get("model_rank"),
        "claim": b.key_sentence,
        "needs": needs_for(vv, b),
        "references": references_for(vv, b, arch, lib, art_vec),
    }
    fv["needs"]["on_hand"] = _on_hand(fv["needs"], assets)
    fv["options"] = _options(vv, fv, b, arch, lib, art_vec, assets)
    return fv


def _options(vv, fv, b, arch, lib, art_vec, assets):
    """The kinds of visual that fit this spot, recommended first. Option 0 is
    the visual itself; each other option has its own needs and examples."""
    out = [{"type": fv["type"], "form": fv["form"], "shows": fv["shows"], "needs": fv["needs"], "references": fv["references"]}]
    for o in vv.get("options") or []:
        if o["type"] == fv["type"]:
            continue
        alt = dict(vv, type=o["type"], form=o["form"] if fv["steps"] == 1 else fv["form"])
        needs = needs_for(alt, b)
        needs["on_hand"] = _on_hand(needs, assets)
        out.append({"type": alt["type"], "form": alt["form"], "shows": o.get("shows") or fv["shows"], "needs": needs, "references": references_for(alt, b, arch, lib, art_vec)})
    return out


def _frames(order, beats_by_n, visuals, arch, lib, art_vec, paras_by_i, variation, central_beats=(), assets=()):
    frames = []
    for pos, n in enumerate(order, 1):
        b = beats_by_n[n]
        here = [v for v in visuals if n in v["beats"]]
        here.sort(key=lambda v: (not v.get("central", False), v["beats"][0] != n))
        frame = {
            "frame": pos,
            "beat": n,
            "paragraphs": b.paras,
            "heading": b.heading,
            "function": b.function,
            "evidence": b.evidence,
            "summary": b.summary,
            "key_sentence": b.key_sentence,
            "visuals": [_frame_visual(v, n, b, arch, lib, art_vec, assets) for v in here],
        }
        lead = frame["visuals"][0] if frame["visuals"] else None
        frame["text_guidance"] = text_guidance(lead, b, variation, central=n in central_beats)
        frames.append(frame)
    return frames


def _on_hand(need, assets):
    det = need["detail"].lower()
    for a in assets:
        words = [w for w in tokenize(a.get("description", "")) if len(w) > 3]
        if a.get("kind", need["kind"]) == need["kind"] and any(w in det for w in words):
            return a.get("description")
    return None


def variation_a(beats, visuals):
    return [b.n for b in beats], visuals, "A keeps the text exactly as written and adds visuals where the evidence asks for them."


def _hook_strength(b):
    f = b.feats
    # Experts explain; they rarely make an opening. Count affected people.
    people = max(0.0, f["people"] - f["expert"])
    quotes = f["quote"] if f["human"] > f["expert"] else 0
    return people * 1.0 + quotes * 1.2 + f["sig_number"] * 0.8 + f["surprise"] * 0.3 + f["scenario"] + f["memory"] * 1.5 + f["image"] * 0.3


# Words that mark a name as an organisation, programme or place rather than a
# person. The ingest step's name finder lets some of these through; B only
# names people, so it filters them here.
NOT_PERSON_WORDS = {
    "Advisory", "Agency", "Alliance", "Association", "Authority", "Bank", "Board", "Camp", "Centre", "Center",
    "Commission", "Committee", "Company", "Corporation", "Council", "Cross", "Department", "Electric", "Energy",
    "Foundation", "Fund", "Group", "Inclusion", "Institute", "Kingdom", "Kong", "League", "Ministry", "Museum",
    "Oceanographic", "Office", "Organization", "Organisation", "Party", "Programme", "Program", "Project",
    "Services", "Society", "Trails", "Transition", "Trust", "University", "Hole",
}
# Job words a caption-style name can start with ("Researcher Henry Tan").
NAME_PREFIX_WORDS = {"Researcher", "Homemaker", "Professor", "Prof", "Doctor", "Student", "Teacher", "Engineer", "Analyst", "Resident", "Retiree", "Farmer", "Driver", "Owner"}


def person_of(b):
    """The first name in the beat that reads as a person, or None."""
    for name in b.people:
        words = name.split()
        if any(w in NOT_PERSON_WORDS for w in words) or name in b.places:
            continue
        if len(words) >= 3 and words[0] in NAME_PREFIX_WORDS:
            name = " ".join(words[1:])
        return name
    return None


def variation_b(beats, flags, arch, lib, locked_beats):
    """Re-order beats to fix the flagged order problems; locked beats stay put."""
    order = [b.n for b in beats]
    by_n = {b.n: b for b in beats}
    moves, reasons = [], []
    n = len(beats)

    def move(bn, to_index, why):
        if bn in locked_beats or bn not in order:
            return False
        frm = order.index(bn)
        if frm == to_index:
            return False
        # Locked beats keep their slot: only move within unlocked positions.
        if any(order[k] in locked_beats for k in range(min(frm, to_index), max(frm, to_index) + 1) if order[k] != bn):
            return False
        order.pop(frm)
        order.insert(to_index, bn)
        moves.append({"beat": bn, "from": frm + 1, "to": to_index + 1, "why": why})
        return True

    rules = {f["rule"] for f in flags}
    upper = max(2, int(n * 0.7))
    # 1. Open on the strongest person or surprise.
    cand = max(beats[1:upper], key=_hook_strength, default=None)
    if cand and _hook_strength(cand) > _hook_strength(beats[0]) * 1.3 + 0.5:
        if move(cand.n, 0, "strongest person or surprise moved to the opening"):
            who = person_of(cand) if cand.feats["human"] > cand.feats["expert"] else None
            what = f"it has {who}" if who else ("it carries the strongest number" if cand.feats["sig_number"] else "it is a stronger hook")
            reasons.append(f"B opens on beat {cand.n} because {what}, a stronger hook than the current opening.")
    # 2. Cause before consequence.
    if "consequence-before-cause" in rules:
        mech = next((b for b in beats if b.function == "mechanism"), None)
        proof = next((b for b in beats if b.function == "proof"), None)
        if mech and proof and order.index(mech.n) > order.index(proof.n):
            if move(mech.n, order.index(proof.n), "explain the mechanism before the proof that depends on it"):
                reasons.append(f"B moves the explanation in beat {mech.n} ahead of the proof in beat {proof.n}.")
    # 3. Key number before the midpoint.
    key = key_number_beat(beats)
    if key and order.index(key.n) > n // 2:
        target = min(2, n - 1)
        if move(key.n, target, "key number brought before the midpoint"):
            reasons.append(f"B brings the key number ({key.numbers[0] if key.numbers else 'figure'}) forward from beat {key.n}.")
    # 4. Template order for anything far from where this archetype puts it.
    tpl = lib.templates.get(arch, {})
    if tpl and len(moves) < 2:
        moved = {m["beat"] for m in moves}
        for b in beats:
            # A beat an earlier rule already placed keeps that place: moving it
            # again would undo the earlier fix.
            if b.n in locked_beats or b.n in moved or b.function in ("hook", "return", "context", "method"):
                continue
            want = tpl.get(b.function)
            if want is None:
                continue
            cur = (order.index(b.n) + 0.5) / n
            if abs(cur - want) > 0.35:
                tgt = max(1, min(n - 2, int(want * n)))
                if move(b.n, tgt, f"{b.function} beats sit about {int(want * 100)}% through pieces of this kind"):
                    reasons.append(f"B moves the {b.function} beat {b.n} to where this kind of piece usually puts it.")
                    break
    # 5. Human sandwich: when nothing else moved, end on the opening's person.
    if not moves:
        human = [b for b in beats[1:] if b.function == "human" and person_of(b)]
        if human and beats[-1].function != "human":
            h = human[0]
            if move(h.n, len(order) - 1, "close on a person, the second slice of the human sandwich"):
                reasons.append(f"B closes on {person_of(h)} so the piece returns to a person.")
    if not moves:
        reasons.append("B found no order problem worth fixing; it matches A.")
    return order, moves, " ".join(reasons[:2])


# How well each kind of evidence can carry a whole piece as one visual.
SPINE_PRIOR = dict(kit.value("spine_prior"))


def choose_spine(beats):
    weight = Counter()
    for b in beats:
        for e in b.evidence:
            if e in SPINES:
                weight[e] += b.words * (1.0 if e == b.evidence[0] else 0.5) * SPINE_PRIOR[e]
    if not weight:
        return None, 0
    # A central visual has to carry more than one beat.
    spread = {e: sum(1 for b in beats if e in b.evidence) for e in weight}
    ranked = [e for e, _ in weight.most_common() if spread[e] >= 2] or [weight.most_common(1)[0][0]]
    ev, w = ranked[0], weight[ranked[0]]
    total = sum(b.words for b in beats) or 1
    return ev, w / total


JOURNEY_RE = re.compile(r"\b(ferr(y|ies)|boats?|routes?|crossings?|journey|voyage|trips?|flights?|trains?|bus(es)?|commute|migrat\w*|road|trek|walk(ed|s)? to|sail\w*)\b", re.I)


def _spines(beats, text):
    """Central-visual candidates, best first: (score, kind, evidence, type, role, beats covered)."""
    cands = []
    places = sorted({p for b in beats for p in b.places})
    trips = len(JOURNEY_RE.findall(text))
    if trips >= 4 and places:
        # A story about a journey or a route is told best by travelling it.
        cands.append((1.5 + 0.05 * min(trips, 10), "journey", "location-movement", "animated-map", "scene", [b.n for b in beats]))
    ev, share = choose_spine(beats)
    weight = Counter()
    for b in beats:
        for e in b.evidence:
            if e in SPINES:
                weight[e] += b.words * (1.0 if e == b.evidence[0] else 0.5) * SPINE_PRIOR[e]
    total = sum(b.words for b in beats) or 1
    for e, w in weight.most_common():
        covered = [b.n for b in beats if e in b.evidence]
        if len(covered) < 2:
            continue
        vtype = SPINES[e][0] if len(covered) >= 3 else SPINES[e][1]
        cands.append((w / total, "evidence", e, vtype, SPINE_ROLE.get(e, "prove"), covered))
    seen, out = set(), []
    for c in sorted(cands, key=lambda c: -c[0]):
        if c[3] in seen:
            continue
        seen.add(c[3])
        out.append(c)
    return out


def _central_shows(kind, vtype, beats):
    if kind == "journey":
        place = next((p for b in beats for p in b.places), "")
        return f"The whole journey{(' to ' + place) if place else ''} on one map, with a numbered marker for each stop the story makes"
    return f"The whole story in one {vtype.replace('-', ' ')}, with a numbered marker for each section that follows from it"


# A summary at the top is read at a glance, so a scroll-driven spine becomes
# its still overview; the sections below zoom into it.
LEAD_TYPE = {"animated-map": "map"}
INTERACTIVE = ("simulator", "radial-chart", "cut-out")
CALLBACK_BONUS = kit.value("callback_bonus")  # a detail of the summary keeps the story flowing from it


def _lead_form(vtype):
    return "interactive" if vtype in INTERACTIVE else "static"


def variation_c(beats, visuals, lib, title, text="", allowed=None):
    """Lead with one summary visual. The opening stays as written and is
    followed at once by one visual that shows the whole story, with a
    numbered marker for each section it covers. The rest of the article
    keeps its words and its order and flows from that visual: each covered
    section opens with a drafted signpost back to its marker and takes a
    detail of the summary (its part, zoomed in) as its visual, with the
    section's own kinds of visual as options. Sections the summary does not
    cover keep their own visuals.

    Returns order, visuals, the lead visual, the covered beats, the reason
    and C's plan."""
    order = [b.n for b in beats]
    spines = _spines(beats, text)
    if allowed is not None:
        n_all = len(spines)
        spines = [c for c in spines if LEAD_TYPE.get(c[3], c[3]) in allowed or c[3] in allowed]
        if n_all and not spines:
            return order, visuals, None, [], "C is not offered: none of the visual types switched on in the settings could summarise this story.", None
    if not spines:
        return order, visuals, None, [], "C is not offered: no single visual could summarise this story.", None
    first, last = beats[0], beats[-1]
    ending_beat = last if len(beats) > 2 and last.function in ("return", "human", "outlook") and last.words <= 120 else None
    opening = list(first.paras if first.function != "hook" or len(first.paras) == 1 else first.paras[:1])
    later = [b for b in beats[1:] if b is not ending_beat]
    score, kind, ev, vtype, role, covered = spines[0]
    if kind == "journey":
        # A stop on the route is a section with a place in it.
        stops = [b.n for b in later if b.places or "location-movement" in b.evidence]
        covered = stops if len(stops) >= 2 else [b.n for b in later]
    else:
        covered = [b.n for b in later if b.n in covered]
    if len(covered) < 2:
        return order, visuals, None, [], f"C is not offered: the best summary visual, a {vtype.replace('-', ' ')}, would lead into only {len(covered)} later section{'s' if len(covered) != 1 else ''}.", None
    beats_by_n = {b.n: b for b in beats}

    def lead_type(t):
        t2 = LEAD_TYPE.get(t, t)
        return t2 if allowed is None or t2 in allowed else t

    vtype = lead_type(vtype)
    role = "explain" if kind == "journey" else role
    lead = {
        "id": "c1",
        "role": role,
        "type": vtype,
        "form": _lead_form(vtype),
        "evidence": ev,
        "central": True,
        "lead": True,
        "summary": True,
        "beats": [first.n],
        "shows": _central_shows(kind, vtype, beats),
        "kind": kind,
        "markers": covered,
        "options": [
            {"type": lead_type(c[3]), "form": _lead_form(lead_type(c[3])), "role": c[4], "evidence": c[2], "shows": _central_shows(c[1], lead_type(c[3]), beats)}
            for c in spines[:MAX_CENTRAL_OPTIONS]
        ],
    }
    # Overview candidates go: the lead is the overview.
    other_job = lambda v: v["role"] in ("humanise", "participate") or v["type"] in ("audio-clip", "video-clip")
    out = [lead]
    # Each marked section zooms into its part of the summary; the kinds of
    # visual it would have had on its own become options on that detail. A
    # face, a voice or a control stays as its own figure. A tool the reader
    # works is used once, at the top: its sections only point back to it.
    own_of = {n: [v for v in visuals if v["beats"][0] == n and not v.get("summary") and not v.get("central") and not other_job(v)] for n in covered}
    zoom = [] if vtype in INTERACTIVE else covered
    for v in visuals:
        if v.get("summary") or v.get("central"):
            continue
        if v["beats"][0] == first.n and not other_job(v):
            continue  # the lead visual is the opening's visual
        if v["beats"][0] in zoom and not other_job(v):
            continue  # folded into the section's detail, as an option
        out.append(v)
    markers = {n: k for k, n in enumerate(covered, 1)}
    for n in zoom:
        k = markers[n]
        b = beats_by_n[n]
        own = own_of[n]
        cb = {
            "id": f"c{k + 1}",
            "role": choose_visual(b, lib)["role"] if ev in b.evidence else role,
            "type": vtype,
            "form": "static" if vtype not in INTERACTIVE else "interactive",
            "evidence": ev,
            "callback": True,
            "marker": k,
            "beats": [n],
            "cue": "lead",
        }
        if cb["role"] in ("humanise", "participate"):
            cb["role"] = role
        part = what_it_shows(cb, b, title)
        part = "" if not part or "this beat" in part else part[0].lower() + part[1:]
        cb["shows"] = f"Marker {k} of the summary, zoomed in" + (f": {part}" if part else " on this section's part of it")
        opts = [{"type": cb["type"], "form": cb["form"], "shows": cb["shows"]}]
        for v in own:
            for o in [v] + list(v.get("options") or []):
                if o["type"] not in [x["type"] for x in opts] and len(opts) < 3:
                    opts.append({"type": o["type"], "form": o.get("form", v["form"]), "shows": o.get("shows") or v.get("shows") or what_it_shows(dict(v, **o), b, title)})
        cb["options"] = opts
        out.append(cb)
    plan = {"offered": True, "kind": kind, "evidence": ev, "opening": opening, "covered": covered}
    noun = "map" if kind == "journey" else vtype.replace("-", " ")
    why = (f"C opens with the whole story in one {noun}, straight after your opening. "
           f"The {len(covered)} sections it marks follow from it in your order and words: each opens with a short signpost back to its marker" + (" and zooms into its part." if zoom else "."))
    return order, out, lead, covered, why, plan


MAX_CENTRAL_OPTIONS = kit.value("max_central_options")


# ------------------------------------------------------------------ checker
def check(variation, order, frames, beats, paras, locked_paras, numeric):
    problems = []
    original = [b.n for b in beats]
    seen = [p for f in frames for p in f["paragraphs"]]
    if sorted(seen) != sorted(p.i for p in paras if not p.heading):
        problems.append({"rule": "every-paragraph-once", "note": "A paragraph is missing or repeated."})
    if variation == "A" and order != original:
        problems.append({"rule": "a-moves-no-text", "note": "Variation A changed the beat order."})
    pos_before = {i: k for k, i in enumerate(p for b in beats for p in b.paras)}
    pos_after = {i: k for k, i in enumerate(seen)}
    for i in locked_paras:
        if i in pos_before and pos_after.get(i) != pos_before[i]:
            problems.append({"rule": "locked-text-stays", "paragraph": i, "note": f"Locked paragraph {i} moved."})
    covered = {p for f in frames if f["visuals"] for p in f["paragraphs"]}
    for c in numeric:
        if c["paragraph"] not in covered and not c.get("reason"):
            problems.append({"rule": "numeric-claim-has-visual", "paragraph": c["paragraph"], "note": f"Numbers {', '.join(c['numbers'][:3])} have no visual and no reason."})
    return problems


REPAIR_CHARTS = ("bar-chart", "line-chart", "icon-grid", "strip-plot", "dot-map")


def repair(problems, frames, numeric, beats_by_n, lib, title, variation=None, allowed=None):
    """One repair pass: give uncovered numbers a chart or a stated reason."""
    fixed = []
    bad = {p["paragraph"] for p in problems if p["rule"] == "numeric-claim-has-visual"}
    for c in numeric:
        if c["paragraph"] in bad:
            fr = next(f for f in frames if c["paragraph"] in f["paragraphs"])
            b = beats_by_n[fr["beat"]]
            charts = [t for t in REPAIR_CHARTS if allowed is None or t in allowed]
            if not charts:
                c["reason"] = "Kept in text: no chart type is switched on in the settings."
                fixed.append({"paragraph": c["paragraph"], "fix": "kept in text (charts switched off)"})
                continue
            if len(c["numbers"]) >= 2 or any(re.search(r"%|million|billion|\$|,\d{3}", x) for x in c["numbers"]):
                v = choose_visual(b, lib, force_role="prove")
                if v["role"] != "prove" or v["type"] not in charts:
                    pref = "line-chart" if len(b.years) >= 2 else "bar-chart"
                    v["type"] = pref if pref in charts else charts[0]
                if v["type"] == "bar-chart" and "icon-grid" in charts and not sd.bars(b.key_sentence or "") and sd.share(b.key_sentence or ""):
                    v["type"] = "icon-grid"  # one share ("7 in 10") reads better as counted icons
                v.update(id=f"r{fr['frame']}", beats=[b.n])
                v["shows"] = what_it_shows(v, b, title)
                fr["visuals"].append({
                    "id": v["id"], "role": "prove", "type": v["type"], "form": "static", "shows": v["shows"], "step": 1, "steps": 1,
                    "continues": False, "central": False, "claim": b.key_sentence, "needs": needs_for(v, b), "references": [], "added_by_repair": True,
                })
                fr["visuals"][-1]["options"] = [{k: fr["visuals"][-1][k] for k in ("type", "form", "shows", "needs", "references")}]
                fr["text_guidance"] = text_guidance(fr["visuals"][0], b, variation)
                fixed.append({"paragraph": c["paragraph"], "fix": f"added a {v['type']} to frame {fr['frame']}"})
            else:
                c["reason"] = "A single supporting figure; the sentence carries it without a chart."
                fixed.append({"paragraph": c["paragraph"], "fix": "kept in text with a reason"})
    return fixed


# ------------------------------------------------------------------ limit
MAX_VISUALS = kit.value("max_visuals")
MIN_IMPACT = kit.value("min_impact")
MAP_BONUS = kit.value("map_bonus")  # tried 0.8 and 1.5 on the tuning set: both lowered recall, so maps get no bonus
BUDGET_WEIGHT = kit.value("budget_weight")  # pull toward the story type's usual mix of roles
SPREAD_WEIGHT = kit.value("spread_weight")  # pull toward shortening the longest stretch with no visual
BUDGET_MIN_P = kit.value("budget_min_p")  # how well a beat must suit a role to get an extra candidate


def impact(fv, b):
    """How much a visual adds to the story: what job it does for this beat,
    how strong the beat's evidence is, and how long it stays on screen."""
    f = b.feats
    role = fv["role"]
    if fv.get("central"):
        return 100.0
    if role == "participate":
        s = 3.0
    elif role == "prove":
        s = 1.4 + 0.6 * min(f["sig_number"], 2) + 0.2 * min(len(b.years), 3)
    elif role == "humanise":
        s = 1.3 + 0.7 * min(len(b.quotes), 1) + 0.3 * min(f["human"], 2)
    elif role == "explain":
        s = 1.8
    else:  # scene
        s = 1.4
    if b.n == 1:
        s += 0.6  # the opening image sets up the whole piece
    if b.function in ("method",):
        s -= 1.0
    s += 0.4 * min(fv.get("steps", 1) - 1, 3)
    if fv.get("filler"):
        s -= 1.0
    if fv.get("callback"):
        s += CALLBACK_BONUS
    if fv.get("summary"):
        s += SUMMARY_BONUS  # long pieces carry more with one overview than with another small visual
    if fv.get("model"):
        s += MODEL_BONUS - 0.1 * (fv.get("model_rank") or 1)  # stage 6: the model asked for it
    if role in ("scene", "humanise") and not (b.people or b.places or sd.objects(getattr(b, "text", "") or b.key_sentence)):
        s -= 1.2  # nothing concrete to picture
    if fv.get("type") in ("audio-clip", "video-clip"):
        s += 0.3
    if fv.get("type") in MAP_TYPES and (len(set(b.places)) >= 2 or "location-movement" in b.evidence):
        s += MAP_BONUS  # publishers map places far more often than the rules alone propose
    return round(s, 2)


def cap_visuals(frames, beats_by_n, numeric, limit=MAX_VISUALS, lib=None, archetype=None, order=None):
    """Keep at most `limit` visuals (a visual that runs over several beats
    counts once). Picked one at a time: each pick weighs the visual's impact,
    how far it brings the story type's usual mix of roles (from the library),
    and how much it shortens the longest stretch of text with no visual. None
    that adds too little is kept, so a piece may end with no visuals. Numbers
    left without a chart get a stated reason."""
    best, role, starts = {}, {}, {}
    words = {f["beat"]: beats_by_n[f["beat"]].words for f in frames}
    seq = [f["beat"] for f in frames]
    for k, f in enumerate(frames):
        b = beats_by_n[f["beat"]]
        for v in f["visuals"]:
            sc = impact(v, b)
            if sc > best.get(v["id"], -1e9):
                best[v["id"]] = sc
            role[v["id"]] = v["role"]
            starts.setdefault(v["id"], k)
    share = lib.role_share(archetype) if lib is not None and archetype else None
    total = sum(words.values()) or 1

    def bare(ids):
        run, top = 0, 0
        at = {starts[i] for i in ids}
        for k, n in enumerate(seq):
            if k in at:
                top, run = max(top, run), 0
            run += words[n]
        return max(top, run) / total

    keep, picked_roles = [], Counter()
    cand = {k for k in best if best[k] >= MIN_IMPACT}
    while cand and len(keep) < limit:
        def gain(k):
            g = best[k]
            if best[k] >= 100:
                return g
            if share:
                want = share.get(role[k], 0) * limit
                g += BUDGET_WEIGHT * max(-1.0, min(1.0, want - picked_roles[role[k]]))
            g += SPREAD_WEIGHT * (bare(keep) - bare(keep + [k]))
            return g
        k = max(sorted(cand), key=gain)
        keep.append(k)
        picked_roles[role[k]] += 1
        cand.discard(k)
    keep = set(keep)
    dropped = [k for k in sorted(best, key=lambda k: -best[k]) if k not in keep]
    if not dropped:
        return {"kept": len(keep), "dropped": [], "scores": best}
    for f in frames:
        f["visuals"] = [v for v in f["visuals"] if v["id"] in keep]
    covered = {p for f in frames if f["visuals"] for p in f["paragraphs"]}
    for c in numeric:
        if c["paragraph"] not in covered and not c.get("reason"):
            c["reason"] = f"Left in the text: the storyboard keeps to the {limit} most useful visuals."
    return {"kept": len(keep), "dropped": dropped, "scores": best}


CHOICE_RE = re.compile(r"\b(?:which (?:would|do|will) you|what would you|if you were|you decide|your (?:budget|choice|vote|pick)|trade-?offs?|rank (?:them|these)|how (?:much|many) would you|try (?:it|this)|test yourself)\b", re.I)
MAP_TYPES = set(kit.value("map_types"))


def cue_candidates(beats, visuals, lib, archetype, title):
    """Extra candidates from cues the beat rules under-use (stage 4): maps
    where a section names places or movement, a tool where the text offers the
    reader a choice, and an opening image for stories about people and places.
    Like the budget candidates, they only survive if the 5-visual selection
    picks them."""
    out = []
    vid = max([int(v["id"][1:]) for v in visuals if v["id"][1:].isdigit()] + [0])
    on_beat = {}
    for v in visuals:
        for n in v["beats"]:
            on_beat.setdefault(n, []).append(v)

    def add(b, ev, role=None, why=""):
        nonlocal vid
        v = choose_visual(Beat2(b, [ev] + [e for e in b.evidence if e != ev]), lib, force_role=role)
        vid += 1
        v = dict(v, id=f"v{vid}", beats=[b.n], cue=why)
        v["shows"] = what_it_shows(v, b, title)
        v["options"] = [dict(o, shows=what_it_shows(dict(v, **o), b, title)) for o in (v.get("options") or [])] or [{"type": v["type"], "form": v["form"], "shows": v["shows"]}]
        out.append(v)
        on_beat.setdefault(b.n, []).append(v)

    # Maps: the visuals publishers used most that the rules missed.
    places = sorted((b for b in beats if ("location-movement" in b.evidence or len(set(b.places)) >= 2) and b.function != "method"),
                    key=lambda b: -(len(set(b.places)) + 2 * ("location-movement" in b.evidence)))
    for b in places[:2]:
        if not any(v["type"] in MAP_TYPES for v in on_beat.get(b.n, [])):
            add(b, "location-movement", why="places")
    # Participation: the text offers the reader a choice.
    for b in beats:
        if CHOICE_RE.search(getattr(b, "text", "") or b.key_sentence) and not any(v["role"] == "participate" for v in on_beat.get(b.n, [])):
            add(b, "scenario", role="participate", why="choice")
            break
    # Opening image for people and place stories.
    if beats and archetype in ("character-place-feature", "human-impact-investigation", "visual-forensic-investigation"):
        b = beats[0]
        if not any(v["role"] in ("scene", "humanise") for v in on_beat.get(b.n, [])) and (b.people or b.places):
            add(b, b.evidence[0], role="scene", why="opening")
    return out


def restrict_types(visuals, allowed, lib, beats_by_n, title):
    """Keep only the kinds of visual the writer switched on in the settings.
    A visual whose kind is off switches to its best allowed option, or to
    another kind that fits the same job; with none left it is dropped."""
    if allowed is None:
        return visuals
    from .visuals import _type_candidates
    out = []
    for v in visuals:
        b = beats_by_n[v["beats"][0]]
        opts = [o for o in v.get("options") or [] if o["type"] in allowed]
        if v["type"] not in allowed:
            if not opts:
                alt = next((t for t in _type_candidates(v["role"], v.get("evidence", ""), b) if t in allowed), None)
                if alt is None:
                    continue
                opts = [{"type": alt, "form": lib.form_for(alt)}]
            o = opts[0]
            v = dict(v, type=o["type"], form=o.get("form") if len(v["beats"]) == 1 else v["form"])
            v["shows"] = what_it_shows(v, b, title)
        v["options"] = [dict(o, shows=o.get("shows") or what_it_shows(dict(v, **o), b, title)) for o in opts] or [{"type": v["type"], "form": v["form"], "shows": v["shows"]}]
        if v["options"][0]["type"] != v["type"]:
            v["options"] = [{"type": v["type"], "form": v["form"], "shows": v["shows"]}] + [o for o in v["options"] if o["type"] != v["type"]]
        out.append(v)
    return out


def summary_candidates(beats, visuals, lib, title):
    """An overview visual for pieces whose length band usually has one in the
    library (fix 7). Placed where the library's overviews usually sit, as a
    kind the library has used for overviews and that fits the role there.
    Like the other extra candidates it must win a place among the 5."""
    words = sum(b.words for b in beats)
    sp = lib.summary_plan(words)
    if not sp or len(beats) < 3 or any(v.get("summary") for v in visuals):
        return []
    target, run, pick = words * sp["pct"] / 100, 0, beats[-1]
    for b in beats:
        run += b.words
        if run >= target and b.function != "method":
            pick = b
            break
    v = choose_visual(pick, lib, force_role=sp["role"])
    fits = [t for t in sp["types"] if t in [o["type"] for o in v["options"]]]
    if fits:
        v["type"], v["form"] = fits[0], lib.form_for(fits[0])
    vid = max([int(x["id"][1:]) for x in visuals if x["id"][1:].isdigit()] + [0]) + 1
    v = dict(v, id=f"v{vid}", beats=[pick.n], summary=True, cue="summary")
    v["shows"] = f"An overview of the whole piece in one {v['type'].replace('-', ' ')}, so the reader can see all of it at once"
    v["options"] = [{"type": v["type"], "form": v["form"], "shows": v["shows"]}] + [dict(o, shows=v["shows"]) for o in v["options"] if o["type"] != v["type"]][:2]
    return [v]


def budget_candidates(beats, visuals, lib, archetype, title):
    """Extra candidates for roles the story type usually spends visuals on but
    the beat rules did not propose (often explaining maps and diagrams). They
    only survive if the 5-visual selection picks them."""
    share = lib.role_share(archetype)
    have = Counter(v["role"] for v in visuals)
    taken = {(n, v["role"]) for v in visuals for n in v["beats"]}
    out = []
    vid = max([int(v["id"][1:]) for v in visuals if v["id"][1:].isdigit()] + [0])
    for r in sorted(share, key=lambda r: -share[r]):
        want = round(share[r] * MAX_VISUALS)
        if want <= have[r] or r == "participate":
            continue
        fits = []
        for b in beats:
            if (b.n, r) in taken or b.function == "method":
                continue
            p = max((lib.role_scores(b.function, e)[0].get(r, 0) for e in b.evidence), default=0)
            if p >= BUDGET_MIN_P:
                fits.append((p, b))
        for p, b in sorted(fits, key=lambda x: -x[0])[: want - have[r]]:
            v = choose_visual(b, lib, force_role=r)
            vid += 1
            v = dict(v, id=f"v{vid}", beats=[b.n], budget=True)
            v["shows"] = what_it_shows(v, b, title)
            v["options"] = [dict(o, shows=what_it_shows(dict(v, **o), b, title)) for o in (v.get("options") or [])] or [{"type": v["type"], "form": v["form"], "shows": v["shows"]}]
            out.append(v)
    return out


def numeric_claims(beats, paras):
    return audit_numbers(beats, paras)
