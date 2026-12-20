#!/usr/bin/env python3
"""Write the kit's generated files from their sources:

- kit/snippets.json: the Node CMS snippet library for storyboard figures (one
  snippet per family of visual, plus version C's summary and detail figures,
  signposts and B's bridges), in the same format as `library` in a Node CMS
  project file. Each snippet's CSS takes its values from the house style
  (tokens/design-tokens.json), through CSS custom properties, so a page that
  also loads kit/tokens.css follows the decided style.
- kit/tokens.css: the house style as CSS custom properties (--sb-...).
- the cms_snippet of each kind in kit/visual-kinds.json (by its group), unless
  the kit already names another snippet for it.

Usage: python3 scripts/make_kit.py [--check]
--check writes nothing and exits 1 when a generated file is out of date.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "kit"
VERSION = 1  # bump when a snippet's template, params or CSS change: saved versions never change in Node CMS

ROLES = ["scene", "humanise", "explain", "prove", "participate"]
ROLE_COLOURS = {"scene": "#9C755F", "humanise": "#F28E2B", "explain": "#4E79A7", "prove": "#59A14F", "participate": "#B07AA1"}

# Group in kit/visual-kinds.json -> snippet family. Video and audio get their own frame.
GROUP_FAMILY = {
    "Photos, video and audio": "photo",
    "Charts": "chart",
    "Maps": "map",
    "Diagrams and illustration": "diagram",
    "Text cards": "card",
    "Interactive": "interactive",
}
KIND_FAMILY = {"video-clip": "media", "audio-clip": "media"}
FAMILIES = {
    "photo": ("Photo frame", "A photo or picture to find or commission", "4 / 3"),
    "media": ("Video or audio frame", "A clip to film, record or license", "16 / 9"),
    "chart": ("Chart frame", "A chart to build from data", "4 / 3"),
    "map": ("Map frame", "A map to draw", "1 / 1"),
    "diagram": ("Diagram frame", "A diagram or illustration to draw", "4 / 3"),
    "card": ("Text card", "A quote, fact box or title card", "auto"),
    "interactive": ("Interactive frame", "Something the reader works: a calculator, simulator or game", "4 / 3"),
}


def token(tokens, *path):
    t = tokens
    for p in path:
        t = t[p]
    return t["value"] if t.get("status") == "decided" and t.get("value") is not None else t["fallback"]


def tokens_css(tokens):
    v = {
        "text": token(tokens, "color", "text"),
        "muted": token(tokens, "color", "text-muted"),
        "background": token(tokens, "color", "background"),
        "gridline": token(tokens, "color", "gridline"),
        "highlight": token(tokens, "color", "highlight"),
        "font-headline": token(tokens, "type", "family-headline"),
        "font-body": token(tokens, "type", "family-body"),
        "font-chart": token(tokens, "type", "family-chart"),
        "size-caption": token(tokens, "type", "size-caption"),
        "weight-emphasis": token(tokens, "type", "weight-emphasis"),
    }
    v.update({f"role-{r}": c for r, c in ROLE_COLOURS.items()})
    return v


BASE_CSS = (
    ".sb-fig{margin:1.5rem 0;font-family:var(--sb-font-chart,{font-chart});color:var(--sb-text,{text})}"
    ".sb-fig-frame{position:relative;aspect-ratio:var(--sb-ratio,4/3);background:var(--sb-background,{background});"
    "border:2px dashed var(--sb-role,var(--sb-gridline,{gridline}));border-radius:6px;display:flex;align-items:center;justify-content:center;overflow:hidden}"
    ".sb-fig-sketch{max-width:100%;max-height:100%;object-fit:contain}"
    ".sb-fig-label{position:absolute;top:.5rem;left:.5rem;font-size:var(--sb-size-caption,{size-caption});font-weight:var(--sb-weight-emphasis,{weight-emphasis});"
    "background:var(--sb-role,{muted});color:#fff;padding:.1rem .45rem;border-radius:3px}"
    ".sb-fig-marker{position:absolute;top:.5rem;right:.5rem;width:1.6rem;height:1.6rem;border-radius:50%;background:var(--sb-highlight,{highlight});color:#fff;"
    "display:flex;align-items:center;justify-content:center;font-weight:var(--sb-weight-emphasis,{weight-emphasis})}"
    ".sb-fig figcaption{font-size:var(--sb-size-caption,{size-caption});color:var(--sb-muted,{muted});margin-top:.4rem;display:flex;flex-direction:column;gap:.15rem}"
    ".sb-fig figcaption .sb-fig-shows{color:var(--sb-text,{text})}"
    ".sb-fig-summary-line{font-family:var(--sb-font-body,{font-body});color:var(--sb-text,{text})}"
    + "".join(f".sb-role-{r}{{--sb-role:var(--sb-role-{r},{c})}}" for r, c in ROLE_COLOURS.items())
)
TEXT_CSS = (
    ".sb-signpost,.sb-bridge{font-family:var(--sb-font-body,{font-body});border-left:3px solid var(--sb-highlight,{highlight});padding-left:.6rem}"
    ".sb-draft{font-size:.75em;color:var(--sb-muted,{muted});margin-left:.4rem}"
)


def fill(css, values):
    for k, val in values.items():
        css = css.replace("{" + k + "}", str(val))
    return css


FIG_PARAMS = [
    {"name": "kind", "label": "Kind of visual", "type": "text", "default": ""},
    {"name": "role", "label": "Role", "type": "select", "options": ROLES, "default": "explain"},
    {"name": "shows", "label": "What it shows", "type": "text", "default": ""},
    {"name": "claim", "label": "Claim it supports", "type": "text", "default": ""},
    {"name": "needs", "label": "Data or material needed", "type": "text", "default": ""},
    {"name": "refs", "label": "Done well in", "type": "text", "default": ""},
    {"name": "sketch", "label": "Sketch (image address)", "type": "text", "default": ""},
    {"name": "suggestion", "label": "Storyboard suggestion id", "type": "text", "default": ""},
]
CAPTION = (
    "<figcaption><span class=\"sb-fig-shows\">{{params.shows}}</span>"
    "{{#if params.claim}}<span class=\"sb-fig-claim\">Supports: {{params.claim}}</span>{{/if}}"
    "{{#if params.needs}}<span class=\"sb-fig-needs\">Needs: {{params.needs}}</span>{{/if}}"
    "{{#if params.refs}}<span class=\"sb-fig-refs\">Done well in: {{params.refs}}</span>{{/if}}</figcaption>"
)
SKETCH = "{{#if params.sketch}}<img class=\"sb-fig-sketch\" src=\"{{params.sketch}}\" alt=\"Sketch: {{params.shows}}\">{{/if}}"


def figure(family, label_html, extra_class="", extra_params=(), extra_frame="", extra_caption=""):
    title, _, ratio = FAMILIES.get(family, (None, None, "4 / 3"))
    style = f" style=\"--sb-ratio:{ratio}\"" if ratio != "auto" else " style=\"--sb-ratio:auto;min-height:6rem\""
    tpl = (
        f"<figure class=\"sb-fig sb-fig-{family}{extra_class} sb-role-{{{{params.role}}}}\" data-sb-kind=\"{{{{params.kind}}}}\" data-sb-suggestion=\"{{{{params.suggestion}}}}\">"
        f"<div class=\"sb-fig-frame\"{style}><span class=\"sb-fig-label\">{label_html}</span>{extra_frame}{SKETCH}</div>"
        + CAPTION.replace("</figcaption>", extra_caption + "</figcaption>")
        + "</figure>"
    )
    return tpl, FIG_PARAMS + list(extra_params)


def snippets(css_values):
    base = fill(BASE_CSS, css_values)
    text_css = fill(TEXT_CSS, css_values)
    out = {}
    for fam, (name, desc, _) in FAMILIES.items():
        tpl, params = figure(fam, "{{params.kind}}")
        out[f"sb-{fam}"] = [{
            "kind": "snippet", "id": f"sb-{fam}", "name": f"Storyboard: {name.lower()}",
            "description": f"{desc}. A placeholder after the paragraph it belongs to, from a storyboard suggestion.",
            "version": VERSION, "mode": "append", "template": tpl, "params": params, "css": base,
        }]
    marker = {"name": "marker", "label": "Marker number", "type": "text", "default": ""}
    tpl, params = figure("summary", "Summary: {{params.kind}}", extra_params=[
        {"name": "summary", "label": "One-line summary", "type": "text", "default": ""},
        {"name": "markers", "label": "Markers (one per section it covers)", "type": "text", "default": ""},
    ], extra_caption="{{#if params.summary}}<span class=\"sb-fig-summary-line\">{{params.summary}}</span>{{/if}}{{#if params.markers}}<span class=\"sb-fig-markers\">Markers: {{params.markers}}</span>{{/if}}")
    out["sb-summary"] = [{
        "kind": "snippet", "id": "sb-summary", "name": "Storyboard: summary visual (version C)",
        "description": "The one visual after the opening that shows the whole story, with a numbered marker per section it covers.",
        "version": VERSION, "mode": "append", "template": tpl, "params": params, "css": base,
    }]
    tpl, params = figure("detail", "Detail: {{params.kind}}", extra_params=[marker],
                         extra_frame="{{#if params.marker}}<span class=\"sb-fig-marker\">{{params.marker}}</span>{{/if}}")
    out["sb-detail"] = [{
        "kind": "snippet", "id": "sb-detail", "name": "Storyboard: detail of the summary (version C)",
        "description": "A zoomed-in part of the summary visual for one marked section.",
        "version": VERSION, "mode": "append", "template": tpl, "params": params, "css": base,
    }]
    for sid, cls, name, desc in (
        ("sb-signpost", "sb-signpost", "Storyboard: signpost (version C)", "A drafted line at the start of a marked section that points back to its marker."),
        ("sb-bridge", "sb-bridge", "Storyboard: bridge sentence (version B)", "A drafted sentence that joins text the storyboard moved."),
    ):
        out[sid] = [{
            "kind": "snippet", "id": sid, "name": name, "description": desc, "version": VERSION, "mode": "prepend",
            "template": f"<p class=\"{cls}\" data-sb-suggestion=\"{{{{params.suggestion}}}}\">{{{{params.text}}}}<span class=\"sb-draft\">(draft)</span></p>",
            "params": [{"name": "text", "label": "Text", "type": "text", "default": ""},
                       {"name": "suggestion", "label": "Storyboard suggestion id", "type": "text", "default": ""}],
            "css": text_css,
        }]
    return out


def problems(library):
    """The checks Node CMS's validateSnippet makes, plus the library's shape."""
    errs = []
    for sid, versions in library.items():
        for i, s in enumerate(versions):
            where = f"{sid} v{s.get('version')}"
            for key in ("kind", "id", "name", "version", "mode", "template", "params"):
                if key not in s:
                    errs.append(f"{where}: missing {key}")
            if errs:
                continue
            if s["kind"] != "snippet" or s["id"] != sid:
                errs.append(f"{where}: kind must be 'snippet' and id must match its key")
            if s["version"] != i + 1:
                errs.append(f"{where}: versions must be numbered 1..n, oldest first")
            if s["mode"] not in ("wrap", "prepend", "append", "replace", "attributes"):
                errs.append(f"{where}: unknown mode {s['mode']}")
            if not s["name"].strip():
                errs.append(f"{where}: no name")
            if not s["template"].strip() and s["mode"] != "replace":
                errs.append(f"{where}: empty template")
            names = set()
            for p in s["params"]:
                n = p.get("name", "")
                if not n or not (n[0].isalpha() or n[0] == "_") or not all(c.isalnum() or c == "_" for c in n):
                    errs.append(f"{where}: bad parameter name {n!r}")
                elif n in names:
                    errs.append(f"{where}: two parameters called {n!r}")
                names.add(n)
                if p.get("type") not in ("text", "number", "boolean", "select"):
                    errs.append(f"{where}: parameter {n!r} has unknown type")
                if p.get("type") == "select" and (not p.get("options") or ("default" in p and str(p["default"]) not in p["options"])):
                    errs.append(f"{where}: select parameter {n!r} needs options that include its default")
            for ref in (t.split(".", 1)[1].split("}")[0] for t in s["template"].split("{{")[1:] if t.startswith(("params.", "#if params."))):
                if ref not in names:
                    errs.append(f"{where}: template uses params.{ref}, which it doesn't declare")
    return errs


def build():
    tokens = json.loads((ROOT / "tokens" / "design-tokens.json").read_text(encoding="utf-8"))["tokens"]
    values = tokens_css(tokens)
    lib = snippets(values)
    css = ":root{\n" + "".join(f"  --sb-{k}: {v};\n" for k, v in values.items()) + "}\n"
    kinds = json.loads((KIT / "visual-kinds.json").read_text(encoding="utf-8"))
    for g in kinds["groups"]:
        for k in g["kinds"]:
            if not k.get("cms_snippet"):
                k["cms_snippet"] = f"sb-{KIND_FAMILY.get(k['id'], GROUP_FAMILY[g['name']])}@{VERSION}"
    return {
        "snippets.json": json.dumps(lib, indent=2, ensure_ascii=False) + "\n",
        "tokens.css": "/* The house style as CSS custom properties. Made by scripts/make_kit.py from tokens/design-tokens.json. */\n" + css,
        "visual-kinds.json": json.dumps(kinds, indent=2, ensure_ascii=False) + "\n",
    }, lib


def main():
    check = "--check" in sys.argv
    files, lib = build()
    errs = problems(lib)
    stale = [n for n, text in files.items() if not (KIT / n).exists() or (KIT / n).read_text(encoding="utf-8") != text]
    if check:
        for n in stale:
            print(f"kit/{n} is out of date: run python3 scripts/make_kit.py")
    else:
        for n in stale:
            (KIT / n).write_text(files[n], encoding="utf-8")
        print(f"kit: {len(lib)} snippets; wrote {', '.join(stale) or 'nothing (up to date)'}")
    for e in errs:
        print(f"snippet problem: {e}")
    return 1 if errs or (check and stale) else 0


if __name__ == "__main__":
    sys.exit(main())
