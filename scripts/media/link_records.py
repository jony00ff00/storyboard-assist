#!/usr/bin/env python3
"""Link captured clips and screenshots from the library records.

Usage: python3 scripts/media/link_records.py [MEDIA_ROOT]
MEDIA_ROOT defaults to /mnt/project-files/reference-media. Each record with a
plan in scripts/media/plans/<id>.json gets, per visual, a `screenshot` or
`clip` path (relative to the project files, like capture.files) plus a
`media_note`, and a `capture.media` block. Records listed in BLOCKED get
`capture.media.status = blocked`.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLANS = ROOT / "scripts" / "media" / "plans"
MEDIA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/mnt/project-files/reference-media")
PREFIX = "project-files/reference-media"
BLOCKED_FILE = ROOT / "scripts" / "media" / "blocked.json"

NOTES = {
    "still": "Screenshot of the page at 1280x800 with the visual in view.",
    "scroll": "Scroll clip: the page is stepped {step} px per frame and played at 20 fps, so scroll-driven changes show in order. Not real time.",
    "live": "Real-time screen recording at 1280x800. No sound.",
    "interact": "Real-time screen recording of scripted mouse moves, clicks or drags. No sound.",
}


def main():
    blocked = json.loads(BLOCKED_FILE.read_text()) if BLOCKED_FILE.exists() else {}
    for rec_path in sorted((ROOT / "library" / "records").glob("*.json")):
        rec = json.loads(rec_path.read_text())
        rid = rec["id"]
        cap = rec["capture"]
        if rid in blocked:
            cap["media"] = {"status": "blocked", "captured": blocked[rid]["date"], "notes": blocked[rid]["note"]}
        plan_path = PLANS / f"{rid}.json"
        result_path = MEDIA / rid / "capture.json"
        if plan_path.exists() and result_path.exists():
            plan = {v["id"]: v for v in json.loads(plan_path.read_text())["visuals"]}
            result = json.loads(result_path.read_text())
            files = {r["id"]: r["file"] for r in result["results"] if "file" in r and (MEDIA / rid / r["file"]).exists()}
            missing = []
            for vis in rec["visuals"]:
                vis.pop("screenshot", None)
                vis.pop("clip", None)
                vis.pop("media_note", None)
                f = files.get(vis["id"])
                p = plan.get(vis["id"])
                if not f or not p:
                    missing.append(vis["id"])
                    continue
                key = "screenshot" if f.endswith(".jpg") else "clip"
                vis[key] = f"{PREFIX}/{rid}/{f}"
                note = NOTES[p["mode"]].format(step=p.get("step", 24))
                if p.get("note"):
                    note += " " + p["note"]
                vis["media_note"] = note
            status = "captured" if not missing else "partial"
            media = {"status": status, "captured": result["captured"], "folder": f"{PREFIX}/{rid}/"}
            extra = json.loads(plan_path.read_text()).get("media_notes")
            if missing:
                extra = ((extra + " ") if extra else "") + "No media for " + ", ".join(missing) + "."
            if extra:
                media["notes"] = extra
            cap["media"] = media
        rec_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
        print(rid, cap.get("media", {}).get("status", "-"))


if __name__ == "__main__":
    main()
