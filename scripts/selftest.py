#!/usr/bin/env python3
"""Quick self-test: run the engine on the sample article and check the rules
the plan says must never break. No network, no captures needed.

Usage: python3 scripts/selftest.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard.html import render_html  # noqa: E402
from storyboard.library import ARCHETYPES, ROLES, VISUAL_TYPES, Library  # noqa: E402
from storyboard.pipeline import run  # noqa: E402


def main():
    text = (ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8")
    lib = Library()
    out = run(text, locked=[1, 2], lib=lib)
    fails = []
    ok = lambda cond, msg: None if cond else fails.append(msg)  # noqa: E731
    ok(out["archetype"]["main"] in ARCHETYPES, "archetype not in vocabulary")
    ok(set(out["variations"]) == {"A", "B", "C"}, "missing a variation")
    prose = sorted(p["n"] for p in out["article"]["paragraphs"] if not p["heading"])
    original = [p for b in out["beats"] for p in b["paragraphs"]]
    for k, v in out["variations"].items():
        seen = [p for f in v["frames"] for p in f["paragraphs"]]
        ok(sorted(seen) == prose, f"{k}: paragraphs missing or repeated")
        ok(not v["check"]["problems"], f"{k}: rule problems {v['check']['problems']}")
        for f in v["frames"]:
            for vis in f["visuals"]:
                ok(vis["role"] in ROLES, f"{k}: bad role {vis['role']}")
                ok(vis["type"] in VISUAL_TYPES, f"{k}: bad visual type {vis['type']}")
        for i in (1, 2):
            ok(seen.index(i) == original.index(i), f"{k}: locked paragraph {i} moved")
    ok(out["variations"]["A"]["order"] == sorted(out["variations"]["A"]["order"]), "A moved text")
    # B: each beat moves at most once (a later rule must not undo an earlier
    # one), and B never rewrites text.
    from storyboard.analyse import tag_and_group  # noqa: E402
    from storyboard.ingest import ingest  # noqa: E402
    from storyboard.plan import variation_b  # noqa: E402

    from collections import Counter  # noqa: E402

    _, paras = ingest(text)
    beats, _ = tag_and_group(paras)
    # A flat opening and a big number in beat 2: B should open on beat 2 and
    # keep it there, not let the template rule carry it back to the middle.
    beats[0].feats = Counter()
    beats[1].feats["sig_number"] = 6
    order, moves, reason = variation_b(beats, [], "human-impact-investigation", lib, set())
    ok(order[0] == 2, f"B did not open on the strongest beat: {order} ({reason})")
    ok(len({m["beat"] for m in moves}) == len(moves), "B moved the same beat twice")
    if any(m["to"] == 1 for m in moves):
        ok(order[0] == next(m["beat"] for m in moves if m["to"] == 1), "B says it opens on a beat but does not")
    ok(all(f["text_guidance"] == "No change to your text." for f in out["variations"]["B"]["frames"]), "B changed text")
    C = out["variations"]["C"]
    if C["offered"]:
        P = C["plan"]
        ok(C["order"] == sorted(C["order"]), "C moved text: it keeps the writer's order")
        leads = [v for f in C["frames"] for v in f["visuals"] if v.get("lead")]
        ok(len(leads) == 1 and leads[0]["central"] and C["frames"][0]["visuals"][0] is leads[0], "C must open with exactly one lead summary visual")
        ok(len(P["sections"]) >= 2 and [x["marker"] for x in P["sections"]] == list(range(1, len(P["sections"]) + 1)), "C's marked sections are not numbered 1..n")
        ok(all(x["signpost"] for x in P["sections"]) and P["summary"]["caption"], "C is missing a summary line or a signpost")
        ok(all(v.get("marker") in {x["marker"] for x in P["sections"]} for f in C["frames"] for v in f["visuals"] if v.get("callback")), "a detail visual points at a marker C does not have")
    html = render_html(out, lib.tokens)
    ok(html.count("<svg") >= 3, "HTML strip has too few sketches")
    # Leave-one-out really removes a record.
    lib2 = Library(exclude=["hcn-rural-power"])
    ok("hcn-rural-power" not in lib2.by_id and len(lib2.records) == len(lib.records) - 1, "exclude did not remove the record")
    # The kit drives the engine: a kit with max_visuals 2 gives at most 2 visuals.
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(ROOT / "kit" / "visual-kinds.json", tmp)
        eng = json.loads((ROOT / "kit" / "engine.json").read_text(encoding="utf-8"))
        eng["values"]["max_visuals"]["value"] = 2
        Path(tmp, "engine.json").write_text(json.dumps(eng), encoding="utf-8")
        probe = "import json,sys;from storyboard.pipeline import run;o=run(open(sys.argv[1]).read());print(json.dumps(len([v for f in o['variations']['A']['frames'] for v in f['visuals']])))"
        r = subprocess.run([sys.executable, "-c", probe, str(ROOT / "examples" / "sample-article.txt")], cwd=ROOT, env={**os.environ, "SB_KIT": tmp}, capture_output=True, text=True)
        ok(r.returncode == 0 and int(r.stdout.strip() or 99) <= 2, f"kit max_visuals not applied: {r.stdout.strip()} {r.stderr[-300:]}")
    # Node CMS export: a page for A, B and C, every kept visual placed once, C's lead and signposts in C only.
    from storyboard import cms_export  # noqa: E402
    proj = cms_export.export(out, tokens=lib.tokens)
    rows = {k: [n for n in proj["graph"]["nodes"] if n["type"] == "snippet" and n["id"].startswith(k.lower() + "-")] for k in "ABC"}
    for k in "ABC":
        want = {f"{k}:v:{v['id']}@{f['beat']}" for f in out["variations"][k]["frames"] for v in f["visuals"] if not v["continues"]}
        got = [n["config"]["params"]["suggestion"] for n in rows[k] if n["config"]["params"]["suggestion"].startswith(f"{k}:v:")]
        ok(sorted(got) == sorted(want), f"Node CMS export of {k} places {sorted(got)}, expected {sorted(want)}")
    ok(sum(n["config"]["ref"]["id"] == "sb-signpost" for n in rows["C"]) == len(out["variations"]["C"]["plan"]["sections"]) and not any(n["config"]["ref"]["id"] in ("sb-summary", "sb-signpost") for n in rows["A"]), "Node CMS export: signposts and the summary belong to C only")
    # Reading the export back as if built unchanged in Node CMS: everything built, nothing taken out.
    from storyboard import cms_feedback  # noqa: E402
    fb_rows, fb_dec = cms_feedback.read_back(out, proj, lib.tokens)
    ok(fb_rows and all(r["status"] == "built" for r in fb_rows) and all(d["state"] == "accepted" for d in fb_dec.values()), f"Node CMS read-back of an unchanged export: {[r for r in fb_rows if r['status'] != 'built'][:3]}")
    # The kit's generated files (snippets, tokens.css, snippet names) are up to date and the snippets are valid.
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_kit.py"), "--check"], capture_output=True, text=True)
    ok(r.returncode == 0, f"kit: {r.stdout.strip()}")
    if fails:
        print("FAIL\n  " + "\n  ".join(fails))
        sys.exit(1)
    print(f"ok: {len(out['beats'])} beats, archetype {out['archetype']['main']}, variations A/B/C pass the rule checks")


if __name__ == "__main__":
    main()
