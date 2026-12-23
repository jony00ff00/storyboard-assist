#!/usr/bin/env python3
"""Check the visual studies and report what they show.

Usage: python3 scripts/studies.py [--captures FOLDER]

Checks each file in library/studies/ against its schema, its library record and
the list of prose moves. With --captures (the project's article-reads/ folder)
it also checks that every quote is in the captured article. Then prints how
many studies show each purpose, and the words per step.
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def plain(text):
    """Text with quote marks, dashes and spacing evened out, for comparing."""
    text = re.sub(r"[‘’“”«»\"'`]", "", text)
    return re.sub(r"[\s–—-]+", " ", text).lower()


def families():
    """Visual kind -> study family, following the groups in the kit."""
    names = ["photo", "chart", "map", "diagram", "text-card", "interactive"]
    groups = load(ROOT / "kit/visual-kinds.json")["groups"]
    return {k["id"]: name for name, g in zip(names, groups, strict=True) for k in g["kinds"]}


def check(path, study, purposes, sets, captures):
    record_path = ROOT / f"library/records/{study['record']}.json"
    if not record_path.exists():
        return [f"no record {study['record']}"]
    errors = []
    if path.stem != f"{study['record']}--{study['visual']}":
        errors.append("file name does not match record and visual")
    visual = next((v for v in load(record_path)["visuals"] if v["id"] == study["visual"]), None)
    if visual is None:
        return errors + [f"record has no visual {study['visual']}"]
    if families()[visual["type"]] != study["family"]:
        errors.append(f"family should be {families()[visual['type']]} for a {visual['type']}")
    if sets.get(study["record"], {}).get("set") == "holdout":
        errors.append("record is in the holdout set, which must stay unread")
    numbers = [s["n"] for s in study["steps"]]
    if numbers != list(range(1, len(numbers) + 1)):
        errors.append(f"steps must be numbered from 1 in order, got {numbers}")
    for step in study["steps"]:
        errors += [f"step {step['n']}: unknown purpose {p}" for p in step["purposes"] if p not in purposes]
        if (step["n"] == 1) != (step["change"] is None):
            errors.append(f"step {step['n']}: only the first step has no change")
    if study["clip_moments"] and "clip" not in visual:
        errors.append("clip moments, but the record has no clip")
    for m in study["clip_moments"]:
        if m["step"] not in numbers or m["end"] <= m["start"]:
            errors.append(f"bad clip moment at step {m['step']}")
    if captures:
        text = plain((captures / sets[study["record"]]["path"]).read_text(encoding="utf-8"))
        errors += [f"step {s['n']}: quote is not in the article" for s in study["steps"]
                   if s["quote"] and s.get("quote_from") != "clip" and plain(s["quote"]) not in text]
    return errors


def run(captures=None):
    """All studies, and the errors in each by file name."""
    validator = Draft202012Validator(load(ROOT / "schema/visual-study.schema.json"))
    purposes = {p["id"] for p in load(ROOT / "library/prose-moves.json")["purposes"]}
    sets = load(ROOT / "eval/captures.json")["captures"]
    studies, failures = [], {}
    for path in sorted((ROOT / "library/studies").glob("*.json")):
        study = load(path)
        errors = [f"{e.json_path}: {e.message}" for e in validator.iter_errors(study)]
        errors = errors or check(path, study, purposes, sets, captures)
        if errors:
            failures[path.name] = errors
        studies.append(study)
    return studies, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--captures", type=Path)
    studies, failures = run(parser.parse_args().captures)
    for name, errors in failures.items():
        print(f"FAIL {name}")
        for error in errors:
            print(f"  - {error}")
    if failures:
        return 1
    print(f"{len(studies)} studies OK\n\nPurpose: studies that show it")
    for p in load(ROOT / "library/prose-moves.json")["purposes"]:
        n = sum(any(p["id"] in s["purposes"] for s in study["steps"]) for study in studies)
        print(f"  {n:2}  {p['label']}" + ("  (not seen yet)" if n == 0 else ""))
    words = [s["words"] for study in studies if len(study["steps"]) > 1 for s in study["steps"]]
    print(f"\nWords per step, {len(words)} steps in stepped visuals: median {statistics.median(words):g}, "
          f"from {min(words)} to {max(words)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
