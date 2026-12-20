#!/usr/bin/env python3
"""Quick self-test: run the engine on the sample article and check the rules
the plan says must never break. No network, no captures needed.

Usage: python3 scripts/selftest.py
"""
import sys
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
    if fails:
        print("FAIL\n  " + "\n  ".join(fails))
        sys.exit(1)
    print(f"ok: {len(out['beats'])} beats, archetype {out['archetype']['main']}, variations A/B/C pass the rule checks")


if __name__ == "__main__":
    main()
