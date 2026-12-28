"""One version of the storyboard as the reader meets it: its paragraphs in order,
with the sentences the version adds, after the writer's decisions."""


def _state(decisions, key):
    return (decisions.get(key) or {}).get("state", "open")


def _order(frames, original, moves):
    """The sections in order. A move the writer rejected goes back to where it was."""
    order = [f["beat"] for f in frames]
    for beat, _, live in moves:
        if live:
            continue
        order.remove(beat)
        at = original.index(beat)
        order.insert(order.index(original[at - 1]) + 1 if at else 0, beat)
    return order


def blocks(result, k, decisions=None):
    """[{n, text, heading, add, moved}]: add is a bridge or signpost in front of the
    paragraph, moved says why its section stands in a new place."""
    dec, version = decisions or {}, result["variations"][k]
    paras = result["article"]["paragraphs"]
    frames = {f["beat"]: f for f in version["frames"]}
    original = [b["n"] for b in result["beats"]]
    moves, bridges, signs = [], {}, {}
    if k == "B":
        diff = version.get("diff") or {}
        first = {b["paragraphs"][0]: b["n"] for b in result["beats"]}
        moves = [(first[m["paragraphs"][0]], m, _state(dec, f"B:m:{i}") != "rejected") for i, m in enumerate(diff.get("moved", [])) if m["paragraphs"][0] in first]
        bridges = {x["before_paragraph"]: x["draft"] for x in diff.get("bridges", []) if x.get("draft")}
    if k == "C" and version.get("offered"):
        lead = next(((f, v) for f in version["frames"] for v in f["visuals"] if v.get("central")), None)
        if lead and _state(dec, f"C:v:{lead[1]['id']}@{lead[0]['beat']}") != "rejected":
            signs = {x["before_paragraph"]: x["signpost"] for x in version["plan"]["sections"]}
    live = {beat: m for beat, m, on in moves if on}
    by_n = {p["n"]: p for p in paras}
    out, done = [], set()
    for beat in _order(version["frames"], original, moves):
        own = frames[beat]["paragraphs"]
        # A heading stands before the section it opened, unless that section has moved away.
        above = [p["n"] for p in paras if p["heading"] and p["n"] < own[0] and not any(not q["heading"] and p["n"] < q["n"] < own[0] for q in paras)]
        for n in ([] if beat in live else above):
            if n not in done:
                done.add(n)
                out.append({"n": n, "text": by_n[n]["text"], "heading": True, "add": "", "moved": ""})
        for n in own:
            head = beat in live and n == own[0]
            out.append({"n": n, "text": by_n[n]["text"], "heading": False, "add": (bridges.get(n, "") if head else "") or signs.get(n, ""), "moved": live[beat]["why"] if head else ""})
    return out


def spot(result, k, visual, beat):
    """Where a visual stands: (its own paragraphs, the paragraph it follows, its marked sections when it leads C)."""
    version = result["variations"][k]
    frame = next(f for f in version["frames"] if f["beat"] == beat)
    if k == "C" and visual.get("central") and version.get("offered"):
        plan = version["plan"]
        own = {b["n"]: b["paragraphs"] for b in result["beats"]}
        return [p for x in plan["sections"] for p in own[x["beat"]]], plan["opening"][-1], [dict(x, paragraphs=own[x["beat"]]) for x in plan["sections"]]
    return list(frame["paragraphs"]), frame["paragraphs"][-1], []
