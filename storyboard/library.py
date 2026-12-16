"""Load the reference library and the design tokens, and derive what the
engine learns from them: evidence-to-visual statistics, beat-order templates
per archetype and text profiles for retrieval.

Everything here is recomputed from the records on each run, so leaving one
record out (the leave-one-out test) really removes what it taught.
"""
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# SB_RECORDS points the engine at another records folder (for example a
# branch's records, to test before they are merged).
RECORDS_DIR = Path(os.environ["SB_RECORDS"]) if os.environ.get("SB_RECORDS") else ROOT / "library" / "records"
TOKENS_PATH = ROOT / "tokens" / "design-tokens.json"
SCHEMA_PATH = ROOT / "schema" / "reference-record.schema.json"


def _schema_defs():
    with open(globals()["SCHEMA_PATH"], encoding="utf-8") as f:
        return json.load(f)["$defs"]


DEFS = _schema_defs()
ARCHETYPES = list(DEFS["archetype"]["enum"])
ROLES = list(DEFS["role"]["enum"])
FUNCTIONS = list(DEFS["beat_function"]["enum"])
EVIDENCE = list(DEFS["evidence_type"]["enum"])
VISUAL_TYPES = list(DEFS["visual_type"]["enum"])


def reload_vocab():
    """Re-read the vocabularies after a value is added to the schema. The
    lists are updated in place so modules that imported them see the change."""
    DEFS.clear()
    DEFS.update(_schema_defs())
    for lst, key in ((ARCHETYPES, "archetype"), (ROLES, "role"), (FUNCTIONS, "beat_function"), (EVIDENCE, "evidence_type"), (VISUAL_TYPES, "visual_type")):
        lst[:] = DEFS[key]["enum"]

WORD_RE = re.compile(r"[a-z][a-z'\-]+")
STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been being it its this that these those
there their they them he she his her we our you your i me my not no so than then too very can could would should will may might
has have had do does did into over under about after before up down out more most less such which who whom what when where why how
also just only some any all each every both other one two three said says say like new per""".split())


def tokenize(text):
    return [w for w in WORD_RE.findall(text.lower()) if w not in STOP and len(w) > 2]


def load_records(exclude=(), records_dir=None):
    recs = []
    for p in sorted(Path(records_dir or RECORDS_DIR).glob("*.json")):
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        if r["id"] in exclude:
            continue
        recs.append(r)
    return recs


def load_tokens():
    with open(TOKENS_PATH, encoding="utf-8") as f:
        return json.load(f)


class TfIdf:
    """A small TF-IDF index; the library is tens of records, so plain Python is enough."""

    def __init__(self, docs):
        self.df = Counter()
        for d in docs:
            self.df.update(set(d))
        self.n = max(len(docs), 1)

    def vec(self, tokens):
        tf = Counter(tokens)
        v = {t: (1 + math.log(c)) * math.log((self.n + 1) / (self.df.get(t, 0) + 1) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    @staticmethod
    def cos(a, b):
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(t, 0.0) for t, x in a.items())


def record_profile_text(r):
    parts = [r["source"]["title"], r["reader_question"], " ".join(r["subject_tags"]), r["lesson"]]
    parts += [b["summary"] + " " + b.get("key_sentence", "") for b in r["beats"]]
    parts += [v["shows"] for v in r["visuals"]]
    return " ".join(parts)


SUMMARY_MIN_RATE = 0.25


def length_band(words):
    return "short" if words < 1500 else "medium" if words < 3000 else "long"


class Library:
    """What the engine knows, derived from the records it was given."""

    def __init__(self, exclude=(), records_dir=None, feedback=None):
        self.records = load_records(exclude, records_dir)
        self.excluded = list(exclude)
        self.tokens = load_tokens()
        # Writers' accept/reject decisions, net counts (accepted minus rejected):
        # {"type": {(role, evidence): Counter(type)}, "role": {(function, evidence): Counter(role)}}
        self.feedback = feedback or {"type": {}, "role": {}}
        self._learn()

    # ------------------------------------------------------------------ learning
    def _learn(self):
        recs = self.records
        # Evidence and function histograms per archetype (main counts 1, secondary 0.5).
        self.arch_evidence = defaultdict(Counter)
        self.arch_function = defaultdict(Counter)
        self.arch_records = defaultdict(list)
        # Visual statistics keyed by evidence type and by (function, evidence).
        self.role_by_ev = defaultdict(Counter)
        self.role_by_fn_ev = defaultdict(Counter)
        self.type_by_role_ev = defaultdict(Counter)
        self.type_by_role = defaultdict(Counter)
        self.form_by_type = defaultdict(Counter)
        self.has_visual = defaultdict(lambda: [0, 0])  # (function, evidence) -> [with, total]
        # Mean position of each function per archetype -> order templates.
        fn_pos = defaultdict(lambda: defaultdict(list))
        for r in recs:
            arch = [(r["archetype"]["main"], 1.0)]
            if r["archetype"].get("secondary"):
                arch.append((r["archetype"]["secondary"], 0.5))
            self.arch_records[r["archetype"]["main"]].append(r["id"])
            vis = {v["id"]: v for v in r["visuals"]}
            nb = len(r["beats"])
            for b in r["beats"]:
                pos = (b["n"] - 0.5) / nb
                for a, w in arch:
                    fn_pos[a][b["function"]].append(pos)
                    self.arch_function[a][b["function"]] += w
                    for e in b["evidence"]:
                        self.arch_evidence[a][e] += w / len(b["evidence"])
                vs = [vis[i] for i in b["visual_ids"] if i in vis]
                for e in b["evidence"]:
                    key = (b["function"], e)
                    self.has_visual[key][1] += 1
                    if vs:
                        self.has_visual[key][0] += 1
                    for v in vs:
                        self.role_by_ev[e][v["role"]] += 1
                        self.role_by_fn_ev[key][v["role"]] += 1
                        self.type_by_role_ev[(v["role"], e)][v["type"]] += 1
            for v in r["visuals"]:
                self.type_by_role[v["role"]][v["type"]] += 1
                self.form_by_type[v["type"]][v["form"]] += 1
        # Visual budget and spacing (fix 7): which roles each story type
        # spends its visuals on, and how far apart visuals sit by length.
        self.role_mix = defaultdict(Counter)
        self.gap_words = defaultdict(list)
        self.summary_rate = defaultdict(lambda: [0, 0])
        self.summary_visuals = []  # (band, pct through the piece, type, role)
        for r in recs:
            for v in r["visuals"]:
                self.role_mix[r["archetype"]["main"]][v["role"]] += 1
            L = (r.get("length") or {}).get("words")
            if L:
                band = length_band(L)
                self.gap_words[band] += [v["words_before"] for v in r["visuals"] if v.get("words_before") is not None]
                self.summary_rate[band][1] += 1
                self.summary_rate[band][0] += any(v.get("summary") for v in r["visuals"])
                self.summary_visuals += [(band, (v.get("position") or {}).get("pct"), v["type"], v["role"]) for v in r["visuals"] if v.get("summary")]
        self.templates = {}
        for a, fns in fn_pos.items():
            self.templates[a] = {f: sum(p) / len(p) for f, p in fns.items()}
        # Text index for retrieval and archetype neighbours.
        self.profile_tokens = {r["id"]: tokenize(record_profile_text(r)) for r in recs}
        self.tfidf = TfIdf(list(self.profile_tokens.values()))
        self.profile_vecs = {i: self.tfidf.vec(t) for i, t in self.profile_tokens.items()}
        self.by_id = {r["id"]: r for r in recs}

    # ------------------------------------------------------------------ queries
    def evidence_profile(self, archetype):
        c = self.arch_evidence.get(archetype, Counter())
        tot = sum(c.values()) or 1
        return {k: v / tot for k, v in c.items()}

    def function_profile(self, archetype):
        c = self.arch_function.get(archetype, Counter())
        tot = sum(c.values()) or 1
        return {k: v / tot for k, v in c.items()}

    def p_has_visual(self, function, evidence):
        w, t = self.has_visual.get((function, evidence), [0, 0])
        # Beta(1,1) prior pulled toward the library-wide rate.
        allw = sum(x[0] for x in self.has_visual.values())
        allt = sum(x[1] for x in self.has_visual.values()) or 1
        prior = allw / allt
        return (w + 2 * prior) / (t + 2)

    def role_scores(self, function, evidence):
        """P(role | function, evidence) blended with P(role | evidence)."""
        out = Counter()
        a = self.role_by_fn_ev.get((function, evidence), Counter())
        b = self.role_by_ev.get(evidence, Counter())
        ta, tb = sum(a.values()), sum(b.values())
        for role in ROLES:
            s = 0.0
            if ta:
                s += 0.6 * a[role] / ta
            if tb:
                s += 0.4 * b[role] / tb
            out[role] = s
        return out, ta + tb

    def types_for(self, role, evidence):
        c = Counter(self.type_by_role_ev.get((role, evidence), Counter()))
        if not c:
            c = Counter(self.type_by_role.get(role, Counter()))
        return c

    def role_share(self, archetype):
        """Share of visuals per role for a story type, smoothed toward the whole library."""
        c = self.role_mix.get(archetype, Counter())
        allc = Counter()
        for x in self.role_mix.values():
            allc.update(x)
        n, na = sum(c.values()), sum(allc.values()) or 1
        return {r: (c[r] + 3 * allc[r] / na) / (n + 3) for r in ROLES}

    def summary_plan(self, words):
        """Whether pieces of this length usually carry an overview visual, and
        where and what kind, learned from the measured records. None while
        the band has fewer than 3 measured pieces or overviews in under a
        quarter of them."""
        band = length_band(words)
        have, n = self.summary_rate.get(band, (0, 0))
        if n < 3 or have / n < SUMMARY_MIN_RATE:
            return None
        pcts = sorted(p for _, p, _, _ in self.summary_visuals if p is not None)
        types = Counter(t for _, _, t, _ in self.summary_visuals)
        roles = Counter(r for _, _, _, r in self.summary_visuals)
        return {
            "band": band,
            "rate": round(have / n, 2),
            "measured": n,
            "pct": pcts[len(pcts) // 2] if pcts else 50.0,
            "role": roles.most_common(1)[0][0] if roles else "explain",
            "types": [t for t, _ in types.most_common()],
        }

    def typical_gap(self, words):
        """Median words between visuals in pieces of this length; None until measured."""
        g = sorted(self.gap_words.get(length_band(words), []))
        return g[len(g) // 2] if len(g) >= 8 else None

    def form_for(self, vtype):
        c = self.form_by_type.get(vtype)
        return c.most_common(1)[0][0] if c else "static"
