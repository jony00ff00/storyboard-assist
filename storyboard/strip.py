"""Turn a raw page capture (article-reads/<slug>/text.txt, the innerText of the
page) into the plain text a writer would paste: prose paragraphs and
section headings only.

Used by the leave-one-out test. It drops navigation, bylines, credits,
captions and the short labels that charts and maps leave in innerText, so the
engine cannot read the publisher's visuals back out of the input.
"""
import re

DROP_LINE = re.compile(
    r"^(?:skip to|sign in|log ?in|subscribe|newsletters?|share|print|menu|search|advert|read in |back to|support (?:us|the)|"
    r"by |published|updated|produced by|reporting (?:from|by)|visuals?:|editing:|graphics? by|photo(?:graph)?s?(?: by)?:|source:|sources?$|credit|"
    r"footage from|illustration|©|copyright|all rights|this article is more than|scrolly background|play_arrow|listen|watch|"
    r"related|more on this|most (?:read|viewed)|follow us|join |sign up|like to see more|here are some other)",
    re.I,
)
END_MARKERS = re.compile(r"^(?:share this story|like to see more graphics|support the guardian|related stories|more from|recommended|most popular|topics?:|tags?:)", re.I)
CAPTION_HINT = re.compile(r"(?:ST PHOTO|PHOTO:|Photo:|AFP|Reuters|Getty|EPA|AP Photo|\(via [^)]+\))")


def is_prose(line):
    words = len(line.split())
    return (words >= 9 and re.search(r"[.!?”\"’)]\s*$", line) is not None) or words >= 18 or (words >= 4 and line.endswith("?"))


def strip_capture(raw):
    lines = [ln.strip() for ln in raw.replace("\r\n", "\n").split("\n")]
    # Group into blank-line separated blocks.
    blocks, cur = [], []
    for ln in lines:
        if not ln:
            if cur:
                blocks.append(cur)
                cur = []
        else:
            cur.append(ln)
    if cur:
        blocks.append(cur)

    out = []
    started = False
    for k, blk in enumerate(blocks):
        if any(END_MARKERS.match(x) for x in blk) and started and len(out) > 5:
            break
        prose = [x for x in blk if is_prose(x) and not DROP_LINE.match(x) and not CAPTION_HINT.search(x)]
        if prose:
            started = True
            out.extend(prose)
            continue
        # A heading is a lone short line, in a block of its own, followed by prose.
        if len(blk) == 1 and started:
            ln = blk[0]
            nxt = blocks[k + 1] if k + 1 < len(blocks) else []
            if 2 <= len(ln.split()) <= 12 and not DROP_LINE.match(ln) and not re.search(r"\d{1,2}:\d{2}|^\W*$", ln) and nxt and is_prose(nxt[0]):
                out.append("## " + ln)
    # Headings as their own blocks, prose as paragraphs.
    text = "\n\n".join(x[3:] if x.startswith("## ") else x for x in out)
    return text
