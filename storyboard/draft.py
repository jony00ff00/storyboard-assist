"""Drafted wording for the storyboards: step captions and step titles for C.

Rules only, no model call. Every draft is marked as a draft in the output so
the writer knows to read it before use. A model pass can replace these
functions later without changing their inputs or outputs.
"""
import re

from .analyse import sentences

CAPTION_WORDS = 40

TITLES = {
    "hook": "The big picture",
    "mechanism": "How it works",
    "proof": "The evidence",
    "human": "Who it affects",
    "policy": "What could change",
    "outlook": "What comes next",
    "context": "Background",
    "return": "The ending",
    "method": "How we did it",
}


LEADS_BACK = re.compile(r"(?:He|She|His|Her|They|Their|Them|It|Its|This|These|Those|That|Such)\b")


def _score(s):
    groups = re.findall(r"\d+(?:[.,]\d+)*%?", s)
    years = [g for g in groups if re.fullmatch(r"(19|20)\d\d", g)]
    strong = [g for g in groups if g.endswith("%") or "," in g]
    return 1.0 * min(len(groups) - len(years), 3) + 0.4 * len(years) + 2.0 * min(len(strong), 2) + 1.5 * ("“" in s or '"' in s) + 0.5 * bool(re.search(r"\b[A-Z][a-z]+ [A-Z][a-z]+", s))


def _words(s):
    return len(s.split())


def caption(texts, limit=CAPTION_WORDS):
    """A step caption of at most `limit` words, built from whole sentences of
    the paragraphs it replaces: the ones carrying numbers, quotes and names,
    kept in their original order."""
    sents = [s for t in texts for s in sentences(t)]
    if not sents:
        return ""
    ranked = sorted(range(len(sents)), key=lambda i: -_score(sents[i]))
    keep, total = [], 0
    for i in ranked:
        w = _words(sents[i])
        # A sentence that opens with "His", "They", "This"... needs the one
        # before it, or the caption points at someone the reader never met.
        if i > 0 and LEADS_BACK.match(sents[i]) and i - 1 not in keep:
            w2 = _words(sents[i - 1])
            if total + w + w2 > limit:
                continue
            keep.append(i - 1)
            total += w2
        if not keep and w > limit and ": " in sents[i]:
            # A long sentence that lists things: keep the claim before the colon.
            head = sents[i].split(": ", 1)[0].rstrip(",;") + "."
            sents[i], w = head, _words(head)
        if total + w <= limit:
            keep.append(i)
            total += w
        if total >= limit * 0.8:
            break
    if not keep:
        words = sents[ranked[0]].split()[:limit]
        return " ".join(words).rstrip(",;:") + "…"
    return " ".join(sents[i] for i in sorted(keep))


def step_title(beat):
    h = (beat.heading or "").strip()
    if h and _words(h) <= 8:
        return h
    return TITLES.get(beat.function, "The story continues")
