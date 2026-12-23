"""Build the GitHub Pages site into _site/ (or a folder given as the first argument).

The site is the writer's app: the same pages as `python3 -m webapp` (new
storyboard, the storyboard strip with decisions and examples, exports,
feedback), with the Python app running in the browser through Pyodide and its
data kept in the browser. The engine, the app's Python code, library records,
shared feedback, schema and design tokens are bundled into engine.json, and
the reference screenshots and clips in media/ are copied alongside. The
single-visual app (single_visual/) goes in visual/ and runs the same way. Capture by
link, the style board and the token queue stay in the local app.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build_visual(out):
    """The single-visual app, in visual/ beside Storyboard assist. It uses the same media folder."""
    shutil.copytree(ROOT / "single_visual" / "app", out / "visual")
    files = {}
    studies = [json.loads(p.read_text(encoding="utf-8"))["record"] for p in (ROOT / "library/studies").glob("*.json")]
    for pattern in ("single_visual/*.py", "single_visual/*.html", "single_visual/draw/*.py", "library/studies/*.json", "library/prose-moves.json", "library/basemap/*.json",
                    "schema/visual-description.schema.json", "examples/*.txt", "docs/single-visual/*/description.json", *(f"library/records/{r}.json" for r in set(studies))):
        for p in sorted(ROOT.glob(pattern)):
            files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    (out / "visual" / "files.json").write_text(json.dumps(files), encoding="utf-8")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    for name in ("app.js", "app.css"):
        shutil.copy(ROOT / "webapp" / "static" / name, out / name)
    shutil.copytree(ROOT / "webapp" / "static" / "vendor", out / "vendor")
    files = {}
    for pattern in ("storyboard/*.py", "webapp/*.py", "library/records/*.json", "library/feedback/*.jsonl", "tokens/*.json", "schema/*.json", "kit/*.json"):
        for p in sorted(ROOT.glob(pattern)):
            files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    media = []
    if (ROOT / "media").is_dir():
        shutil.copytree(ROOT / "media", out / "media")
        media = sorted(p.relative_to(ROOT / "media").as_posix() for p in (ROOT / "media").rglob("*") if p.is_file())
    # The kit is also published on its own, so Node CMS can load it by URL.
    shutil.copytree(ROOT / "kit", out / "kit")
    (out / "engine.json").write_text(json.dumps({"files": files, "media": media}), encoding="utf-8")
    (out / "sample-article.txt").write_text((ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copy(ROOT / "examples" / "sample-output" / "storyboards.html", out / "sample.html")
    build_visual(out)
    (out / ".nojekyll").write_text("")
    n = sum(1 for k in files if k.startswith("library/records/"))
    print(f"built {out}: {len(files)} bundled files, {n} library records, {len(media)} media files")


if __name__ == "__main__":
    main()
