"""Build the GitHub Pages site into _site/ (or a folder given as the first argument).

The site is a static demo: the engine runs in the browser through Pyodide
(Python compiled to WebAssembly), so a visitor can paste an article and get
the three storyboards with sketches. The engine, library records, schema and
design tokens are bundled into engine.json. The full web app (uploads,
decisions, style board, library growth) needs `python3 -m webapp` locally.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    files = {}
    for pattern in ("storyboard/*.py", "library/records/*.json", "tokens/*.json", "schema/*.json"):
        for p in sorted(ROOT.glob(pattern)):
            files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    (out / "engine.json").write_text(json.dumps(files), encoding="utf-8")
    (out / "sample-article.txt").write_text((ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copy(ROOT / "examples" / "sample-output" / "storyboards.html", out / "sample.html")
    (out / ".nojekyll").write_text("")
    n = sum(1 for k in files if k.startswith("library/records/"))
    print(f"built {out}: {len(files)} bundled files, {n} library records")


if __name__ == "__main__":
    main()
