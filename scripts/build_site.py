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
with an API key (site/claude.js). That build has no kit. --claude-visual does
the same for the single-visual app, as a page of its own. Each page must
declare the `sample` and `downloads` capabilities. --link URL makes the tab
that leads to the other app point at its page in Claude.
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
# build carries Python itself, with its standard library and packages as plain
# source text in pyodide/python-files.json (site/claude.js puts them in place).
VISUAL_META = (
    '<meta name="claude:search" content="One visual: pick a passage of an article and work it into a detailed mock-up of one visual, '
    "a dot count, bar chart, map or diagram, with the text rewritten to fit it step by step. Claude suggests the ideas and drafts them. "
    'Ends in a handoff pack for a graphics desk. A companion to Storyboard assist.">\n'
)
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/"
PYODIDE_FILES = {
    "pyodide.js": "ee1ce9d20fd7d5fc6df64f77751bf635e7a929665f2c33bfdaf84c175a525d52",
    "pyodide.asm.js": "c5bc43242dbdd922b03fd9f9ca22480d37451238686e84cb38499143f81ec75b",
    "pyodide.asm.wasm": "7936ef6019d80723adce4bd86666b84534d071362839f1cf9b2b80bed917c812",
    "python_stdlib.zip": "7a4edf94cc3d937ba29078adb857d1646d9ce064ad93e795645d124e212eb5a1",
    "pyodide-lock.json": "3a3cfb1c0bc02917a1792c1ecdf2b9b484ca406f5d03cb8af4083e97ec7d706a",
}
SQLITE = {"sqlite3-1.0.0-py2.py3-none-any.whl": "23c51f8913c23ea67eb7c86ad80db7d26ce98f22e1ed48909d80be4452e9b20e"}
JSONSCHEMA = {
    "attrs-23.2.0-py3-none-any.whl": "a23f168e4d416843171974929b5a9d546bd4a6dd9f7632cc8b1a46fa43236fc9",
    "rpds_py-0.18.0-cp312-cp312-pyodide_2024_0_wasm32.whl": "a3f26d0f7a2eb06781e2d2c6cc4c13bca3a66d667601620c679c6978e661a07f",
    "referencing-0.34.0-py3-none-any.whl": "85a54b89cffad1552bb4c7f5c2cb5a69e8476cb1f331fe7b816bcf61361cd421",
    "jsonschema_specifications-2023.12.1-py3-none-any.whl": "b4a840c945a4af3580c086935b1f0ada771752a72044d86a86175f6bfb88d32d",
    "jsonschema-4.21.1-py3-none-any.whl": "119305091e05dd548496debb4b13474049790bbff15450b41eea4c44d09a7141",
}


def fetch_pyodide(folder, wheels):
    """Put Pyodide and the given packages in folder, after checking each download."""
    folder.mkdir()
    text, binaries = {"stdlib": {}, "packages": {}}, {}
    for name, sha in {**PYODIDE_FILES, **wheels}.items():
        with urllib.request.urlopen(PYODIDE + name) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            sys.exit(f"{PYODIDE + name} is not the file this build expects")
        if not name.endswith((".zip", ".whl")):
            (folder / name).write_bytes(data)
            continue
        z = zipfile.ZipFile(io.BytesIO(data))
        part = text["stdlib" if name.endswith(".zip") else "packages"]
        for f in (i for i in z.namelist() if not i.endswith("/")):
            if f.endswith(".so"):  # compiled code: WebAssembly under another name
                binaries[f] = Path(f).name.split(".")[0].lstrip("_") + ".wasm"
                (folder / binaries[f]).write_bytes(z.read(f))
            else:
                part[f] = z.read(f).decode("utf-8")
    (folder / "python-files.json").write_text(json.dumps({**text, "binaries": binaries}), encoding="utf-8")


def edit_page(path, edits):
    """Turn a page of the site into its version for Claude."""
    page = path.read_text(encoding="utf-8")
    for old, new in edits:
        assert old in page, f"{path} no longer has {old!r}"
        page = page.replace(old, new)
    path.write_text(page, encoding="utf-8")


def build_claude_visual(out, link):
    """The single-visual app on its own, to open inside Claude, with the clips its studies use."""
    build_visual(out)
    for p in (out / "visual").iterdir():
        p.rename(out / p.name)
    (out / "visual").rmdir()
    shutil.copy(ROOT / "site" / "claude.js", out / "claude.js")
    fetch_pyodide(out / "pyodide", JSONSCHEMA)
    for p in (ROOT / "library/studies").glob("*.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        rel = f"media/reference-media/{s['record']}/{s['visual']}" + (".mp4" if s["clip_moments"] else ".jpg")
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, out / rel)
    edit_page(out / "index.html", (
        ('<a href="../">Storyboard assist</a>', f'<a href="{link}" target="_blank" rel="noopener">Storyboard assist</a>' if link else ""),
        (PYODIDE + "pyodide.js", "pyodide/pyodide.js"),
        ('<script src="app.js"></script>', '<script src="claude.js"></script>\n<script src="app.js"></script>'),
        ("</title>\n", "</title>\n" + VISUAL_META),
    ))
    print(f"built {out}: the One visual app, to open inside Claude")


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
    args = sys.argv[1:]
    link = args.pop(args.index("--link") + 1) if "--link" in args else ""
    in_claude, claude_visual = "--claude" in args, "--claude-visual" in args
    args = [a for a in args if not a.startswith("--")]
    out = Path(args[0]) if args else ROOT / "_site"
    if out.exists():
        shutil.rmtree(out)
    if claude_visual:
        out.mkdir(parents=True)
        return build_claude_visual(out, link)
    shutil.copytree(ROOT / "site", out)
    for name in ("app.js", "develop.js", "app.css"):
        shutil.copy(ROOT / "webapp" / "static" / name, out / name)
    if not in_claude:
        shutil.copytree(ROOT / "webapp" / "static" / "vendor", out / "vendor")
    files = {}
    for pattern in ("storyboard/*.py", "webapp/*.py", "library/records/*.json", "library/feedback/*.jsonl", "tokens/*.json", "schema/*.json", "kit/*.json",
                    "single_visual/*.py", "single_visual/*.html", "single_visual/draw/*.py", "library/prose-moves.json", "library/basemap/*.json"):
        for p in sorted(ROOT.glob(pattern)):
            files[p.relative_to(ROOT).as_posix()] = p.read_text(encoding="utf-8")
    media = []
    if (ROOT / "media").is_dir():
        only_media = shutil.ignore_patterns("*.json", "*.md") if in_claude else None
        shutil.copytree(ROOT / "media", out / "media", ignore=only_media)
        media = sorted(p.relative_to(out / "media").as_posix() for p in (out / "media").rglob("*") if p.is_file())
    (out / "engine.json").write_text(json.dumps({"files": files, "media": media}), encoding="utf-8")
    if in_claude:
        fetch_pyodide(out / "pyodide", SQLITE)
        edit_page(out / "index.html", (
            ('  <a href="visual/">One visual</a>\n', f'  <a href="{link}" target="_blank" rel="noopener">One visual</a>\n' if link else ""),
            (PYODIDE + "pyodide.js", "pyodide/pyodide.js"),
            ('<script src="boot.js"></script>', '<script src="claude.js"></script>\n<script src="boot.js"></script>'),
            ("<title>Storyboard assist</title>\n", "<title>Storyboard assist</title>\n" + CLAUDE_META),
            ("Everything runs in your browser. Your", "The app runs in your browser, and Claude reads an article only when you ask it to. Your"),
        ))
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
