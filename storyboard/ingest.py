"""Step 1, ingest: split the article into numbered paragraphs and pull out the
people, places, dates, numbers, quotes and scenarios each one holds.

Plain regular expressions, no model: the output must be checkable and the
later steps only need counts and labels.
"""
import re
from dataclasses import dataclass, field

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d)s?\b")
DATE_RE = re.compile(rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\.?|(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?)\b")
MONTH_YEAR_RE = re.compile(rf"\b(?:in|by|since|until|from|on|of)\s+(?:early\s+|late\s+|mid-)?(?:{MONTHS})\b")
NUM_RE = re.compile(
    r"(?<![\w.])(?:US\$|S\$|\$|£|€|¥)?\d[\d,]*(?:\.\d+)?\s?(?:%|per\s?cent|percent|million|billion|trillion|bn|m\b|km|kilometres|kilometers|miles|kg|tonnes|hours|days|weeks|months|years|times|people|pairs|cm|metres|meters|GW|MW|kWh)?",
    re.I,
)
WORD_NUM_RE = re.compile(r"\b(?:half|a third|one-third|two-thirds|a quarter|dozens|hundreds|thousands|millions|billions)\b", re.I)
QUOTE_RE = re.compile(r"[“\"]([^”\"]{12,})[”\"]")
SPEECH_RE = re.compile(r"\b(?:says|said|told|explained|recalled|added|asked|according to|recalls|explains|adds|speaks to|warned|noted)\b", re.I)
TITLE_NAME_RE = re.compile(r"\b(?:Mr|Mrs|Ms|Mdm|Madam|Dr|Prof|Professor|Sir|President|Minister|Senator|Captain|Capt|Chief|Judge|General|Father|Sister)\.?\s+((?:[A-Z][a-z'’\-]+\s?){1,3})")
NAME_RE = re.compile(r"\b([A-Z][a-z'’\-]+(?:\s+[A-Z][a-z'’\-]+){1,2})\b")
ACRONYM_RE = re.compile(r"\b([A-Z]{3,6})s?\b")
SECOND_PERSON_RE = re.compile(r"\b(?:you|your|you're|you’re|you'd|you’d|yourself)\b", re.I)
IMPERATIVE_RE = re.compile(r"(?:^|[.!?]\s+)(?:Try|Choose|Pick|Select|Drag|Click|Tap|Build|Enter|Move|Use|Imagine|Guess|Find|Explore|Scroll|See|Compare)\b")
SCENARIO_RE = re.compile(r"\b(?:what if|imagine|suppose|if you|would you|could you|you could|you would|scenario|simulat\w*|calculat\w*|your own|test your)\b", re.I)
MEMORY_RE = re.compile(r"\b(?:remember|recall|nostalgi\w*|familiar|used to|childhood|growing up|old-school|which of these)\b", re.I)
PROCESS_RE = re.compile(
    r"\b(?:how|because|causes?|caused|leads? to|results? in|works?|process|mechanism|means that|which means|this means|so that|in order to|first|then|next|finally|step|stage|cycle|triggers?|drives?|depends? on|allows?|enables?|produces?|converts?|guided by|thanks to)\b",
    re.I,
)
LOCATION_RE = re.compile(
    r"\b(?:north\w*|south\w*|east\w*|west\w*|across|route|routes|flew|fly|flies|travel\w*|migrat\w*|border|region|regions|coast|island|ocean|sea|river|map|province|district|estate|city|cities|country|countries|town|village|neighbourhood|neighborhood|streets?|road|kilomet\w*|miles|corridor|oblast|nearby|area)\b",
    re.I,
)
MOVEMENT_RE = re.compile(r"\b(?:flew|fly|flies|flight|travel\w*|migrat\w*|moved|spread|crossed|journey\w*|launched|route|routes|flyway\w*|path)\b", re.I)
IMAGE_RE = re.compile(
    r"\b(?:footage|video|videos|photo\w*|images?|imagery|satellite|pictured|visible|seen (?:in|on|at)|appears? (?:in|on)|appeared|identified|shows?|showed|frame|frames|screenshots?|clip|clips|broadcast|aired|televis\w*)\b",
    re.I,
)
PARTS_RE = re.compile(
    r"\b(?:parts?|components?|engine|wings?|nose|warhead|fuselage|body|chips?|layers?|inside|made of|fitted|stacked|shelves|shelf|fridges?|signboard|structure|design|built|assembled|circuit|cells?|pieces?)\b",
    re.I,
)
REL_RE = re.compile(
    r"\b(?:network|connected|connections?|ties|alliance|allies|partners?|relationship\w*|links?|linked|between|access to|visa-free|coalition|together|bond\w*|rivals?|versus|vs)\b",
    re.I,
)
OWN_RE = re.compile(
    r"\b(?:(?:we|our team|our reporters|the reporting team|our analysis)\s+(?:\w+\s+)?(?:analy[sz]\w*|measur\w*|count\w*|track\w*|survey\w*|observ\w*|monitor\w*|found|compiled|filtered|mapped|visited|tested|recorded|collected)|our (?:analysis|observation|survey|research|measurement|data|count|investigation)|from our observation|analy[sz]ed \d)",
    re.I,
)
POLICY_RE = re.compile(
    r"\b(?:government|law|laws|policy|policies|regulat\w*|minist\w*|ban|banned|guidelines?|authorit\w*|council|agency|rules?|bill|court|legislat\w*|sanctions?|parliament|officials?|should|must|reform\w*|measures?|subsid\w+|licen[cs]\w*|tenders?|fix(?:es)?|review)\b",
    re.I,
)
OUTLOOK_RE = re.compile(
    r"\b(?:future|will|going forward|next year|in the coming|by 20\d\d|plans?|expected|expects?|remains? to be seen|uncertain|could become|may become|hopes?|ahead|eventually|successor|long-term)\b",
    re.I,
)
METHOD_RE = re.compile(r"\b(?:methodology|how we (?:did|made|reported)|we used|data (?:was|were|came) from|dataset|sourced from|this analysis uses|data for)\b", re.I)
HUMAN_RE = re.compile(r"\b(?:residents?|families|family|mother|father|daughter|son|wife|husband|children|parents?|grandkids|victims?|patients?|workers?|owners?|shopkeepers?|neighbours?|neighbors?|aged|\d{2},|years old)\b", re.I)
EXPERT_RE = re.compile(r"\b(?:professor|prof|lecturer|researcher|scientist|analyst|fellow|director|expert|spokes\w+|official|minister|chief|economist|associate|senior|head of|president of|according to|study|report)\b", re.I)
SOUND_RE = re.compile(r"\b(?:sound|hear|heard|hum|buzz|calls?|calling|song|sing\w*|listen\w*|noise|loud|whirr|music)\b", re.I)
SURPRISE_RE = re.compile(r"\b(?:only|nearly|almost|more than|fewer than|as many as|record|highest|lowest|doubled|tripled|times|first|biggest|largest|most)\b", re.I)

GAZETTEER = set(
    """Africa Asia Europe America Americas Australia Antarctica Atlantic Pacific Arctic Indian Mediterranean
Singapore Malaysia Indonesia Japan China Korea India Pakistan Bangladesh Vietnam Thailand Philippines Myanmar Cambodia Laos Taiwan
Russia Ukraine Iran Iraq Israel Gaza Syria Turkey Egypt Saudi Yemen Lebanon Jordan
Britain England Scotland Wales Ireland France Germany Spain Portugal Italy Netherlands Belgium Poland Sweden Norway Finland Denmark
Estonia Latvia Lithuania Greece Austria Switzerland Mexico Canada Brazil Argentina Chile Peru Colombia Venezuela Cuba
Nigeria Kenya Ethiopia Sudan Morocco Algeria Ghana Senegal Mauritania Congo
Kyiv Moscow Beijing Tokyo Seoul Pyongyang London Paris Berlin Washington California Texas York Jakarta Bangkok Manila Delhi
Mumbai Sydney Brisbane Melbourne Queensland Odessa Mykolaiv Kherson Kharkiv Crimea Tehran Brussels Geneva Hanoi Johor Penang
Changi Marina Punggol Sengkang Shunfu Toa Payoh Bugio Madeira Sahara Siberia Alaska Oaxaca Veracruz Nusantara Kalimantan Borneo Java Sumatra""".split()
)

STOP_NAMES = set(
    """The This That These Those There Their They When Where What Which While Who Why How However But And Over Under
In On At By For From With Into After Before During Since Until Among Between Every Each Some Many Most Today Yesterday
Mr Mrs Ms Dr Prof Madam January February March April May June July August September October November December
Monday Tuesday Wednesday Thursday Friday Saturday Sunday Our We You It He She His Her Its A An If As So Then Now Here""".split()
)


PLACE_PREFIX = set("Pulau Kampung Kampong Bukit Jalan Lake Mount Mt Port Fort Cape Gunung Sungai Tanjung Lorong Saint St New North South East West Upper Lower Greater".split())


@dataclass
class Paragraph:
    i: int  # 1-based paragraph number, the id every frame points back to
    text: str
    heading: bool = False
    words: int = 0
    numbers: list = field(default_factory=list)
    years: list = field(default_factory=list)
    dates: list = field(default_factory=list)
    quotes: list = field(default_factory=list)
    people: list = field(default_factory=list)
    places: list = field(default_factory=list)
    acronyms: list = field(default_factory=list)
    f: dict = field(default_factory=dict)  # feature counts


def split_paragraphs(text):
    """Blank-line separated blocks; a single-line block of under 12 words with no
    end punctuation is treated as a heading."""
    text = text.replace("\r\n", "\n").replace("​", "")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) <= 2 and text.count("\n") > 4:
        blocks = [b.strip() for b in text.split("\n") if b.strip()]
    out = []
    for b in blocks:
        lines = [ln.strip() for ln in b.split("\n") if ln.strip()]
        # Inside a block, single newlines inside prose are soft wraps.
        if len(lines) > 1 and all(len(ln.split()) >= 8 for ln in lines[:-1]):
            out.append((" ".join(lines), False))
            continue
        for ln in lines:
            words = len(ln.split())
            is_heading = words < 12 and not re.search(r"[.!?”\"]$", ln)
            out.append((ln, is_heading))
    return out


def _people(text):
    found = []
    for m in TITLE_NAME_RE.finditer(text):
        found.append(m.group(1).strip())
    for m in NAME_RE.finditer(text):
        name = m.group(1)
        first = name.split()[0]
        if first in STOP_NAMES or first in PLACE_PREFIX or any(w in GAZETTEER for w in name.split()):
            continue
        # A name is a person when it sits next to a speech verb or a comma-age.
        tail = text[m.end(): m.end() + 40]
        head = text[max(0, m.start() - 30): m.start()]
        if SPEECH_RE.search(tail) or SPEECH_RE.search(head) or re.match(r",\s*\d{2}\b", tail) or re.match(r",\s+(?:a|an|the|who|whose)\s", tail):
            found.append(name)
    seen, out = set(), []
    for n in found:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _places(text):
    out = []
    for w in re.findall(r"\b[A-Z][a-z]+\b", text):
        if w in GAZETTEER and w not in out:
            out.append(w)
    for m in re.finditer(r"\b((?:%s)\s+[A-Z][a-z]+)" % "|".join(PLACE_PREFIX - {"New", "North", "South", "East", "West", "Upper", "Lower", "Greater", "Saint", "St"}), text):
        if m.group(1) not in out:
            out.append(m.group(1))
    for m in re.finditer(r"\b(?:in|at|from|across|near|to|off)\s+((?:[A-Z][a-z]+\s?){1,3})", text):
        cand = m.group(1).strip()
        if cand.split()[0] not in STOP_NAMES and cand not in out and len(cand) > 3:
            if any(w in GAZETTEER for w in cand.split()) or re.search(r"(?:Road|Street|Island|Bay|River|Province|Estate|Park|Court|Valley|County|City)$", cand):
                out.append(cand)
    return out


def _numbers(text):
    nums = []
    for m in NUM_RE.finditer(text):
        s = m.group(0).strip().rstrip(",.")
        if re.fullmatch(r"\d", s):
            continue  # single digits are usually counts in prose ("3 shops"), not claims
        digits = re.sub(r"[^\d]", "", s)
        if not digits:
            continue
        # A bare year is a date, not a quantity.
        if YEAR_RE.fullmatch(s.rstrip("s")):
            continue
        if re.fullmatch(r"\d{1,2}", s) and int(s) <= 31 and DATE_RE.search(text[max(0, m.start() - 12): m.end() + 12]):
            continue
        nums.append(s)
    return nums


def is_significant(n):
    return bool(re.search(r"%|per|million|billion|trillion|\$|£|€|,\d{3}|\d{3,}|\.\d", n, re.I))


def analyse(i, text, heading=False):
    p = Paragraph(i=i, text=text, heading=heading, words=len(text.split()))
    p.years = YEAR_RE.findall(text)
    p.dates = DATE_RE.findall(text) + MONTH_YEAR_RE.findall(text)
    p.numbers = _numbers(text)
    p.quotes = QUOTE_RE.findall(text)
    p.people = _people(text)
    p.places = _places(text)
    p.acronyms = ACRONYM_RE.findall(text)
    sig_nums = [n for n in p.numbers if is_significant(n)]
    p.f = {
        "number": len(p.numbers) + 0.5 * len(sig_nums) + 0.5 * len(WORD_NUM_RE.findall(text)),
        "sig_number": len(sig_nums),
        "year": len(set(p.years)),
        "date": len(p.dates) + len(set(p.years)),
        "quote": len(p.quotes),
        "speech": len(SPEECH_RE.findall(text)),
        "people": len(p.people),
        "places": len(p.places),
        "location": len(LOCATION_RE.findall(text)) + 1.0 * len(p.places),
        "movement": len(MOVEMENT_RE.findall(text)),
        "process": len(PROCESS_RE.findall(text)),
        "image": len(IMAGE_RE.findall(text)),
        "parts": len(PARTS_RE.findall(text)),
        "relationships": len(REL_RE.findall(text)),
        "own": len(OWN_RE.findall(text)),
        "policy": len(POLICY_RE.findall(text)),
        "outlook": len(OUTLOOK_RE.findall(text)),
        "method": len(METHOD_RE.findall(text)),
        "second_person": len(SECOND_PERSON_RE.findall(text)),
        "imperative": len(IMPERATIVE_RE.findall(text)),
        "scenario": len(SCENARIO_RE.findall(text)),
        "memory": len(MEMORY_RE.findall(text)),
        "human": len(HUMAN_RE.findall(text)),
        "surprise": len(SURPRISE_RE.findall(text)),
        "expert": len(EXPERT_RE.findall(text)),
        "sound": len(SOUND_RE.findall(text)),
        "question": text.count("?"),
    }
    return p


def ingest(text, title=None):
    """Return (title, paragraphs). The first heading-like line is taken as the
    headline when no title is given."""
    blocks = split_paragraphs(text)
    if title is None and blocks and blocks[0][1]:
        title = blocks.pop(0)[0]
    paras = [analyse(n + 1, t, h) for n, (t, h) in enumerate(blocks)]
    return title or "", paras


def glossary(paras):
    """Acronyms and where each is first used and first explained."""
    first_use, explained = {}, {}
    for p in paras:
        for a in set(p.acronyms):
            first_use.setdefault(a, p.i)
            if re.search(rf"\({a}\)|{a}\s*\(|{a},\s+(?:which|the|a|an)\b|{a}\s+(?:stands for|is short for)", p.text):
                explained.setdefault(a, p.i)
    return first_use, explained
