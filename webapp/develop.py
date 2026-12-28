"""Develop a suggested visual inside its storyboard.

A piece of work belongs to one visual, one option and one version, and is saved
after every change, so closing the page or losing the connection loses at most
the answer that was on its way. The browser asks Claude; this only prepares the
requests and reads the answers (single_visual/parts.py).
"""
import re

from single_visual import develop, draw, pack, parts
from single_visual.model import text_view
from storyboard import figures
from storyboard.reading import blocks, spot

KEY = re.compile(r"([ABC]):v:(\w+)@(\d+)")


def _find(result, key):
    m = KEY.fullmatch(key)
    if not m:
        raise KeyError("no such visual")
    k, vid, beat = m.group(1), m.group(2), int(m.group(3))
    for f in result["variations"][k]["frames"]:
        for v in f["visuals"]:
            if v["id"] == vid and f["beat"] == beat:
                return k, v, beat
    raise KeyError("no such visual")


def options(visual):
    return visual.get("options") or [visual]


def setting(result, decisions, key, opt, media=lambda r: None):
    """Where the visual stands, as single_visual/develop.py wants it. None for a kind that cannot be developed yet."""
    k, visual, beat = _find(result, key)
    o = options(visual)[opt] if opt < len(options(visual)) else visual
    if o["type"] not in develop.KINDS:
        return None
    own, after, sections = spot(result, k, visual, beat)
    plan = result["variations"]["C"].get("plan") or {}
    refs = [dict(r, media=media(r)) for r in o.get("references") or visual.get("references") or []]
    return {"k": k, "title": result["article"]["title"] or "Untitled article", "blocks": _body(result, k, decisions), "kind": develop.KINDS[o["type"]],
            "scroll": (o.get("form") or visual["form"]) == "scroll-driven", "own": own, "after": after, "sections": sections, "shows": o.get("shows") or visual["shows"],
            "references": refs, "markers": [x["marker"] for x in plan.get("sections", [])] if k == "C" else []}


def _body(result, k, decisions):
    """The version's paragraphs, without a first line that only repeats the headline."""
    found = blocks(result, k, decisions)
    first = result["article"]["paragraphs"][0]
    if first["heading"] and first["text"] == result["article"]["title"]:
        found = [b for b in found if b["n"] != first["n"]]
    return found


def gather(result, where):
    prose = [(p["n"], p["text"]) for p in result["article"]["paragraphs"] if not p["heading"]]
    found = figures.gather(prose, [x for b in result["beats"] for x in b["people"]], [x for b in result["beats"] for x in b["places"]])
    return figures.choose(found, where["kind"], where["own"])


def _number(value, low, high):
    try:
        value = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return value if low <= value <= high else None


def edited(old, new):
    """The writer's list of facts. A value they changed is marked as theirs."""
    was, out = {f["id"]: f for f in old}, []
    for i, x in enumerate(new[:300]):
        f = dict(was.get(x.get("id")) or {"id": str(x.get("id") or f"w{i}")[:12], "kind": "place" if x.get("kind") == "place" else "number", "by": "writer", "p": None, "source": "", "unit": "", "shown": "", "year": None})
        f |= {"on": bool(x.get("on")), "label": re.sub(r"\s+", " ", str(x.get("label") or f.get("label") or "")).strip()[:40] or "No name"}
        if f["kind"] == "number":
            value = _number(x.get("value"), -1e15, 1e15)
            if value != f.get("value"):
                f |= {"value": value, "shown": "", "by": "writer"}
            f["unit"] = str(x.get("unit") if x.get("unit") is not None else f.get("unit") or "")[:30]
        else:
            lon, lat = _number(x.get("lon"), -180, 180), _number(x.get("lat"), -85, 85)
            if "lon" not in f and lon is None:  # A place the writer typed: the base map may know it.
                at = figures.locate(f["label"])
                lon, lat, f["sort"] = (at[0], at[1], at[2]) if at else (None, None, "place")
            f |= {"lon": lon, "lat": lat}
            f.setdefault("sort", "place")
        out.append(f)
    return out


def make(where, work):
    """(description or None, what was left out)."""
    stop = develop.suits(work["facts"], where["kind"])
    if stop and stop["stop"]:
        return None, []
    return develop.settled(where, work)


def view(where, work, visual, opt):
    """Everything the screen shows for one visual."""
    desc, left = make(where, work)
    suits = develop.suits(work["facts"], where["kind"])
    others = [{"i": i, "type": o["type"]} for i, o in enumerate(options(visual)) if i != opt and o["type"] in develop.KINDS]
    asked = work.get("asked", {})
    rows = []
    for name in parts.due(where, desc):
        a = asked.get(name, {})
        if name == "facts" and work.get("touched") and a.get("state") != "done":
            continue  # The writer has chosen the facts; Claude does not choose them again.
        rows.append({"id": name, "name": parts.PARTS[name][0], "state": a.get("state", "waiting"), "left": a.get("left", []), "why": a.get("why", ""),
                     "old": a.get("state") == "done" and name != "facts" and a.get("rev", 0) != work.get("rev", 0)})
    # Beside the facts the mock-up has less room, so its side column of references starts at a smaller width.
    page = pack.page(desc, develop.clips(where)).replace("min-width:1100px", "min-width:820px").replace("max-width:1099px", "max-width:819px") if desc else None
    return {"kind": where["kind"], "kindName": develop.NAMES[where["kind"]], "version": where["k"], "facts": work["facts"], "suits": suits, "others": others,
            "scrollLost": bool(where["scroll"] and desc and not desc["scroll"]), "page": page, "left": left,
            "title": desc["title"] if desc else "", "parts": rows, "begun": bool(asked), "fits": (work.get("words") or {}).get("fits"),
            "fit": [dict(c, i=i, marked=pack.marked(develop.choices.parts(c["old"], c["new"]))) for i, c in enumerate(work.get("fit") or [])],
            "fitAsked": asked.get("fit"), "said": (asked.get("wish") or {}), "used": bool(work.get("used")), "clips": develop.clips(where)}


def placed(desc, where, work):
    """The developed visual as the storyboard shows it, in place of the sketch."""
    passage = [s for s in desc["sentences"] if s["step"] and "after" not in s]
    covered = []
    for s in passage:  # The paragraphs the scroll reads out, so the storyboard does not print them twice.
        words = text_view(s["parts"], "original").strip()
        n = next((b["n"] for b in where["blocks"] if words and words in b["text"]), None)
        if n is not None and n not in covered:
            covered.append(n)
    fit = {}
    for c in work.get("fit") or []:
        block = next((b for b in where["blocks"] if b["n"] == c["p"]), None)
        if c.get("state") != "rejected" and where["k"] != "A" and block and c["p"] not in covered:
            fit.setdefault(str(c["p"]), [block["text"]])
            now = []
            for piece in fit[str(c["p"])]:
                if isinstance(piece, str) and c["old"] in piece:
                    before, after = piece.split(c["old"], 1)
                    now += [x for x in (before, *develop.choices.parts(c["old"], c["new"]), after) if x]
                else:
                    now.append(piece)
            fit[str(c["p"])] = now
    steps = [{"n": s["n"], "label": s["label"], "parts": next(x["parts"] for x in desc["sentences"] if x["step"] == s["n"]), "drawing": draw.drawing(desc, s["n"], "wide") if desc["scroll"] else ""} for s in desc["steps"]]
    return {"title": desc["title"], "caption": desc.get("caption", ""), "scroll": desc["scroll"], "wide": draw.drawing(desc, 1, "wide", 'class="wide"'), "phone": draw.drawing(desc, 1, "phone", 'class="phone"'),
            "describe": [s["describe"] for s in desc["steps"]], "steps": steps, "covered": covered, "fit": fit}


class Developing:
    """The server's side, one method for each thing the screen does."""

    def __init__(self, app):
        self.app = app

    def _open(self, sid, body):
        sb = self.app.store.storyboard(sid)
        if not sb:
            raise KeyError("storyboard not found")
        key, opt = body["key"], int(body.get("opt") or 0)
        where = setting(sb["result"], self.app.store.decisions(sid), key, opt, self.app._ref_media)
        if where is None:
            raise ValueError("this kind of visual cannot be developed yet")
        work = self.app.store.developed(sid).get(f"{key}#{opt}")
        if work is None:
            work = {"facts": gather(sb["result"], where), "rev": 0}
        return sb["result"], where, work, _find(sb["result"], key)[1], f"{key}#{opt}", opt

    def do(self, sid, body):
        result, where, work, visual, saved, opt = self._open(sid, body)
        what, extra = body.get("do", "open"), {}
        asked = work.setdefault("asked", {})
        if what == "facts":
            work |= {"facts": edited(work["facts"], body["facts"]), "rev": work.get("rev", 0) + 1, "touched": True}
        elif what == "again":
            work |= {"facts": gather(result, where), "rev": work.get("rev", 0) + 1, "touched": False}
        elif what == "request":
            desc, _ = make(where, work)
            extra["spec"] = parts.request(body["part"], where, work, desc, str(body.get("wish") or "")[:1000])
            asked[body["part"]] = {**asked.get(body["part"], {}), "state": "asking"}
        elif what == "answer":
            got, left = parts.take(body["part"], where, work, body.get("answer"))
            state = "done" if got else "failed"
            if got:
                if "facts" in got:
                    work |= {"facts": got["facts"], "rev": work.get("rev", 0) + 1}
                work["words"] = {**(work.get("words") or {}), **got.get("words", {})}
                if "fit" in got:
                    work["fit"] = got["fit"]
            asked[body["part"]] = {"state": state, "left": left, "why": "" if got else left[0], "said": (got or {}).get("said", ""), "rev": work.get("rev", 0)}
        elif what == "failed":
            asked[body["part"]] = {**asked.get(body["part"], {}), "state": "failed", "why": str(body.get("why") or "Claude did not answer.")[:300], "left": []}
        elif what == "fit":
            work["fit"][int(body["i"])]["state"] = body["state"] if body["state"] in ("accepted", "rejected") else "open"
        elif what == "use":
            work["used"] = bool(body["on"])
            k, vid = body["key"].split(":v:")
            chosen = self.app.store.decisions(sid).get(f"{k}:o:{vid}", {}).get("note") or "0"
            if work["used"] and chosen != str(opt):  # The storyboard shows the option that was developed.
                self.app.store.decide(sid, f"{k}:o:{vid}", "accepted", str(opt))
        elif what == "pack":
            desc, _ = make(where, work)
            if not desc:
                raise ValueError("there is no drawing to pack yet")
            name = re.sub(r"[^a-z0-9]+", "-", desc["title"].lower()).strip("-")[:60] or "visual"
            return {"zip": pack.zipped(desc, develop.clips(where), body.get("media") or {}), "name": f"{name}-pack.zip"}
        elif what != "open":
            raise ValueError("unknown request")
        if what != "open":
            self.app.store.save_developed(sid, saved, work)
        return {**view(where, work, visual, opt), **extra}

    def shown(self, sid, result, decisions):
        """{key#option: the drawing} for every developed visual the writer put in the storyboard."""
        out = {}
        for saved, work in self.app.store.developed(sid).items():
            if not work.get("used"):
                continue
            key, opt = saved.rsplit("#", 1)
            try:
                where = setting(result, decisions, key, int(opt), self.app._ref_media)
                desc = make(where, work)[0] if where else None
            except (KeyError, StopIteration, ValueError):
                desc = None  # The sketch stays when the storyboard has changed under it.
            if desc:
                out[saved] = placed(desc, where, work)
        return out
