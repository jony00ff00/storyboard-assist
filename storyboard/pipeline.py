"""The seven-step pipeline from the plan doc, end to end.

    1 ingest     2 classify archetype     3 tag paragraphs into beats
    4 check order     5 audit visual coverage     6 retrieve references
    7 write A, B and C, check them with rules, one repair pass
"""
import copy
from datetime import date

from . import __version__
from .analyse import check_order, classify, tag_and_group
from .hints import apply_story_type, hint_candidates
from .hints import clean as clean_hints
from .ingest import ingest
from .library import Library, tokenize
from .plan import (
    restrict_types,
    summary_candidates,
    MAX_VISUALS,
    _frames,
    budget_candidates,
    cue_candidates,
    cap_visuals,
    check,
    numeric_claims,
    person_of,
    place_visuals,
    references_for,
    repair,
    text_guidance,
    variation_a,
    variation_b,
    variation_c,
)
from .sketchdata import beat_data
from .sketchdata import objects as sketch_objects
from .sketchdata import setting as sketch_setting
from .visuals import what_it_shows


def run(text, title=None, standfirst=None, locked=(), assets=(), platform=None, exclude=(), lib=None, hints=None, allowed_types=None):
    lib = lib or Library(exclude=exclude)
    steps = []

    # 1. Ingest
    title, paras = ingest(text, title=title)
    paras_by_i = {p.i: p for p in paras}
    steps.append({"step": 1, "name": "ingest", "paragraphs": len(paras), "headings": sum(p.heading for p in paras)})

    # 3 before 2: archetype signals use the beat tags.
    beats, tags = tag_and_group(paras)
    beats_by_n = {b.n: b for b in beats}

    # 2. Classify
    arch = classify(paras, beats, lib, title)
    arch.pop("_components", None)
    hints = clean_hints(hints)
    arch = apply_story_type(arch, hints)
    steps.append({"step": 2, "name": "classify", "main": arch["main"], "confidence": arch["confidence"]})
    steps.append({"step": 3, "name": "tag", "beats": len(beats)})

    # 4. Order check
    flags = check_order(beats, paras, arch["main"], lib)
    steps.append({"step": 4, "name": "order-check", "flags": len(flags)})

    # 5. Visual coverage
    visuals = place_visuals(beats, lib, title)
    visuals += budget_candidates(beats, visuals, lib, arch["main"], title)
    visuals += cue_candidates(beats, visuals, lib, arch["main"], title)
    visuals += summary_candidates(beats, visuals, lib, title)
    visuals += hint_candidates(beats, visuals, lib, title, hints)
    allowed = set(allowed_types) if allowed_types is not None else None
    visuals = restrict_types(visuals, allowed, lib, beats_by_n, title)
    numeric = numeric_claims(beats, paras)
    steps.append({"step": 5, "name": "visual-audit", "visuals": len(visuals), "numeric_claims": len(numeric)})

    # 6. References for the storyboard as a whole
    art_vec = lib.tfidf.vec(tokenize(title + " " + text))
    overall = _overall_refs(arch, lib, art_vec)
    steps.append({"step": 6, "name": "retrieve", "library_records": len(lib.records), "excluded": list(exclude)})

    locked = sorted(set(int(x) for x in locked))
    locked_beats = {b.n for b in beats if set(b.paras) & set(locked)}

    out_vars = {}
    # A
    order, vis, reason = variation_a(beats, visuals)
    out_vars["A"] = _build("A", order, vis, reason, beats, beats_by_n, arch, lib, art_vec, paras, paras_by_i, locked, numeric, title, assets, allowed=allowed)
    # B
    order_b, moves, reason_b = variation_b(beats, flags, arch["main"], lib, locked_beats)
    vb = _build("B", order_b, copy.deepcopy(visuals), reason_b, beats, beats_by_n, arch, lib, art_vec, paras, paras_by_i, locked, numeric, title, assets, allowed=allowed)
    vb["diff"] = _diff(order_b, moves, beats_by_n)
    out_vars["B"] = vb
    # C
    order_c, vis_c, lead, covered, reason_c, plan_c = variation_c(beats, copy.deepcopy(visuals), lib, title, text, allowed=allowed)
    vc = _build("C", order_c, vis_c, reason_c, beats, beats_by_n, arch, lib, art_vec, paras, paras_by_i, locked, numeric, title, assets, central_beats=covered, allowed=allowed)
    if lead:
        vc["central_visual"] = {k: lead[k] for k in ("type", "form", "evidence", "beats", "shows", "markers")}
        vc["plan"] = _c_plan(plan_c, lead, beats_by_n, paras_by_i, arch, lib, art_vec, assets)
    else:
        vc["plan"] = {"offered": False}
    vc["offered"] = bool(lead)
    vc["diff"] = _diff(order_c, [], beats_by_n)
    if lead:
        vc["diff"]["signposts"] = [{"before_paragraph": x["before_paragraph"], "marker": x["marker"], "draft": x["signpost"], "status": "draft"} for x in vc["plan"]["sections"]]
    out_vars["C"] = vc

    if platform:
        for var in out_vars.values():
            for f in var["frames"]:
                for v in f["visuals"]:
                    v["layout_note"] = _layout_note(v, platform)

    steps.append({"step": 7, "name": "write-and-check", "problems_after_repair": {k: len(v["check"]["problems"]) for k, v in out_vars.items()}})

    full = " ".join(p.text for p in paras)
    art_setting = sketch_setting(full)
    art_places = [p for b in beats for p in b.places][:3]
    art_objects = sketch_objects(full)
    out_beats = []
    for b in beats:
        d = beat_data(" ".join(paras_by_i[i].text for i in b.paras), b.people)
        if not d["setting"]:
            d["article_setting"] = art_setting
        if not b.places:
            d["article_places"] = art_places
        d["article_objects"] = art_objects
        out_beats.append(d)
    data_by_n = {b.n: d for b, d in zip(beats, out_beats)}
    if out_vars["C"].get("offered"):
        P = out_vars["C"]["plan"]
        P["summary"]["sketch_beat"] = _summary_beat([beats_by_n[out_vars["C"]["central_visual"]["beats"][0]]] + [beats_by_n[n] for n in P["covered"]], data_by_n)
        for f in out_vars["C"]["frames"]:
            for v in f["visuals"]:
                if v.get("lead"):
                    v["sketch_beat"] = P["summary"]["sketch_beat"]
                    v["needs"], v["options"] = P["summary"]["options"][0]["needs"], P["summary"]["options"]
    for var in out_vars.values():
        for f in var["frames"]:
            for v in f["visuals"]:
                for o in [v] + (v.get("options") or [])[1:]:
                    better = _shows_from_data(o["type"], data_by_n[f["beat"]])
                    if better:
                        o["shows"] = better
                if v.get("options"):
                    v["options"][0]["shows"] = v["shows"]
    return {
        "engine": {"name": "storyboard-assist", "version": __version__, "run": date.today().isoformat(), "mode": "rules + library statistics" + (" + Claude hints" if hints else " (no model call)")},
        "article": {
            "title": title,
            "standfirst": standfirst,
            "paragraphs": [{"n": p.i, "heading": p.heading, "words": p.words, "text": p.text} for p in paras],
            "words": sum(p.words for p in paras),
            "platform": platform,
            "locked_paragraphs": locked,
            "allowed_types": sorted(allowed) if allowed is not None else None,
        },
        "archetype": arch,
        "model_hints": hints,
        "beats": [
            {
                "n": b.n,
                "paragraphs": b.paras,
                "function": b.function,
                "evidence": b.evidence,
                "heading": b.heading,
                "summary": b.summary,
                "key_sentence": b.key_sentence,
                "words": b.words,
                "people": b.people,
                "places": b.places,
                "numbers": b.numbers[:6],
                "years": b.years,
                "quotes": b.quotes[:3],
                "data": d,
            }
            for b, d in zip(beats, out_beats)
        ],
        "order_flags": flags,
        "audit": _audit(out_vars["A"], numeric, flags),
        "references": overall,
        "variations": out_vars,
        "tokens_needed": tokens_needed(lib.tokens, sorted({v["type"] for var in out_vars.values() for f in var["frames"] for v in f["visuals"]})),
        "steps": steps,
    }


def _build(name, order, visuals, reason, beats, beats_by_n, arch, lib, art_vec, paras, paras_by_i, locked, numeric, title, assets, central_beats=(), allowed=None):
    numeric = copy.deepcopy(numeric)
    frames = _frames(order, beats_by_n, visuals, arch["main"], lib, art_vec, paras_by_i, name, central_beats, assets)
    problems = check(name, order, frames, beats, paras, locked, numeric)
    repairs = []
    if problems:
        repairs = repair(problems, frames, numeric, beats_by_n, lib, title, name, allowed=allowed)
        problems = check(name, order, frames, beats, paras, locked, numeric)
    capped = cap_visuals(frames, beats_by_n, numeric, lib=lib, archetype=arch["main"])
    if capped["dropped"]:
        for f in frames:
            f["text_guidance"] = text_guidance(f["visuals"][0] if f["visuals"] else None, beats_by_n[f["beat"]], name, central=f["beat"] in central_beats)
        problems = check(name, order, frames, beats, paras, locked, numeric)
    roles = {}
    for f in frames:
        for v in f["visuals"]:
            if not v["continues"]:
                roles[v["role"]] = roles.get(v["role"], 0) + 1
    return {
        "variation": name,
        "reason": reason,
        "order": order,
        "frames": frames,
        "role_counts": roles,
        "check": {"problems": problems, "repairs": repairs, "numeric_claims": numeric},
        "limit": {"max": MAX_VISUALS, "kept": capped["kept"], "dropped": capped["dropped"], "impact": capped["scores"]},
    }


def _shows_from_data(vtype, d):
    """Say what a chart shows in the article's own numbers, when the text has them."""
    ser = d.get("series")
    if vtype in ("line-chart", "bar-chart", "strip-plot", "embedded-tracker") and ser:
        (l0, _, t0), (l1, _, t1) = ser["points"][0], ser["points"][-1]
        what = ser["unit"] or "the figure"
        when = lambda l: "now" if l == "now" else f"in {l}"
        return f"{what.capitalize()}: {t0} {when(l0)} to {t1} {when(l1)}" + (f", {len(ser['points'])} points from the text" if len(ser["points"]) > 2 else "")
    if vtype in ("bar-chart", "strip-plot", "scatter-plot", "treemap") and d.get("bars"):
        return "Compares " + ", ".join(f"{lab} ({t})" for lab, _, t in d["bars"][:4])
    if vtype == "icon-grid" and d.get("share"):
        return f"{d['share']['text']} as a grid of icons the reader can count"
    if vtype == "timeline" and len(d.get("events") or []) >= 2:
        return "What happened when: " + "; ".join(f"{y} {w}" for y, w in d["events"][:4])
    return None


def _c_plan(plan, lead, beats_by_n, paras_by_i, arch, lib, art_vec, assets):
    """C as the writer reads it: the opening kept as written, then the lead
    visual with its options, a drafted one-line summary and a numbered marker
    per covered section; then the rest of the article in its own order, each
    marked section opening with a drafted signpost back to its marker."""
    from .draft import signpost, step_title, summary_line
    from .plan import _on_hand, needs_for

    sections = []
    for k, n in enumerate(plan["covered"], 1):
        b = beats_by_n[n]
        sections.append({
            "marker": k,
            "beat": n,
            "title": step_title(b),
            "signpost": signpost(k, b, lead["type"], step_title(b)),
            "signpost_status": "draft",
            "before_paragraph": b.paras[0],
        })
    b0 = beats_by_n[lead["beats"][0]]
    options = []
    for o in lead["options"]:
        alt = dict(lead, **o)
        needs = needs_for(alt, b0)
        needs["detail"] = "One overview of every marked section: " + needs["detail"][0].lower() + needs["detail"][1:].replace("in this beat", "in the whole piece").replace("this beat", "the whole piece")
        needs["on_hand"] = _on_hand(needs, assets)
        options.append(dict(o, needs=needs, references=references_for(alt, b0, arch["main"], lib, art_vec)))
    # The summary line comes from the key sentences of the marked sections, so
    # it spans the piece; the opening was just read and the rest of its
    # section comes straight after the visual, so neither is repeated.
    texts = [beats_by_n[n].key_sentence for n in plan["covered"] if beats_by_n[n].key_sentence]
    return {
        "offered": True,
        "kind": plan["kind"],
        "opening": plan["opening"],
        "covered": plan["covered"],
        "summary": {
            "id": lead["id"],
            "type": lead["type"],
            "form": lead["form"],
            "role": lead["role"],
            "shows": lead["shows"],
            "caption": summary_line(texts),
            "caption_status": "draft",
            "options": options,
        },
        "sections": sections,
    }


def _summary_beat(bs, data_by_n):
    """One beat that stands for the whole piece, so the lead visual's sketch
    draws every marked section: all places, years, figures and events in
    reading order."""
    def uniq(xs):
        seen, out = set(), []
        for x in xs:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return out

    ds = [data_by_n[b.n] for b in bs]
    series = max((d.get("series") for d in ds if d.get("series")), key=lambda x: len(x["points"]), default=None)
    data = dict(ds[0])
    data.update(
        series=series,
        bars=[x for d in ds for x in (d.get("bars") or [])][:6] or None,
        events=[x for d in ds for x in (d.get("events") or [])][:8],
        steps=[x for d in ds for x in (d.get("steps") or [])][:6],
        share=next((d["share"] for d in ds if d.get("share")), None),
    )
    return {
        "n": "summary",
        "function": "summary",
        "places": uniq(p for b in bs for p in b.places)[:6],
        "people": uniq(p for b in bs for p in b.people)[:4],
        "years": sorted(uniq(y for b in bs for y in b.years))[:8],
        "numbers": uniq(x for b in bs for x in b.numbers)[:6],
        "quotes": [],
        "key_sentence": bs[0].key_sentence,
        "data": data,
    }


def _layout_note(v, platform):
    t, form = v["type"], v["form"]
    photo = t in ("photo", "portrait", "archive-photo", "photo-grid", "photo-pair", "annotated-still", "cut-out")
    chart = t in ("line-chart", "bar-chart", "strip-plot", "scatter-plot", "treemap", "icon-grid", "timeline", "radial-chart", "scale-ladder")
    if platform == "mobile":
        if photo:
            return "Mobile: crop 4:5 and keep the subject in the middle third; annotations inside the crop."
        if chart:
            return "Mobile: label lines and bars directly, five or fewer axis labels, the key figure above the chart."
        if form in ("scroll-driven", "interactive"):
            return "Mobile: one change per scroll step, text cards over the graphic, and a static fallback image."
        return "Mobile: full width, caption below."
    if platform == "print":
        if form in ("scroll-driven", "interactive", "animation", "video", "audio"):
            return "Print: show the key state as a static image or a small multiple of the steps."
        return "Print: static, grayscale-safe colours, source line under the graphic."
    if photo:
        return "Desktop: 3:2 crop; can sit beside the text."
    return "Desktop: can sit beside the text at two-thirds width; scroll steps can pin the graphic."


def _diff(order, moves, beats_by_n):
    out = {"moved": [], "bridges": []}
    for m in moves:
        b = beats_by_n[m["beat"]]
        out["moved"].append({"paragraphs": b.paras, "from_frame": m["from"], "to_frame": m["to"], "why": m["why"]})
    original = sorted(order)
    for a, b in zip(order, order[1:]):
        if original.index(b) != original.index(a) + 1:
            ba, bb = beats_by_n[a], beats_by_n[b]
            out["bridges"].append(
                {
                    "between_paragraphs": [ba.paras[-1], bb.paras[0]],
                    "draft": _bridge(ba, bb),
                    "before_paragraph": bb.paras[0],
                    "status": "draft",
                }
            )
    return out


def _bridge(a, b):
    """A drafted bridge sentence for the join between beat a and the beat b
    that now follows it: plain wording the writer can keep or rewrite. Empty
    when no general sentence fits the join; the writer is better served by a
    gap than by a sentence that says something the article does not."""
    who = person_of(b)
    if b.n == 1:
        return ""  # the writer's own opening, now further down: only they can link it
    if b.function == "mechanism":
        return "To see why, start with how it works."
    if b.function == "proof" and b.feats["sig_number"]:
        return "The numbers bear this out."
    if b.function in ("return", "outlook"):
        return "Back to where this story began."
    if who and who not in a.people and b.function == "human":
        return f"Take {who}."
    if who and who not in a.people and b.quotes:
        return f"{who} explains."
    return ""


def _audit(var_a, numeric, flags):
    items = []
    for c in var_a["check"]["numeric_claims"]:
        fr = next((f for f in var_a["frames"] if c["paragraph"] in f["paragraphs"]), None)
        if fr and not fr["visuals"]:
            items.append({"tag": "numeric-claim-no-visual", "paragraph": c["paragraph"], "note": f"In the text as written, {', '.join(c['numbers'][:3])} has no visual."})
    covered = 0
    for f in var_a["frames"]:
        if f["visuals"]:
            covered = 0
        else:
            covered += 1
            if covered == 4:
                items.append({"tag": "section-without-visual", "paragraph": f["paragraphs"][0], "note": "Four beats in a row with no visual."})
    for fl in flags:
        items.append({"tag": "order:" + fl["rule"], "note": fl["note"]})
    return items


def _overall_refs(arch, lib, art_vec):
    from .library import TfIdf

    scored = []
    for r in lib.records:
        s = 2.0 * (r["archetype"]["main"] == arch["main"]) + 0.8 * (r["archetype"].get("secondary") == arch["main"])
        s += 3.0 * TfIdf.cos(art_vec, lib.profile_vecs[r["id"]])
        s += 0.3 * r.get("house_example", False)
        scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    out = []
    for s, r in scored[:3]:
        out.append({"record": r["id"], "publisher": r["source"]["publisher"], "title": r["source"]["title"], "url": r["source"]["url"], "models_variation": r["variation_model"], "lesson": r["lesson"], "score": round(s, 2)})
    return out


ROLE_SUGGEST = {"scene": "#9C755F", "humanise": "#F28E2B", "explain": "#4E79A7", "prove": "#59A14F", "participate": "#B07AA1"}


def tokens_needed(tokens, visual_types=()):
    """Values sketches needed that no token covers: these go to the
    'Tokens needing a decision' queue."""
    t = tokens["tokens"]
    needed = []
    roles = t.get("color", {}).get("role", {})
    for r, hexv in ROLE_SUGGEST.items():
        if r not in roles:
            needed.append({"token": f"color.role.{r}", "type": "color", "needed_for": f"the '{r}' role tag on frames", "suggested": hexv, "status": "missing"})
    maps = {"map", "animated-map", "dot-map"} & set(visual_types)
    if maps and "place-marker" not in t.get("map", {}):
        needed.append({"token": "map.place-marker", "type": "color", "needed_for": "place dots on map sketches", "suggested": t.get("color", {}).get("highlight", {}).get("fallback", "#D9480F"), "status": "missing"})
    if len([v for v in visual_types if v in ("bar-chart", "line-chart", "radial-chart", "strip-plot")]) and len(t.get("color", {}).get("categorical", {}).get("fallback", [])) < 6:
        needed.append({"token": "color.categorical", "type": "colorList", "needed_for": "a sixth category colour", "suggested": "add one colour", "status": "missing"})
    undecided = []

    def walk(d, p=""):
        for k, v in d.items():
            if isinstance(v, dict) and "status" in v:
                if v["status"] != "decided":
                    undecided.append(p + k)
            elif isinstance(v, dict):
                walk(v, p + k + ".")

    walk(t)
    return {"missing": needed, "undecided_used_with_fallback": undecided}
