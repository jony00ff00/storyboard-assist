"""Command line: article text in, three storyboards out as JSON plus an HTML strip.

  python3 -m storyboard article.txt --out out/
  python3 -m storyboard article.txt --title "Headline" --lock 1 2 --assets assets.json --platform mobile
  python3 -m storyboard capture.txt --from-capture --exclude <record-id>

The article is plain text: paragraphs separated by blank lines; a short line
without end punctuation is read as a section heading.
"""
import argparse
import json
import sys
from pathlib import Path

from . import cms_export
from .html import render_html
from .library import Library
from .pipeline import run
from .strip import strip_capture


def main(argv=None):
    ap = argparse.ArgumentParser(prog="storyboard", description="Three storyboards for an article: A keep, B re-order, C lead with one summary visual.")
    ap.add_argument("article", help="plain-text article file, or - for stdin")
    ap.add_argument("--out", default="storyboard-out", help="output folder (default: storyboard-out)")
    ap.add_argument("--title", help="headline; by default the first line if it looks like one")
    ap.add_argument("--standfirst")
    ap.add_argument("--lock", nargs="*", type=int, default=[], help="paragraph numbers B and C must not move")
    ap.add_argument("--assets", help="JSON list of assets on hand: [{\"kind\": \"asset\"|\"data\", \"description\": \"...\"}]")
    ap.add_argument("--platform", choices=["mobile", "desktop", "print"])
    ap.add_argument("--exclude", nargs="*", default=[], help="library record ids to leave out (for testing)")
    ap.add_argument("--from-capture", action="store_true", help="input is a raw page capture; strip it to prose first")
    ap.add_argument("--cms", action="store_true", help="also write storyboards.node-cms.json: versions A, B and C as a Node CMS project")
    a = ap.parse_args(argv)

    text = sys.stdin.read() if a.article == "-" else Path(a.article).read_text(encoding="utf-8")
    if a.from_capture:
        text = strip_capture(text)
    assets = json.loads(Path(a.assets).read_text()) if a.assets else []
    lib = Library(exclude=a.exclude)
    result = run(text, title=a.title, standfirst=a.standfirst, locked=a.lock, assets=assets, platform=a.platform, exclude=a.exclude, lib=lib)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "storyboards.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "storyboards.html").write_text(render_html(result, lib.tokens), encoding="utf-8")
    if a.cms:
        (out / "storyboards.node-cms.json").write_text(json.dumps(cms_export.export(result, tokens=lib.tokens), ensure_ascii=False), encoding="utf-8")
    arch = result["archetype"]
    print(f"{result['article']['words']} words, {len(result['beats'])} beats, archetype {arch['main']} ({arch['confidence']})")
    for k, v in result["variations"].items():
        nv = len({x['id'] for f in v['frames'] for x in f['visuals']})
        print(f"  {k}: {nv} visuals, {len(v['check']['problems'])} rule problems. {v['reason']}")
    print(f"wrote {out / 'storyboards.json'} and {out / 'storyboards.html'}" + (f" and {out / 'storyboards.node-cms.json'}" if a.cms else ""))


if __name__ == "__main__":
    main()
