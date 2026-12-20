"""Read a Node CMS project back (docs/node-cms-integration-plan.md, phase 5):
compare a project built from a storyboard export with what the storyboard
suggested, and turn the difference into writers' decisions.

The export gives each placement's Snippet node a `suggestion` parameter (the
storyboard's decision key, such as `A:v:v2@4` or `B:b:0`), and each version B
move node ids that hold its key (`b-move0-pick` for `B:m:0`). Node ids and
parameters survive editing in the CMS, so for every suggestion we can tell
whether it is still in the built page (connected to an Output), was taken
out, or now has another kind. Snippet nodes of the kit (`sb-*`) without a
known suggestion were added by hand.
"""
import re

from . import cms_export

KEY = re.compile(r"[ABC]:(?:v:\w+@\d+|[mb]:\d+|s:\w+)")
DECISION = re.compile(r"[ABC]:(?:v:\w+@\d+|[mb]:\d+)")
MOVE_ID = re.compile(r"^([abc])-move(\d+)-(pick|put)$")


def _feeding(graph, output_ids):
    """Ids of every node a page (Output) is built from."""
    into = {}
    for e in graph.get("edges", []):
        into.setdefault(e["target"], []).append(e["source"])
    seen, todo = set(), list(output_ids)
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo += into.get(n, [])
    return seen


def suggestions(project):
    """What a project holds, by suggestion key: {key: {"kind", "snippet", "node", "used"}}.
    `used` says whether the node feeds an Output. Also returns the kit snippet
    nodes with no suggestion key, as a list."""
    graph = project.get("graph") or {}
    nodes = graph.get("nodes", [])
    used = _feeding(graph, [n["id"] for n in nodes if n.get("type") == "output"])
    found, extra = {}, []
    moves = {}
    for n in nodes:
        cfg = n.get("config") or {}
        if n.get("type") == "snippet":
            ref = (cfg.get("ref") or {}).get("id") or (cfg.get("snippet") or {}).get("id") or ""
            params = cfg.get("params") or {}
            key = str(params.get("suggestion") or "")
            entry = {"kind": params.get("kind") or "", "snippet": ref, "node": n["id"], "name": n.get("name") or n["id"], "used": n["id"] in used}
            if KEY.fullmatch(key):
                # The same suggestion on several nodes (a duplicated node): any one in use counts.
                if key not in found or (entry["used"] and not found[key]["used"]):
                    found[key] = entry
            elif ref.startswith("sb-"):
                extra.append(entry)
        m = MOVE_ID.match(n["id"])
        if m:
            moves.setdefault(f"{m.group(1).upper()}:m:{m.group(2)}", {})[m.group(3)] = n["id"]
    for key, parts in moves.items():
        if "pick" in parts and "put" in parts:
            found[key] = {"kind": "move", "snippet": "", "node": parts["put"], "name": key, "used": parts["put"] in used}
    return found, extra


def compare(expected, built):
    """Each suggestion of `expected` (the export) against `built` (the project as
    the writer saved it in the CMS). Rows: {key, status, kind, built_kind, name}
    with status built | changed | removed, then added rows for kit snippets put
    in by hand."""
    want, _ = suggestions(expected)
    have, extra = suggestions(built)
    rows = []
    for key, w in want.items():
        h = have.get(key)
        if not h or not h["used"]:
            rows.append({"key": key, "status": "removed", "kind": w["kind"], "built_kind": "", "name": w["name"]})
        elif h["kind"] != w["kind"]:
            rows.append({"key": key, "status": "changed", "kind": w["kind"], "built_kind": h["kind"], "name": h["name"]})
        else:
            rows.append({"key": key, "status": "built", "kind": w["kind"], "built_kind": h["kind"], "name": h["name"]})
    for key, h in have.items():
        if key not in want and h["used"]:
            rows.append({"key": key, "status": "added", "kind": "", "built_kind": h["kind"], "name": h["name"]})
    rows += [{"key": "", "status": "added", "kind": "", "built_kind": x["kind"] or x["snippet"], "name": x["name"]} for x in extra if x["used"]]
    return rows


def _visual(result, key):
    m = re.fullmatch(r"([ABC]):v:(\w+)@(\d+)", key)
    if not m:
        return None
    for f in result["variations"][m.group(1)]["frames"]:
        if f["beat"] == int(m.group(3)):
            return next((v for v in f["visuals"] if v["id"] == m.group(2)), None)
    return None


def _kind(o, v):
    t, form = o.get("type", v["type"]), o.get("form", v["form"])
    return t.replace("-", " ") + ("" if form == "static" else f" ({form})")


def read_back(result, built, tokens=None):
    """Compare a built project with everything the storyboard could export
    (every suggestion offered, first options) and return (rows, decisions):
    decisions is {key: {"state", "note"}} for the storyboard's own decision
    keys. Built → accepted; taken out → rejected; built as another of the
    visual's options → that option chosen (`X:o:` key) and accepted with note
    "option=N", as the app records it; built as a kind the storyboard did not offer → accepted
    with a note naming it."""
    expected = cms_export.export(result, {}, tokens, sketches=False)
    rows = compare(expected, built)
    out = {}
    for r in rows:
        k = r["key"]
        if not DECISION.fullmatch(k) or r["status"] == "added":
            continue  # signposts follow the C summary; no decision of their own
        if r["status"] == "removed":
            out[k] = {"state": "rejected", "note": "Taken out in Node CMS"}
        elif r["status"] == "built":
            out[k] = {"state": "accepted", "note": ""}
        else:
            v = _visual(result, k)
            opts = (v or {}).get("options") or []
            i = next((i for i, o in enumerate(opts) if _kind(o, v) == r["built_kind"]), None)
            r["option"] = i
            if i:
                # As the app records a chosen option: the option key, then the accept naming it.
                out[k.replace(":v:", ":o:", 1)] = {"state": "accepted", "note": str(i)}
                out[k] = {"state": "accepted", "note": f"option={i}"}
            else:
                out[k] = {"state": "accepted", "note": f"Built as {r['built_kind']} in Node CMS"}
    return rows, out
