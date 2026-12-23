#!/usr/bin/env python3
"""Validate library records and design tokens against their JSON schemas.

Usage: python3 scripts/validate.py
Needs: pip install jsonschema
Also checks things a schema cannot: file name matches id, beats numbered
1..n in order, every visual id referenced by a beat exists, every visual
points at a real beat, and no visual is orphaned. Visual studies are checked by
studies.py.
"""
import json
import sys
from pathlib import Path

import studies as visual_studies
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_record(path, validator):
    rec = load(path)
    errors = [f"{e.json_path}: {e.message}" for e in validator.iter_errors(rec)]
    if errors:
        return errors
    if rec["id"] != path.stem:
        errors.append(f"id '{rec['id']}' does not match file name")
    nums = [b["n"] for b in rec["beats"]]
    if nums != list(range(1, len(nums) + 1)):
        errors.append(f"beats must be numbered 1..{len(nums)} in order, got {nums}")
    vids = [v["id"] for v in rec["visuals"]]
    if len(vids) != len(set(vids)):
        errors.append("duplicate visual ids")
    referenced = {vid for b in rec["beats"] for vid in b["visual_ids"]}
    for vid in referenced - set(vids):
        errors.append(f"beat references unknown visual {vid}")
    for v in rec["visuals"]:
        if v["beat"] not in nums:
            errors.append(f"{v['id']} points at missing beat {v['beat']}")
        elif v["id"] not in rec["beats"][v["beat"] - 1]["visual_ids"]:
            errors.append(f"{v['id']} is not listed in beat {v['beat']}")
    for w in rec["weaknesses"]:
        if "beat" in w and w["beat"] not in nums:
            errors.append(f"weakness points at missing beat {w['beat']}")
    return errors


def main():
    failed = 0
    rec_validator = Draft202012Validator(load(ROOT / "schema/reference-record.schema.json"))
    records = sorted((ROOT / "library/records").glob("*.json"))
    for path in records:
        errs = check_record(path, rec_validator)
        if errs:
            failed += 1
            print(f"FAIL {path.relative_to(ROOT)}")
            for e in errs:
                print(f"  - {e}")
    tok_validator = Draft202012Validator(load(ROOT / "schema/design-tokens.schema.json"))
    tok_errors = [f"{e.json_path}: {e.message}" for e in tok_validator.iter_errors(load(ROOT / "tokens/design-tokens.json"))]
    if tok_errors:
        failed += 1
        print("FAIL tokens/design-tokens.json")
        for e in tok_errors:
            print(f"  - {e}")
    for name in ("engine", "visual-kinds"):
        kv = Draft202012Validator(load(ROOT / f"schema/kit-{name}.schema.json"))
        kit_file = load(ROOT / f"kit/{name}.json")
        errs = [f"{e.json_path}: {e.message}" for e in kv.iter_errors(kit_file)]
        if name == "visual-kinds" and not errs:
            vocab = set(load(ROOT / "schema/reference-record.schema.json")["$defs"]["visual_type"]["enum"])
            ids = [k["id"] for g in kit_file["groups"] for k in g["kinds"]]
            errs += [f"kind {i!r} is listed twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
            errs += [f"kind {i!r} is not a visual_type in the record schema" for i in ids if i not in vocab]
        if errs:
            failed += 1
            print(f"FAIL kit/{name}.json")
            for e in errs:
                print(f"  - {e}")
    studies, bad_studies = visual_studies.run()
    failed += len(bad_studies)
    for name, errs in bad_studies.items():
        print(f"FAIL library/studies/{name}")
        for e in errs:
            print(f"  - {e}")
    print(f"{len(records)} records, {len(studies)} visual studies, 1 token file, 2 kit files checked; {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
