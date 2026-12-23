"""Check a visual description and make its handoff pack.

Usage: python3 -m single_visual FOLDER [--check]

FOLDER holds description.json and a refs/ folder with the reference clips. The
pack is written beside them. --check only checks. Needs jsonschema; the PDF
also needs Node with Playwright, and is skipped without them.
"""
import argparse
import sys
from pathlib import Path

from .check import check
from .model import load
from .pack import write


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    desc = load(args.folder / "description.json")
    problems = check(desc, args.folder)
    for problem in problems:
        print(f"PROBLEM {problem}")
    if problems:
        return 1
    print(f"checked: {len(desc['facts'])} facts, {len(desc['sentences'])} sentences, {len(desc['steps'])} steps")
    if not args.check:
        files, pdf = write(desc, args.folder)
        print("wrote " + ", ".join(files) + ("" if pdf else " (no PDF: Node with Playwright was not found)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
