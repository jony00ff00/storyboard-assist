#!/usr/bin/env python3
"""Check the kit's snippets in a real Node CMS: build a project that uses every
kit snippet once on an invented article, open it with Node CMS's own loader,
run it with its engine, and check each figure or line lands where it should.

Usage: python3 scripts/cms/check_kit.py --cms /path/to/CMS-test [--keep out.node-cms.json]
Needs the CMS checkout with `npm ci` done (it runs that checkout's tsx).
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from storyboard import cms_project  # noqa: E402

ARTICLE = """<h1>The last ferry to Pulau Kecil</h1>
<p>Para one: the ferry leaves at dawn with eleven passengers.</p>
<p>Para two: fares have doubled since 2019 while trips fell by half.</p>
<p>Para three: Aminah Rahman has sold fish on the jetty for 30 years.</p>
<p>Para four: the route crosses the strait past three islands.</p>
<p>Para five: the engine room is a maze of pipes and valves.</p>
<p>Para six: “We will not leave,” Aminah says of the island.</p>
<p>Para seven: try working out what a family of four pays each month.</p>
<p>Para eight: the island overview shows every stop on the route.</p>
<p>Para nine: at the second stop, the jetty is sinking.</p>
<p>Para ten: the council plans a bridge by 2030.</p>
<p>Para eleven: the last word goes to the ferry captain.</p>"""


def run(cms, project_path):
    tsx = Path(cms) / "node_modules" / ".bin" / "tsx"
    r = subprocess.run([str(tsx), str(ROOT / "scripts" / "cms" / "check_project.mts"), str(cms), str(project_path)], capture_output=True, text=True, cwd=ROOT)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        raise SystemExit(f"check_project.mts gave no report (exit {r.returncode}):\n{r.stderr[-2000:]}")
    return json.loads(lines[-1]), r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cms", required=True)
    ap.add_argument("--keep")
    a = ap.parse_args()
    lib = cms_project.library()
    para = lambda n: cms_project.paragraph_pattern(re.findall(r"<p>(.*?)</p>", ARTICLE)[n - 1])  # noqa: E731
    placements = []
    fam_paras = {"photo": 1, "chart": 2, "card": 6, "media": 3, "map": 4, "diagram": 5, "interactive": 7}
    for fam, n in fam_paras.items():
        placements.append({"name": f"{fam} after para {n}", "pattern": para(n), "snippet": f"sb-{fam}@1",
                           "params": {"kind": fam, "role": "explain", "shows": f"What the {fam} shows", "claim": "a claim", "needs": "the data", "refs": "A reference", "suggestion": f"s-{fam}"}})
    placements.append({"name": "summary after para 8", "pattern": para(8), "snippet": "sb-summary@1",
                       "params": {"kind": "map", "role": "scene", "shows": "Every stop", "summary": "One line on the whole route.", "markers": "1 Jetty, 2 Bridge", "suggestion": "s-sum"}})
    placements.append({"name": "signpost before para 9", "pattern": para(9), "snippet": "sb-signpost@1", "params": {"text": "On the map above, marker 1 is the jetty.", "suggestion": "s-sign"}})
    placements.append({"name": "detail after para 9", "pattern": para(9), "snippet": "sb-detail@1",
                       "params": {"kind": "map", "role": "scene", "shows": "The sinking jetty", "marker": "1", "suggestion": "s-det"}})
    placements.append({"name": "bridge before para 10", "pattern": para(10), "snippet": "sb-bridge@1", "params": {"text": "Take the council.", "suggestion": "s-bridge"}})
    used = {p["snippet"].split("@")[0] for p in placements}
    fails = [f"kit snippet {s} is not used by the check" for s in lib if s not in used]

    proj = cms_project.chain_project({"id": "article", "name": "article.html", "data": ARTICLE}, placements, lib)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(a.keep or Path(tmp) / "kit-check.node-cms.json")
        path.write_text(json.dumps(proj, ensure_ascii=False, indent=1), encoding="utf-8")
        rep, code = run(a.cms, path)
    if rep.get("loadError"):
        raise SystemExit(f"Node CMS could not open the project: {rep['loadError']}")
    fails += [f"load warning: {w}" for w in rep["loadWarnings"]]
    fails += [f"invalid snippet {k}: {v}" for k, v in rep["invalidSnippets"].items()]
    for nid, n in rep["nodes"].items():
        if n["status"] != "ok":
            fails.append(f"{nid}: {n['status']} {n.get('error') or ''}")
        fails += [f"{nid} warning: {w}" for w in n["warnings"]]
        fails += [f"{nid} problem: {p}" for p in n["problems"]]
    html = rep["outputs"].get("output", "")
    # Each placement lands next to its paragraph, in order.
    order = [m.group(1) for m in re.finditer(r'data-sb-suggestion="([^"]+)"', html)]
    want = ["s-photo", "s-chart", "s-media", "s-map", "s-diagram", "s-card", "s-interactive", "s-sum", "s-sign", "s-det", "s-bridge"]
    if order != want:
        fails.append(f"placements in the wrong order or missing: {order}")
    for n, sid in ((2, "s-chart"), (8, "s-sum"), (9, "s-det")):
        p_at = html.find(f"Para {['one','two','three','four','five','six','seven','eight','nine','ten','eleven'][n-1]}:")
        f_at = html.find(f'data-sb-suggestion="{sid}"')
        if not (0 <= p_at < f_at):
            fails.append(f"{sid} is not after paragraph {n}")
    nxt = html.find("Para ten:")
    if not (0 <= html.find('data-sb-suggestion="s-bridge"') < nxt):
        fails.append("the bridge is not before paragraph 10")
    if "sb-fig-marker" not in html or ">1<" not in html:
        fails.append("the detail's marker badge is missing")
    if html.count('data-snippet="sb-') < len(lib):
        fails.append("some kit snippets' CSS did not reach the page")
    if fails:
        print("FAIL\n  " + "\n  ".join(fails))
        return 1
    print(f"ok: {len(lib)} kit snippets open and run in Node CMS {rep['engineVersion']}; every figure and line lands at its paragraph")
    return 0


if __name__ == "__main__":
    sys.exit(main())
