"""The kit: newsroom settings kept as files in git, shared by storyboard
assist and Node CMS (see docs/node-cms-integration-plan.md).

kit/engine.json holds the engine's tuning values and kit/visual-kinds.json the
kinds of visual with the desk's defaults. SB_KIT points the engine at another
kit folder, for example to try a change before it is merged.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT_DIR = Path(os.environ["SB_KIT"]) if os.environ.get("SB_KIT") else ROOT / "kit"

_cache = {}


def _load(name):
    if name not in _cache:
        with open(KIT_DIR / name, encoding="utf-8") as f:
            _cache[name] = json.load(f)
    return _cache[name]


def value(key):
    """One engine setting from kit/engine.json. A missing key is an error, not
    a silent default, so the kit and the code can't drift apart."""
    values = _load("engine.json")["values"]
    if key not in values:
        raise KeyError(f"kit/engine.json has no value {key!r}")
    return values[key]["value"]


def type_groups():
    """[(group name, [kind id, ...]), ...] in the settings panel's order."""
    return [(g["name"], [k["id"] for k in g["kinds"]]) for g in _load("visual-kinds.json")["groups"]]


def default_off():
    """Kinds of visual the desk has switched off by default."""
    return [k["id"] for g in _load("visual-kinds.json")["groups"] for k in g["kinds"] if not k["on_by_default"]]


def cms_snippets():
    """{kind id: "snippet-id@version"} for kinds that name a Node CMS snippet."""
    return {k["id"]: k["cms_snippet"] for g in _load("visual-kinds.json")["groups"] for k in g["kinds"] if k.get("cms_snippet")}
