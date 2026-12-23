"""Ask Claude for the first draft of a visual description.

Claude writes the description; the code in check.py decides whether it holds
together. Problems go back to Claude in the same conversation, up to ROUNDS
times. Nothing is drawn from a draft that still has problems.
"""
import json
from pathlib import Path

from .check import check
from .model import ROOT, article_lines, load, text_view

MODEL = "claude-opus-5-6"  # Needs 30-day data retention; use claude-opus-5-5 without it.
EFFORT = "high"
ROUNDS = 3
EXAMPLES = ["ferry", "suez-ships", "two-routes", "gatun-locks"]

RULES = """You help a newsroom writer develop one visual and the passage around it. The result is a detailed mock-up for a graphics desk, not a finished graphic.

You write one JSON object, a visual description. Code draws the mock-up, the text views and the handoff pack from it, and checks it. Follow the schema exactly.

The text
- Every fact, name and number comes from the article. Never add one. Work out a number only if the article states it.
- Join the parts of a sentence without the added words and you must get the article's own words, character for character. Keep the article's order.
- Keep the writer's voice. Change a sentence only when the visual gives a reason to, and give that reason in "changes". Never reword a quote.
- "changes" says why each sentence changed. Give the places of those sentences in "sentences".
- One sentence for each step, making one point, matched by one change on screen. A step may hold two short sentences when they make one point.
- A number or name you cut must still be on the drawing or in another sentence. List every fact in the passage with every home it has.

The visual
- Pick the kind that lets the reader see the point. Use a scroll when the change between states is the point, and a still when one look is enough.
- Parts stay where they are. Between steps they only fade in, fade out or change in place. Say in "states" what each part looks like at every step, and null when it is off screen.
- Keep one thing in colour: the thing the sentence is about.
- If the article does not give a position, a date or a scale, do not guess silently. Mark a place as approximate, and put a question to the writer in "questions".
- On a map, draw sea routes over water. Coordinates are longitude, latitude.

References
- For each step choose a study whose published graphic solves the same problem, and say in "lends" what to borrow. Give "clip" a short new name and "moment" one of the study's clip moments. Leave "moment" out for a study with no clip moments.

Reply with the JSON object only."""


def _studies():
    """What each study offers, without the detail Claude does not need to choose."""
    out = []
    for path in sorted((ROOT / "library/studies").glob("*.json")):
        s = load(path)
        out.append({"study": path.stem, **{k: s[k] for k in ("family", "point", "clip_moments", "lesson", "weakness")}})
    return out


def system():
    """The fixed part of the request. It is the same every time, so it can be cached."""
    show = lambda data: json.dumps(data, ensure_ascii=False)  # noqa: E731
    parts = [RULES, "<schema>\n" + show(load(ROOT / "schema/visual-description.schema.json")) + "\n</schema>",
             "<prose_moves>\n" + show(load(ROOT / "library/prose-moves.json")) + "\n</prose_moves>",
             "<studies>\n" + show(_studies()) + "\n</studies>"]
    for name in EXAMPLES:
        desc = load(ROOT / f"docs/single-visual/{name}/description.json")
        parts.append(f"<example>\n<article>\n{chr(10).join(article_lines(desc))}\n</article>\n<description>\n{show(desc)}\n</description>\n</example>")
    return "\n\n".join(parts)


DEPTHS = {
    "light": "Light: the writer's sentences stay exactly as they are. Make a still with a title, labels and a caption, and add at most one lead-in sentence.",
    "stepped": "Stepped: split the passage into steps that build the visual, about 28 words a step.",
    "visual-led": "Visual-led: let the visual carry the facts. The prose keeps what a picture cannot say: cause, voice and doubt.",
}


def _article(article):
    """The article as Claude sees it, a numbered paragraph to a line."""
    return "<article>\n" + "\n".join(f"[{n}] {line}" for n, line in enumerate(article_lines({"article": article}))) + "\n</article>"


def request(article, passage, want=None):
    """What Claude is asked for one passage.

    passage is a list of paragraph numbers. want may hold kind, scroll, depth,
    and treatment (words that say which idea to develop).
    """
    want = want or {}
    ask = [_article(article), "", f"Develop one visual for paragraph {', '.join(map(str, passage))}. The numbers in brackets are not part of the text.",
           f'Use exactly this for "article": {json.dumps(article, ensure_ascii=False)}']
    if want.get("treatment"):
        ask.append(f"The writer chose this idea: {want['treatment']}")
    if want.get("kind"):
        ask.append(f"The kind must be {want['kind']}.")
    if want.get("scroll") is not None:
        ask.append("It must be a scroll." if want["scroll"] else "It must be a still.")
    if want.get("depth"):
        ask.append(f"{DEPTHS[want['depth']]} Set \"depth\" to {want['depth']}.")
    return "\n".join(ask)


def _spec(rules, effort, messages, **extra):
    """One request to the Messages API, for the SDK here or the one in the browser."""
    return {
        "model": MODEL, "max_tokens": 64000, "thinking": {"type": "adaptive"}, "output_config": {"effort": effort, **extra},
        "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default",
        "system": [{"type": "text", "text": rules, "cache_control": {"type": "ephemeral"}}], "messages": messages,
    }


def spec(article, passage, want=None):
    return _spec(system(), EFFORT, [{"role": "user", "content": request(article, passage, want)}])


def revision(desc, wish):
    """Ask for a change to a description the writer has already worked on."""
    kept = [f"“{text_view(s['parts'], 'proposed').strip()}”" for s in desc["sentences"] if s.get("decision") == "accepted"]
    ask = ["This is the current description of one visual, for the article it names.", _article(desc["article"]),
           "<description>\n" + json.dumps(desc, ensure_ascii=False) + "\n</description>", "", f"The writer asks: {wish}",
           "Change what that needs and leave the rest as it is. Send the whole corrected JSON object."]
    if kept:
        ask.insert(-1, "The writer has accepted these sentences, so keep their words: " + " ".join(kept))
    return _spec(system(), EFFORT, [{"role": "user", "content": "\n".join(ask)}])


IDEAS = """You help a newsroom writer choose one visual for a passage of their article. Offer up to three treatments that differ in what they make the reader see, best first. Offer fewer, or none, if the passage does not need a visual, and say why in "note".

- Each makes one point, stated as a finding.
- Use only what the article says. Do not suggest a visual that needs data the article lacks.
- kind: dot-count (one mark for each person or thing, up to a few hundred), bar-chart (2 to 8 comparable amounts), map (places and routes) or diagram (how parts work together, or a process).
- scroll: true when the change between states is the point, false when one look is enough.
- study: the published graphic from the list that solves the most similar problem. lends: what to borrow from it, in a few words. Prefer a study with clip moments for a scroll and one without for a still."""

IDEAS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["treatments", "note"],
    "properties": {
        "note": {"type": "string"},
        "treatments": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["title", "point", "kind", "scroll", "study", "lends"],
            "properties": {"title": {"type": "string"}, "point": {"type": "string"}, "kind": {"type": "string", "enum": ["dot-count", "bar-chart", "map", "diagram"]},
                           "scroll": {"type": "boolean"}, "study": {"type": "string"}, "lends": {"type": "string"}}}},
    },
}


def ideas(article, passage):
    """Ask for up to three treatments to choose from."""
    rules = IDEAS + "\n\n<studies>\n" + json.dumps(_studies(), ensure_ascii=False) + "\n</studies>"
    ask = f"{_article(article)}\n\nThe passage is paragraph {', '.join(map(str, passage))}."
    return _spec(rules, "medium", [{"role": "user", "content": ask}], format={"type": "json_schema", "schema": IDEAS_SCHEMA})


def judge(text, article, want=None):
    """(description, problems) for a reply. A description with problems must not be drawn."""
    try:
        desc = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError as error:
        return None, [f"the reply is not one JSON object: {error}"]
    desc["article"] = article
    problems = check(desc)
    for key, value in (want or {}).items():
        if key in ("kind", "scroll", "depth") and value is not None and desc.get(key) != value:
            problems.append(f"{key} must be {json.dumps(value)}")
    return desc, problems


def again(problems):
    """What to send back when the checks find problems."""
    return "The checks found these problems. Send the whole corrected JSON object.\n" + "\n".join(f"- {p}" for p in problems)


def draft(client, article, passage, want=None):
    """(description, problems left, rounds used)."""
    ask = spec(article, passage, want)
    for n in range(1, ROUNDS + 1):
        with client.beta.messages.stream(**ask) as stream:
            reply = stream.get_final_message()
        if reply.stop_reason != "end_turn":
            raise RuntimeError(f"Claude gave no usable draft: {reply.stop_reason}")
        desc, problems = judge("".join(b.text for b in reply.content if b.type == "text"), article, want)
        if not problems:
            break
        # Thinking blocks only stay valid in an unchanged conversation, so the reply goes back whole.
        ask["messages"] += [{"role": "assistant", "content": reply.content}, {"role": "user", "content": again(problems)}]
    return desc, problems, n


def main(args):
    """python3 -m single_visual FOLDER --draft ARTICLE --passage WORDS"""
    try:
        import anthropic
    except ImportError:
        print("Drafting needs the Anthropic SDK: pip install anthropic")
        return 1
    path = Path(args.draft).resolve()
    if not path.is_relative_to(ROOT):
        print(f"PROBLEM the article must be a text file inside {ROOT}")
        return 1
    file = str(path.relative_to(ROOT))
    lines = article_lines({"article": {"file": file}})
    passage = [n for n, line in enumerate(lines) if line.startswith(args.passage)]
    if not passage:
        print(f"PROBLEM no paragraph starts with: {args.passage}")
        return 1
    want = {"kind": args.kind, "scroll": args.scroll, "depth": args.depth}
    try:
        desc, problems, rounds = draft(anthropic.Anthropic(), {"file": file, "headline": lines[0]}, passage, want)
    except (RuntimeError, anthropic.AnthropicError) as error:
        print(f"PROBLEM {error}")
        return 1
    for problem in problems:
        print(f"PROBLEM {problem}")
    if desc is not None:
        args.folder.mkdir(parents=True, exist_ok=True)
        name = "description.json" if not problems else "draft-with-problems.json"
        (args.folder / name).write_text(json.dumps(desc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {name} after {rounds} round{'s' if rounds > 1 else ''}")
    return 1 if problems else 0
