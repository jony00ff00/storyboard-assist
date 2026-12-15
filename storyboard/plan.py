"""Steps 5 to 7: place visuals, retrieve reference examples, write the three
variations and check them with plain rules.

A keeps the text order. B re-orders beats to fix the order problems found in
step 4. C rebuilds the piece around one central visual that most beats can be
told through.
"""
import copy
import re
from collections import Counter

from .analyse import key_number_beat, sentences
from .library import TfIdf, tokenize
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
            if prev and len(prev["beats"]) < 4:
                prev["beats"].append(b.n)
                if prev["form"] == "static":
                    prev["form"] = "scroll-driven"
                nxt[key] = prev
                continue
            vid += 1
            v = dict(v, id=f"v{vid}", beats=[b.n])
            v["shows"] = what_it_shows(v, b, title)
            visuals.append(v)
            nxt[key] = v
        open_runs = nxt
    return visuals


class Beat2:
    """A view of a beat with a different evidence list, for second proposals."""

    def __init__(self, b, evidence):
        self._b, self.evidence = b, evidence

    def __getattr__(self, k):
        return getattr(self._b, k)


def references_for(visual, beat, arch, lib, art_vec, k=3):
    scored = []
    for r in lib.records:
        best = None
        beats = {b["n"]: b for b in r["beats"]}
        sim = TfIdf.cos(art_vec, lib.profile_vecs[r["id"]])
        for rv in r["visuals"]:
            s = 3.0 * (rv["type"] == visual["type"]) + 1.5 * (rv["role"] == visual["role"])
            rb = beats.get(rv["beat"], {})
            s += 1.0 * (visual["evidence"] in rb.get("evidence", []))
            s += 0.8 * (r["archetype"]["main"] == arch) + 0.3 * (r["archetype"].get("secondary") == arch)
            s += 2.0 * sim
            s += 0.3 * (r.get("house_example", False))
            if best is None or s > best[0]:
                best = (s, rv)
        if best and best[0] >= 3.0:
            scored.append((best[0], r, best[1]))
    # Say why each example was picked, so the writer can judge it.
    scored.sort(key=lambda x: -x[0])
    out = []
    for s, r, rv in scored[:k]:
        rb = next((b for b in r["beats"] if b["n"] == rv["beat"]), {})
        why = []
        if rv["type"] == visual["type"]:
            why.append(f"same visual type ({rv['type'].replace('-', ' ')})")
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
    if frame_visual is None:
        if beat.function == "method":
            return "Keep as is, or move to a methodology note at the end."
        return "Keep the paragraph as it is; no visual needed here."
    t, role = frame_visual["type"], frame_visual["role"]
    num = beat.numbers[0] if beat.numbers else None
    if central:
        ks = (beat.key_sentence or beat.summary).strip("“”\"")
        return f"Cut this beat to a step caption of under 40 words that the central visual can carry, built on: “{ks[:160]}”. Move the rest into the step's labels or cut it."
    if role == "prove" and t in ("line-chart", "bar-chart", "strip-plot", "icon-grid", "dot-map"):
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
    if t in ("line-chart", "bar-chart", "strip-plot", "icon-grid", "scale-ladder", "dot-map"):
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
        "steps": len(vv["beats"]),
        "continues": vv["beats"][0] != n,
        "central": vv.get("central", False),
        "claim": b.key_sentence,
        "needs": needs_for(vv, b),
        "references": references_for(vv, b, arch, lib, art_vec),
    }
    fv["needs"]["on_hand"] = _on_hand(fv["needs"], assets)
    return fv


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
            who = cand.people[0] if cand.people and cand.feats["human"] > cand.feats["expert"] else None
            reasons.append(f"B opens on beat {cand.n} because {'it has ' + who if who else 'it carries the strongest number'}, a stronger hook than the current opening.")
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
        for b in beats:
            if b.n in locked_beats or b.function in ("hook", "return", "context", "method"):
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
        human = [b for b in beats[1:] if b.function == "human" and b.people]
        if human and beats[-1].function != "human":
            h = human[0]
            if move(h.n, len(order) - 1, "close on a person, the second slice of the human sandwich"):
                reasons.append(f"B closes on {h.people[0]} so the piece returns to a person.")
    if not moves:
        reasons.append("B found no order problem worth fixing; it matches A.")
    return order, moves, " ".join(reasons[:2])


# How well each kind of evidence can carry a whole piece as one visual.
SPINE_PRIOR = {"location-movement": 1.3, "image-as-evidence": 1.2, "own-measurement": 1.1, "scenario": 1.4, "relationships": 1.2, "object-with-parts": 1.1, "reader-memory": 1.1, "date-sequence": 1.0, "process": 0.9, "number": 0.8}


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


def variation_c(beats, visuals, lib, title):
    ev, share = choose_spine(beats)
    if not ev:
        return [b.n for b in beats], visuals, None, [], "C has no evidence a single visual could carry; it matches A."
    multi = sum(1 for b in beats if ev in b.evidence)
    vtype = SPINES[ev][0] if multi >= 3 else SPINES[ev][1]
    spine_beats = [b.n for b in beats if ev in b.evidence]
    # Open on the central visual: the hook becomes its establishing state.
    if beats[0].n not in spine_beats:
        spine_beats = [beats[0].n] + spine_beats
    central = {
        "id": "c1",
        "role": SPINE_ROLE.get(ev, "prove"),
        "type": vtype,
        "form": "interactive" if vtype in ("simulator", "radial-chart", "cut-out") else "scroll-driven",
        "evidence": ev,
        "central": True,
        "beats": spine_beats,
        "shows": f"One {vtype.replace('-', ' ')} that the whole piece is told through, one step per beat",
    }
    # The central visual absorbs the visuals of its own family; visuals doing a
    # different job (a face, a sound, a control) stay beside it.
    family = set(SPINES[ev])
    out = [central]
    for v in visuals:
        if v.get("filler") and v["role"] == "scene":
            continue  # pacing photos are not needed when one visual carries the piece
        if v["type"] in family or (v["evidence"] == ev and v["role"] in ("prove", "explain")):
            kept = [n for n in v["beats"] if n not in spine_beats]
            if not kept:
                continue
            v = dict(v, beats=kept)
        out.append(v)
    # Bookend: return to the central visual at the end.
    order = [b.n for b in beats]
    last = beats[-1]
    if last.n not in spine_beats:
        central["beats"].append(last.n)
    central["beats"] = sorted(set(central["beats"]))
    reason = f"C rebuilds around a {vtype.replace('-', ' ')} because {multi} of {len(beats)} beats carry {ev.replace('-', ' ')} evidence ({int(share * 100)}% of the words)."
    return order, out, central, central["beats"], reason


def step_roles(central, beats_by_n, lib):
    roles = {}
    for n in central["beats"]:
        b = beats_by_n[n]
        if n == central["beats"][0] and b.function == "hook":
            roles[n] = "scene"
        else:
            roles[n] = choose_visual(b, lib)["role"] if central["evidence"] in b.evidence else central["role"]
    return roles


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


def repair(problems, frames, numeric, beats_by_n, lib, title):
    """One repair pass: give uncovered numbers a chart or a stated reason."""
    fixed = []
    bad = {p["paragraph"] for p in problems if p["rule"] == "numeric-claim-has-visual"}
    for c in numeric:
        if c["paragraph"] in bad:
            fr = next(f for f in frames if c["paragraph"] in f["paragraphs"])
            b = beats_by_n[fr["beat"]]
            if len(c["numbers"]) >= 2 or any(re.search(r"%|million|billion|\$|,\d{3}", x) for x in c["numbers"]):
                v = choose_visual(b, lib, force_role="prove")
                if v["role"] != "prove" or v["type"] not in ("bar-chart", "line-chart", "icon-grid", "strip-plot", "dot-map"):
                    v["type"] = "line-chart" if len(b.years) >= 2 else "bar-chart"
                v.update(id=f"r{fr['frame']}", beats=[b.n])
                v["shows"] = what_it_shows(v, b, title)
                fr["visuals"].append({
                    "id": v["id"], "role": "prove", "type": v["type"], "form": "static", "shows": v["shows"], "step": 1, "steps": 1,
                    "continues": False, "central": False, "claim": b.key_sentence, "needs": needs_for(v, b), "references": [], "added_by_repair": True,
                })
                fr["text_guidance"] = text_guidance(fr["visuals"][0], b, None)
                fixed.append({"paragraph": c["paragraph"], "fix": f"added a {v['type']} to frame {fr['frame']}"})
            else:
                c["reason"] = "A single supporting figure; the sentence carries it without a chart."
                fixed.append({"paragraph": c["paragraph"], "fix": "kept in text with a reason"})
    return fixed


def numeric_claims(beats, paras):
    return audit_numbers(beats, paras)
