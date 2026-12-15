"""The style workflow from the plan: extract values from each upload, combine
them across the batch into proposed or undecided tokens with evidence, and
spot drift from decided tokens.

Values read from SVG, HTML, CSS, theme JSON or PDF drawing commands are
marked exact. Colours from PNG or JPG are measured in the browser from the
pixels (the page sends a palette) and are marked approximate. This step uses
rules, not a model; the plan's model pass can replace extract() later.
"""
import colorsys
import io
import re
import zlib
from collections import Counter, defaultdict

HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
RGB_RE = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")
HEXWORD_RE = re.compile(r"\b(?:HEX|Hex|hex)\s*[:#]?\s*([0-9A-Fa-f]{6})\b")
FONT_RE = re.compile(r"font-family\s*[:=]\s*[\"']?([^;\"'>]+)", re.I)
SIZE_RE = re.compile(r"font-size\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)px", re.I)
PDF_RG_RE = re.compile(rb"(\d*\.?\d+)\s+(\d*\.?\d+)\s+(\d*\.?\d+)\s+(rg|RG)\b")
PDF_FONT_RE = re.compile(rb"/BaseFont\s*/(?:[A-Z]{6}\+)?([A-Za-z0-9\-]+)")
GENERIC_FONTS = {"sans-serif", "serif", "monospace", "system-ui", "inherit", "initial", "-apple-system", "blinkmacsystemfont", "cursive", "fantasy"}


# ------------------------------------------------------------------ colour maths
def norm_hex(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return "#" + h.upper()


def rgb(h):
    h = norm_hex(h)[1:]
    return tuple(int(h[i: i + 2], 16) for i in (0, 2, 4))


def hexof(r, g, b):
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(round(x)))) for x in (r, g, b)))


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** 0.5


def hls(h):
    r, g, b = (x / 255 for x in rgb(h))
    return colorsys.rgb_to_hls(r, g, b)  # hue, lightness, saturation


# ------------------------------------------------------------------ extraction
def extract(name, mime, data, client=None, tags=None):
    """Return {'colors': [{hex, weight}], 'fonts': [{name, weight}], 'sizes': [...], 'exact': bool, 'method': str, 'jobs': {...}}"""
    name = (name or "").lower()
    tags = tags or {}
    colors, fonts, sizes = Counter(), Counter(), []
    exact, method = True, "text"
    if client and client.get("colors"):
        for c in client["colors"]:
            colors[norm_hex(c["hex"])] += float(c.get("weight", 1))
        exact, method = False, "pixels"
    if data:
        if name.endswith(".pdf") or (mime or "").endswith("pdf"):
            method = "pdf"
            _from_pdf(data, colors, fonts)
        elif not name.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            text = data.decode("utf-8", "replace")
            method = "svg" if name.endswith(".svg") or "<svg" in text[:2000] else ("json" if name.endswith(".json") else "text")
            _from_text(text, colors, fonts, sizes)
    total = sum(colors.values()) or 1
    cols = [{"hex": h, "weight": round(w / total, 4)} for h, w in _merge_close(colors).most_common(16)]
    fl = [{"name": f, "weight": c} for f, c in fonts.most_common(6)]
    out = {"colors": cols, "fonts": fl, "sizes": sorted(sizes)[:200], "exact": exact, "method": method}
    out["jobs"] = assign_jobs(out, tags, kind_is_guide=False)
    return out


def _from_text(text, colors, fonts, sizes):
    for m in HEX_RE.finditer(text):
        colors[norm_hex(m.group(1))] += 1
    for m in HEXWORD_RE.finditer(text):
        colors[norm_hex(m.group(1))] += 1
    for m in RGB_RE.finditer(text):
        colors[hexof(*(int(x) for x in m.groups()))] += 1
    for m in FONT_RE.finditer(text):
        first = m.group(1).split(",")[0].strip().strip("'\"")
        if first and first.lower() not in GENERIC_FONTS and len(first) < 40:
            fonts[first] += 1
    for m in SIZE_RE.finditer(text):
        sizes.append(float(m.group(1)))
    # Style guides often name typefaces in prose: "Typeface: Inter".
    for m in re.finditer(r"(?:typeface|font)s?\s*[:\-–]\s*([A-Z][\w ]{2,30}?)(?:[,.\n]| for | in )", text):
        fonts[m.group(1).strip()] += 1


def _from_pdf(data, colors, fonts):
    streams = [data]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            streams.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    for s in streams:
        for m in PDF_RG_RE.finditer(s):
            try:
                vals = [float(x) for x in m.groups()[:3]]
            except ValueError:
                continue
            if all(0 <= v <= 1 for v in vals):
                colors[hexof(*(v * 255 for v in vals))] += 1
        for m in PDF_FONT_RE.finditer(s):
            fonts[re.sub(r"[-,](Bold|Italic|Regular|Light|Medium|Semibold|Black).*$", "", m.group(1).decode())] += 1
        for m in HEX_RE.finditer(s.decode("latin-1")):
            colors[norm_hex(m.group(1))] += 1
    try:  # pypdf, when installed, reads hex codes typed in the guide's text
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:40])
        _from_text(text, colors, fonts, [])
    except Exception:
        pass


def _merge_close(colors, thresh=18):
    merged = Counter()
    for h, w in colors.most_common():
        for k in merged:
            if dist(h, k) < thresh:
                merged[k] += w
                break
        else:
            merged[h] += w
    return merged


def assign_jobs(ex, tags, kind_is_guide=False):
    """Guess each colour's job (text, background, gridline, highlight,
    categorical) and each font's, so values can be compared across uploads."""
    jobs = {}
    cols = ex["colors"]
    greys = [c for c in cols if hls(c["hex"])[2] < 0.12]
    sat = [c for c in cols if hls(c["hex"])[2] >= 0.25 and 0.15 < hls(c["hex"])[1] < 0.9]
    light = [c for c in greys if hls(c["hex"])[1] > 0.95]
    if light:
        jobs["color.background"] = light[0]["hex"]
    dark = [c for c in greys if hls(c["hex"])[1] < 0.22]
    if dark:
        jobs["color.text"] = dark[0]["hex"]
        jobs["color.annotation"] = dark[0]["hex"]
    mid = [c for c in greys if 0.3 < hls(c["hex"])[1] < 0.65]
    if mid:
        jobs["color.text-muted"] = mid[0]["hex"]
        jobs["color.axis"] = mid[-1]["hex"]
    grid = [c for c in greys if 0.82 < hls(c["hex"])[1] <= 0.95]
    if grid:
        jobs["color.gridline"] = grid[0]["hex"]
    if sat:
        # The highlight is the warmest strong colour; the rest are categories.
        warm = [c for c in sat if hls(c["hex"])[0] < 0.11 or hls(c["hex"])[0] > 0.93]
        hi = max(warm or sat, key=lambda c: hls(c["hex"])[2])
        jobs["color.highlight"] = hi["hex"]
        cats = [c["hex"] for c in sat if c["hex"] != hi["hex"]][:6]
        if len(cats) >= 2:
            jobs["color.categorical"] = cats
    vt = (tags or {}).get("visual_type", "")
    if vt == "map":
        lights = [c for c in cols if hls(c["hex"])[1] > 0.8]
        blues = [c for c in lights if 0.5 < hls(c["hex"])[0] < 0.7]
        lands = [c for c in lights if c not in blues and hls(c["hex"])[2] < 0.5]
        if blues:
            jobs["map.water"] = blues[0]["hex"]
        if lands:
            jobs["map.land"] = lands[0]["hex"]
    fonts = [f["name"] for f in ex["fonts"]]
    if fonts:
        if kind_is_guide:
            jobs["type.family-headline"] = fonts[0]
            if len(fonts) > 1:
                jobs["type.family-body"] = fonts[1]
        else:
            jobs["type.family-chart"] = fonts[0]
    sizes = ex.get("sizes") or []
    small = sorted(s for s in sizes if 9 <= s <= 15)
    big = sorted(s for s in sizes if 15 < s <= 30)
    if small:
        jobs["type.size-chart-label"] = f"{small[len(small) // 2]:g}px"
    if big:
        jobs["type.size-chart-title"] = f"{big[len(big) // 2]:g}px"
    return jobs


# ------------------------------------------------------------------ tokens
def get_token(tokens, path):
    node = tokens["tokens"]
    for k in path.split("."):
        if not isinstance(node, dict) or k not in node:
            return None
        node = node[k]
    return node if isinstance(node, dict) and "status" in node else None


def walk_tokens(tokens):
    out = []

    def rec(d, p):
        for k, v in d.items():
            if isinstance(v, dict) and "status" in v:
                out.append((p + k, v))
            elif isinstance(v, dict):
                rec(v, p + k + ".")

    rec(tokens["tokens"], "")
    return out


def set_token(tokens, path, value, status, evidence=None, ttype=None, description=None, fallback=None):
    parts = path.split(".")
    node = tokens["tokens"]
    for k in parts[:-1]:
        node = node.setdefault(k, {})
    tok = node.get(parts[-1])
    if tok is None:
        tok = node[parts[-1]] = {"$type": ttype or "color", "$description": description or "", "status": status, "fallback": fallback if fallback is not None else value}
    old = {k: tok.get(k) for k in ("status", "value")}
    tok["status"] = status
    if status == "undecided":
        tok.pop("value", None)
    else:
        tok["value"] = value
    if evidence is not None:
        tok["evidence"] = evidence
    return old


def _same(a, b):
    if isinstance(a, str) and isinstance(b, str) and a.startswith("#") and b.startswith("#"):
        return dist(a, b) < 25
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return str(a).strip().lower() == str(b).strip().lower()


def combine(uploads, tokens, rejected=()):
    """Board entries: for every token some upload has a value for, the
    proposed value (when one clearly leads) or the options (when they conflict),
    with the uploads it came from. Newer uploads weigh more."""
    use = [u for u in uploads if not u["outlier"]]
    use.sort(key=lambda u: u["created"])
    n = len(use)
    votes = defaultdict(list)  # token -> [(value, weight, upload)]
    for rank, u in enumerate(use):
        w = 1.0 + rank / max(n - 1, 1)  # newest counts twice the oldest
        for path, value in (u["extract"].get("jobs") or {}).items():
            votes[path].append((value, w, u))
    board = []
    for path, vs in votes.items():
        clusters = []
        for value, w, u in vs:
            for c in clusters:
                if _same(c["value"], value):
                    c["weight"] += w
                    c["uploads"].append(u)
                    break
            else:
                clusters.append({"value": value, "weight": w, "uploads": [u]})
        clusters = [c for c in clusters if f"{path}={c['value']}" not in rejected]
        if not clusters:
            continue
        clusters.sort(key=lambda c: -c["weight"])
        total = sum(c["weight"] for c in clusters)
        top = clusters[0]
        share = top["weight"] / total
        state = "proposed" if (len(clusters) == 1 or share >= 0.6) else "undecided"
        tok = get_token(tokens, path)
        cur = None
        if tok:
            cur = {"status": tok["status"], "value": tok.get("value"), "fallback": tok.get("fallback"), "description": tok.get("$description", ""), "type": tok.get("$type")}
        entry = {
            "token": path,
            "state": state,
            "current": cur,
            "suggested": top["value"],
            "share": round(share, 2),
            "count": len(top["uploads"]),
            "of": len({id(u) for _, _, u in vs}),
            "options": [
                {"value": c["value"], "count": len(c["uploads"]), "share": round(c["weight"] / total, 2), "uploads": [u["id"] for u in c["uploads"]], "exact": all(u["extract"].get("exact") for u in c["uploads"])}
                for c in clusters[:4]
            ],
        }
        entry["evidence_text"] = f"appears in {entry['count']} of {entry['of']} uploads"
        entry["already_decided"] = bool(cur and cur["status"] == "decided" and _same(cur["value"], top["value"]))
        board.append(entry)
    order = [p for p, _ in walk_tokens(tokens)]
    board.sort(key=lambda e: order.index(e["token"]) if e["token"] in order else 999)
    return board


def drift(uploads, tokens, decided_at):
    """Decided tokens that newer uploads contradict."""
    out = []
    for path, tok in walk_tokens(tokens):
        if tok["status"] != "decided":
            continue
        since = decided_at.get(path, 0)
        for u in uploads:
            if u["outlier"] or u["created"] <= since:
                continue
            v = (u["extract"].get("jobs") or {}).get(path)
            dv = tok.get("value")
            if isinstance(v, list) and isinstance(dv, list):
                # A graphic that uses fewer categories is not drift; a new colour is.
                differs = any(not any(_same(x, y) for y in dv) for x in v)
            else:
                differs = v is not None and not _same(v, dv)
            if differs:
                out.append({"token": path, "decided": tok.get("value"), "seen": v, "upload": u["id"], "upload_name": u["name"]})
    return out
