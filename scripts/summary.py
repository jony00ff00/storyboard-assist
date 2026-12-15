#!/usr/bin/env python3
"""Print library coverage: records per archetype, the beat-function order of
each record (to read off archetype templates), and visual-role counts.

Usage: python3 scripts/summary.py
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_EXAMPLES = 3

records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "library/records").glob("*.json"))]
by_arch = defaultdict(list)
for r in records:
    by_arch[r["archetype"]["main"]].append(r)
    if "secondary" in r["archetype"]:
        by_arch[r["archetype"]["secondary"]].append(r)

print(f"{len(records)} records\n")
for arch, recs in sorted(by_arch.items()):
    mains = sum(1 for r in recs if r["archetype"]["main"] == arch)
    flag = "" if mains >= MIN_EXAMPLES else f"   <- fewer than {MIN_EXAMPLES} main examples"
    print(f"{arch}: {mains} main, {len(recs) - mains} secondary{flag}")
    for r in recs:
        order = " > ".join(b["function"] for b in r["beats"])
        print(f"    {r['id']}: {order}")
roles = Counter(v["role"] for r in records for v in r["visuals"])
print("\nvisual roles:", ", ".join(f"{k} {v}" for k, v in roles.most_common()))
print("variation models:", ", ".join(f"{k} {v}" for k, v in sorted(Counter(r['variation_model'] for r in records).items())))
