#!/usr/bin/env python3
"""Check storyboard exports in a real Node CMS: export versions A, B and C of
articles as Node CMS projects, open them with Node CMS's own loader, run them
with its engine, and check that every placement lands once, at its
paragraph, with no warnings or problems.

Usage:
  python3 scripts/cms/check_export.py --cms /path/to/CMS-test [--captures /mnt/project-files/article-reads] [--only id ...] [--keep dir]

Always checks examples/sample-article.txt; with --captures also every
captured reference article in eval/captures.json (or --only some of them).
Needs the CMS checkout with `npm ci` done.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from storyboard import cms_export  # noqa: E402
from storyboard.library import Library  # noqa: E402
from storyboard.pipeline import run  # noqa: E402
from storyboard.strip import strip_capture  # noqa: E402


def articles(captures, only):
    yield "sample-article", (ROOT / "examples" / "sample-article.txt").read_text(encoding="utf-8"), None
    if not captures:
        return
    manifest = json.loads((ROOT / "eval" / "captures.json").read_text(encoding="utf-8"))["captures"]
    for rid, it in manifest.items():
        if only and rid not in only:
            continue
        f = Path(captures) / it["path"]
        if f.exists():
            yield rid, strip_capture(f.read_text(encoding="utf-8")), rid


def where(html, n):
    """Position of paragraph n in the page (the export gives each an id)."""
    m = re.search(rf'<(p|h2) id="sb-p{n}"', html)
    return m.start() if m else -1


def check(name, result, report, placements_by_version):
    fails = []
    if report.get("loadError"):
        return [f"{name}: Node CMS could not open it: {report['loadError']}"]
    fails += [f"{name}: load warning: {w}" for w in report["loadWarnings"]]
    fails += [f"{name}: invalid snippet {k}" for k in report["invalidSnippets"]]
    for nid, n in report["nodes"].items():
        if n["status"] != "ok":
            fails.append(f"{name} {nid}: {n['status']} {n.get('error') or ''}")
        fails += [f"{name} {nid}: warning: {w}" for w in n["warnings"]]
        fails += [f"{name} {nid}: problem: {p}" for p in n["problems"]]
    paras = [p for p in result["article"]["paragraphs"]]
    for k, pls in placements_by_version.items():
        html = report["outputs"].get(f"{k.lower()}-output", "")
        if not html:
            fails.append(f"{name} {k}: no page")
            continue
        pos = {p["n"]: where(html, p["n"]) for p in paras}
        if k == "B":
            # The page's paragraphs read in B's order, each once.
            want = [n for f in result["variations"]["B"]["frames"] for n in f["paragraphs"]]
            seen = sorted((pos[n], n) for n in want if pos[n] >= 0)
            got = [n for _, n in seen]
            dupes = [n for n in want if len(re.findall(rf'id="sb-p{n}"', html)) != 1]
            if got != want or dupes:
                fails.append(f"{name} B: paragraphs not in B's order (first difference at {next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), '?')}) or repeated {dupes[:5]}")
        for pl in pls:
            if pl.get("move"):
                continue
            sid = pl["params"]["suggestion"]
            at = [m.start() for m in re.finditer(re.escape(f'data-sb-suggestion="{escape(sid)}"'), html)]
            n = int(re.search(r"¶(\d+)\)$", pl["name"]).group(1))
            if len(at) != 1:
                fails.append(f"{name} {k}: {sid} appears {len(at)} times")
                continue
            others = [pos[p["n"]] for p in paras if p["n"] != n and pos[p["n"]] >= 0]
            if "(after" in pl["name"]:
                ok = 0 <= pos[n] < at[0] and not any(pos[n] < x < at[0] for x in others)
            else:
                ok = 0 <= at[0] < pos[n] and not any(at[0] < x < pos[n] for x in others)
            if not ok:
                fails.append(f"{name} {k}: {sid} is not {pl['name'].rsplit('(', 1)[1][:-1]}")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cms", required=True)
    ap.add_argument("--captures")
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--keep")
    a = ap.parse_args()
    lib = Library()
    tsx = Path(a.cms) / "node_modules" / ".bin" / "tsx"
    fails, done, figures, moves = [], 0, 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        outdir = Path(a.keep or tmp)
        outdir.mkdir(parents=True, exist_ok=True)
        jobs = []
        for name, text, rid in articles(a.captures, set(a.only)):
            result = run(text, lib=lib, exclude=[rid] if rid else ())
            proj = cms_export.export(result, tokens=lib.tokens)
            pls = {k: cms_export.placements(result, k, tokens=lib.tokens, sketches=False) for k in ("A", "B", "C")}
            if result["variations"]["C"].get("offered") is False:
                pls.pop("C")
            path = outdir / f"{name}.node-cms.json"
            path.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
            jobs.append((name, result, pls, path))
        r = subprocess.run([str(tsx), str(ROOT / "scripts" / "cms" / "check_project.mts"), a.cms, *[str(j[3]) for j in jobs]], capture_output=True, text=True, cwd=ROOT)
        reports = [json.loads(ln) for ln in r.stdout.splitlines() if ln.startswith("{")]
        if len(reports) != len(jobs):
            raise SystemExit(f"check_project.mts reported {len(reports)} of {len(jobs)} projects:\n{r.stderr[-2000:]}")
        for (name, result, pls, _), rep in zip(jobs, reports):
            f = check(name, result, rep, pls)
            fails += f
            done += 1
            figures += sum(len(x) for x in pls.values())
            moves += sum(1 for x in pls["B"] if x.get("move"))
    if fails:
        print("FAIL\n  " + "\n  ".join(fails))
        print(f"{len(fails)} problems in {done} articles")
        return 1
    print(f"ok: {done} articles exported (A, B and C), opened and run in Node CMS; all {figures} placements land once at their paragraph, and B's {moves} moves put every page in B's order")
    return 0


if __name__ == "__main__":
    sys.exit(main())
