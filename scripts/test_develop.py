#!/usr/bin/env python3
"""Test developing a suggested visual: the facts match the article, every version
that can be drawn passes the checks and the schema, version A keeps its text,
and a broken answer from Claude costs only its own part.

  python3 scripts/test_develop.py [--captures FOLDER]

--captures also builds every suggestion for the development articles in eval/captures.json.
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from single_visual import develop, pack, parts  # noqa: E402
from single_visual.check import check  # noqa: E402
from single_visual.model import text_view  # noqa: E402
from storyboard import figures  # noqa: E402
from storyboard.pipeline import run  # noqa: E402
from webapp import develop as web  # noqa: E402
from webapp.server import App  # noqa: E402

fails = []


def ok(cond, what):
    if not cond:
        fails.append(what)
        print("FAIL", what)


def sample(name):
    return (ROOT / f"examples/{name}.txt").read_text(encoding="utf-8")


def each(result):
    """(version, key, option, setting) for every suggestion that can be developed."""
    for k, version in result["variations"].items():
        for f in version["frames"]:
            for v in f["visuals"]:
                for i, _ in enumerate([] if v["continues"] else web.options(v)):
                    where = web.setting(result, {}, f"{k}:v:{v['id']}@{f['beat']}", i)
                    if where:
                        yield k, f"{k}:v:{v['id']}@{f['beat']}", i, where


def facts():
    want = {
        "long-way-round": {("2020", 18830, "ships"), ("2021", 20694, "ships"), ("2022", 23851, "ships"), ("2023", 26434, "ships"), ("2024", 13213, "ships"), ("2025", 12758, "ships"),
                           ("Suez Canal", 10600, "nautical miles"), ("Cape of Good Hope", 13800, "nautical miles"), ("Suez Canal", 27, "days"), ("Cape of Good Hope", 35, "days")},
        "sample-article": {("1995", 23, "routes"), ("2005", 310000, "trips"), ("2025", 41000, "trips"), ("2010", 112, "passengers"), ("Now", 9, "passengers"), ("Now", 68, "%")},
        "up-to-the-lake": {("Average", 2e8, "litres")},
    }
    for name, expected in want.items():
        prose = [(p["n"], p["text"]) for p in run(sample(name))["article"]["paragraphs"] if not p["heading"]]
        got = figures.gather(prose)
        found = {(f["label"], f["value"], f["unit"]) for f in got if f["kind"] == "number"}
        ok(expected <= found, f"{name}: missing {expected - found}")
        ok(all(f["source"] in dict(prose)[f["p"]] for f in got), f"{name}: a fact without its sentence")
    places = {f["label"] for f in figures.gather([(1, sample("long-way-round"))]) if f["kind"] == "place" and f["lon"] is not None}
    ok({"Shanghai", "Rotterdam", "Suez Canal", "Cape of Good Hope", "Red Sea", "Strait of Malacca"} <= places, f"places: {places}")


def builds(result, name):
    drawn = 0
    for k, key, i, where in each(result):
        work = {"facts": web.gather(result, where)}
        stop = develop.suits(work["facts"], where["kind"])
        if stop and stop["stop"]:
            continue
        desc = develop._build(where, work, {}, [])
        problems = check(desc)
        ok(not problems, f"{name} {key}#{i}: {problems[:2]}")
        for make in (pack.page, pack.print_page, pack.passage, pack.data):
            make(desc)
        shown = web.placed(desc, where, work)
        if k == "A":
            ok(all(text_view(s["parts"], "original") == text_view(s["parts"], "proposed") for s in desc["sentences"]) and not shown["fit"], f"{name} {key}: version A changed text")
        covered = "".join(b["text"] for b in where["blocks"] if b["n"] in shown["covered"])
        read = "".join(text_view(s["parts"], "original") for s in shown["steps"])
        ok(not shown["covered"] or "".join(covered.split()) == "".join(read.split()), f"{name} {key}: the scroll does not read out its paragraphs whole")
        drawn += 1
    return drawn


GOOD = {
    "words": {"title": "Three record years, then a fall by half", "point": "The count grew for three years and then fell by half.", "caption": "Ships through the canal each year.", "source": "Source: Suez Canal Authority",
              "highlight": [], "notes": [], "fits": {"suits": True, "why": "", "better": ""}},
    "steps": {"steps": [{"n": 1, "label": "Three years of growth"}, {"n": 2, "label": "The fall"}, {"n": 3, "label": "And again"}]},
    "desk": {"desk": [{"target": "Line", "must_stay": "It starts at zero.", "open": "Its weight."}], "questions": [], "phone": "The same line, narrower."},
    "fit": {"changes": [{"p": 99, "old": "In 2025 it slipped again, to 12,758.", "new": "In 2025 it slipped again.", "why": "The figure is on the line."}]},
}


def answers():
    """Through the app's own calls, as the browser makes them."""
    with tempfile.TemporaryDirectory() as tmp:
        app = App(tmp)
        sid = app.make({"kind": "text", "text": sample("long-way-round")})["id"]
        result = app.store.storyboard(sid)["result"]
        line = {k: next((key, i) for kk, key, i, w in each(result) if kk == k and w["kind"] == "line-chart" and w["scroll"]) for k in "ABC"}

        def do(k, **body):
            key, opt = line[k]
            return app.developing.do(sid, {"key": key, "opt": opt, **body})

        first = do("A")
        ok(first["page"] and not first["begun"], "a plain drawing stands before Claude is asked")
        spec = do("A", do="request", part="words")["spec"]
        ok("18,830" in spec["user"] and spec["schema"]["required"] and spec["model"].startswith("claude-"), "the request holds the article and the answer's shape")
        ids = {f["label"]: f["id"] for f in first["facts"] if f["on"]}
        good = copy.deepcopy(GOOD["words"])
        good["highlight"], good["notes"] = [ids["2024"]], [{"fact": ids["2024"], "text": "Ships came under attack"}]
        v = do("A", do="answer", part="words", answer=good)
        ok(v["title"] == good["title"] and "Ships came under attack" in v["page"], "a good answer is used")
        for bad in (None, [], "no", {}, {"title": 5}, {"title": None, "notes": "x", "highlight": 3}, {"notes": [None]}):
            v = do("A", do="answer", part="words", answer=bad)
            ok(v["page"] and v["title"], f"a broken answer costs the drawing: {bad!r}")
        ok(next(p for p in v["parts"] if p["id"] == "words")["state"] == "failed" and v["title"] == good["title"], "a failed part keeps what was there and says so")
        half = copy.deepcopy(good)
        half["title"], half["source"] = "Down by 77,777 ships", "Source: Lloyd's Register"
        v = do("A", do="answer", part="words", answer=half)
        left = " ".join(next(p for p in v["parts"] if p["id"] == "words")["left"])
        ok("77,777" not in v["page"] and "77777" in left.replace(",", "") and "Lloyd" not in v["page"], f"an invented figure or source is left out: {left}")
        v = do("A", do="answer", part="steps", answer=GOOD["steps"])
        ok("Three years of growth" in v["page"], "step labels are used")
        ok("It starts at zero." in do("A", do="answer", part="desk", answer=GOOD["desk"])["page"], "desk notes are used")
        v = do("A", do="failed", part="desk", why="Your Claude usage limit was reached.")
        ok(next(p for p in v["parts"] if p["id"] == "desk")["why"].startswith("Your Claude") and "It starts at zero." in v["page"], "a lost answer is named and the old one kept")

        # Facts: Claude's own additions must be in the article; the writer's need not be.
        missed = {"quote": "blocked the canal for six days in March 2021", "label": "Ever Given", "value": 6, "shown": "", "unit": "days", "longitude": None, "latitude": None}
        use = list(ids.values())
        v = do("A", do="answer", part="facts", answer={"use": use, "labels": [], "missed": [dict(missed, value=9)]})
        ok([f["id"] for f in v["facts"] if f["on"]] == use, "a figure the article does not give is left out")
        v = do("A", do="answer", part="facts", answer={"use": [use[0]], "labels": [], "missed": []})
        ok(sum(f["on"] for f in v["facts"]) == 6, "a choice that cannot be drawn is not taken")
        mine = [dict(f, value="26,000") if f["label"] == "2023" else f for f in v["facts"]] + [{"id": "w1", "kind": "number", "label": "2026", "value": "11000", "unit": "ships", "on": True}]
        v = do("A", do="facts", facts=mine)
        ok("26,000" in v["page"] and "11,000" in v["page"] and "Figures you gave" in v["page"], "the writer's figures are drawn and a question names them")
        ok(all(p["old"] for p in v["parts"] if p["state"] == "done" and p["id"] in ("words", "steps")), "words written before the facts changed are marked")
        v = do("A", do="facts", facts=[dict(f, on=False) for f in v["facts"]])
        ok(v["suits"]["stop"] and not v["page"], "no facts: the screen says what is needed")
        ok(do("A", do="again")["page"], "the facts can be found again")

        # Text: never in A, and in B and C only what the writer has not rejected.
        do("A", do="answer", part="fit", answer=GOOD["fit"])
        ok("slipped again.</ins>" not in do("A")["page"], "version A never takes a text change")
        for k in "BC":
            v = do(k, do="answer", part="fit", answer=GOOD["fit"])
            ok(len(v["fit"]) == 1 and v["fit"][0]["p"] != 99, f"{k}: a change with a wrong paragraph number finds its sentence: {v['fitAsked']}")
            bad = do(k, do="answer", part="fit", answer={"changes": [GOOD["fit"]["changes"][0], {"p": 6, "old": "Words nobody wrote.", "new": "x", "why": ""}, {"p": 5, "old": "From 2020 the canal got busier every year.", "new": "It rose by 9,999 ships.", "why": ""}]})
            ok(len(bad["fit"]) == 1 and len(bad["fitAsked"]["left"]) == 2, f"{k}: a bad change is left out, the good one stays")
            do(k, do="use", on=True)
            shown = app.payload(sid)["developed"][f"{line[k][0]}#{line[k][1]}"]
            cut = any("cut" in p for s in shown["steps"] for p in s["parts"] if isinstance(p, dict))
            ok(cut, f"{k}: the change is marked in the storyboard")
            do(k, do="fit", i=0, state="rejected")
            shown = app.payload(sid)["developed"][f"{line[k][0]}#{line[k][1]}"]
            ok(not any("cut" in p for s in shown["steps"] for p in s["parts"] if isinstance(p, dict)), f"{k}: a rejected change leaves the text alone")
        from webapp.server import call
        do("A", do="use", on=True)
        html = call(app, "GET", f"/api/storyboards/{sid}/export.html").text()
        ok(html.count("class='dev devscroll'") == 3 and "addEventListener('scroll'" in html, "the export holds the developed scrolls")
        ok(html.count("In 2025 it slipped again, to 12,758.") == 3, "the export prints a covered paragraph once in each version")
        z = do("A", do="pack", media={})
        ok(len(z["zip"]) > 1000 and z["name"].endswith("-pack.zip"), "the desk pack is made")
        app.store.delete_storyboard(sid)
        ok(not app.store.developed(sid), "deleting a storyboard deletes what was developed in it")


def routes():
    result = run(sample("long-way-round"))
    k, key, i, where = next(x for x in each(result) if x[3]["kind"] == "map")
    work = {"facts": web.gather(result, where)}
    sea = {"from": "Suez Canal", "to": "Red Sea", "path": [[33.8, 27.5], [36.5, 23.5]], "narrow": [[32.5, 30], [33.5, 28]]}
    got, left = parts.take("routes", where, work, {"routes": [sea, {"from": "Rotterdam", "to": "Shanghai", "path": [[60, 45]], "narrow": []}, {"from": "Oz", "to": "Shanghai", "path": [], "narrow": []}]})
    ok(len(got["words"]["routes"]) == 1 and len(left) == 2, f"routes over land or to nowhere are left out: {left}")
    desc, dropped = develop.settled(where, {**work, "words": got["words"]})
    ok(not dropped and any(p["draw"] == "route" for p in desc["parts"]), f"a sea route is drawn {dropped}")


def main():
    facts()
    n = sum(builds(run(sample(name)), name) for name in ("long-way-round", "sample-article", "up-to-the-lake"))
    answers()
    routes()
    if "--captures" in sys.argv:
        folder = Path(sys.argv[sys.argv.index("--captures") + 1])
        for x in json.loads((ROOT / "eval/captures.json").read_text(encoding="utf-8"))["captures"].values():
            if x["set"] == "dev" and (folder / x["path"]).exists():
                n += builds(run((folder / x["path"]).read_text(encoding="utf-8")), x["path"])
    print(f"develop: {f'{len(fails)} failed' if fails else 'all checks passed'}, {n} drawings built")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
