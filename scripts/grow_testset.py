#!/usr/bin/env python3
"""Stage 5: add newly captured articles to the leave-one-out test set.

Every library record with a saved text capture (article-reads/<id>/text.txt)
that is not yet in eval/captures.json is added. One in three goes to the
frozen holdout, chosen by a hash of the record id so the split never depends
on how the article scores:  int(sha1(id), 16) % 3 == 0  ->  holdout.
Records already in the set keep their place.

  python3 scripts/grow_testset.py --captures /mnt/project-files/article-reads [--dry-run]

Then re-run scripts/leave_one_out.py and add a row to eval/RESULTS.md.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard.library import Library  # noqa: E402


def split_for(rid):
    return "holdout" if int(hashlib.sha1(rid.encode()).hexdigest(), 16) % 3 == 0 else "dev"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captures", required=True)
    ap.add_argument("--manifest", default=str(ROOT / "eval" / "captures.json"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    path = Path(a.manifest)
    m = json.loads(path.read_text())
    added = []
    for r in Library().records:
        rid = r["id"]
        if rid in m["captures"]:
            continue
        cap = Path(a.captures) / rid / "text.txt"
        if not cap.exists():
            continue
        m["captures"][rid] = {"path": f"{rid}/text.txt", "set": split_for(rid)}
        m.get("no_capture", {}).pop(rid, None)
        added.append((rid, m["captures"][rid]["set"], r["archetype"]["main"]))
    for rid, s, arch in added:
        print(f"{rid}: {s} ({arch})")
    n = len(m["captures"])
    h = sum(c["set"] == "holdout" for c in m["captures"].values())
    print(f"{len(added)} added; set now {n} ({n - h} dev, {h} holdout)")
    if added and not a.dry_run:
        path.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
