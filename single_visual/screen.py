"""What the app screen asks of Python: call(name, data) takes and returns plain JSON.

The screen (single_visual/app/) runs this in the browser, so nothing here
opens a network connection. A piece of work is {"text": the pasted article,
"desc": its visual description}; an example from docs/ has no text of its own.
"""
import base64
import io
import json
import zipfile

from . import choices, draft, draw, pack
from .check import check
from .model import ROOT, article_lines, is_heading, load, reference, shows, step_notes, text_view

MEDIA = "../media/reference-media"  # From the app's page on the site.
PASTED = "articles/pasted.txt"
EXAMPLES = ROOT / "docs/single-visual"


def _article(text):
    """Keep pasted text where article_lines finds it, and name it as a description does."""
    path = ROOT / PASTED
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return {"file": PASTED, "headline": article_lines({"article": {"file": PASTED}})[0]}


def _desc(data):
    desc = data["desc"]
    if data.get("text"):
        desc["article"] = {**desc["article"], **_article(data["text"])}
    return desc


def examples(data):
    out = []
    for name in draft.EXAMPLES:
        desc = load(EXAMPLES / name / "description.json")
        out.append({"id": name, "title": desc["title"], "kind": desc["kind"], "scroll": desc["scroll"], "desc": desc})
    return out


def lines(data):
    """The article's paragraphs, to pick a passage from."""
    _article(data["text"])
    return [{"n": n, "text": line, "heading": n == 0 or is_heading(line)} for n, line in enumerate(article_lines({"article": {"file": PASTED}}))]


def _clips(desc):
    """Where the published clips are on the site: a moment of the library's own files."""
    out = {}
    for ref in desc["references"]:
        study = load(ROOT / f"library/studies/{ref['study']}.json")
        media = f"{MEDIA}/{study['record']}/{study['visual']}"
        moment = next((m for m in study["clip_moments"] if m["step"] == ref.get("moment")), None) or next(iter(study["clip_moments"]), None)
        out[ref.get("clip", ref["study"])] = {"src": f"{media}.mp4", "image": "", "start": moment["start"], "end": moment["end"]} if moment else {"src": None, "image": f"{media}.jpg"}
    return out


def _with_clips(desc):
    for ref in desc["references"]:
        ref.setdefault("clip", ref["study"])
    return desc


def ideas(data):
    return draft.ideas(_article(data["text"]), data["passage"])


def read_ideas(data):
    """Claude's treatments with the published work each borrows from. One with an unknown study keeps no reference."""
    answer, out = json.loads(data["reply"]), []
    for t in answer["treatments"][:3]:
        ref = None
        if (ROOT / f"library/studies/{t['study']}.json").exists():
            ref = reference({"study": t["study"], "lends": t["lends"]})
            ref |= _clips({"references": [ref]})[t["study"]]
        out.append({**t, "ref": ref})
    return {"treatments": out, "note": answer["note"]}


def ask(data):
    """A request for a first draft of a passage."""
    return draft.spec(_article(data["text"]), data["passage"], data["want"])


def revise(data):
    """A request to change a draft. Rejected changes are undone first, so Claude sees the text the writer wants."""
    desc, _ = choices.settled(_desc(data))
    return draft.revision(desc, data["wish"])


def judge(data):
    """Claude's reply, checked: the description, or the message to send back."""
    article = _article(data["text"]) if data.get("text") else data["article"]
    desc, problems = draft.judge(data["reply"], article, data.get("want"))
    return {"desc": desc, "problems": problems, "again": draft.again(problems)}


def decide(data):
    return choices.decide(_desc(data), data["sentence"], data["decision"])


def reword(data):
    """The writer's own words for a sentence. view then says what they no longer agree with."""
    return choices.reword(_desc(data), data["sentence"], data["words"])


def view(data):
    """Everything the screen shows for one description."""
    full = _with_clips(_desc(data))
    desc, notes = choices.settled(full)
    labels = {m["id"]: m["label"] for m in load(ROOT / "library/prose-moves.json")["edits"]}
    clips = _clips(desc)
    refs = [{**reference(r), **clips[r["clip"]]} for r in desc["references"]]
    tables = {k: pack._table(*v) for k, v in pack._tables(desc).items()}
    sentences = []
    for i, s in enumerate(full["sentences"]):
        sentences.append({
            "step": s["step"], "changed": choices.changed(s), "decision": s.get("decision"), "group": choices.group(full, i), "parts": choices.linked_parts(desc, i),
            "edits": [labels[e] for e in s["edits"]], "why": [c["why"] for c in full["changes"] if i in c.get("sentences", [])],
            "changes": pack.marked(s["parts"]), "original": text_view(s["parts"], "original").strip(), "proposed": text_view(s["parts"], "proposed").strip()})
    steps = []
    for s in desc["steps"]:
        notes_here = step_notes(desc, s["n"]) if desc["scroll"] else [("Shows", shows(desc))]
        steps.append({"n": s["n"], "label": s["label"], "describe": s["describe"], "notes": notes_here, "thumb": draw.drawing(desc, s["n"], "wide")})
    first = max(1, min((s["step"] for s in desc["sentences"] if s["step"]), default=1))
    return {
        "title": desc["title"], "headline": desc["article"]["headline"], "note": desc["article"].get("note", ""), "point": desc["point"], "scroll": desc["scroll"], "depth": desc.get("depth"),
        "steps": steps, "sentences": sentences, "refs": refs, "phone": desc["phone"], "questions": desc["questions"],
        "wide": draw.drawing(desc, first, "wide"), "small": draw.drawing(desc, first, "phone"), "notes": notes, "problems": check(desc),
        "tables": tables, "full": pack._full_text(desc), "key": pack.KEY, "page": pack.page(desc, clips)}


def bundle(data):
    """The handoff pack as a zip. The page plays moments of whole clips, which data["media"] holds as base64 by file name."""
    desc, _ = choices.settled(_with_clips(_desc(data)))
    where, clips = _clips(desc), {}
    for name, at in where.items():
        have = {ext: f"refs/{name}.{ext}" for ext in ("mp4", "jpg") if f"{name}.{ext}" in data["media"]}
        clips[name] = {**at, "src": have.get("mp4"), "image": have.get("jpg", "")}
    files = {"index.html": pack.page(desc, clips), "print.html": pack.print_page(desc), "passage.md": pack.passage(desc), "data.csv": pack.data(desc)}
    for s in desc["steps"]:
        files |= {f"step-{s['n']}.svg": draw.still(desc, s["n"], "wide"), f"step-{s['n']}-phone.svg": draw.still(desc, s["n"], "phone")}
    files["README.md"] = pack.readme(desc, list(files))
    files["description.json"] = json.dumps(desc, ensure_ascii=False, indent=2) + "\n"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
        for name, raw in data["media"].items():
            z.writestr(f"refs/{name}", base64.b64decode(raw))
    return base64.b64encode(out.getvalue()).decode()


def printed(data):
    return pack.print_page(choices.settled(_with_clips(_desc(data)))[0])


CALLS = {f.__name__: f for f in (examples, lines, ideas, read_ideas, ask, revise, judge, decide, reword, view, bundle, printed)}


def call(name, data):
    return json.dumps(CALLS[name](json.loads(data)), ensure_ascii=False)
