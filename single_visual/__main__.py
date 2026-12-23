"""Check a visual description and make its handoff pack.

Usage: python3 -m single_visual FOLDER [--check]
       python3 -m single_visual FOLDER --draft ARTICLE.txt --passage "First words" [--kind map] [--scroll | --still] [--depth stepped]

FOLDER holds description.json. The pack is written beside it, and any reference
clip that is not in refs/ yet is cut from media/reference-media/ with ffmpeg. --check only checks. Needs jsonschema; the PDF
also needs Node with Playwright, and is skipped without them.

--draft first asks Claude for description.json. ARTICLE.txt is a text file in
this repo with the headline on its first line, and --passage is how the
paragraph to work on begins. This needs `pip install anthropic` and an
Anthropic sign-in (`ant auth login`) or ANTHROPIC_API_KEY, and is billed.
"""
import argparse
import sys
from pathlib import Path

from . import draft, draw
from .check import check
from .model import load
from .pack import write
from .refs import cut


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--draft", metavar="ARTICLE")
    parser.add_argument("--passage")
    parser.add_argument("--kind", choices=draw.KINDS)
    parser.add_argument("--scroll", action="store_const", const=True)
    parser.add_argument("--still", dest="scroll", action="store_const", const=False)
    parser.add_argument("--depth", choices=draft.DEPTHS)
    args = parser.parse_args()
    if args.draft:
        if not args.passage:
            parser.error("--draft needs --passage")
        if (args.folder / "description.json").exists():
            parser.error(f"{args.folder / 'description.json'} is already there")
        failed = draft.main(args)
        if failed:
            return failed
    desc = load(args.folder / "description.json")
    problems = check(desc)
    if not problems and not args.check:
        for name in cut(desc, args.folder):
            print(f"cut reference {name}")
    problems = problems or check(desc, args.folder)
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
