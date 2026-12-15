#!/usr/bin/env python3
"""Run the leave-one-out reconstruction test and print a table.

Usage:
  python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads [--only id ...] [--json out.json] [--outputs dir]

Pass rule (per article): the engine's main archetype equals the record's, and at
least 60% of the publisher's visuals are matched by a suggestion with the same
role within one beat, in the variation the record says the piece models.
Phase 2 is done when at least five articles pass.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard.evaluate import PASS_RECALL, evaluate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captures", required=True, help="folder holding the article-reads captures")
    ap.add_argument("--manifest", default=str(ROOT / "eval" / "captures.json"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--json", help="write full results here")
    ap.add_argument("--outputs", help="also write each article's storyboard JSON here")
    a = ap.parse_args()
    res = evaluate(a.captures, a.manifest, only=a.only, out_dir=a.outputs)
    print(f"{'record':36} {'set':8} {'archetype (got)':32} {'var':3} {'recall':>6} {'A':>5} {'B':>5} {'C':>5} {'sugg':>4} {'extra':>5}  pass")
    for r in res:
        if "error" in r:
            print(f"{r['record']:36} {r['set']:8} ERROR {r['error']}")
            continue
        v = r["by_variation"]
        m = v[r["variation_compared"]]
        arch = ("ok " if r["archetype_ok"] else ("~  " if r["archetype_partial"] else "no ")) + r["archetype_got"]
        print(
            f"{r['record']:36} {r['set']:8} {arch[:32]:32} {r['variation_compared']:3} {r['recall']:6.2f} "
            f"{v['A']['recall']:5.2f} {v['B']['recall']:5.2f} {v['C']['recall']:5.2f} {m['suggested_visuals']:4d} {m['suggestions_without_counterpart']:5d}  {'PASS' if r['pass'] else '-'}"
        )
    ok = [r for r in res if r.get("pass")]
    for s in ("dev", "holdout"):
        sub = [r for r in res if r.get("set") == s and "error" not in r]
        if sub:
            print(f"{s}: {sum(r['pass'] for r in sub)}/{len(sub)} pass, archetype {sum(r['archetype_ok'] for r in sub)}/{len(sub)}, mean recall {sum(r['recall'] for r in sub) / len(sub):.2f}")
    print(f"total: {len(ok)} pass (needs 5; recall threshold {PASS_RECALL})")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    sys.exit(0 if len(ok) >= 5 else 1)


if __name__ == "__main__":
    main()
