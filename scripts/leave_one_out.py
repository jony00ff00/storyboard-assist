#!/usr/bin/env python3
"""Run the leave-one-out reconstruction test and print the results.

Usage:
  python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads [--only id ...] [--json out.json] [--outputs dir] [--show-holdout]

Per article, in the variation the record says the piece models:
  story type   the engine's main archetype equals the record's
  top recall   share of the publisher's 5 most prominent visuals matched by a
               suggestion with the same role within one section
  precision    share of the engine's suggestions (each visual once) that match
               any of the publisher's visuals
  kind         share of matched pairs where the publisher's kind of visual is
               among the suggestion's options
  bare         longest run of text with no visual, as a share of the article
               (engine / publisher, when the record is measured)
Pass: story type right, top recall >= 0.6 and precision >= 0.5.

The holdout set is frozen: by default only its totals are printed, so the
rules are not tuned to its articles. --show-holdout prints its rows too.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard.evaluate import PASS_PRECISION, PASS_RECALL, evaluate  # noqa: E402


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


def summary(rows):
    n = len(rows)
    v = [r["v2"] for r in rows]
    sp = [x["spacing_ok"] for x in v if x["spacing_ok"] is not None]
    return (f"{sum(r['pass'] for r in rows)}/{n} pass, story type {sum(r['archetype_ok'] for r in rows)}/{n}, "
            f"top recall {mean([x['top_recall'] for x in v]):.2f}, precision {mean([x['precision'] for x in v]):.2f}, "
            f"kind in options {mean([x['kind_in_options'] for x in v]):.2f}, spacing ok {sum(sp)}/{len(sp)}"
            f" (old test: {sum(r['pass_old'] for r in rows)}/{n})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captures", required=True, help="folder holding the article-reads captures")
    ap.add_argument("--manifest", default=str(ROOT / "eval" / "captures.json"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--json", help="write full results here")
    ap.add_argument("--outputs", help="also write each article's storyboard JSON here")
    ap.add_argument("--show-holdout", action="store_true")
    ap.add_argument("--hints", help="folder of Claude hints per record (scripts/model_eval.py); runs the engine with them")
    a = ap.parse_args()
    res = [r for r in evaluate(a.captures, a.manifest, only=a.only, out_dir=a.outputs, hints_dir=a.hints)]
    errs = [r for r in res if "error" in r]
    res = [r for r in res if "error" not in r]
    print(f"{'record':36} {'set':8} {'story type (got)':30} {'var':3} {'top':>5} {'prec':>5} {'kind':>5} {'bare':>10} {'sugg':>4} {'real':>4}  pass")
    for r in res:
        if r["set"] == "holdout" and not a.show_holdout:
            continue
        v = r["v2"]
        arch = ("ok " if r["archetype_ok"] else ("~  " if r["archetype_partial"] else "no ")) + r["archetype_got"]
        bare = f"{v['bare_engine']:.2f}/{v['bare_publisher']:.2f}" if v["bare_publisher"] is not None else f"{v['bare_engine']:.2f}/-"
        kind = f"{v['kind_in_options']:.2f}" if v["kind_in_options"] is not None else "  -"
        print(f"{r['record'][:36]:36} {r['set']:8} {arch[:30]:30} {r['variation_compared']:3} {v['top_recall']:5.2f} {v['precision']:5.2f} {kind:>5} {bare:>10} {v['suggested']:4d} {v['real']:4d}  {'PASS' if r['pass'] else '-'}")
    for e in errs:
        print(f"{e['record']:36} ERROR {e['error']}")
    for s in ("dev", "holdout"):
        sub = [r for r in res if r["set"] == s]
        if sub:
            print(f"{s}: {summary(sub)}")
    print(f"all: {summary(res)}  (pass = story type right, top recall >= {PASS_RECALL}, precision >= {PASS_PRECISION})")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
