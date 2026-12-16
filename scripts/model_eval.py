#!/usr/bin/env python3
"""Stage 6 test harness: measure the Claude model pass on the test set.

Step 1 asks Claude for hints on every captured article (the same prompt,
schema and settings the app uses, from storyboard/hints.py) and saves them,
one JSON file per record. Step 2 is the normal leave-one-out test with those
hints, so the scores compare directly with the rules-only run.

  pip install anthropic            # the official SDK, only needed for step 1
  ant auth login                   # or export ANTHROPIC_API_KEY=...
  python3 scripts/model_eval.py fetch --captures /mnt/project-files/article-reads --out /tmp/hints
  python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads --hints /tmp/hints

Step 1 calls the API once per article (33 calls at medium effort) and skips
articles that already have a hints file, so a stopped run can be resumed.
Holdout articles are fetched too, but leave_one_out.py still prints only
their totals.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from storyboard import hints as H  # noqa: E402
from storyboard.ingest import ingest  # noqa: E402
from storyboard.library import Library  # noqa: E402
from storyboard.strip import strip_capture  # noqa: E402


def ask(client, spec, user):
    """One model pass. Returns (hints or None, note)."""
    with client.beta.messages.stream(
        model=spec["model"],
        max_tokens=spec["max_tokens"],
        thinking={"type": "adaptive"},
        output_config={"effort": spec["effort"], "format": {"type": "json_schema", "schema": spec["schema"]}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=spec["system"],
        messages=[{"role": "user", "content": user}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        return None, "refused"
    if msg.stop_reason == "max_tokens":
        return None, "cut off"
    text = "".join(b.text for b in msg.content if b.type == "text")
    note = f"served by {msg.model}"
    return json.loads(text), note


def fetch(a):
    try:
        import anthropic
    except ImportError:
        sys.exit("Step 1 needs the Anthropic SDK: pip install anthropic")
    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or an `ant auth login` profile
    spec = H.prompt_spec()
    if a.effort:
        spec["effort"] = a.effort
    manifest = json.loads(Path(a.manifest).read_text())
    titles = {r["id"]: r["source"]["title"] for r in Library().records}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for rid, cap in manifest["captures"].items():
        if a.only and rid not in a.only:
            continue
        dest = out / f"{rid}.json"
        if dest.exists():
            continue
        p = Path(a.captures) / cap["path"]
        if not p.exists():
            print(f"{rid}: capture not found, skipped")
            continue
        text = strip_capture(p.read_text(encoding="utf-8"))
        title, paras = ingest(text, title=titles.get(rid))
        user = H.user_message(title, [(q.i, q.text) for q in paras if not q.heading])
        t0 = time.time()
        try:
            hints, note = ask(client, spec, user)
        except anthropic.APIStatusError as e:
            print(f"{rid}: API error {e.status_code}; stopping (rerun to resume)")
            break
        if hints is None:
            print(f"{rid}: {note}, no hints saved")
            continue
        dest.write_text(json.dumps(hints, indent=1))
        print(f"{rid}: {hints['story_type']}, {len(hints['visuals'])} visuals ({time.time() - t0:.0f}s, {note})")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="ask Claude for hints on each captured article")
    f.add_argument("--captures", required=True)
    f.add_argument("--out", required=True, help="folder for one hints JSON per record")
    f.add_argument("--manifest", default=str(ROOT / "eval" / "captures.json"))
    f.add_argument("--only", nargs="*")
    f.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], help="override the app's effort")
    a = ap.parse_args()
    if a.cmd == "fetch":
        fetch(a)


if __name__ == "__main__":
    main()
