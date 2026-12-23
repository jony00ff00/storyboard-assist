"""Ask Claude for the first draft of a visual description.

Claude writes the description; the code in check.py decides whether it holds
together. Problems go back to Claude in the same conversation, up to ROUNDS
times. Nothing is drawn from a draft that still has problems.
"""
import json
from pathlib import Path

from .check import check
from .model import ROOT, article_lines, load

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


def request(article, passage, kind=None, scroll=None):
    """What Claude is asked for one passage. passage is the start of the paragraph to work on."""
    lines = article_lines({"article": article})
    if not any(line.startswith(passage) for line in lines):
        raise ValueError(f"no paragraph starts with: {passage}")
    ask = [f"<article file={json.dumps(article['file'])}>", *lines, "</article>", "",
           f"Develop one visual for the passage that starts “{passage}”.",
           f'Use exactly this for "article": {json.dumps(article, ensure_ascii=False)}']
    if kind:
        ask.append(f"The kind must be {kind}.")
    if scroll is not None:
        ask.append("It must be a scroll." if scroll else "It must be a still.")
    return "\n".join(ask)


def _ask(client, messages):
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=[{"type": "text", "text": system(), "cache_control": {"type": "ephemeral"}}],
        messages=messages,
    ) as stream:
        reply = stream.get_final_message()
    if reply.stop_reason != "end_turn":
        raise RuntimeError(f"Claude gave no usable draft: {reply.stop_reason}")
    return reply


def _read(reply):
    """(description, problems) from a reply."""
    text = "".join(block.text for block in reply.content if block.type == "text")
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1]), []
    except ValueError as error:
        return None, [f"the reply is not one JSON object: {error}"]


def draft(client, article, passage, kind=None, scroll=None):
    """(description, problems left, rounds used). A draft with problems left must not be drawn."""
    messages = [{"role": "user", "content": request(article, passage, kind, scroll)}]
    for n in range(1, ROUNDS + 1):
        reply = _ask(client, messages)
        desc, problems = _read(reply)
        if desc is not None:
            desc["article"] = article
            problems = check(desc)
            if kind and desc.get("kind") != kind:
                problems.append(f"the kind must be {kind}")
            if scroll is not None and desc.get("scroll") != scroll:
                problems.append(f"scroll must be {json.dumps(scroll)}")
        if not problems:
            break
        # Thinking blocks only stay valid in an unchanged conversation, so the reply goes back whole.
        messages += [{"role": "assistant", "content": reply.content},
                     {"role": "user", "content": "The checks found these problems. Send the whole corrected JSON object.\n" + "\n".join(f"- {p}" for p in problems)}]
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
    headline = article_lines({"article": {"file": file}})[0]
    try:
        desc, problems, rounds = draft(anthropic.Anthropic(), {"file": file, "headline": headline}, args.passage, args.kind, args.scroll)
    except (ValueError, RuntimeError, anthropic.AnthropicError) as error:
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
