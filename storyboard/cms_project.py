"""Build Node CMS project files (format "node-cms-project", version 1) from
storyboard placements. See docs/node-cms-integration-plan.md.

A project is a chain: Document Source -> (Selector -> Snippet) per placement
-> Output. Each Selector finds the paragraph a placement belongs to, and the
kit snippet after it adds the figure or text there (append: after it,
prepend: before it). Snippets are copied into the project's library and into
each node, as Node CMS does, so the file opens the same anywhere.
"""
import base64
import json
from datetime import datetime, timezone
from pathlib import Path

from . import kit

PROJECT_FORMAT = "node-cms-project"
PROJECT_VERSION = 1
ENGINE_VERSION = "0.13.0"  # the CMS-test engine this exporter is tested against


def library():
    """The kit's Node CMS snippet library (kit/snippets.json)."""
    with open(Path(kit.KIT_DIR) / "snippets.json", encoding="utf-8") as f:
        return json.load(f)


def snippet_ref(ref, lib):
    """"sb-chart@1" -> the snippet dict, from the library."""
    sid, _, version = ref.partition("@")
    for s in lib.get(sid, []):
        if s["version"] == int(version or 1):
            return s
    raise KeyError(f"the kit has no snippet {ref}")


def paragraph_pattern(text, words=12):
    """A regular expression for a paragraph: its first words, at the start of
    a block (Node CMS's text index puts each block on its own line; the
    selector runs with the m flag), with any run of whitespace or punctuation
    before and between them allowed to differ. Anchoring at the start keeps a
    caption that quotes the paragraph from matching too."""
    import re
    toks = re.findall(r"\w+", text)[:words]
    if not toks:
        return "^" + re.escape(text.strip()[:60])
    return r"^\W*" + r"\W+".join(re.escape(t) for t in toks)


def file_entry(file_id, name, data):
    if isinstance(data, (bytes, bytearray)):
        return {"id": file_id, "name": name, "encoding": "base64", "data": base64.b64encode(data).decode()}
    return {"id": file_id, "name": name, "encoding": "text", "data": data}


def chain_project(source, placements, lib, output_name="Page", saved_at=None, variant=None):
    """One chain from one source to one Output. See `project`."""
    return project(source, [{"name": output_name, "placements": placements, "variant": variant}], lib, saved_at)


def project(source, chains, lib, saved_at=None):
    """source: {"id", "name", "data"} (text or bytes). chains: each
    {"name", "placements", "variant"?, "prefix"?} becomes its own row of nodes
    from the shared Document Source to its own Output. placements: in order,
    each {"name", "pattern", "snippet": "id@version", "params": {...}}. The
    pattern (a regular expression, or {"css": selector}) selects one paragraph
    and expects exactly one match, so a paragraph that is later rewritten
    shows as a problem."""
    rows = max(1, len(chains))
    nodes = [{"id": "source", "type": "documentSource", "name": source["name"], "position": {"x": 40, "y": 40 + 180 * (rows - 1)}, "config": {"fileId": source["id"]}}]
    edges = []
    for r, ch in enumerate(chains):
        pre = ch.get("prefix") or (f"{chr(ord('a') + r)}-" if len(chains) > 1 else "")
        y = 40 + 360 * r
        prev = ("source", "document")
        x = 40
        for i, p in enumerate(ch["placements"], 1):
            x += 230
            if p.get("move"):
                # A storyboard move keeps its key in the node ids (b-move0-pick for B:m:0), so a project
                # built from this one can be read back (storyboard/cms_feedback.py).
                mid = f"move{p['key'].rsplit(':', 1)[-1]}" if p.get("key") else f"m{i}"
                prev = _move(nodes, edges, prev, p, f"{pre}{mid}-", x, y)
                x += 230
                continue
            s = snippet_ref(p["snippet"], lib)
            sel, snip = f"{pre}find-{i}", f"{pre}add-{i}"
            nodes.append({"id": sel, "type": "selector", "name": f"Where: {p['name']}", "position": {"x": x, "y": y},
                          "config": dict(selector_config(p["pattern"]), expect={"min": 1, "max": 1})})
            nodes.append({"id": snip, "type": "snippet", "name": p["name"], "position": {"x": x, "y": y + 160},
                          "config": {"snippet": s, "ref": {"id": s["id"], "version": s["version"]}, "params": p.get("params", {})}})
            edges.append(edge(prev[0], prev[1], sel, "document"))
            edges.append(edge(sel, "selection", snip, "selection"))
            prev = (snip, "document")
        out_cfg = {"format": "html", "fullDocument": True, "inlineAssets": True}
        if ch.get("variant"):
            out_cfg["variant"] = ch["variant"]
        oid = f"{pre}output"
        nodes.append({"id": oid, "type": "output", "name": ch["name"], "position": {"x": x + 230, "y": y + 80}, "config": out_cfg})
        edges.append(edge(prev[0], prev[1], oid, "document"))
    return {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "savedAt": (saved_at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "engineVersion": ENGINE_VERSION,
        "graph": {"nodes": nodes, "edges": edges},
        "files": [file_entry(source["id"], source["name"], source["data"])],
        "library": lib,
    }


def selector_config(pattern):
    """A paragraph pattern (regular expression, or {"css": selector}) as a Selector's settings."""
    if isinstance(pattern, dict):
        return {"mode": "css", "selector": pattern["css"]}
    return {"mode": "regex", "pattern": pattern, "flags": "im", "scope": "block"}


def paragraphs_config(patterns):
    """Several paragraphs at once: one alternation of their patterns, or a CSS
    list when any of them can only be found by id."""
    if any(isinstance(p, dict) for p in patterns):
        if not all(isinstance(p, dict) for p in patterns):
            raise ValueError("mix of text patterns and ids: pass ids for all")
        return {"mode": "css", "selector": ", ".join(p["css"] for p in patterns)}
    return {"mode": "regex", "pattern": "|".join(f"(?:{p})" for p in patterns), "flags": "im", "scope": "block"}


def _move(nodes, edges, prev, p, pre, x, y):
    """Move paragraphs (version B): pick them, take them out, find the new
    place in what is left, and put a copy of them there.
    p: {"name", "move": [patterns], "to": pattern, "place": "before" | "after"}."""
    what = paragraphs_config(p["move"])
    n = len(p["move"])
    pick, cut, where, put = f"{pre}pick", f"{pre}cut", f"{pre}to", f"{pre}put"
    nodes.append({"id": pick, "type": "selector", "name": f"Move: {p['name']}", "position": {"x": x, "y": y},
                  "config": dict(what, expect={"min": n, "max": n})})
    nodes.append({"id": cut, "type": "object", "name": "Take them out", "position": {"x": x, "y": y + 160},
                  "config": {"content": {"kind": "selection"}, "place": "replace"}})
    nodes.append({"id": where, "type": "selector", "name": f"New place: {p['place']} {p['to_name']}", "position": {"x": x + 230, "y": y},
                  "config": dict(selector_config(p["to"]), place=p["place"], expect={"min": 1, "max": 1})})
    nodes.append({"id": put, "type": "object", "name": "Put them there", "position": {"x": x + 230, "y": y + 160},
                  "config": {"content": {"kind": "selection", "wrap": "none", "styles": False}}})
    edges += [
        edge(prev[0], prev[1], pick, "document"),
        edge(pick, "selection", cut, "where"),
        edge(cut, "document", where, "document"),
        edge(where, "point", put, "where"),
        edge(pick, "selection", put, "content"),
    ]
    return (put, "document")


def edge(source, source_port, target, target_port):
    return {"id": f"{source}.{source_port}->{target}.{target_port}", "source": source, "sourcePort": source_port, "target": target, "targetPort": target_port}
