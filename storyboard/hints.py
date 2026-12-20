"""Stage 6: hints from a Claude model pass.

The app can ask Claude (with the writer's own API key, in the browser) to read
the article first. The model returns a story type and up to five visual hints,
each tied to a paragraph. The rules engine still builds every storyboard; the
hints only (1) replace the rules' story type and (2) boost, re-type or add
visual candidates, which then go through the same 5-visual selection.

Without hints the engine runs exactly as before.
"""

from .visuals import choose_visual, what_it_shows

# Shared with the app (GET /api/model-prompt) and scripts/model_eval.py, so the
# browser call and the test harness ask the model the same thing.
ARCHETYPES = [
    "human-impact-investigation", "economic-technical-explainer", "concept-science-explainer",
    "participatory-model", "chronology-reference", "character-place-feature", "visual-forensic-investigation",
]
ROLES = ["scene", "humanise", "explain", "prove", "participate"]
VISUAL_TYPES = [
    "photo", "photo-grid", "photo-pair", "archive-photo", "portrait", "cut-out", "illustration", "analogy-illustration",
    "line-chart", "bar-chart", "strip-plot", "scatter-plot", "treemap", "radial-chart", "framework-chart", "icon-grid", "thumbnail-grid", "map",
    "animated-map", "dot-map", "satellite-image", "globe", "timeline", "step-diagram", "scale-ladder", "exploded-diagram",
    "3d-model", "annotated-still", "annotated-document", "quote-card", "fact-box", "calculator", "simulator",
    "builder-game", "embedded-tracker", "video-clip", "audio-clip", "title-graphic", "teaser-cards",
]
# The settings panel lists every kind of visual, grouped for the writer.
TYPE_GROUPS = [
    ("Photos, video and audio", ["photo", "photo-grid", "photo-pair", "archive-photo", "portrait", "cut-out", "video-clip", "audio-clip", "satellite-image", "annotated-still"]),
    ("Charts", ["line-chart", "bar-chart", "strip-plot", "scatter-plot", "treemap", "radial-chart", "icon-grid", "scale-ladder", "framework-chart"]),
    ("Maps", ["map", "animated-map", "dot-map", "globe"]),
    ("Diagrams and illustration", ["illustration", "analogy-illustration", "step-diagram", "exploded-diagram", "3d-model", "timeline", "annotated-document"]),
    ("Text cards", ["quote-card", "fact-box", "title-graphic", "teaser-cards", "thumbnail-grid"]),
    ("Interactive", ["calculator", "simulator", "builder-game", "embedded-tracker"]),
]
MAX_HINTS = 5
# How much a model hint adds to a visual's impact in the 5-visual selection.
# Large enough that a hinted visual is usually kept, small enough that a
# central C visual (impact 100) and strong rule picks still compete.
MODEL_BONUS = 2.0

SYSTEM = """You help a newsroom writer plan the visuals for a long-form article. You read the article and say what kind of story it is and which few visuals would add the most.

Story types:
- human-impact-investigation: reporting on harm or wrongdoing told through the people affected.
- economic-technical-explainer: how an economic, technical or policy system works and what it costs.
- concept-science-explainer: teaches a scientific or abstract idea.
- participatory-model: the reader plugs in their own situation (calculator, quiz, simulator).
- chronology-reference: a timeline, tracker or reference of events.
- character-place-feature: a portrait of a person, community or place.
- visual-forensic-investigation: proves what happened from images, video, maps or documents.

Visual roles: scene (put the reader somewhere), humanise (a person or voice), explain (how something works), prove (show the evidence or numbers), participate (the reader does something).

Pick at most five visuals, the ones that do the most work for the reader, ranked by impact. Return fewer, or none, if the text does not need them. Each visual sits at the paragraph it supports (use the paragraph numbers given). Prefer a chart where the text gives several comparable numbers, a map where it moves between places, a diagram where it explains a process, and a photo or portrait where a named person or place carries the story. In "why", say in one short sentence what the visual shows that the text alone does not."""


def schema():
    return {
        "type": "object",
        "properties": {
            "story_type": {"type": "string", "enum": ARCHETYPES},
            "visuals": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "paragraph": {"type": "integer"},
                        "role": {"type": "string", "enum": ROLES},
                        "type": {"type": "string", "enum": VISUAL_TYPES},
                        "why": {"type": "string"},
                    },
                    "required": ["paragraph", "role", "type", "why"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["story_type", "visuals"],
        "additionalProperties": False,
    }


def prompt_spec():
    """Everything the app needs to make the call, in one place."""
    return {
        "model": "claude-opus-5-5",
        "effort": "medium",
        "max_tokens": 16000,
        "system": SYSTEM,
        "schema": schema(),
        "max_hints": MAX_HINTS,
    }


def user_message(title, paragraphs):
    """paragraphs: [(n, text)] as numbered by the engine's ingest step."""
    lines = [f"Title: {title or '(none)'}", "", "Article, numbered by paragraph:"]
    lines += [f"[{n}] {t}" for n, t in paragraphs]
    return "\n".join(lines)


def clean(hints):
    """Keep only well-formed hints; anything unknown is dropped, not guessed."""
    if not isinstance(hints, dict):
        return None
    st = hints.get("story_type")
    out = {"story_type": st if st in ARCHETYPES else None, "visuals": []}
    for h in hints.get("visuals") or []:
        if not isinstance(h, dict):
            continue
        try:
            n = int(h.get("paragraph"))
        except (TypeError, ValueError):
            continue
        if h.get("role") not in ROLES:
            continue
        t = h.get("type") if h.get("type") in VISUAL_TYPES else None
        out["visuals"].append({"paragraph": n, "role": h["role"], "type": t, "why": str(h.get("why") or "")[:300]})
        if len(out["visuals"]) >= MAX_HINTS:
            break
    if not out["story_type"] and not out["visuals"]:
        return None
    return out


def apply_story_type(arch, hints):
    """The model's story type replaces the rules' choice; the rules' pick is kept for comparison."""
    st = hints and hints.get("story_type")
    if not st or st == arch["main"]:
        if st:
            arch["source"] = "model + rules"
        return arch
    arch = dict(arch, rules_main=arch["main"], main=st, source="model")
    if arch.get("secondary") == st:
        arch["secondary"] = arch["rules_main"]
    return arch


def hint_candidates(beats, visuals, lib, title, hints):
    """Mark rule candidates the model agrees with, and add the ones it asks for
    that the rules missed. Returns the new candidates; marks existing ones in place."""
    if not hints or not hints.get("visuals"):
        return []
    by_para = {}
    for b in beats:
        for i in b.paras:
            by_para[i] = b
    out = []
    vid = max([int(v["id"][1:]) for v in visuals if v["id"][1:].isdigit()] + [0])
    for rank, h in enumerate(hints["visuals"], 1):
        b = by_para.get(h["paragraph"])
        if b is None:  # a heading or a skipped line: the beat that follows it
            b = next((x for x in beats if min(x.paras) > h["paragraph"]), None)
        if b is None:
            continue
        here = [v for v in visuals + out if b.n in v["beats"]]
        same = next((v for v in here if v["role"] == h["role"]), None)
        if same is None and h["type"]:
            same = next((v for v in here if v["type"] == h["type"]), None)
        if same is not None:
            if not same.get("model"):
                same["model"], same["model_why"], same["model_rank"] = True, h["why"], rank
                _prefer(same, h["type"], lib, b, title)
            continue
        v = choose_visual(b, lib, force_role=h["role"])
        vid += 1
        v = dict(v, id=f"v{vid}", beats=[b.n], cue="model", model=True, model_why=h["why"], model_rank=rank)
        _prefer(v, h["type"], lib, b, title)
        v["shows"] = what_it_shows(v, b, title)
        v["options"] = [dict(o, shows=what_it_shows(dict(v, **o), b, title)) for o in v["options"]]
        out.append(v)
    return out


def _prefer(v, vtype, lib, b, title):
    """Make the model's kind of visual the recommended option; the rules' pick stays as an option."""
    if not vtype or vtype == v["type"]:
        return
    if v.get("central") or len(v.get("beats", [])) > 1:
        # A visual over several beats (C's central one) keeps its kind; the hint is an option.
        opts = [o for o in v.get("options") or [] if o["type"] != vtype]
        v["options"] = (opts or [{"type": v["type"], "form": v["form"]}])[:1] + [{"type": vtype, "form": lib.form_for(vtype)}] + opts[1:2]
        return
    old = {"type": v["type"], "form": v["form"]}
    v["type"], v["form"] = vtype, lib.form_for(vtype)
    rest = [o for o in v.get("options") or [] if o["type"] not in (vtype, old["type"])]
    v["options"] = [{"type": vtype, "form": v["form"]}, old] + rest[:1]
    if "shows" in v:
        v["shows"] = what_it_shows(v, b, title)


# ---------------------------------------------------------------- wording
# A second, optional call after the engine has run: Claude rewrites the
# drafted wording (C's summary line and signposts, B's bridge sentences) from
# the writer's own text. Rule drafts stay when there is no key.

WORDING_SYSTEM = """You edit drafts for a newsroom writer. A rules engine has storyboarded the writer's article and drafted some short connecting text. Rewrite each draft so it reads naturally in the writer's own voice.

Rules:
- Use only facts, names and numbers that appear in the writer's paragraphs you are given. Never add a fact.
- The summary line sits under one visual placed straight after the opening that shows the whole story at once. One or two sentences, under 40 words, that tell the reader what the whole piece shows; name any person or place on first mention.
- Signposts open a section that the summary visual marks with a number. One sentence, under 20 words, that points the reader back to that numbered marker on the visual and carries them into the section's first paragraph, which follows it. Keep the marker number.
- Bridge sentences sit before a section that was moved. One sentence, under 20 words, that carries the reader from the paragraph before into the moved section. Return an empty string if the text reads on fine without one.
- Plain words, no headline style, no exclamation marks."""


def wording_schema():
    return {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "signposts": {"type": "array", "items": {"type": "object", "properties": {"marker": {"type": "integer"}, "text": {"type": "string"}}, "required": ["marker", "text"], "additionalProperties": False}},
            "bridges": {"type": "array", "items": {"type": "object", "properties": {"before_paragraph": {"type": "integer"}, "text": {"type": "string"}}, "required": ["before_paragraph", "text"], "additionalProperties": False}},
        },
        "required": ["summary", "signposts", "bridges"],
        "additionalProperties": False,
    }


def wording_spec(result):
    """The request for the wording call, or None when nothing is drafted."""
    paras = {p["n"]: p["text"] for p in result["article"]["paragraphs"]}
    C, B = result["variations"]["C"], result["variations"]["B"]
    P = C.get("plan") or {} if C.get("offered") is not False else {}
    sections = P.get("sections", [])
    bridges = [b for b in (B.get("diff") or {}).get("bridges", [])]
    if not sections and not bridges:
        return None
    beats = {b["n"]: b for b in result["beats"]}
    lines = [f"Title: {result['article']['title'] or '(none)'}", ""]
    if sections:
        S = P["summary"]
        lines.append("SUMMARY LINE")
        lines.append(f"Visual: {S['type'].replace('-', ' ')}. {S['shows']}. Draft: {S['caption']}")
        lines += [f"  opening [{n}] {paras[n]}" for n in P["opening"]]
        lines.append("")
        lines.append("SIGNPOSTS")
        for x in sections:
            lines.append(f"Marker {x['marker']} ({x['title']}). Draft: {x['signpost']}")
            lines += [f"  section [{n}] {paras[n]}" for n in beats[x["beat"]]["paragraphs"]]
        lines.append("")
    if bridges:
        lines.append("BRIDGE SENTENCES")
        for b in bridges:
            a, z = b["between_paragraphs"]
            lines.append(f"Before paragraph {b['before_paragraph']}. Draft: {b['draft'] or '(none)'}")
            lines.append(f"  paragraph before [{a}] {paras.get(a, '')}")
            lines.append(f"  moved section starts [{z}] {paras.get(z, '')}")
    spec = prompt_spec()
    spec.update(system=WORDING_SYSTEM, schema=wording_schema(), user="\n".join(lines))
    return spec


def apply_wording(result, wording):
    """Put Claude's wording in place of the rule drafts. Drafts it did not
    return stay; each changed item is marked so the writer knows its source."""
    if not isinstance(wording, dict):
        return 0
    n = 0
    C = result["variations"]["C"]
    P = C.get("plan") or {}
    summ = str(wording.get("summary") or "").strip()
    if summ and P.get("summary"):
        S = P["summary"]
        S["rule_caption"], S["caption"], S["caption_status"] = S["caption"], summ[:400], "claude"
        n += 1
    sps = {int(x["marker"]): str(x["text"]).strip() for x in wording.get("signposts") or [] if isinstance(x, dict) and str(x.get("text", "")).strip()}
    for x in P.get("sections", []):
        if x["marker"] in sps:
            x["rule_signpost"], x["signpost"], x["signpost_status"] = x["signpost"], sps[x["marker"]][:300], "claude"
            n += 1
    for x in (C.get("diff") or {}).get("signposts", []):
        if x["marker"] in sps:
            x["draft"], x["status"] = sps[x["marker"]][:300], "claude"
    brs = {int(b["before_paragraph"]): str(b["text"]).strip() for b in wording.get("bridges") or [] if isinstance(b, dict)}
    for b in (result["variations"]["B"].get("diff") or {}).get("bridges", []):
        if b["before_paragraph"] in brs:
            b["rule_draft"], b["draft"], b["status"] = b["draft"], brs[b["before_paragraph"]][:300], "claude"
            n += 1
    return n
