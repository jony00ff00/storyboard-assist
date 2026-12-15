"""Fold writers' feedback files into the library.

Writers using the Pages site download their accepts and rejects from the
Feedback page (storyboard-feedback.jsonl) and send the file in. This adds
the new lines to library/feedback/writers.jsonl, skipping ones already there,
so the engine learns from them on the site's next build:

    python3 scripts/import_feedback.py storyboard-feedback.jsonl [more.jsonl ...] [--writer NAME]
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "library" / "feedback" / "writers.jsonl"
KEEP = ("created", "storyboard", "key", "state", "note", "context")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--writer", default="", help="optional label for who sent the file")
    a = ap.parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            seen.add((e["storyboard"], e["key"], e["created"]))
    added = skipped = bad = 0
    with OUT.open("a", encoding="utf-8") as out:
        for f in a.files:
            for line in Path(f).read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    e = json.loads(line)
                    e = {k: e[k] for k in KEEP}
                    assert all(isinstance(e[k], str) for k in ("storyboard", "key", "state")) and isinstance(e["context"], dict)
                except (ValueError, KeyError, AssertionError, TypeError):
                    bad += 1
                    continue
                k = (e["storyboard"], e["key"], e["created"])
                if k in seen:
                    skipped += 1
                    continue
                seen.add(k)
                if a.writer:
                    e["writer"] = a.writer
                out.write(json.dumps(e, ensure_ascii=False) + "\n")
                added += 1
    print(f"added {added}, already there {skipped}, unreadable {bad} -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
