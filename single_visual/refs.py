"""Cut the reference clips a description asks for from the library's captured media."""
import subprocess

from .model import ROOT, load


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def cut(desc, folder):
    """Make each missing clip in folder/refs. Returns the names made."""
    made = []
    for ref in desc["references"]:
        out = folder / "refs" / ref.get("clip", "")
        if "clip" not in ref or out.with_suffix(".jpg").exists():
            continue
        study = load(ROOT / f"library/studies/{ref['study']}.json")
        media = ROOT / f"media/reference-media/{study['record']}/{study['visual']}"
        out.parent.mkdir(exist_ok=True)
        if media.with_suffix(".jpg").exists():
            _ffmpeg("-i", media.with_suffix(".jpg"), "-vf", "scale='min(900,iw)':-2", "-q:v", 4, out.with_suffix(".jpg"))
        else:
            moment = next(m for m in study["clip_moments"] if m["step"] == ref["moment"])
            _ffmpeg("-ss", moment["start"], "-to", moment["end"], "-i", media.with_suffix(".mp4"), "-an", "-c:v", "libx264", "-crf", 26,
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", out.with_suffix(".mp4"))
            _ffmpeg("-sseof", -.2, "-i", out.with_suffix(".mp4"), "-frames:v", 1, "-update", 1, "-q:v", 4, out.with_suffix(".jpg"))
        made.append(ref["clip"])
    return made
