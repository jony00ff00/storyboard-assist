"""Build the GitHub Pages site into _site/ (or a folder given as the first argument).

The site is the writer's app: the same pages as `python3 -m webapp` (new
storyboard, the storyboard strip with decisions and examples, exports,
feedback), with the Python app running in the browser through Pyodide and its
data kept in the browser. The engine, the app's Python code, library records,
shared feedback, schema and design tokens are bundled into engine.json, and
the reference screenshots and clips in media/ are copied alongside. The
single-visual app (single_visual/) goes in visual/ and runs the same way. Capture by
link, the style board and the token queue stay in the local app.

With --claude it builds the version that opens inside Claude as a private page
(an artifact), where Claude is asked on the reader's own account instead of
with an API key (site/claude.js). That build has no kit and no single-visual
app, and the page must declare the `sample` and `downloads` capabilities.
"""
import hashlib
import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_META = (
    '<meta name="claude:search" content="Storyboard assist: paste or upload an article and get three storyboards that place '
    "suggested visuals in the text, with sketches and examples from published visual stories. Accept or reject each suggestion "
    'and export the result. Claude can read the article first. A story planning tool for writers and graphics desks.">\n'
)

# A page inside Claude may not fetch from other sites or hold archives, so that
# build carries Python itself, with its standard library and the sqlite3 package
# as plain source text in pyodide/python-files.json (site/claude.js puts them in place).
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/"
PYODIDE_FILES = {
    "pyodide.js": "ee1ce9d20fd7d5fc6df64f77751bf635e7a929665f2c33bfdaf84c175a525d52",
    "pyodide.asm.js": "c5bc43242dbdd922b03fd9f9ca22480d37451238686e84cb38499143f81ec75b",
    "pyodide.asm.wasm": "7936ef6019d80723adce4bd86666b84534d071362839f1cf9b2b80bed917c812",
    "python_stdlib.zip": "7a4edf94cc3d937ba29078adb857d1646d9ce064ad93e795645d124e212eb5a1",
    "pyodide-lock.json": "3a3cfb1c0bc02917a1792c1ecdf2b9b484ca406f5d03cb8af4083e97ec7d706a",
    "sqlite3-1.0.0-py2.py3-none-any.whl": "23c51f8913c23ea67eb7c86ad80db7d26ce98f22e1ed48909d80be4452e9b20e",
}


def fetch_pyodide(folder):
    folder.mkdir()
    text = {}
    for name, sha in PYODIDE_FILES.items():
        with urllib.request.urlopen(PYODIDE + name) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            sys.exit(f"{PYODIDE + name} is not the file this build expects")
        if not name.endswith((".zip", ".whl")):
            (folder / name).write_bytes(data)
            continue
        z = zipfile.ZipFile(io.BytesIO(data))
        part = text["stdlib" if name.endswith(".zip") else "sqlite3"] = {}
        for f in (i for i in z.namelist() if not i.endswith("/")):
            if f.endswith(".so"):
                (folder / "sqlite3.wasm").write_bytes(z.read(f))
            else:
                part[f] = z.read(f).decode("utf-8")
    (folder / "python-files.json").write_text(json.dumps(text), encoding="utf-8")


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
    args = [a for a in sys.argv[1:] if a != "--claude"]
    in_claude = "--claude" in sys.argv[1:]
    out = Path(args[0]) if args else ROOT / "_site"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    for name in ("app.js", "app.css"):
        shutil.copy(ROOT / "webapp" / "static" / name, out / name)
    if not in_claude:
        shutil.copytree(ROOT / "webapp" / "static" / "vendor", out / "vendor")
    files = {}
    for pattern in ("storyboard/*.py", "webapp/*.py", "library/records/*.json", "library/feedback/*.jsonl", "tokens/*.json", "schema/*.json", "kit/*.json"):
        for p in sorted(ROOT.glob(pattern)):
            files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    media = []
    if (ROOT / "media").is_dir():
        only_media = shutil.ignore_patterns("*.json", "*.md") if in_claude else None
        shutil.copytree(ROOT / "media", out / "media", ignore=only_media)
        media = sorted(p.relative_to(out / "media").as_posix() for p in (out / "media").rglob("*") if p.is_file())
    (out / "engine.json").write_text(json.dumps({"files": files, "media": media}), encoding="utf-8")
    if in_claude:
        fetch_pyodide(out / "pyodide")
        page = (out / "index.html").read_text(encoding="utf-8")
        for old, new in (
            ('  <a href="visual/">One visual</a>\n', ""),
            (PYODIDE + "pyodide.js", "pyodide/pyodide.js"),
            ('<script src="boot.js"></script>', '<script src="claude.js"></script>\n<script src="boot.js"></script>'),
            ("<title>Storyboard assist</title>\n", "<title>Storyboard assist</title>\n" + CLAUDE_META),
            ("Everything runs in your browser. Your", "The app runs in your browser, and Claude reads an article only when you ask it to. Your"),
        ):
            assert old in page, f"site/index.html no longer has {old!r}"
            page = page.replace(old, new)
        (out / "index.html").write_text(page, encoding="utf-8")
        print(f"built {out} to open inside Claude: {len(files)} bundled files, {len(media)} media files")
        return
    (out / "claude.js").unlink()
    # The kit is also published on its own, so Node CMS can load it by URL.
    shutil.copytree(ROOT / "kit", out / "kit")
    (out / "sample-article.txt").write_text((ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copy(ROOT / "examples" / "sample-output" / "storyboards.html", out / "sample.html")
    build_visual(out)
    (out / ".nojekyll").write_text("")
    n = sum(1 for k in files if k.startswith("library/records/"))
    print(f"built {out}: {len(files)} bundled files, {n} library records, {len(media)} media files")


if __name__ == "__main__":
    main()
