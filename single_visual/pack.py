"""Make the handoff pack from a visual description."""
import base64
import csv
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from html import escape
from pathlib import Path
from string import Template

from . import draw
from .model import ROOT, change_kind, folded_lines, full_text, homes, is_heading, load, reference, sentence, shows, step_notes, text_view

HERE = Path(__file__).parent


class Page(Template):
    """The page template marks its slots with %%, because $ is taken by the script in it."""
    delimiter = "%%"


def marked(parts, add="<ins>{}</ins>", cut="<del>{}</del>", clean=escape):
    """A sentence with its changes marked."""
    style = {"keep": "{}", "add": add, "cut": cut}
    return "".join(style[what].format(clean(words)) for what, words in text_view(parts, "changes"))


def _markdown(parts):
    """The same in Markdown, where marks must hug the words."""
    out = ""
    for what, words in text_view(parts, "changes"):
        before, after = {"keep": ("", ""), "add": ("<ins>", "</ins>"), "cut": ("~~", "~~")}[what]
        inner = words.strip()
        lead, tail = words[:len(words) - len(words.lstrip())], words[len(words.rstrip()):]
        out += f"{lead}{before}{inner}{after}{tail}"
    return out


def _table(head, rows):
    cells = lambda tag, row: "".join(f"<{tag}>{escape(c)}</{tag}>" for c in row)  # noqa: E731
    return (f"<thead><tr>{cells('th scope=col', head).replace('</th scope=col>', '</th>')}</tr></thead>"
            f"<tbody>{''.join(f'<tr>{cells('td', row)}</tr>' for row in rows)}</tbody>")


def _md_table(head, rows):
    line = lambda row: "| " + " | ".join(row) + " |"  # noqa: E731
    return "\n".join([line(head), line(["---"] * len(head)), *map(line, rows)])


def _spot(desc, step):
    """What to call the place where a sentence sits with the visual."""
    return f"Visual, step {step}" if desc["scroll"] else "Visual, caption"


def _notes(desc, step):
    return "".join(f"<dt>{kind}</dt><dd>{escape(words)}</dd>" for kind, words in step_notes(desc, step))


def _tables(desc):
    return {
        "why": (["Change", "Why"], [[c["what"], c["why"]] for c in desc["changes"]]),
        "facts": (["Fact in the original", "Where it is now"], [[f["says"], homes(desc, f)] for f in desc["facts"]]),
        "desk": (["Part", "Must stay", "Open to the desk"],
                 [[f"{d['letter']}. {d['target']}", d["must_stay"], d["open"]] for d in desc["desk_notes"]]),
    }


NO_WORDS = "<em>The visual sits here.</em>"


def _full_text(desc):
    """The whole article, original beside proposed. Sentences that sit with the visual each get a line and its step."""
    rows = '<div class="row head"><b>My original</b><b>Proposed</b></div>'
    for block in full_text(desc):
        if block["heading"]:
            rows += f'<div class="row same"><h3>{escape(block["original"])}</h3><h3>{escape(block["original"])}</h3></div>'
            continue
        lines = "".join(f'<p class="with-step"><small>{_spot(desc, step)}</small>{marked(parts) or NO_WORDS}</p>' if step else f"<p>{marked(parts)}</p>"
                        for step, parts in block["lines"] if step or marked(parts))
        touched = any(step or parts != [block["original"]] for step, parts in block["lines"])
        rows += f'<div class="row{"" if touched else " same"}"><p>{escape(block["original"])}</p><div>{lines}</div></div>'
    return rows


def _sheet(desc):
    numbers = range(1, len(desc["steps"]) + 1)
    head = "".join(f'<th scope="col">Step {n}<div class="static">{draw.drawing(desc, n, "wide")}</div></th>' for n in numbers)
    rows = ""
    for part in desc["parts"]:
        cells = ""
        for n in numbers:
            kind, now = change_kind(part["states"], n), part["states"][n - 1]
            shown = "" if now in (None, "Shown", "Same") or part["draw"] in ("base", "callout") else escape(now)
            cells += (f'<td class="{"stay" if kind == "Stays" else ""}"><b>{kind}</b>{shown}</td>' if kind
                      else '<td class="stay">Not shown</td>')
        rows += f'<tr><th scope="row">{escape(part["name"])}</th>{cells}</tr>'
    return f'<thead><tr><th scope="col">Part</th>{head}</tr></thead><tbody>{rows}</tbody>'


def _glance(desc):
    note = escape(desc["article"].get("note", ""))
    if not desc["scroll"]:
        return ""
    return f"""  <section class="sheet">
    <h2>Every step at a glance</h2>
    <p>Nothing moves or changes size. Every change is a 0.6-second fade in the same place. {note}</p>
    <div class="scroll" tabindex="0" role="region" aria-label="Step sheet"><table>{_sheet(desc)}</table></div>
  </section>
"""


def _art(desc, step):
    return draw.drawing(desc, step, "wide", 'class="wide"') + draw.drawing(desc, step, "phone", 'class="phone"')


def _still(desc, clips):
    """One graphic with its caption between two paragraphs, and its reference at the side."""
    r = next(iter(desc["references"]), None)
    aside = ""
    if r:
        r, at = reference(r), clips[r["clip"]]
        media = f'<img src="{escape(at["image"])}" alt="The published graphic">' if at["image"] else f'<video src="{escape(at["src"])}" muted loop autoplay playsinline></video>'
        aside = f"""<button class="text-button open-ref" data-ref="1">Reference</button>
    <aside class="ref"><h3>Reference</h3><button class="clip" data-ref="1" aria-label="Enlarge the image from {escape(r["publisher"])}">{media}</button>
      <p><b>Borrows:</b> {escape(r["lends"])} <a href="{escape(r["url"])}" target="_blank" rel="noopener">{escape(r["publisher"])}, “{escape(r["title"])}”</a></p></aside>"""
    return f"""  <section class="still">
    <figure><h3>{escape(desc["title"])}</h3><div class="art">{_art(desc, 1)}</div>
      <figcaption>{f"<p>{escape(desc['caption'])}</p>" if desc.get("caption") else _views(desc, 1)}</figcaption>
      <div class="notes"><dl><dt>Shows</dt><dd>{escape(shows(desc))}</dd></dl></div></figure>
    {aside}
  </section>"""


def _stage(desc, step):
    return f"""    <div class="stage" data-from="{step}">
      <h3>{escape(desc["title"])}</h3><div class="art">{_art(desc, step)}</div><div class="notes"><dl>{_notes(desc, step)}</dl></div>
      <button class="text-button open-ref"></button>
      <aside class="ref"><div class="top"><h3></h3><button class="text-button fold-ref"></button></div>
        <button class="clip"><video muted loop playsinline preload="none"></video></button><p></p></aside>
    </div>"""


def _views(desc, n):
    """The sentence at a step in all three views; the page shows one."""
    parts = sentence(desc, n)["parts"]
    views = {"changes": marked(parts), "proposed": escape(text_view(parts, "proposed")), "original": escape(text_view(parts, "original"))}
    empty = {"original": "No sentence here in the original.", "proposed": "This sentence is cut."}
    return "".join(f'<p data-text="{view}">{words or f"<span class=none>{empty[view]}</span>"}</p>' for view, words in views.items())


def _step(desc, n):
    # On a phone the notes scroll with their sentence, so the drawing leaves room for the text.
    beside = f'<div class="notes"><dl>{_notes(desc, n)}</dl></div>'
    beside += "".join(f'<button class="text-button open-ref" data-ref="{n}">Reference for step {n}</button>' for r in desc["references"] if r["step"] == n)
    return f'      <div class="step" id="step-{n}" data-step="{n}"><small>Step {n}. {escape(desc["steps"][n - 1]["label"])}</small>{_views(desc, n)}{beside}</div>'


def _body(desc, clips):
    out = []
    for b in desc["layout"]:
        if "steps" in b and not desc["scroll"]:
            out.append(_still(desc, clips))
            continue
        if "steps" in b:
            # A later scene opens on the state the reader last saw.
            start = max(1, b["steps"][0] - 1)
            steps = "\n".join(_step(desc, n) for n in b["steps"])
            out.append(f'  <section class="scrolly">\n{_stage(desc, start)}\n    <div>\n{steps}\n    </div>\n  </section>')
            continue
        if "folded" in b:
            lines = folded_lines(desc, b)
            count = sum(not is_heading(line) for line in lines)
            inner = "".join(f"<h3>{escape(x)}</h3>" if is_heading(x) else f"<p>{escape(x)}</p>" for x in lines)
            html = f"<details><summary>{escape(b['folded'])} ({count} paragraphs)</summary>{inner}</details>"
        elif "skip" in b:
            html = f'<p class="skip">{escape(b["skip"])}</p>'
        elif "sentences" in b:
            all_parts = [desc["sentences"][i]["parts"] for i in b["sentences"]]
            html = "".join(f'<p data-text="{view}">{" ".join(filter(None, words))}</p>' for view, words in {
                "changes": [marked(p) for p in all_parts], "proposed": [escape(text_view(p, "proposed")) for p in all_parts],
                "original": [escape(text_view(p, "original")) for p in all_parts]}.items())
        else:
            html = f"<h2>{escape(b['text'])}</h2>" if is_heading(b["text"]) else f"<p>{escape(b['text'])}</p>"
        out.append(f'  <div class="prose">{html}</div>')
    return "\n".join(out)


def clip_files(desc):
    """Where each reference is beside the pack: {clip: {"src": clip or None, "image": still}}. A still has no src."""
    out = {}
    for ref in filter(lambda r: "clip" in r and "study" in r, desc["references"]):
        study = load(ROOT / f"library/studies/{ref['study']}.json")
        name = f"refs/{ref['clip']}"
        out[ref["clip"]] = {"src": f"{name}.mp4" if study["clip_moments"] else None, "image": f"{name}.jpg"}
    return out


def page(desc, clips=None):
    """The working page. clips says where the references are, as clip_files does; start and end pick a moment of a whole clip."""
    clips = clips or clip_files(desc)
    tables = {k: _table(*v) for k, v in _tables(desc).items()}
    numbers = range(1, len(desc["steps"]) + 1)
    data = {"notes": {n: _notes(desc, n) for n in numbers}, "describe": {s["n"]: s["describe"] for s in desc["steps"]},
            "refs": {r["step"] or 1: {**reference(r), **clips.get(r.get("clip"), {})} for r in desc["references"]}}
    how = ("A working scroll mock-up for a graphics desk." if desc["scroll"] else "A mock-up of one still graphic for a graphics desk.",
           "The drawing stays in place while the text scrolls and parts of it fade in and out." if desc["scroll"] else "The graphic sits between two paragraphs with its caption.")
    return Page((HERE / "template.html").read_text(encoding="utf-8")).substitute(
        title=escape(desc["title"]), headline=escape(desc["article"]["headline"]), note=escape(desc["article"].get("note", "")),
        search=escape(f"{how[0]} {desc['point']} {how[1]} A switch shows the proposed text, its changes or the original, and the whole article is compared at the end. "
                      "A side column shows the published graphics it borrows from. "
                      f"Notes for the desk and open questions are at the end. {desc['article'].get('note', '')}", quote=True),
        nav="".join(f'<a href="#step-{n}">{n}</a>' for n in numbers) if desc["scroll"] else "", body=_body(desc, clips),
        fulltext=_full_text(desc), sheet=_glance(desc), key=KEY if desc["scroll"] else KEY.replace("a step number", "the word “Visual”"), phone=escape(desc["phone"]),
        questions="".join(f"<dt>{escape(q['title'])}</dt><dd>{escape(q['ask'])}</dd>" for q in desc["questions"]),
        pack=json.dumps(data, ensure_ascii=False).replace("</", "<\\/"), **tables)


def passage(desc):
    """The whole article with its changes, for an editor."""
    t = _tables(desc)
    original, proposed = [], []
    for block in full_text(desc):
        mark = "### " if block["heading"] else ""
        original.append(mark + block["original"])
        proposed += [f"> **{_spot(desc, step)}**\\\n> {_markdown(parts) or '*The visual sits here.*'}" if step else mark + _markdown(parts) for step, parts in block["lines"]]
    # A plain comment keeps neighbouring steps as separate blocks.
    joined = "\n\n".join(proposed).replace("\n\n> **Visual", "\n\n<!-- -->\n\n> **Visual")
    return "\n\n".join([
        f"# {desc['article']['headline']}: how the text changed",
        "## Why each change\n\n" + _md_table(*t["why"]), "## Where each fact went\n\n" + _md_table(*t["facts"]),
        "## Proposed, in full\n\n<ins>Underlined</ins> words are added and ~~struck~~ words are cut. A line marked with the visual sits beside it.\n\n" + joined,
        "## My original, in full\n\n" + "\n\n".join(original)]) + "\n"


def data(desc):
    """The facts behind the drawing, with the article's own words as the source."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["fact", "value", "what it is", "source in the article", "where it is shown"])
    for f in desc["facts"]:
        writer.writerow([f["id"], "" if f["value"] is None else f["value"], f["says"], f["source"], homes(desc, f)])
    return out.getvalue()


def readme(desc, files):
    t = _tables(desc)
    about = {
        "index.html": f"The {'working scroll page' if desc['scroll'] else 'graphic in its place in the text'}. Keep the refs folder beside it.", "pack.pdf": "Everything on paper: steps, phone, notes, and the text in full at the end.",
        "print.html": "Everything on paper: open it and print, or save as PDF.",
        "passage.md": "The whole article, proposed and original, with a reason for each change.", "data.csv": "Every figure, with its source and where it is shown."}
    refs = [f"- {f'Step {r["step"]}' if r['step'] else 'The graphic'}: {r['lends']} [{r['publisher']}, “{r['title']}”]({r['url']})" for r in map(reference, desc["references"])]
    listing = [f"- `{f}`: {about[f]}" for f in files if f in about]
    listing.append("- `step-N.svg` and `step-N-phone.svg`: each step as an editable drawing, with a named group for each part." if desc["scroll"] else
                   "- `step-1.svg` and `step-1-phone.svg`: the graphic as an editable drawing, with a named group for each part.")
    return "\n\n".join([
        f"# {desc['title']}: handoff pack", desc["point"], desc["article"].get("note", ""), "## What is here\n\n" + "\n".join(listing),
        "## Notes for the desk\n\n" + _md_table(*t["desk"]), "## Phone\n\n" + desc["phone"],
        "## Questions for the writer\n\n" + "\n".join(f"- **{q['title']}.** {q['ask']}" for q in desc["questions"]),
        "## References\n\n" + "\n".join(refs),
        "Made from `description.json` by `python3 -m single_visual`. Change that file, not these."]) + "\n"


KEY = ("<ins>Added words</ins> and <del>cut words</del> are marked. A new line with a step number is a sentence the visual "
       "sets apart from the ones around it.")

PRINT_CSS = """@page{size:A4 landscape;margin:12mm}*{box-sizing:border-box}
body{margin:0;font:10.5pt/1.4 "Libre Franklin",Arial,sans-serif;color:#17181a;
--ink:#17181a;--soft:#5b5e63;--hull:#e6e7e8;--empty:#a3a6ab;--hi:#1b62d1;--water:#cfe0f7;--bg:#fff}
section{break-after:page}section:last-child{break-after:auto}h1{font-size:22pt;margin:0 0 2mm}h2{font-size:14pt;margin:0 0 3mm}h3{font-size:11pt;margin:5mm 0 1mm}
p{margin:0 0 3mm;max-width:190mm}.two{display:grid;grid-template-columns:1fr 1fr;gap:6mm 12mm}.three{display:grid;grid-template-columns:repeat(3,1fr);gap:5mm 9mm}.phones{display:grid;grid-template-columns:repeat(5,1fr);gap:5mm}.phoneframe svg{max-width:100%}.refs{font-size:9pt;columns:2;column-gap:12mm}.refs p{break-inside:avoid;overflow-wrap:anywhere}.one .cell{border:0}
svg{display:block;width:100%;height:auto;font-family:"Libre Franklin",Arial,sans-serif}.layer{display:none}.layer.on{display:inline}
.cell{break-inside:avoid;border-top:.3mm solid #17181a;padding-top:2mm}.cell svg{max-height:40mm;margin-right:auto;width:auto;max-width:100%}.tall .cell svg{max-height:62mm}.one .cell svg{max-height:120mm}.cell p{margin:1mm 0;font-size:10pt}.cell small{color:#5b5e63;font-size:8pt;display:block;line-height:1.35}
.phoneframe{border:.3mm solid #a3a6ab;border-radius:3mm;padding:3mm;height:118mm}.phoneframe p{font-size:9.5pt;margin-top:14mm}
ins{background:#ddf0e2;color:#14532d}del{background:#fbe4e2;color:#8b1e1e}table{border-collapse:collapse;width:100%;font-size:9.5pt;margin-bottom:4mm}
th,td{text-align:left;vertical-align:top;padding:1.5mm 3mm 1.5mm 0;border-bottom:.2mm solid #d9dadc}dt{font-weight:700}dd{margin:0 0 2mm}
.row{display:grid;grid-template-columns:1fr 1fr;gap:0 12mm;padding:1.5mm 0;break-inside:avoid}.row p{margin:0}.row h3{margin:2mm 0 0;break-after:avoid}.head{border-bottom:.3mm solid #17181a}
.with-step{margin:3mm 0!important;padding-left:3mm;border-left:.8mm solid #1b62d1}.with-step small{display:block;color:#1b62d1;font-weight:700;font-size:8pt}*{print-color-adjust:exact}"""


def print_page(desc):
    """The pack on paper: steps, phone, notes, then the text in full."""
    t = {k: f"<table>{_table(*v)}</table>" for k, v in _tables(desc).items()}
    numbers = range(1, len(desc["steps"]) + 1)
    layout = "one" if len(numbers) == 1 else "two" if len(numbers) <= 4 else "three"
    layout += " tall" if draw.ratio(desc) > .7 else ""
    heading = "Step by step" if desc["scroll"] else "The graphic"
    name = lambda n: f"<b>Step {n}</b>" if desc["scroll"] else ""  # noqa: E731
    notes = lambda n: "".join(f"<small><b>{k}:</b> {escape(w)}</small>" for k, w in (step_notes(desc, n) if desc["scroll"] else [("Shows", shows(desc))]))  # noqa: E731
    wide = "".join(f'<div class="cell">{name(n)}{draw.drawing(desc, n, "wide")}<p>{escape(text_view(sentence(desc, n)["parts"], "proposed"))}</p>{notes(n)}</div>' for n in numbers)
    phone = "".join(f'<div>{name(n)}<div class="phoneframe">{draw.drawing(desc, n, "phone")}<p>{escape(text_view(sentence(desc, n)["parts"], "proposed"))}</p></div></div>' for n in numbers)
    refs = "".join(f"<p>{f'Step {r["step"]}' if r['step'] else 'The graphic'}: {escape(r['lends'])} {escape(r['publisher'])}, “{escape(r['title'])}”<br><a href=\"{escape(r['url'])}\">{escape(r['url'])}</a></p>" for r in map(reference, desc["references"]))
    questions = "".join(f"<dt>{escape(q['title'])}</dt><dd>{escape(q['ask'])}</dd>" for q in desc["questions"])
    return f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>{escape(desc["title"])}</title><style>{PRINT_CSS}</style>
<section><h1>{escape(desc["title"])}</h1><p>{escape(desc["point"])} {escape(desc["article"].get("note", ""))}</p>
<h2>{heading}</h2><div class="{layout}">{wide}</div></section>
<section><h2>On a phone</h2><p>{escape(desc["phone"])}</p><div class="phones">{phone}</div></section>
<section><h2>Notes for the desk</h2>{t["desk"]}<h3>Still to be answered by the writer</h3><dl>{questions}</dl><h3>References</h3><div class="refs">{refs}</div></section>
<section><h2>Why each change</h2>{t["why"]}<h2>Where each fact went</h2>{t["facts"]}</section>
<section class="full"><h2>Original and proposed text, in full</h2><p>{KEY}</p>{_full_text(desc)}</section></html>"""


def make_pdf(html, out):
    """Print a page to PDF with headless Chromium, through Node's Playwright as webapp/capture.js does."""
    if not shutil.which("node"):
        return False
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "print.html"
        source.write_text(html, encoding="utf-8")
        done = subprocess.run(["node", str(HERE / "pdf.js"), str(source), str(out)], capture_output=True, text=True)
    return done.returncode == 0


def zipped(desc, where, media):
    """The pack as a zip, in base64, for a browser to save. where says where each reference is; media holds them as base64 by file name."""
    clips = {}
    for name, at in where.items():
        have = {file.rsplit(".", 1)[1]: f"refs/{file}" for file in media if file.rsplit(".", 1)[0] == name}
        clips[name] = {**at, "src": have.get("mp4"), "image": next((have[e] for e in ("jpg", "png") if e in have), "")}
    files = {"index.html": page(desc, clips), "print.html": print_page(desc), "passage.md": passage(desc), "data.csv": data(desc)}
    for s in desc["steps"]:
        files |= {f"step-{s['n']}.svg": draw.still(desc, s["n"], "wide"), f"step-{s['n']}-phone.svg": draw.still(desc, s["n"], "phone")}
    files["README.md"] = readme(desc, list(files))
    files["description.json"] = json.dumps(desc, ensure_ascii=False, indent=2) + "\n"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
        for name, raw in media.items():
            z.writestr(f"refs/{name}", base64.b64decode(raw))
    return base64.b64encode(out.getvalue()).decode()


def write(desc, folder):
    """Write the pack into a folder. Returns the file names, and whether the PDF was made."""
    files = {"index.html": page(desc), "passage.md": passage(desc), "data.csv": data(desc)}
    for s in desc["steps"]:
        files[f"step-{s['n']}.svg"] = draw.still(desc, s["n"], "wide")
        files[f"step-{s['n']}-phone.svg"] = draw.still(desc, s["n"], "phone")
    pdf = make_pdf(print_page(desc), folder / "pack.pdf")
    files["README.md"] = readme(desc, [*files, *(["pack.pdf"] if pdf else [])])
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return [*files, *(["pack.pdf"] if pdf else [])], pdf
