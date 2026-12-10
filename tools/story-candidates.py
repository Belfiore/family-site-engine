#!/usr/bin/env python3
"""Suggest family stories that a site's research already holds the evidence for.

    python3 tools/story-candidates.py --site path/to/site [--out DIR] [--top N] [--force]

It reads one site (people, sources, places, assets, the researcher's notes in data/discoveries.json, the stories it
already has) and looks for nine shapes of story: a crossing, war service, one rich document, a household over time,
records that disagree, a name that changed, an occupation over decades, children lost young, and a brick wall broken.
A person several of them come back to is joined into a tenth, a life, so one story is not told as four.
Each candidate comes with an evidence pack: a few plain sentences on what the story is, what the dates add up to (ages,
a widowhood, children lost, the distance from home), a timeline with ages and the family's events beside the person's own,
the researcher's notes where they belong, the sources, the record pictures, what disagrees, what is missing, and whether
a story on the site already covers it.

It changes nothing in the site. It writes two files, story-candidates.json and story-candidates.md, in the output
folder (story-candidates/ in the site folder unless --out says otherwise), and the build never publishes that folder.
They are suggestions for a person to read through, step 1 of the story pipeline (candidates, Story Scout, Story
Writer, check, the maintainer approves). See docs/story-candidates.md.

Rules it keeps:
  * the privacy rule of the Discovery Timeline: people who are living, or in a hidden region (tree.hiddenRegions), are
    withheld (build/discoveries.py: build_snapshot, is_living, public_ok). public_ok matches a withheld person's full
    display name. This tool also matches the shorter forms the research uses for that same person (the name without a
    maiden name in brackets, a middle name left out, knownAs, a quoted nickname, and a first name no one else uses).
    A living relative of someone in a candidate is named with their relationship and nothing else: no id, dates, places,
    pictures, occupations or records. People in a hidden region are left out entirely, even when timeline.showRegions
    shows them on the timeline. A fact, source or picture whose words name a withheld person is left out;
  * which facts come from one document is decided by build/findings.py, as everywhere in the engine;
  * nothing is made up: every fact is a claim the data makes or a note the researcher wrote, quoted as it is. What is
    missing is listed as a gap, never filled in. What the dates add up to is a sum over dated claims, kept apart from
    the facts, marked as worked out, and listing the claims it came from. No date is read out of free text;
  * standard library only, no network, no model: the same data always gives the same files, byte for byte.
"""
import argparse, datetime, json, math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ENGINE_ROOT, 'build'))
import discoveries as D  # noqa: E402
import findings as F  # noqa: E402
import media, occupations, sitecfg, stories, timeline  # noqa: E402

# ---------------------------------------------------------------------------------------------------------------------
# Thresholds and weights: every number and word list the rules use, in one place.
# ---------------------------------------------------------------------------------------------------------------------
# 1 Crossing: born in one country, records later in another. Strong when one of these records is cited.
CROSSING_RECORD = re.compile(r'\b(passenger|manifest|naturali[sz]|immigra|emigra|arrivals?\b|border crossing|ship\b|ships\b|steamship|voyage)', re.I)
# 2 War service: words that mark military service, and words that mark a draft registration. A draft registration alone
#   is still a candidate (the source is a military record) but is not strong and says so: registering is not serving.
MILITARY = re.compile(r'\b(military|army|navy|naval|marine corps|marines|regiment|enlist\w*|veterans?|soldiers?|'
                      r'sailors?|service record|discharge|national guard|militia|infantry|cavalry|artillery|world war|civil war|war of \d{4}|'
                      r'killed in action|sergeant|corporal|lieutenant|private first class|air force|coast guard)\b', re.I)
DRAFT = re.compile(r'\bdraft\b', re.I)
DRAFT_WORDS = re.compile(r'(\bworld war\s+(i{1,3}|one|two|\d)\s+)?\bdraft\b(\s+(registration|registrations|cards?|boards?))?', re.I)
DRAFT_MIN_OWN_RECORDS = 2       # a draft card counts for the person who registered: at least this many of their own records cite it
# 3 One rich document: one source behind this many facts (pictures of it are not facts) about at least
#   RICH_DOC_MIN_PEOPLE_WITH_FACTS people, or behind RICH_DOC_MIN_FACTS_MANY_PEOPLE facts about RICH_DOC_MIN_PEOPLE people.
#   Sources of these types gather many documents and are not one document.
RICH_DOC_MIN_FACTS = 8
RICH_DOC_MIN_PEOPLE_WITH_FACTS = 2
RICH_DOC_MIN_PEOPLE = 4
RICH_DOC_MIN_FACTS_MANY_PEOPLE = 4
RICH_DOC_SKIP_TYPES = re.compile(r'compiled|genealog|family history|family tree|online tree|^web$|website|\bindex\b', re.I)
# 4 Household over time: one address (or a place this exact) in this many records with different years, spanning this long.
HOUSEHOLD_MIN_RECORDS = 3
HOUSEHOLD_MIN_SPAN_YEARS = 10
HOUSEHOLD_PRECISIONS = ('address', 'building', 'street')
# 5 Records that disagree: a note or a source's note with one of these words says so. At least this many disagreements.
DISAGREE = re.compile(r'\b(conflict\w*|disagree\w*|discrepan\w*|contradict\w*|inconsisten\w*|differs?|differing|mismatch\w*)\b', re.I)
DISAGREE_MIN = 1
# 6 Name change or variants: at least this many other names (nameVariants, knownAs) besides the display name. A name that only
#   writes out or shortens the display name (its words in order, an initial for a word) is not another name; words in
#   brackets in the display name (a maiden name, "born Briggs") are left out of that comparison.
NAME_MIN_OTHER_NAMES = 1
# 7 Occupation over decades: one title or employer held across this many years, or by a parent and a child.
OCCUPATION_MIN_SPAN_YEARS = 20
# 8 Clustered child deaths: this many children of one couple dying under this age, within this many years.
CHILD_DEATH_MIN = 2
CHILD_DEATH_MAX_AGE = 12
CHILD_DEATH_WINDOW_YEARS = 10

# 9 Brick wall broken: researcher findings of these types (connection: tied to a parent; correction: of a person or a parent link).
# The child's own birth or baptism record joins the evidence when the data has one with a source. Read
# only from fields: the birth, a "baptised" place event, or a fact or timeline item whose label says baptism or christening
BAPTISM = re.compile(r'\b(baptis\w*|baptiz\w*|christen\w*)', re.I)

# 10 A life in several threads: a person the other shapes keep coming back to. Candidates of this many different shapes
#    about one person are joined into one life; strong with LIFE_STRONG_THREADS, or when one of its threads is strong,
#    so a life does not rank below a thread of its own.
LIFE_MIN_THREADS = 2
LIFE_STRONG_THREADS = 3

# What the dates add up to: plain sums over dated claims, never a new fact. Each says which claims it was worked out from.
# Only a full date the data does not call approximate gives an exact figure; anything else says "about". A date the data
# gives as "before", "after", "between" or "or" is not used for a sum at all.
YOUNG_AT_PARENT_DEATH = 16        # a parent's death is told when the child was under this age
CHILD_AT_HOME = 14                # "children under 14" when a parent is widowed or serves
SHORT_LIFE, LONG_LIFE = 45, 85    # died before this age; lived to this age
MARRIED_YOUNG, MARRIED_LATE = 18, 40
SPOUSE_AGE_GAP = 10               # years between the partners
MANY_CHILDREN = 8
NEAR_KM, FAR_KM = 40, 300         # born near each other; far from home
COARSE_PLACES = ('country', 'state', 'province', 'region', 'county')    # a place this wide is not measured from
MARRIAGE_ENDED = re.compile(r'\b(divorc\w*|annul\w*|separat\w*|dissol\w*)', re.I)    # in a marriage's note: no widowhood, no length
POSTHUMOUS_DAYS = 300             # born this soon after the father's death
AFTER_BIRTH_DAYS = 60             # a mother's death this soon after a birth
CLOSE_DEATHS_DAYS = 366           # a couple dying this close together
RECORD_GAP_YEARS = 25             # this long with nothing dated between two records
MANY_HOMES = 3                    # recorded living in this many different places
SOLE_SOURCE_MIN = 3               # one rich document: the only source for this many of its facts
FAMILY_MIN_GENERATIONS = 3        # "across the family": a line of at least this many generations
FAMILY_MIN_LONG_LIFE = 70         # the longest life is told when it reached this age
FAMILY_MIN_LONG_MARRIAGE = 20     # the longest marriage is told when it lasted this many years
FAMILY_MIN_CHILDREN = 4           # the largest family is told when it had this many children on record
FAMILY_MIN_BORN_IN_ONE_PLACE = 3  # a birthplace is told when this many people were born there
INSIGHTS_MAX = 10                 # per candidate, the weightiest first
# how much each is worth as a story: 3 changes a life, 2 is a turn in it, 1 is colour, 0 is only told
INSIGHT_WEIGHT = {
    'parent-died': 3, 'born-after-father-died': 3, 'orphaned': 3, 'children-lost': 3, 'died-after-a-birth': 3,
    'named-after-sibling': 3, 'married-far-from-home': 3, 'widowed-with-children': 3,
    'widowed': 2, 'died-close-together': 2, 'long-life': 2, 'short-life': 2, 'far-from-home': 2, 'born-abroad-first': 2,
    'siblings-married-siblings': 2, 'marriage-of-note': 2, 'many-children': 2, 'crossing-age': 2, 'service-age': 2,
    'household-children': 2, 'parents-at-loss': 2, 'line-pushed-back': 2, 'only-source': 2,
    'marriage': 1, 'children': 1, 'eldest-or-youngest': 1, 'named-after-grandparent': 1, 'record-gap': 1, 'trades': 1,
    'homes': 1, 'generations': 1, 'children-survived': 1,
    'birth-order': 0,
}

# the Markdown summary: at most this many candidates of a shape get a row and an evidence pack there, so one shape does not
# fill it. Every candidate stays in the full list at the end of story-candidates.md and in story-candidates.json. A thread
# that is part of a life is shown under that life, not on a row of its own
SUMMARY_MAX_PER_SHAPE = {'rich-document': 3}
SHORT_LIST = 5                    # the candidates told in a few sentences at the top of story-candidates.md

# The score: points per signal, each capped, then the total. Story interest: INTEREST_POINTS for each point of weight of
# the sums shown with the candidate. Already covered: the total is multiplied by a fraction.
POINTS_PER_SOURCE, MAX_SOURCE_POINTS = 3, 30
YEARS_PER_POINT, MAX_YEAR_POINTS = 5, 20
POINTS_PER_IMAGE, MAX_IMAGE_POINTS = 2, 20
CONFIDENCE_POINTS = {'confirmed': 2, 'probable': 1, 'family tradition': 0, 'unverified': 0}
MAX_CONFIDENCE_POINTS = 20
STRONG_POINTS = 10
INTEREST_POINTS, MAX_INTEREST_POINTS = 2, 20       # story interest: points for each unit of weight of what the dates add up to
COVERED_FACTOR = {'all': (1, 2), 'some': (3, 4), 'none': (1, 1)}

SCHEMA_VERSION = 2                     # 2: the timeline holds dated facts only (undated ones in "undated"); sums, in brief, lives
OUT_NAME = 'story-candidates'          # the default output folder in the site; build/build_site.py never publishes it
NOTE = 'Suggestions only. Not published. Review every fact against its record before using any of this.'
FIXED_NOW = '1970-01-01T00:00:00Z'      # the researcher's notes are read without a clock, so a second run gives the same files
CORE_KINDS = ('birth', 'death', 'burial', 'spouse')
RECORD_GIVES = {'birth': ('birth', 'births'), 'spouse': ('marriage', 'marriages'), 'death': ('death', 'deaths'), 'burial': ('burial', 'burials'),
                'residence': ('home', 'homes'), 'occupation': ('occupation', 'occupations'), 'immigration': ('immigration record', 'immigration records'),
                'voyage': ('voyage', 'voyages')}             # what one rich document is said to be a source for
PLACE_EVENT_CLAIM = {'spouse': 'married', 'residence': 'lived', 'birth': 'born', 'death': 'died', 'burial': 'buried', 'occupation': 'worked',
                     'voyage': 'sailed', 'immigration': 'sailed'}      # a map event of this type says what the claim already says
ONE_PERSON_SHAPES = ('crossing', 'war-service', 'disagreement', 'names', 'brick-wall', 'life')    # told through one person's life
VITAL_KINDS = ('birth', 'death', 'burial', 'spouse', 'parent')
ISO_DATE = re.compile(r'^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$')
LOOSE_DATE = re.compile(r'\b(before|after|bef|aft|by|between|or)\b', re.I)
ABOUT_DATE = re.compile(r'\b(about|abt|around|circa|ca|c|approx\w*|est\w*|calculated|probably|possibly|perhaps|early|late|mid)\b|[?~]', re.I)
DASHES = {0x2012: '-', 0x2013: '-', 0x2014: '-', 0x2015: '-'}

SHAPES = [
    ('crossing', 'Crossing', 'Born in one country, with records later in another; stronger with an immigration, voyage, passenger, '
                             'manifest or naturalization record.'),
    ('war-service', 'War service', 'A military record cited by the person\'s own records (a draft card by at least %d of them), a "served" place '
                                   'event, or a fact, occupation or finding about the person in military words. Strong with evidence of service; '
                                   'a draft registration alone is not strong.' % DRAFT_MIN_OWN_RECORDS),
    ('rich-document', 'One rich document', 'One source (one document, as build/findings.py decides) behind %d or more facts about %d or more '
                                           'people, or %d or more facts about %d or more people. Strong when the site has a picture of it; only pictures of '
                                           'this document count as its record images.'
                                           % (RICH_DOC_MIN_FACTS, RICH_DOC_MIN_PEOPLE_WITH_FACTS, RICH_DOC_MIN_FACTS_MANY_PEOPLE, RICH_DOC_MIN_PEOPLE)),
    ('household', 'Household over time', 'One address, or a place exact to the %s, in %d or more records with different years, spanning %d or '
                                         'more years.' % ('/'.join(HOUSEHOLD_PRECISIONS), HOUSEHOLD_MIN_RECORDS, HOUSEHOLD_MIN_SPAN_YEARS)),
    ('disagreement', 'Records that disagree', 'Alternate dates, an occupation whose records conflict, a correction, or a note saying the '
                                              'records disagree.'),
    ('names', 'Name change or variants', 'At least %d other name (nameVariants, knownAs) besides the display name, not counting a name that only '
                                         'writes it out or shortens it.' % NAME_MIN_OTHER_NAMES),
    ('occupation', 'Occupation over decades', 'One occupation title or employer held across %d or more years, or by a parent and a child.'
                                              % OCCUPATION_MIN_SPAN_YEARS),
    ('child-deaths', 'Children lost young', '%d or more children of one couple dying under %d, within %d years.'
                                            % (CHILD_DEATH_MIN, CHILD_DEATH_MAX_AGE, CHILD_DEATH_WINDOW_YEARS)),
    ('brick-wall', 'Brick wall broken', 'A researcher\'s connection finding that ties a person to a parent, or a correction of a person or a '
                                        'parent link. The person\'s own birth or baptism record, when the data has one with a source, is part '
                                        'of the evidence.'),
    ('life', 'A life in several threads', 'A person who is at the centre of candidates of %d or more of the shapes above: they are joined '
                                          'into one life, with all their evidence. Strong with %d or more, or when one of them is strong.' % (LIFE_MIN_THREADS, LIFE_STRONG_THREADS)),
]
SHAPE_NAME = {s[0]: s[1] for s in SHAPES}
YEAR = re.compile(r'(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)')


# ---------------------------------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------------------------------
def years_in(*values):
    out = []
    for v in values:
        if v not in (None, ''): out += [int(y) for y in YEAR.findall(str(v))]
    return out


def first_year(*values):
    ys = years_in(*values)
    return ys[0] if ys else None


def no_dashes(o):
    """Every string in o with long dashes made plain hyphens: the site style, applied to what the data says too."""
    if isinstance(o, str): return o.translate(DASHES)
    if isinstance(o, list): return [no_dashes(x) for x in o]
    if isinstance(o, dict): return {k: no_dashes(v) for k, v in o.items()}
    return o


def join(parts, sep=', '):
    return sep.join(str(p).strip() for p in parts if p not in (None, '') and str(p).strip())


def and_list(items):
    items = [i for i in items if i]
    if len(items) <= 2: return ' and '.join(items)
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def span_text(a, b):
    if a is None: return ''
    return str(a) if a == b else '%d to %d' % (a, b)


def shorten(s, n=90):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    if len(s) <= n: return s
    cut = s[:n].rsplit(' ', 1)[0].rstrip(',;:')
    return cut + '...'


def read_json(path):
    """(document, status): status is 'read', 'missing' or 'unreadable: why'."""
    if not os.path.exists(path): return None, 'missing'
    try:
        with open(path, encoding='utf-8') as f: return json.load(f), 'read'
    except (OSError, ValueError, UnicodeDecodeError) as e:
        return None, 'unreadable: %s' % type(e).__name__


def listed(doc, key):
    v = (doc or {}).get(key) if isinstance(doc, dict) else None
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def site_commit(site):
    try:
        p = subprocess.run(['git', '-C', site, 'rev-parse', 'HEAD'], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    out = p.stdout.decode('utf-8', 'replace').strip()
    return out if p.returncode == 0 and re.match(r'^[0-9a-f]{40}$', out) else None


def ids_in(p, key):
    """The person ids in one of a person's family lists, whatever shape the list is in."""
    v = p.get(key)
    return [i for i in (D.idof(r) for r in v) if isinstance(i, str)] if isinstance(v, list) else []


def related_pages(p):
    out = []
    for r in p.get('relatedPages') or []:
        u = r if isinstance(r, str) else ((r.get('url') or r.get('href') or '') if isinstance(r, dict) else '')
        if u: out.append(u.split('#')[0])
    return out


# A nickname written in quotes in a display name. Straight single quotes are left alone: they are apostrophes (O'Brien).
_QUOTED_NAME = re.compile(r'"([^"]+)"|“([^”]+)”|‘([^’]+)’|«([^»]+)»')
_PAREN = re.compile(r'\([^)]*\)')
_MAIDEN_LEAD = re.compile(r'^(?:born|nee|née|formerly)\s+', re.I)
# A bare first name that is a month names a date as often as a person ("born May 1891"). The longer form ("May Keene")
# is still matched. Abbreviations are not listed: "Jan" is kept when it is really someone's name.
_BARE_MONTHS = frozenset({
    'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december',
    'januar', 'februar', 'marz', 'mai', 'juni', 'juli', 'oktober', 'dezember'})


def _words(s):
    return D.norm(s).split() if s else []


def _quoted(s):
    return [''.join(g for g in m if g) for m in _QUOTED_NAME.findall(s or '')]


def _maiden_words(s):
    """The name inside brackets, without a leading "born" or "nee": "(Shaw)", "(born Briggs)"."""
    out = []
    for raw in _PAREN.findall(s or ''):
        inner = _MAIDEN_LEAD.sub('', raw[1:-1].strip())
        ws = [w for w in _words(inner) if len(w) >= 2]
        if ws: out.append(ws)
    return out


def _core_words(s):
    """The display name with a maiden name in brackets, and a quoted nickname, taken out. Initials (one letter) go too."""
    plain = _QUOTED_NAME.sub(' ', _PAREN.sub(' ', s or ''))
    return [w for w in _words(plain) if len(w) >= 2]


def _name_bits(p):
    bits = [p.get('displayName'), p.get('givenNames'), p.get('surname'), p.get('knownAs')]
    for v in p.get('nameVariants') or []:
        if isinstance(v, dict): bits.append(v.get('name'))
    return [b for b in bits if isinstance(b, str)]


def name_forms(p):
    """(phrases, bare words) that refer to this person, taken only from the name fields.

    A phrase is at least two words: the display name, that name with a bracketed maiden name removed, the same with a
    middle name or initial left out ("Clara Jo Young" and "Clara Young"), knownAs or a quoted nickname plus the
    surname, and the same for each nameVariant. A bare word is one given name, knownAs or quoted nickname. A surname
    on its own is not a bare word, and neither is a two-letter name ("Jo", an initial)."""
    phrases, bare = set(), set()
    display = p.get('displayName') or ''
    given = [w for w in _words(p.get('givenNames') or '') if len(w) >= 2]
    surname = _words(p.get('surname') or '')

    def add_phrase(words):
        words = [w for w in words if w]
        if len(words) >= 2: phrases.add(' '.join(words))

    shown = _words(display)
    add_phrase(shown)
    if len(shown) == 1 and len(shown[0]) >= 3: bare.add(shown[0])
    core = _core_words(display)
    add_phrase(core)
    if len(core) >= 2: add_phrase([core[0], core[-1]])
    if given and surname:
        add_phrase(given + surname)
        add_phrase([given[0]] + surname)
    if len(given) >= 2: add_phrase(given)
    bare.update(w for w in given if len(w) >= 3)
    for maiden in _maiden_words(display):
        if given:
            add_phrase([given[0]] + maiden)
            add_phrase(given + maiden)
        elif core:
            add_phrase([core[0]] + maiden)
    nicks = []
    if isinstance(p.get('knownAs'), str) and p['knownAs'].strip(): nicks.append(p['knownAs'])
    nicks += _quoted(display)
    for v in p.get('nameVariants') or []:
        if not isinstance(v, dict) or not isinstance(v.get('name'), str) or not v['name'].strip(): continue
        vw = _words(v['name'])
        add_phrase(vw)
        if len(vw) == 1 and len(vw[0]) >= 3 and vw[0] not in surname: bare.add(vw[0])
        vcore = _core_words(v['name'])
        add_phrase(vcore)
        if len(vcore) >= 2: add_phrase([vcore[0], vcore[-1]])
        nicks += _quoted(v['name'])
        for maiden in _maiden_words(v['name']):
            if vcore: add_phrase([vcore[0]] + maiden)
    for nick in nicks:
        nw = _words(nick)
        if not nw: continue
        if len(nw) == 1:
            if len(nw[0]) >= 3: bare.add(nw[0])
        else:
            add_phrase(nw)
        if surname: add_phrase(nw + surname)
    return phrases, bare


def name_tokens(p):
    """Every word of three letters or more in this person's names, so a shared word is not matched on its own."""
    out = set()
    for b in _name_bits(p):
        out.update(w for w in _words(b) if len(w) >= 3)
    return out


def private_name_phrases(people, withheld):
    """The phrases that name a withheld person and do not equally name someone who may be shown.

    Who is withheld is the timeline's decision (the ids in snap.withheld). How the name is written is decided here,
    because public_ok matches only the full display name, and changing that would change the published timeline.

    A single word is kept only when no person who may be shown uses it. "William" is not kept when a deceased William
    Hartley is on the page and a living William Keene is withheld: matching it would drop William Hartley's records.
    "William Keene" is still kept. A month is never a bare word, because a date is not a person. When the exact phrase
    is also a name of someone who may be shown, it is not kept either: the two cannot be told apart, and dropping it
    would drop the other person's evidence."""
    withheld = set(withheld)
    public_phrases, public_words = set(), set(_BARE_MONTHS)
    for p in people:
        if not isinstance(p, dict) or not p.get('id') or p['id'] in withheld: continue
        phrases, bare = name_forms(p)
        public_phrases |= phrases
        public_words |= name_tokens(p)
        public_words |= bare
    out = set()
    for p in people:
        if not isinstance(p, dict) or p.get('id') not in withheld: continue
        phrases, bare = name_forms(p)
        out |= {x for x in phrases if x not in public_phrases}
        out |= {w for w in bare if len(w) >= 3 and w not in public_words}
    return tuple(sorted(out, key=lambda s: (-len(s), s)))


# ---------------------------------------------------------------------------------------------------------------------
# reading the site
# ---------------------------------------------------------------------------------------------------------------------
class Site:
    """Everything read from one site, with the withheld people taken out by the engine's own rules."""

    def __init__(self, site):
        self.site = site
        self.cfg = sitecfg.load(site)
        ddir = os.path.join(site, (self.cfg.get('data') or {}).get('dir') or 'data')
        self.inputs = {}

        def doc(name, path=None):
            d, st = read_json(path or os.path.join(ddir, name))
            self.inputs[os.path.relpath(path or os.path.join(ddir, name), site).replace(os.sep, '/')] = st
            return d
        people_doc, sources_doc, places_doc = doc('people.json'), doc('sources.json'), doc('places.json')
        assets_doc = doc('assets.json')
        curated_doc = doc(None, timeline.curated_path(site, self.cfg))
        self.people = listed(people_doc, 'people')
        self.people = [p for p in self.people if isinstance(p.get('id'), str) and p['id']]
        self.by = {p['id']: p for p in self.people}
        # people in a hidden region are left out here even when timeline.showRegions lets the timeline name them
        cfg = dict(self.cfg, timeline=dict(self.cfg.get('timeline') or {}, showRegions=[]))
        self.snap = D.build_snapshot(site, cfg, {'meta': people_doc.get('meta') if isinstance(people_doc, dict) else None, 'people': self.people},
                                     {'sources': listed(sources_doc, 'sources')}, {'places': listed(places_doc, 'places')},
                                     {'discoveries': listed(curated_doc, 'discoveries')})
        s = self.snap
        # shorter forms of a withheld name. public_ok, called from withheld_words, still matches the full display name.
        self.private_names = private_name_phrases(self.people, s.withheld)
        self.living = {p['id'] for p in self.people if D.is_living(p)}
        self.public = set(s.persons)
        # in a hidden region: left out entirely, living or not (the region rule of build_snapshot, which withholds both)
        meta = (people_doc.get('meta') if isinstance(people_doc, dict) else None) or {}
        regions = set((self.cfg.get('tree') or {}).get('hiddenRegions') or (meta.get('hiddenRegions') if isinstance(meta, dict) else None) or [])
        self.hidden = (set(s.withheld) - self.living) | {p for p in self.living if self.by[p].get('region') in regions}
        self.sources = s.sources
        self.places = s.places
        self.index = F.SourceIndex(self.sources)
        self.left_out = {'findings about a withheld person': 0, 'facts naming a withheld person': 0, 'sources naming a withheld person': 0,
                         'pictures of a withheld person': 0}
        self.countries = {D.norm(p.get('country')): p.get('country') for p in self.places.values() if isinstance(p.get('country'), str) and p['country'].strip()}
        self.note_of_atom = {}
        for d in sorted(listed(curated_doc, 'discoveries'), key=lambda d: str(d.get('id') or '')):
            for k in d.get('covers') or []:
                if isinstance(k, str) and d.get('id'): self.note_of_atom.setdefault(k, str(d['id']))
        self.source_ok = {sid: not self.withheld_words(sid, src.get('title'), src.get('url'), src.get('note')) for sid, src in self.sources.items()}
        self.left_out['sources naming a withheld person'] = sum(1 for v in self.source_ok.values() if not v)
        self.facts = self.claim_facts() + self.finding_facts()
        self.facts.sort(key=lambda f: f['key'])
        self.facts_of, self.fact = {}, {f['key']: f for f in self.facts}
        for f in self.facts:
            for pid in f['personIds']: self.facts_of.setdefault(pid, []).append(f)
        # the family links the sums use, read from the same claims (so nobody withheld is in them): a child's parents, a
        # parent's children, a couple's marriage claim. And, from the data as it is, whether a person has a child or a
        # brother or sister the site may not show: then nothing is said about being the first, the last or the only one
        self.parents_of, self.children_of, self.partners_of, self.all_children = {}, {}, {}, {}
        for f in self.facts:
            v = (s.atoms.get(f['key']) or {}).get('v') or {}
            if f['kind'] == 'parent' and v.get('child') and v.get('parent'):
                self.parents_of.setdefault(v['child'], []).append(v['parent'])
                self.children_of.setdefault(v['parent'], []).append(v['child'])
            elif f['kind'] == 'spouse' and len(f['personIds']) == 2:
                a, b = f['personIds']
                self.partners_of.setdefault(a, []).append((b, f['key']))
                self.partners_of.setdefault(b, []).append((a, f['key']))
        for p in self.people:
            for par in ids_in(p, 'parents'): self.all_children.setdefault(par, set()).add(p['id'])
            for kid in ids_in(p, 'children'): self.all_children.setdefault(p['id'], set()).add(kid)
        # a marriage whose note says it ended before a death: no widowhood and no length is worked out for it. The note is
        # read only to hold a sum back, never to say anything
        self.ended = set()
        for p in self.people:
            for sp in p.get('spouses') if isinstance(p.get('spouses'), list) else []:
                if isinstance(sp, dict) and isinstance(sp.get('note'), str) and MARRIAGE_ENDED.search(sp['note']) and isinstance(D.idof(sp), str):
                    self.ended.add(frozenset((p['id'], D.idof(sp))))
        self._insights, self._kin = {}, {}
        try:
            table = media.derive(site, self.cfg, self.people, list(self.sources.values()), assets_doc if isinstance(assets_doc, dict) else {})
        except Exception:      # an asset file in a shape the media module cannot read: no pictures, rather than no candidates
            table = {}
        self.images, self.not_records = {}, set()
        for k, a in sorted(table.items()):
            if media.is_photo(a, self.sources):
                self.not_records.add(k)
                continue
            pids = [p for p in a.get('personIds') or [] if isinstance(p, str)]
            if any(p in s.withheld or p not in s.names for p in pids) or self.withheld_words(k, a.get('id'), a.get('title')):
                self.left_out['pictures of a withheld person'] += 1
                self.not_records.add(k)
                continue
            self.images[k] = {'file': k, 'assetId': a.get('id'), 'personIds': pids,
                              'sourceIds': sorted({self.canon(x) for x in a.get('sourceIds') or [] if self.canon(x)})}
        self.stories = self.read_stories()

    # the one privacy door: a text that names a withheld person is not used. public_ok matches the full display name.
    # The phrases added here are the shorter forms of that same name. The family line does not come through this door:
    # a living relative is still written out as the display name and the relationship.
    def withheld_words(self, *texts):
        blob = ' '.join(str(t).replace('-', ' ') for t in texts if t)
        if not D.public_ok({'headline': blob}, self.snap): return True
        n = ' ' + D.norm(blob) + ' '
        return any((' %s ' % p) in n for p in self.private_names)

    def canon(self, sid):
        return self.index.canon.get(sid) if isinstance(sid, str) else None

    def name(self, pid):
        return self.snap.names.get(pid) or pid

    def place_name(self, plid):
        return (self.places.get(plid) or {}).get('name') or ''

    def shown(self, pid):
        """A person the sums may use: not withheld, not a placeholder."""
        return pid in self.public and pid in self.by and not self.by[pid].get('placeholder')

    def sex(self, pid):
        x = (self.by.get(pid) or {}).get('sex')
        return x if isinstance(x, str) else None

    def his(self, pid):
        return {'M': 'his', 'F': 'her'}.get(self.sex(pid), 'their')

    def he(self, pid):
        return {'M': 'he', 'F': 'she'}.get(self.sex(pid), 'they')

    def rel(self, pid, kind):
        """father, mother, son, daughter, husband, wife, brother, sister: from the sex the data gives, or the plain word."""
        words = {'parent': ('father', 'mother'), 'child': ('son', 'daughter'), 'spouse': ('husband', 'wife'), 'sibling': ('brother', 'sister'),
                 'grandparent': ('grandfather', 'grandmother')}[kind]
        return {'M': words[0], 'F': words[1]}.get(self.sex(pid), 'partner' if kind == 'spouse' else kind)

    def hides_a_child(self, pid):
        return any(not self.shown(k) for k in self.all_children.get(pid, ()))

    def on_record(self, pid):
        """" on record", saying so when a living child is not counted. Whether a living child is counted never depends on
        that child's dates: the words are there for every sum about this person's children, or for none."""
        return ' on record' + (', not counting anyone living' if any(k in self.living and k not in self.hidden for k in self.all_children.get(pid, ())) else '')

    def the(self, country):
        """A country as a sentence names it: "the United States"."""
        c = str(country or '')
        return ('the ' + c) if re.match(r'(?i)(united|netherlands|philippines|czech republic|bahamas|isle of)\b', c) else c

    def country_of(self, place_ids, place_text=''):
        """The country a claim is in: its place's country, or the last part of its place words when that is exactly a
        country this site's places use. None when the data does not say."""
        for pl in place_ids or []:
            c = (self.places.get(pl) or {}).get('country')
            if isinstance(c, str) and c.strip(): return c.strip()
        last = D.norm(str(place_text or '').split(',')[-1]) if place_text else ''
        return self.countries.get(last) if last else None

    # ---- facts: the engine's claims, and the researcher's findings
    def claim_facts(self):
        out = []
        for key in sorted(self.snap.atoms):
            a = self.snap.atoms[key]
            if a['kind'] in ('person', 'place', 'photo') or not a['p']: continue
            text, date, place, extra = self.describe(a)
            if not text: continue
            if self.withheld_words(text):
                self.left_out['facts naming a withheld person'] += 1
                continue
            sids = [x for x in a['src'] if self.source_ok.get(x, not self.withheld_words(x))]
            urls = [self.sources[x].get('url') for x in sids if x in self.sources and self.sources[x].get('url')]
            f = {'key': key, 'kind': a['kind'], 'text': text, 'personIds': list(a['p']), 'sourceIds': sids, 'sourceText': None,
                 'url': urls[0] if urls else None, 'confidence': a['conf'], 'date': date or None, 'year': first_year(date),
                 'place': place or None, 'placeIds': list(a['pl']), 'discoveryId': self.note_of_atom.get(key), 'findType': None}
            f.update(extra)
            f['docs'] = sorted({self.canon(x) or ('id:' + x) for x in sids})
            out.append(f)
        return out

    def describe(self, a):
        """(text, date, place, extra) for one claim, in plain words from the data. The engine adds only connecting words."""
        k, v, names = a['kind'], a['v'], [self.name(p) for p in a['p']]
        who = names[0]
        if k in ('birth', 'death', 'burial'):
            verb = {'birth': 'born', 'death': 'died', 'burial': 'buried'}[k]
            return '%s: %s %s' % (who, verb, join([date_words(v), v.get('place')])), v.get('date'), v.get('place'), {}
        if k == 'parent':
            return '%s is a child of %s' % (self.name(v['child']), self.name(v['parent'])), None, None, {}
        if k == 'spouse':
            what = 'married' if (v.get('rel') or 'marriage') == 'marriage' else 'were partners'
            ww = join([date_words(v), v.get('place')])
            return '%s and %s %s%s' % (names[0], names[-1], what, (', ' + ww) if ww else ''), v.get('date'), v.get('place'), {}
        if k == 'residence':
            parts = [x.strip() for x in str(v.get('place') or '').split(',') if x.strip()]
            while parts and v.get('address') and D.norm(parts[0]) in D.norm(v['address']): parts.pop(0)      # "14 Park Row, Leeds" already names Leeds
            where = join([v.get('address'), ', '.join(parts)])
            return '%s: lived at %s%s' % (who, where, (' (%s)' % v['years']) if v.get('years') else ''), v.get('years'), where, \
                   {'address': v.get('address') or None}
        if k == 'occupation':
            t = v.get('title') + ((' for %s' % v['employer']) if v.get('employer') else '') + ((', %s' % v['place']) if v.get('place') else '')
            t += (' (%s)' % v['years']) if v.get('years') else ''
            t += ('; recorded as "%s"' % v['recorded']) if v.get('recorded') else ''
            return '%s: %s' % (who, t), v.get('years'), v.get('place'), {'title': v.get('title'), 'employer': v.get('employer') or None}
        if k == 'immigration':
            return '%s: immigration%s' % (who, (', ' + join([v.get('date'), v.get('port'), ('ship ' + v['ship']) if v.get('ship') else '']))
                                          if (v.get('date') or v.get('port') or v.get('ship')) else ''), v.get('date'), v.get('port'), {}
        if k == 'voyage':
            dep, arr = (a['c'].split('|') + ['', ''])[:2]
            t = 'voyage' + ((' on the %s' % v['ship']) if v.get('ship') else '') + ((' from %s' % v['from']) if v.get('from') else '') + \
                ((' to %s' % v['to']) if v.get('to') else '') + ((', %s' % join([dep, arr], ' to ')) if (dep or arr) else '')
            return '%s: %s' % (who, t), dep or arr or None, v.get('to') or v.get('from'), {}
        if k == 'fact':
            return '%s: %s%s' % (who, v.get('label'), (': %s' % v['value']) if v.get('value') else ''), None, None, {}
        if k == 'event':
            return '%s: %s%s' % (who, v.get('label'), (': %s' % v['event']) if v.get('event') else ''), v.get('date'), \
                   self.place_name(a['pl'][0]) if a['pl'] else None, {}
        if k == 'document':
            what = v.get('caption') or v.get('alt') or os.path.basename(v.get('file') or '')
            return '%s: document, %s' % (who, what), None, None, {'file': media.norm(v.get('file') or '') or None}
        if k == 'placeevent':
            return '%s at %s: %s' % ((v.get('type') or 'event').capitalize(), v.get('place'), and_list(names)), v.get('date'), v.get('place'), \
                   {'eventType': v.get('type') or None}
        return None, None, None, {}

    def finding_facts(self):
        """The researcher's notes, read the way the timeline reads them (discoveries.overlay), one at a time so each keeps its id."""
        out, manual, s = [], self.snap.manual, self.snap
        try:
            for n, m in enumerate(manual):
                if set(m.get('people') or []) & s.withheld:
                    self.left_out['findings about a withheld person'] += 1
                    continue
                s.manual = [m]
                for e in D.overlay([], s, FIXED_NOW):
                    # public_ok sees the full display name, in every language it stores. The headline and the citation
                    # are what this tool writes out, so a short form there is checked too. A picture's alt text is not
                    # written out, and is not a reason to drop the finding.
                    src_text = (e.get('source') or {}).get('text')
                    if not D.public_ok(e, s) or self.withheld_words(e.get('headline'), src_text):
                        self.left_out['facts naming a withheld person'] += 1
                        continue
                    d = m['d']
                    covered = [s.atoms[k] for k in e.get('atoms') or [] if k in s.atoms]
                    dated = sorted((first_year(x['v'].get('date') or x['v'].get('years')), x['v'].get('date') or x['v'].get('years'))
                                   for x in covered if first_year(x['v'].get('date') or x['v'].get('years')))
                    places = [x['v'].get('place') for x in covered if x['v'].get('place')]
                    sid, keys = F.source_of(e, self.index)
                    src = e.get('source') or {}
                    nid = str(d.get('id')) if d.get('id') else ('inline-%d' % n)
                    out.append({'key': 'note:%s' % nid, 'kind': 'finding', 'text': e.get('headline') or '', 'personIds': list(e.get('personIds') or []),
                                'sourceIds': [sid] if sid and self.source_ok.get(sid, True) else [], 'sourceText': src.get('text') if not sid else None,
                                'url': src.get('url') or ((self.sources.get(sid) or {}).get('url') if sid else None) or None,
                                'confidence': e.get('confidence'), 'date': dated[0][1] if dated else None, 'year': dated[0][0] if dated else None,
                                'place': places[0] if places else None, 'placeIds': list(e.get('placeIds') or []),
                                'discoveryId': str(d['id']) if d.get('id') else None, 'findType': e.get('type'), 'focus': e.get('focus'),
                                'covers': [k for k in e.get('atoms') or []], 'file': media.norm(e['image']) if e.get('image') else None,
                                'docs': [sid] if sid else sorted(keys[:1])})
        finally:
            s.manual = manual
        return [f for f in out if f['text']]

    # ---- the stories the site already has
    def read_stories(self):
        out = []
        d = os.path.join(self.site, sitecfg.STORIES_DIR)
        if os.path.isdir(d):
            self.inputs[sitecfg.STORIES_DIR.replace(os.sep, '/') + '/'] = 'read'
            for name in sorted(os.listdir(d)):
                if not name.lower().endswith('.md') or name.startswith(('.', '_')): continue
                try:
                    with open(os.path.join(d, name), encoding='utf-8') as f: meta, _ = stories.front_matter(f.read())
                except (OSError, UnicodeDecodeError, ValueError):
                    meta = None
                if not isinstance(meta, dict): continue
                ids = meta.get('people') if isinstance(meta.get('people'), list) else []
                out.append({'story': '%s/%s' % (sitecfg.STORIES_DIR.replace(os.sep, '/'), name), 'title': str(meta.get('title') or name),
                            'draft': meta.get('draft') is True, 'people': sorted({str(i) for i in ids if str(i) in self.public})})
        else:
            self.inputs[sitecfg.STORIES_DIR.replace(os.sep, '/') + '/'] = 'missing'
        for it in stories.section_items(self.cfg, 'stories'):
            href = it['href'].split('#')[0]
            ids = sorted(p['id'] for p in self.people if p['id'] in self.public and href in related_pages(p))
            out.append({'story': href, 'title': str(it.get('label') or href), 'draft': False, 'people': ids})
        return out


# ---------------------------------------------------------------------------------------------------------------------
# the detectors: one function each, each returning [(subject key, subjects, evidence facts, reason, strong, extra)]
# ---------------------------------------------------------------------------------------------------------------------
def subjects_ok(S, pids):
    return [p for p in pids if p in S.public and not S.by[p].get('placeholder')]


def cited_sources(S, facts):
    return sorted({x for f in facts for x in f['sourceIds'] if x in S.sources})


def detect_crossing(S):
    out = []
    for pid in subjects_ok(S, sorted(S.public)):
        facts = own_facts(S, pid)
        claims = [f for f in facts if f['kind'] != 'finding']
        birth = next((f for f in claims if f['key'] == 'birth:' + pid), None)
        born_in = S.country_of(birth['placeIds'], birth['place']) if birth else None
        later = []
        for f in claims:
            if f is birth or f['kind'] == 'parent': continue
            c = S.country_of(f['placeIds'], f['place'])
            if c and born_in and D.norm(c) != D.norm(born_in): later.append((f['year'] if f['year'] is not None else 10 ** 6, f['key'], c, f))
        moves = [f for f in claims if f['kind'] in ('immigration', 'voyage')]
        record_words = [x for x in cited_sources(S, facts) if CROSSING_RECORD.search(join([S.sources[x].get('type'), S.sources[x].get('title')], ' '))]
        if not later and not moves: continue
        later.sort(key=lambda t: (t[0], t[1]))
        countries = []
        for t in later:
            if t[2] not in countries: countries.append(t[2])
        if later:
            reason = '%s was born in %s; %d later record%s place%s %s in %s.' % (
                S.name(pid), S.the(born_in), len(later), '' if len(later) == 1 else 's', 's' if len(later) == 1 else '',
                {'M': 'him', 'F': 'her'}.get(S.sex(pid), 'them'), and_list([S.the(x) for x in countries]))
        else:
            reason = '%s has %s.' % (S.name(pid), and_list(['an immigration record' if f['kind'] == 'immigration' else 'a voyage' for f in moves][:2]))
        strong = bool(moves or record_words)
        if strong:
            reason += ' Crossing evidence: %s.' % and_list(
                (['an immigration record'] if any(f['kind'] == 'immigration' for f in moves) else []) +
                (['a voyage'] if any(f['kind'] == 'voyage' for f in moves) else []) +
                ['"%s"' % shorten(S.sources[x].get('title'), 60) for x in record_words[:2]])
        ev = [birth] if birth else []
        ev += [t[3] for t in later] + moves + [f for f in facts if set(f['sourceIds']) & set(record_words)]
        away = next((t[3] for t in later if t[3]['year'] is not None), None)        # the first dated record in another country
        home = [f for f in claims if f['year'] is not None and f['kind'] != 'parent' and born_in and away and f['year'] <= away['year']
                and D.norm(S.country_of(f['placeIds'], f['place']) or '') == D.norm(born_in)]
        out.append({'key': pid, 'subjects': [pid], 'about': [pid], 'evidence': ev, 'reason': reason, 'strong': strong,
                    'from': born_in, 'to': countries[0] if countries else None, 'moveYear': min([f['year'] for f in moves if f['year']] or [0]) or None,
                    'moves': [f['key'] for f in moves], 'firstAway': away['key'] if away else None,
                    'backHome': bool(away and any(f['year'] is not None and f['year'] > away['year'] and f['kind'] != 'parent' and
                                                  D.norm(S.country_of(f['placeIds'], f['place']) or '') == D.norm(born_in) for f in claims)),
                    'lastHome': max(home, key=lambda f: (f['year'], f['key']))['key'] if home else None})
    return out


def detect_war_service(S):
    out = []
    def kind_of(text):
        """'service', 'draft' or None. Draft words ("World War I Draft Registration Cards") do not count as service."""
        if MILITARY.search(DRAFT_WORDS.sub(' ', text or '')): return 'service'
        return 'draft' if DRAFT.search(text or '') else None

    def src_kind(s):
        if DRAFT.search(s.get('title') or ''): return kind_of(s.get('title'))        # a draft card is a draft card, whatever its type says
        return kind_of(join([s.get('type'), s.get('title')], ' '))
    kinds = {sid: src_kind(s) for sid, s in S.sources.items()}
    for pid in subjects_ok(S, sorted(S.public)):
        facts = own_facts(S, pid)
        cites = {}
        for f in facts:
            for x in f['sourceIds']: cites.setdefault(x, set()).add(f['key'])
        counted = {x for x, k in kinds.items() if k == 'service' or (k == 'draft' and len(cites.get(x, ())) >= DRAFT_MIN_OWN_RECORDS)}
        by_src = [f for f in facts if set(f['sourceIds']) & counted]
        served = [f for f in facts if f['kind'] == 'placeevent' and f.get('eventType') == 'served']
        words = [f for f in facts if f not in by_src and f not in served and f['kind'] in ('fact', 'event', 'occupation', 'finding')
                 and kind_of(f['text'])]
        if not (by_src or served or words): continue
        srcs = sorted({x for f in by_src for x in f['sourceIds'] if x in counted})
        service = served or [x for x in srcs if kinds[x] == 'service'] or \
            [f for f in by_src + words if f['kind'] in ('fact', 'event', 'occupation', 'finding') and kind_of(f['text']) == 'service']
        bits = []
        if srcs: bits.append('%d military source%s cited (%s)' % (len(srcs), '' if len(srcs) == 1 else 's', and_list(['"%s"' % shorten(S.sources[x].get('title'), 50) for x in srcs[:2]])))
        if served: bits.append('%d "served" place event%s' % (len(served), '' if len(served) == 1 else 's'))
        if words: bits.append('%d fact%s or finding%s in military words' % (len(words), '' if len(words) == 1 else 's', '' if len(words) == 1 else 's'))
        if not service: bits.append('a draft registration only, no record of service')
        ev = by_src + served + words
        # the years of the service itself: not the birth or the death that a military record also happens to give
        dated = sorted((f['year'], f['key']) for f in ev if f['kind'] not in VITAL_KINDS + ('finding',) and f['year'])
        out.append({'key': pid, 'subjects': [pid], 'about': [pid], 'evidence': ev, 'reason': '%s: %s.' % (S.name(pid), '; '.join(bits)),
                    'strong': bool(service), 'draftOnly': not service, 'years': (dated[0][0], dated[-1][0]) if dated else None,
                    'firstDated': dated[0][1] if dated else None, 'sources': len(srcs)})
    return out


def own_facts(S, pid):
    """A person's claims, and the researcher's findings that are about them (the person a finding names first), not the
    findings that only mention them (a son's draft card that names his mother)."""
    return [f for f in S.facts_of.get(pid, []) if f['kind'] != 'finding' or f.get('focus') == pid]


def detect_rich_document(S):
    groups = {}
    for f in S.facts:
        for d in f['docs']: groups.setdefault(d, []).append(f)
    out = []
    for key in sorted(groups):
        sid = key if key in S.sources else None
        src = S.sources.get(sid) or {}
        if sid and RICH_DOC_SKIP_TYPES.search(str(src.get('type') or '')): continue
        if sid and not S.source_ok.get(sid, True): continue
        facts = groups[key]
        claims = [f for f in facts if f['kind'] != 'document']          # a picture of the record is counted as a picture, not a fact
        people = sorted({p for f in claims for p in f['personIds'] if p in S.public})
        if not ((len(claims) >= RICH_DOC_MIN_FACTS and len(people) >= RICH_DOC_MIN_PEOPLE_WITH_FACTS) or
                (len(claims) >= RICH_DOC_MIN_FACTS_MANY_PEOPLE and len(people) >= RICH_DOC_MIN_PEOPLE)): continue
        title = src.get('title') if sid else next((f['sourceText'] for f in facts if f['sourceText']), key)
        if not sid and S.withheld_words(title): continue
        files = doc_pictures(S, sid, facts)
        reason = '"%s" is behind %d fact%s about %d %s.' % (shorten(title, 80), len(claims), '' if len(claims) == 1 else 's', len(people),
                                                          'person' if len(people) == 1 else 'people')
        if files: reason += ' The site has a picture of it.'
        out.append({'key': sid or 'cite-' + D.sha(key), 'subjects': people, 'about': [], 'evidence': facts, 'reason': reason, 'strong': bool(files),
                    'claims': len(claims),
                    'images': files, 'document': {'sourceId': sid, 'title': title, 'type': src.get('type') if sid else None, 'url': src.get('url') if sid else None}})
    return out


def doc_pictures(S, sid, facts):
    """The pictures of one document: the record pictures tied to its source, and the files its own facts show. Not the
    pictures of the other sources those facts also cite."""
    files = {f['file'] for f in facts if f.get('file')}
    imgs = [i for k, i in sorted(S.images.items()) if k in files or (sid and sid in i['sourceIds'])]
    return imgs + [{'file': f, 'assetId': None, 'personIds': [], 'sourceIds': []} for f in sorted(files)
                   if f not in S.images and f not in S.not_records and not S.withheld_words(f)]


def detect_household(S):
    groups = {}
    for f in S.facts:
        if f['kind'] == 'residence':
            if f.get('address'): k = 'a:' + D.norm(f['address'])
            elif f['placeIds'] and exact_place(S, f['placeIds'][0]): k = 'p:' + f['placeIds'][0]
            else: continue
        elif f['kind'] == 'placeevent' and f.get('eventType') == 'lived' and f['placeIds'] and exact_place(S, f['placeIds'][0]):
            k = 'p:' + f['placeIds'][0]
        else:
            continue
        if k in ('a:', 'p:'): continue
        groups.setdefault(k, []).append(f)
    out = []
    for k in sorted(groups):
        facts = groups[k]
        years = sorted({y for f in facts for y in years_in(f['date'])})
        dated = sorted({first_year(f['date']) for f in facts if first_year(f['date'])})
        if len(dated) < HOUSEHOLD_MIN_RECORDS or not years or years[-1] - years[0] < HOUSEHOLD_MIN_SPAN_YEARS: continue
        people = sorted({p for f in facts for p in f['personIds'] if p in S.public})
        where = next((f['address'] for f in facts if f.get('address')), None) or S.place_name(k[2:]) or k[2:]
        srcs = {d for f in facts for d in f['docs']}
        reason = '%s appears in %d records with different years, %s, for %s.' % (where, len(dated), span_text(years[0], years[-1]),
                                                                                and_list([S.name(p) for p in people]))
        out.append({'key': D.slug(where)[:60] or D.sha(k), 'subjects': people, 'about': people, 'evidence': facts, 'reason': reason,
                    'strong': len(srcs) >= 3, 'where': where, 'years': (years[0], years[-1]), 'records': len(dated)})
    return out


def exact_place(S, plid):
    p = S.places.get(plid) or {}
    return p.get('precision') in HOUSEHOLD_PRECISIONS or p.get('kind') == 'home'


def conflicts_of(S, pid):
    """What disagrees about one person: [{what, says: [{value, sourceIds}], note?}], from the data as it is."""
    p, out = S.by[pid], []
    for kind in ('birth', 'death', 'burial'):
        e = p.get(kind)
        if not isinstance(e, dict): continue
        alts = [x for x in e.get('alternates') or [] if isinstance(x, dict)]
        if alts:
            says = [{'value': join([e.get('display') or e.get('date'), e.get('place')]), 'sourceIds': ok_sources(S, e.get('sourceIds'))}]
            says += [{'value': join([x.get('display') or x.get('date'), x.get('place')]), 'sourceIds': ok_sources(S, x.get('sourceIds')),
                      **({'note': x['note']} if x.get('note') else {})} for x in alts]
            out.append({'what': '%s date' % kind, 'says': says, 'evidence': ['%s:%s' % (kind, pid)]})
        if DISAGREE.search(str(e.get('note') or '')):
            out.append({'what': '%s note' % kind, 'note': e['note'], 'says': [], 'evidence': ['%s:%s' % (kind, pid)]})
    for o in p.get('occupations') or []:
        if isinstance(o, dict) and o.get('title') and occupations.state(o) == 'conflicting':
            says = [{'value': e.get('transcription') or e.get('stance'), 'stance': e.get('stance'), 'sourceIds': ok_sources(S, [e.get('sourceId')])}
                    for e in occupations.evidence_of(o)]
            out.append({'what': 'occupation: %s' % o['title'], 'says': says, 'evidence': []})
    for field in ('residences', 'occupations', 'facts', 'timeline', 'spouses', 'nameVariants'):
        for x in p.get(field) or []:
            if isinstance(x, dict) and DISAGREE.search(str(x.get('note') or '')):
                out.append({'what': '%s note' % field, 'note': x['note'], 'says': [], 'evidence': []})
    for f in S.facts_of.get(pid, []):
        if f['kind'] == 'finding' and f['findType'] == 'correction':
            out.append({'what': 'correction', 'note': f['text'], 'says': [], 'evidence': [f['key']]})
    seen = set()
    for f in S.facts_of.get(pid, []):
        for sid in f['sourceIds']:
            n = (S.sources.get(sid) or {}).get('note')
            if sid not in seen and DISAGREE.search(str(n or '')):
                seen.add(sid)
                out.append({'what': 'source note', 'note': n, 'says': [], 'sourceIds': [sid], 'evidence': []})
    return [c for c in out if not S.withheld_words(c.get('note'), *[s.get('value') for s in c['says']])]


def ok_sources(S, ids):
    return [x for x in ids or [] if isinstance(x, str) and x in S.sources and S.source_ok.get(x, True)]


def detect_disagreement(S):
    out = []
    for pid in subjects_ok(S, sorted(S.public)):
        cs = conflicts_of(S, pid)
        if len(cs) < DISAGREE_MIN: continue
        keys = {k for c in cs for k in c['evidence']}
        ev = [f for f in S.facts_of.get(pid, []) if f['key'] in keys]
        strong = any(len(c['says']) >= 2 and all(s['sourceIds'] for s in c['says']) for c in cs)
        out.append({'key': pid, 'subjects': [pid], 'about': [pid], 'evidence': ev, 'strong': strong, 'conflicts': cs,
                    'reason': '%s: %d disagreement%s in the records (%s).' % (S.name(pid), len(cs), '' if len(cs) == 1 else 's',
                                                                             and_list(sorted({c['what'] for c in cs})))})
    return out


def same_name(a, b):
    """Whether one name only writes out or shortens the other: the shorter one's words appear in order in the longer one,
    each the same word or an initial of it. "Thomas H. Hartley" and "Thomas Henry Hartley"; not "Ellen" and "Eleanor"."""
    ta, tb = D.norm(a).split(), D.norm(b).split()
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    i = 0
    for w in short:
        while i < len(long_) and not (w == long_[i] or (len(w) == 1 and long_[i][0] == w) or (len(long_[i]) == 1 and w[0] == long_[i])):
            i += 1
        if i == len(long_): return False
        i += 1
    return bool(short)


def other_names(S, pid):
    p = S.by[pid]
    own = D.norm(p.get('displayName') or '')
    plain = re.sub(r'\([^)]*\)', ' ', p.get('displayName') or '')        # without "(Briggs)" or "(born Briggs)"
    out = []
    if isinstance(p.get('knownAs'), str) and p['knownAs'].strip() and D.norm(p['knownAs']) not in own.split() and D.norm(p['knownAs']) != own:
        out.append({'name': p['knownAs'].strip(), 'how': 'known as', 'sourceIds': []})
    for v in p.get('nameVariants') or []:
        if isinstance(v, dict) and isinstance(v.get('name'), str) and v['name'].strip() and D.norm(v['name']) != own \
                and D.norm(v['name']) not in [D.norm(x['name']) for x in out]:
            out.append({'name': v['name'].strip(), 'how': 'variant', 'sourceIds': ok_sources(S, v.get('sourceIds')),
                        **({'note': v['note']} if v.get('note') else {}), **({'confidence': v['confidence']} if v.get('confidence') else {})})
    return [x for x in out if not same_name(x['name'], plain) and not S.withheld_words(x['name'], x.get('note'))]


def detect_names(S):
    out = []
    for pid in subjects_ok(S, sorted(S.public)):
        names = other_names(S, pid)
        if len(names) < NAME_MIN_OTHER_NAMES: continue
        out.append({'key': pid, 'subjects': [pid], 'about': [pid], 'evidence': [], 'names': names,
                    'strong': len(names) >= 2 or any(x['sourceIds'] for x in names),
                    'reason': '%s is also recorded as %s.' % (S.name(pid), and_list(['"%s"' % x['name'] for x in names]))})
    return out


def detect_occupation(S):
    out, used = [], []
    for field in ('title', 'employer'):
        groups = {}
        for f in S.facts:
            if f['kind'] == 'occupation' and f.get(field) and D.norm(f[field]):
                groups.setdefault(D.norm(f[field]), []).append(f)
        for k in sorted(groups):
            facts = groups[k]
            holders = sorted({f['personIds'][0] for f in facts if f['personIds'][0] in S.public})
            for comp in family_parts(S, holders):
                ev = [f for f in facts if f['personIds'][0] in comp]
                keys = sorted(f['key'] for f in ev)
                if keys in used: continue
                years = sorted({y for f in ev for y in years_in(f['date'])})
                span = years[-1] - years[0] if years else 0
                gens = len(comp) >= 2
                if span < OCCUPATION_MIN_SPAN_YEARS and not gens: continue
                used.append(keys)
                label = ev[0][field]
                bits = []
                if gens: bits.append('held by %s, linked as parent and child' % and_list([S.name(p) for p in comp]))
                else: bits.append('held by %s' % S.name(comp[0]))
                if years: bits.append('across %s (%d years)' % (span_text(years[0], years[-1]), span))
                out.append({'key': '%s-%s' % (D.slug(label)[:40], comp[0]), 'subjects': comp, 'about': comp, 'evidence': ev, 'strong': gens,
                            'reason': '%s "%s" %s.' % ('The occupation' if field == 'title' else 'The employer', label, ', '.join(bits)),
                            'label': label, 'field': field, 'years': (years[0], years[-1]) if years else None})
    return out


def family_parts(S, pids):
    """The people in pids grouped by parent and child links among them, each group sorted, groups in order."""
    left, parts = list(pids), []
    links = {p: set(ids_in(S.by[p], 'parents')) | set(ids_in(S.by[p], 'children')) for p in pids}
    while left:
        stack, comp = [left.pop(0)], set()
        while stack:
            x = stack.pop()
            if x in comp: continue
            comp.add(x)
            stack += [y for y in left if y in links[x] or x in links[y]]
        left = [y for y in left if y not in comp]
        parts.append(sorted(comp))
    return parts


def age_at_death(p):
    d = p.get('death') if isinstance(p.get('death'), dict) else {}
    if isinstance(d.get('age'), int) and not isinstance(d.get('age'), bool): return d['age']
    if isinstance(d.get('age'), str) and re.match(r'^\d{1,3}$', d['age'].strip()): return int(d['age'])
    b = p.get('birth') if isinstance(p.get('birth'), dict) else {}
    bd, dd = str(b.get('date') or ''), str(d.get('date') or '')
    by_, dy = first_year(bd), first_year(dd)
    if by_ is None or dy is None: return None
    if re.match(r'^\d{4}-\d{2}-\d{2}$', bd) and re.match(r'^\d{4}-\d{2}-\d{2}$', dd):
        return dy - by_ - (1 if dd[5:] < bd[5:] else 0)
    return dy - by_


def detect_child_deaths(S):
    couples = {}
    for pid in sorted(S.public):
        p = S.by[pid]
        parents = tuple(sorted(x for x in set(ids_in(p, 'parents')) if x in S.public))
        if not parents: continue
        age = age_at_death(p)
        dy = first_year((p.get('death') or {}).get('date')) if isinstance(p.get('death'), dict) else None
        if age is not None and dy is not None and 0 <= age < CHILD_DEATH_MAX_AGE:
            couples.setdefault(parents, []).append((dy, pid, age))
    out = []
    for parents in sorted(couples):
        deaths = sorted(couples[parents])
        best = []
        for i in range(len(deaths)):        # the most deaths inside one window
            run = [d for d in deaths[i:] if d[0] - deaths[i][0] <= CHILD_DEATH_WINDOW_YEARS]
            if len(run) > len(best): best = run
        if len(best) < CHILD_DEATH_MIN: continue
        kids = [d[1] for d in best]
        ev = [f for k in kids for f in S.facts_of.get(k, []) if f['kind'] in ('birth', 'death', 'burial')]
        out.append({'key': '-and-'.join(parents), 'subjects': list(parents) + kids, 'about': list(parents), 'evidence': ev, 'strong': len(best) >= 3,
                    'parents': list(parents), 'years': (best[0][0], best[-1][0]), 'lost': [(k, a, y) for y, k, a in best],
                    'reason': '%d children of %s died under %d, in %s: %s.' % (
                        len(best), and_list([S.name(x) for x in parents]), CHILD_DEATH_MAX_AGE, span_text(best[0][0], best[-1][0]),
                        and_list(['%s (age %d, %d)' % (S.name(k), a, y) for y, k, a in best]))})
    return out


def detect_brick_wall(S):
    per = {}
    for f in S.facts:
        if f['kind'] != 'finding' or f['findType'] not in ('connection', 'correction'): continue
        pairs = []
        for k in f.get('covers') or []:
            a = S.snap.atoms.get(k)
            if a and a['kind'] == 'parent': pairs.append((a['v']['child'], a['v']['parent']))
        ps = [p for p in f['personIds'] if p in S.public]
        for c in ps:
            for par in ps:
                if par in ids_in(S.by[c], 'parents') and (c, par) not in pairs: pairs.append((c, par))
        if f['findType'] == 'connection':
            if not pairs: continue
            for c, par in pairs: per.setdefault(c, {'f': [], 'par': set()}); per[c]['f'].append(f); per[c]['par'].add(par)
        else:
            kinds = {(S.snap.atoms.get(k) or {}).get('kind') for k in f.get('covers') or []}
            if not (pairs or kinds & {'person', 'parent'}): continue
            c = pairs[0][0] if pairs else next((x['p'][0] for x in (S.snap.atoms.get(k) for k in f.get('covers') or []) if x and x['p']), None)
            if c not in S.public: continue
            per.setdefault(c, {'f': [], 'par': set()})
            per[c]['f'].append(f)
            per[c]['par'] |= {par for ch, par in pairs if ch == c}
    out = []
    for c in sorted(per):
        if c not in S.public or S.by[c].get('placeholder'): continue
        fs = sorted({f['key']: f for f in per[c]['f']}.values(), key=lambda f: f['key'])
        pars = sorted(p for p in per[c]['par'] if p in S.public)
        conn = [f for f in fs if f['findType'] == 'connection']
        bits = []
        if conn: bits.append('%d connection finding%s tie%s %s to %s' % (len(conn), '' if len(conn) == 1 else 's', 's' if len(conn) == 1 else '',
                                                                    S.name(c), and_list([S.name(p) for p in pars]) or 'a parent'))
        if len(fs) > len(conn): bits.append('%d correction%s' % (len(fs) - len(conn), '' if len(fs) - len(conn) == 1 else 's'))
        born = birth_records(S, c)
        if born:
            what = and_list(sorted({'birth' if f['kind'] == 'birth' else 'baptism' for f in born}))
            n_src = len({d for f in born for d in f['docs']})
            bits.append('the record of %s\'s %s (%d source%s) is part of the evidence' % (S.name(c), what, n_src, '' if n_src == 1 else 's'))
        links = [f for f in S.facts_of.get(c, []) if f['kind'] == 'parent' and ((S.snap.atoms.get(f['key']) or {}).get('v') or {}).get('child') == c]
        ev = fs + links + born         # the findings, the links to the parents (not to the person's own children), and the birth
        reason = '; '.join(bits)
        out.append({'key': c, 'subjects': [c] + pars, 'about': [c], 'evidence': ev, 'strong': any(f['confidence'] == 'confirmed' for f in fs),
                    'parents': pars, 'birthRecords': [f['key'] for f in born], 'findings': [f['key'] for f in conn] or [f['key'] for f in fs], 'reason': (reason[:1].upper() + reason[1:] + '.') if reason else ''})
    return out


def birth_records(S, pid):
    """A person's birth or baptism, from the data's own fields only: the birth, a "baptised" place event, or a fact or
    timeline item labelled as a baptism or christening. Only those that cite a source: a record, not a date alone. A
    researcher's finding is not read for it: that would be reading free text."""
    out = []
    for f in S.facts_of.get(pid, []):
        if not f['sourceIds']: continue
        v = (S.snap.atoms.get(f['key']) or {}).get('v') or {}
        if f['kind'] == 'birth' or (f['kind'] == 'placeevent' and str(v.get('type') or '').lower() == 'baptised') or \
                (f['kind'] in ('fact', 'event') and BAPTISM.search(str(v.get('label') or ''))):
            out.append(f)
    return out


DETECTORS = [('crossing', detect_crossing), ('war-service', detect_war_service), ('rich-document', detect_rich_document),
             ('household', detect_household), ('disagreement', detect_disagreement), ('names', detect_names),
             ('occupation', detect_occupation), ('child-deaths', detect_child_deaths), ('brick-wall', detect_brick_wall)]


# ---------------------------------------------------------------------------------------------------------------------
# what the dates add up to: sums over dated claims. Never a new fact: each is marked as worked out, lists the claims it
# came from, uses only people the site may show, and is dropped if its words would name someone withheld
# ---------------------------------------------------------------------------------------------------------------------
ORDINALS = ('first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth')


def moment(S, key):
    """When a dated claim happened, for sums: (year, the day or None, exact). None when the data gives no one date
    ("before 1850", "1845 or 1846"). exact only for a full date the data does not call approximate."""
    f = S.fact.get(key)
    if not f or not f['date']: return None
    m = ISO_DATE.match(str(f['date']).strip())
    if not m:                                                # "1871 to 1911": a home or a trade, counted from its first year
        return (f['year'], None, False) if f['kind'] not in VITAL_KINDS and f['year'] else None
    v = (S.snap.atoms.get(key) or {}).get('v') or {}
    kind, _, pid = key.partition(':')
    e = (S.by.get(pid) or {}).get(kind) if kind in ('birth', 'death', 'burial') else None
    qual = str(e.get('dateQualifier') or '').lower() if isinstance(e, dict) else ''
    words = str(v.get('display') or '')
    if qual in ('before', 'after') or LOOSE_DATE.search(words): return None
    day = None
    if m.group(2) and m.group(3) and qual in ('', 'exact') and not ABOUT_DATE.search(words):
        try: day = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError: day = None
    return (int(m.group(1)), day, day is not None)


def whole_years(a, b):
    """(whole years from one moment to a later one, exact), or None when the second is not later."""
    if not a or not b: return None
    if a[1] and b[1]:
        if b[1] < a[1]: return None
        return (b[1].year - a[1].year - ((b[1].month, b[1].day) < (a[1].month, a[1].day)), True)
    return (b[0] - a[0], False) if b[0] >= a[0] else None


def days_apart(a, b):
    return (b[1] - a[1]).days if a and b and a[1] and b[1] else None


def age_words(n, exact):
    if n == 0: return 'under 1'
    return ('%d' if exact else 'about %d') % n


def days_words(d):
    if d < 14: return '%d day%s' % (d, '' if d == 1 else 's')
    if d < 60: return 'about %d weeks' % int(round(d / 7.0))
    return 'about %d months' % int(round(d / 30.44))


def km_between(S, key_a, key_b):
    """The distance between the places of two claims, in km. None when either has no place exact enough to measure from."""
    pts = []
    for k in (key_a, key_b):
        f = S.fact.get(k)
        pl = S.places.get(f['placeIds'][0]) if f and f['placeIds'] else None
        if not pl or str(pl.get('precision') or '').lower() in COARSE_PLACES: return None
        lat, lng = pl.get('lat'), pl.get('lng')
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lat, lng)): return None
        pts.append((math.radians(lat), math.radians(lng)))
    (la1, lo1), (la2, lo2) = pts
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def two_figures(x):
    """8, 43, 440, 4300: a distance is not known more closely than that."""
    x = int(round(x))
    if x < 100: return x
    p = 10 ** (len(str(x)) - 2)
    return int(x / float(p) + 0.5) * p


def km_words(d):
    return 'about %s km (%s miles)' % ('{:,}'.format(two_figures(d)), '{:,}'.format(two_figures(d * 0.621371)))


def place_of(S, key):
    f = S.fact.get(key)
    return (S.place_name(f['placeIds'][0]) if f and f['placeIds'] else '') or (f['place'] if f else '') or ''


def first_name(S, pid):
    given = S.by[pid].get('givenNames') or S.by[pid].get('displayName')
    words = D.norm(given).split() if isinstance(given, str) else []
    return words[0] if words and len(words[0]) > 1 else ''


def kin(S, pid):
    """A person's parents, marriages (in date order), children (in birth order) and brothers and sisters, among the people
    the sums may use. full: the brothers and sisters with the same parents on record."""
    if pid in S._kin: return S._kin[pid]
    def born(x):
        m = moment(S, 'birth:' + x)
        return (m[0] if m else 9999, x)
    parents = [x for x in dict.fromkeys(S.parents_of.get(pid, [])) if S.shown(x)]
    kids = sorted((x for x in dict.fromkeys(S.children_of.get(pid, [])) if S.shown(x)), key=born)
    wed = sorted((t for t in dict.fromkeys(S.partners_of.get(pid, [])) if S.shown(t[0])), key=lambda t: ((moment(S, t[1]) or (9999,))[0], t[0]))
    sibs = sorted({x for par in parents for x in S.children_of.get(par, []) if x != pid and S.shown(x)}, key=born)
    full = [x for x in sibs if {p for p in S.parents_of.get(x, []) if S.shown(p)} == set(parents)]
    S._kin[pid] = {'parents': parents, 'children': kids, 'marriages': wed, 'siblings': sibs, 'full': full}
    return S._kin[pid]


def insight(S, kind, text, people, keys):
    """One sum, or None when its words would name someone withheld."""
    if S.withheld_words(text): return None
    return {'kind': kind, 'weight': INSIGHT_WEIGHT[kind], 'text': text, 'personIds': list(dict.fromkeys(p for p in people if p in S.public)),
            'from': sorted({k for k in keys if k in S.fact})}


def household_then(S, pid, year):
    """(words, people, claims): who a person was married to and which young children they had in one year."""
    K, bits, people, keys = kin(S, pid), [], [], []
    for sp, mk in reversed(K['marriages']):
        wed, gone = moment(S, mk), moment(S, 'death:' + sp)
        if wed and wed[0] <= year and not (gone and gone[0] < year):
            n = year - wed[0]
            if frozenset((pid, sp)) in S.ended:              # still true if the marriage had ended by then
                bits.append(('%d year%s after marrying %s' % (n, '' if n == 1 else 's', S.name(sp))) if n else 'married that year to %s' % S.name(sp))
            else:
                bits.append('married to %s for %s' % (S.name(sp), ('about %d year%s' % (n, '' if n == 1 else 's')) if n else 'less than a year'))
            people.append(sp); keys.append(mk)
            break
    young = []
    for c in K['children']:
        cb, cd = moment(S, 'birth:' + c), moment(S, 'death:' + c)
        if cb and 0 <= year - cb[0] < CHILD_AT_HOME and not (cd and cd[0] < year): young.append((c, year - cb[0]))
    if young:
        bits.append('with %d child%s under %d%s: %s' % (
            len(young), '' if len(young) == 1 else 'ren', CHILD_AT_HOME, S.on_record(pid),
            and_list(['%s (%s)' % (S.name(c), 'born that year' if a == 0 else 'about %d' % a) for c, a in young])))
        people += [c for c, a in young]; keys += ['birth:' + c for c, a in young]
    return (', ' + ', '.join(bits)) if bits else '', people, keys


def person_insights(S, pid):
    """What the dates of one person's life add up to. Worked out once for each person."""
    if pid in S._insights: return S._insights[pid]
    if not S.shown(pid): return []
    out = []

    def add(kind, text, people=(), keys=()):
        i = insight(S, kind, text, [pid] + list(people), keys)
        if i: out.append(i)
    n, his, he, K = S.name(pid), S.his(pid), S.he(pid), kin(S, pid)
    bk, dk = 'birth:' + pid, 'death:' + pid
    born, died = moment(S, bk), moment(S, dk)
    kids, hides = K['children'], S.hides_a_child(pid)
    on_record = S.on_record(pid)

    # a long life, or a short one
    life = whole_years(born, died)
    if life and life[0] <= 110:
        if life[0] >= LONG_LIFE: add('long-life', '%s lived to %s (%d to %d).' % (n, age_words(*life), born[0], died[0]), keys=[bk, dk])
        elif life[0] == 0: add('short-life', '%s died in %d, before %s first birthday.' % (n, died[0], his), keys=[bk, dk])
        elif life[0] < SHORT_LIFE: add('short-life', '%s died at %s, in %d.' % (n, age_words(*life), died[0]), keys=[bk, dk])

    # a parent who died while the person was a child, or before the person was born
    lost = []
    for par in K['parents']:
        pk, rel, pn = 'death:' + par, S.rel(par, 'parent'), S.name(par)
        gone = moment(S, pk)
        if not gone or not born: continue
        before = days_apart(gone, born)
        if before is not None and 0 < before <= POSTHUMOUS_DAYS and S.sex(par) != 'F':
            add('born-after-father-died', '%s was born %s after %s %s, %s, died.' % (n, days_words(before), his, rel, pn), [par], [bk, pk])
            lost.append((0, True))
            continue
        a = whole_years(born, gone)
        if not a or a[0] >= YOUNG_AT_PARENT_DEATH or (died and died[0] < gone[0]): continue
        if a[0] == 0 and not a[1]: add('parent-died', '%s was born in %d, the year %s %s, %s, died.' % (n, born[0], his, rel, pn), [par], [bk, pk])
        else: add('parent-died', '%s was %s when %s %s, %s, died in %d.' % (n, age_words(*a), his, rel, pn, gone[0]), [par], [bk, pk])
        lost.append(a)
    if len(lost) >= 2:
        worst = max(a[0] for a in lost)
        by = ('before %s first birthday' % his) if worst == 0 else 'by the time %s was %s' % (he, age_words(worst, all(a[1] for a in lost)))
        add('orphaned', 'Both parents of %s had died %s.' % (n, by), K['parents'], [bk] + ['death:' + p for p in K['parents']])

    # each marriage: the ages, and a couple who grew up near each other and married far away
    for sp, mk in K['marriages']:
        sbk, sn = 'birth:' + sp, S.name(sp)
        wed, sb = moment(S, mk), moment(S, 'birth:' + sp)
        a, b = whole_years(born, wed), whole_years(sb, wed)
        if a and 12 <= a[0] <= 100:
            kind, bits = 'marriage', ''
            if b and 12 <= b[0] <= 100:
                bits = '; %s was %s' % (sn, age_words(*b))
                if b[0] < MARRIED_YOUNG or b[0] >= MARRIED_LATE: kind = 'marriage-of-note'
            if a[0] < MARRIED_YOUNG or a[0] >= MARRIED_LATE: kind = 'marriage-of-note'
            if sb and abs(born[0] - sb[0]) >= SPOUSE_AGE_GAP:
                kind = 'marriage-of-note'
                bits += ', %d years the %s' % (abs(born[0] - sb[0]), 'older' if sb[0] < born[0] else 'younger')
            add(kind, '%s married %s in %d at %s%s.' % (n, sn, wed[0], age_words(*a), bits), [sp], [bk, mk, sbk])
        near, far = km_between(S, bk, sbk), [km_between(S, bk, mk), km_between(S, sbk, mk)]
        if near is not None and near <= NEAR_KM and None not in far and min(far) >= FAR_KM:
            where = ('in the same place, %s' % place_of(S, bk)) if near < 1 else '%s apart (%s and %s)' % (km_words(near), place_of(S, bk), place_of(S, sbk))
            add('married-far-from-home', '%s and %s were born %s, and married %s away, in %s.' % (n, sn, where, km_words(min(far)), place_of(S, mk)),
                [sp], [bk, sbk, mk])

    # children: how many, over how long, and the ones who died first
    years = sorted(m[0] for m in (moment(S, 'birth:' + c) for c in kids) if m)
    if len(kids) == 1 and not hides and years and born and 12 <= years[0] - born[0] <= 75:
        add('children', '%s was about %d when %s only child on record, %s, was born in %d.' % (n, years[0] - born[0], his, S.name(kids[0]), years[0]),
            kids, [bk, 'birth:' + kids[0]])
    elif len(kids) >= 2 or (kids and hides):
        text = '%s had %d child%s%s' % (n, len(kids), '' if len(kids) == 1 else 'ren', on_record)
        if not hides and len(years) == len(kids):
            if years[-1] > years[0]: text += ', born %d to %d' % (years[0], years[-1])
            if born and 12 <= years[0] - born[0] <= 75 and years[-1] - born[0] <= 80:
                text += '; %s was about %d at the first' % (he, years[0] - born[0])
                after = [c for c in kids for m in [moment(S, 'birth:' + c)] if died and m and (m[1] > died[1] if (m[1] and died[1]) else m[0] > died[0])]
                if years[-1] > years[0] and not after: text += ' and about %d at the last' % (years[-1] - born[0])
                elif after: text += '; the last was born after %s death' % his
        add('many-children' if len(kids) >= MANY_CHILDREN else 'children', text + '.', kids, [bk] + ['birth:' + c for c in kids])
    gone = []
    for c in kids:
        cd = moment(S, 'death:' + c)
        if not cd: continue
        a = whole_years(moment(S, 'birth:' + c), cd)
        if died:
            if not (cd[1] < died[1] if (cd[1] and died[1]) else cd[0] < died[0]): continue
        elif not (a and a[0] < CHILD_DEATH_MAX_AGE): continue        # the parent's own death is not on record: only the young are sure
        gone.append((cd[0], c, a))
    if gone:
        gone.sort(key=lambda t: (t[0], t[1]))
        who = and_list(['%s (%d%s)' % (S.name(c), y, (', aged %s' % age_words(*a)) if a and a[0] <= 110 else '') for y, c, a in gone])
        if len(kids) == 1: text = '%s %s %s child%s, %s.' % (n, 'outlived' if died else 'lost', his, on_record, who)
        elif died: text = '%s outlived %d of %s %d children%s: %s.' % (n, len(gone), his, len(kids), on_record, who)
        else: text = '%d of the %d children of %s%s died under %d: %s.' % (len(gone), len(kids), n, on_record, CHILD_DEATH_MAX_AGE, who)
        add('children-lost', text, [c for y, c, a in gone], [dk] + ['death:' + c for y, c, a in gone] + ['birth:' + c for y, c, a in gone])

    # the end of a marriage: a couple who died close together, or a widowhood
    for sp, mk in K['marriages']:
        sk, sn = 'death:' + sp, S.name(sp)
        sd, wed = moment(S, sk), moment(S, mk)
        if not sd or frozenset((pid, sp)) in S.ended: continue
        if died:
            close = days_apart(sd, died)
            if (close is not None and abs(close) <= CLOSE_DEATHS_DAYS) or (close is None and sd[0] == died[0]):
                how = 'in the same year' if close is None else 'on the same day' if close == 0 else '%s apart' % days_words(abs(close))
                add('died-close-together', '%s and %s died %s (%s).' % (n, sn, how, span_text(*sorted((sd[0], died[0])))), [sp], [dk, sk])
                continue
            if sd[0] >= died[0]: continue                             # the partner lived longer
        elif not any(f['year'] and f['year'] > sd[0] for f in own_facts(S, pid) if f['kind'] not in ('parent', 'document', 'finding')):
            continue                                                  # nothing dated shows the person alive afterwards
        others = [(s2, moment(S, k2)) for s2, k2 in K['marriages'] if s2 != sp and moment(S, k2)]
        if any(w[0] < sd[0] and (not wed or w[0] > wed[0]) for s2, w in others): continue      # married again while this partner lived
        a = whole_years(born, sd)
        text = '%s was widowed%s when %s died in %d' % (n, (' at ' + age_words(*a)) if a and a[0] <= 110 else '', sn, sd[0])
        more = whole_years(sd, died)
        if more and more[0] >= 2: text += ', and lived %s more years' % age_words(*more)
        young = []
        for c in kids:
            cb, cd = moment(S, 'birth:' + c), moment(S, 'death:' + c)
            if cb and 0 <= sd[0] - cb[0] < CHILD_AT_HOME and not (cd and cd[0] < sd[0]): young.append(c)
        if young: text += ', with %d of %s children under %d%s' % (len(young), his, CHILD_AT_HOME, on_record)
        again = next(((s2, w) for s2, w in others if w[0] >= sd[0]), None)
        if again:
            gap = again[1][0] - sd[0]
            text += '; %s married %s %s' % (he, S.name(again[0]), 'the same year' if gap == 0 else '%d year%s later' % (gap, '' if gap == 1 else 's'))
        add('widowed-with-children' if young else 'widowed', text + '.', [sp] + young, [bk, dk, sk, mk] + ['birth:' + c for c in young])

    # a mother who died soon after a birth
    if S.sex(pid) == 'F' and died:
        for c in reversed(kids):
            cb = moment(S, 'birth:' + c)
            if not cb: continue
            gap, what = days_apart(cb, died), '%s %s %s' % (his, S.rel(c, 'child'), S.name(c))
            if gap is not None and 0 <= gap <= AFTER_BIRTH_DAYS:
                when = ('on the day %s was born' % what) if gap == 0 else '%s after the birth of %s' % (days_words(gap), what)
                add('died-after-a-birth', '%s died %s.' % (n, when), [c], [dk, 'birth:' + c])
            elif gap is None and cb[0] == died[0] and not hides:
                add('died-after-a-birth', '%s died in %d, the year %s was born.' % (n, died[0], what), [c], [dk, 'birth:' + c])
            break

    # far from home
    for k2, verb in ((dk, 'died'), ('burial:' + pid, 'was buried')):
        d = km_between(S, bk, k2)
        if d is None: continue
        if d >= FAR_KM: add('far-from-home', '%s %s %s from where %s was born (%s to %s).' % (n, verb, km_words(d), he, place_of(S, bk), place_of(S, k2)), keys=[bk, k2])
        break

    # born in another country than the parents
    here = S.country_of(S.fact[bk]['placeIds'], S.fact[bk]['place']) if bk in S.fact else None
    there = [(par, S.country_of(S.fact['birth:' + par]['placeIds'], S.fact['birth:' + par]['place'])) for par in K['parents'] if 'birth:' + par in S.fact]
    there = [(par, c) for par, c in there if c]
    if here and there and all(D.norm(c) != D.norm(here) for par, c in there):
        if len(there) == 2 and D.norm(there[0][1]) == D.norm(there[1][1]): who = 'both %s parents were born in %s' % (his, S.the(there[0][1]))
        else: who = and_list(['%s %s, %s, was born in %s' % (his, S.rel(par, 'parent'), S.name(par), S.the(c)) for par, c in there])
        add('born-abroad-first', '%s was born in %s; %s.' % (n, S.the(here), who), [par for par, c in there], [bk] + ['birth:' + par for par, c in there])

    # where the person came among the children, and whose name the person was given
    if K['parents'] and len(K['full']) >= 2 and not any(S.hides_a_child(p) for p in K['parents']):
        order = [(moment(S, 'birth:' + x), x) for x in K['full'] + [pid]]
        if all(m for m, x in order):
            ys = sorted((m[0], x) for m, x in order)
            if [y for y, x in ys].count(born[0]) == 1:
                i, total = [x for y, x in ys].index(pid), len(ys)
                which = 'eldest' if i == 0 else 'youngest' if i == total - 1 else (ORDINALS[i] if i < len(ORDINALS) else '%dth' % (i + 1))
                add('eldest-or-youngest' if i in (0, total - 1) else 'birth-order',
                    '%s was the %s of the %d children on record of %s.' % (n, which, total, and_list([S.name(p) for p in K['parents']])),
                    K['full'], ['birth:' + x for y, x in ys])
    mine = first_name(S, pid)
    if mine and born:
        for sib in K['siblings']:
            sd = moment(S, 'death:' + sib)
            if not sd or first_name(S, sib) != mine: continue
            gap = days_apart(sd, born)
            if (gap is not None and gap > 0) or (gap is None and sd[0] < born[0]):
                add('named-after-sibling', '%s has the same first name as %s %s %s, who died in %d, before %s was born.' % (
                    n, his, S.rel(sib, 'sibling'), S.name(sib), sd[0], he), [sib], [bk, 'death:' + sib])
        for par in K['parents']:
            for g in kin(S, par)['parents']:
                if first_name(S, g) == mine:
                    add('named-after-grandparent', '%s has the same first name as %s %s, %s.' % (n, his, S.rel(g, 'grandparent'), S.name(g)),
                        [g], ['parent:%s:%s' % (pid, par), 'parent:%s:%s' % (par, g)])

    # two of one family marrying two of another
    for sp, mk in K['marriages']:
        in_laws = set(kin(S, sp)['siblings'])
        for sib in K['siblings']:
            for sp2, mk2 in kin(S, sib)['marriages']:
                if sp2 in in_laws and sp2 != pid:
                    add('siblings-married-siblings', '%s married %s, and %s %s %s married %s %s %s.' % (
                        n, S.name(sp), his, S.rel(sib, 'sibling'), S.name(sib), S.his(sp), S.rel(sp2, 'sibling'), S.name(sp2)), [sp, sib, sp2], [mk, mk2])

    # work and homes over the years, and a long stretch with nothing dated
    jobs, seen, path = sorted((f['year'], f['key'], f.get('title')) for f in S.facts_of.get(pid, []) if f['kind'] == 'occupation' and f['year'] and f.get('title')), set(), []
    for y, k, t in jobs:
        if D.norm(t) not in seen:
            seen.add(D.norm(t))
            path.append((y, k, t))
    if len(path) >= 2:
        add('trades', '%s is recorded as %s.' % (n, ', then '.join('%s (%d)' % (t, y) for y, k, t in path)), keys=[k for y, k, t in path])
    homes = {}
    for f in S.facts_of.get(pid, []):
        if f['kind'] == 'residence' and f['year'] and D.norm(f.get('address') or f['place'] or ''):
            homes.setdefault(D.norm(f.get('address') or f['place']), []).append(f)
    if len(homes) >= MANY_HOMES:
        ys = sorted(f['year'] for fs in homes.values() for f in fs)
        add('homes', '%s is recorded living at %d different addresses or places between %d and %d.' % (n, len(homes), ys[0], ys[-1]),
            keys=[f['key'] for fs in homes.values() for f in fs])
    spans = [(ys[0], ys[-1], f['key']) for f in own_facts(S, pid) if f['kind'] not in ('birth', 'death', 'burial', 'parent', 'document')
             for ys in [sorted(years_in(f['date']))] if ys]
    spans += [(m[0], m[0], 'birth:' + c) for c in kids for m in [moment(S, 'birth:' + c)] if m]
    reach, last, best = None, None, None
    for y1, y2, k in sorted(spans):
        if reach is not None and y1 - reach >= RECORD_GAP_YEARS and (best is None or y1 - reach > best[1] - best[0]): best = (reach, y1, last, k)
        if reach is None or y2 > reach: reach, last = y2, k
    if best:
        add('record-gap', 'Nothing dated places %s between %d and %d: %d years.' % (n, best[0], best[1], best[1] - best[0]), keys=[best[2], best[3]])
    S._insights[pid] = out
    return out


def generations(S, pids):
    """How many generations a set of people spans, by the parent links among them."""
    ps, depth = set(pids), {}
    def deep(x):
        if x not in depth:
            depth[x] = 1                                     # a loop in the data ends here
            depth[x] = 1 + max([deep(p) for p in S.parents_of.get(x, []) if p in ps and p != x] or [0])
        return depth[x]
    return max([deep(x) for x in sorted(ps)] or [0])


def shape_insights(S, shape, c):
    """What the dates add up to for one candidate, beyond the lives of its people. A life has those of each of its threads."""
    if shape == 'life': return [i for s, t in c['threads'] for i in shape_insights(S, s, t)]
    out, about = [], c.get('about') or []

    def add(kind, text, people=(), keys=()):
        i = insight(S, kind, text, list(about) + list(people), keys)
        if i: out.append(i)
    pid = about[0] if about else None
    born = moment(S, 'birth:' + pid) if pid else None
    if shape == 'crossing':
        n, away = S.name(pid), moment(S, c['firstAway']) if c.get('firstAway') else None
        if c.get('moveYear'):
            a = (c['moveYear'] - born[0]) if born else None
            add('crossing-age', '%s made the crossing in %d%s.' % (n, c['moveYear'], (', at about %d' % a) if a is not None and 0 <= a <= 110 else ''),
                keys=['birth:' + pid] + c['moves'])
        elif away and c.get('from') and c.get('to') and c.get('backHome'):
            a = (away[0] - born[0]) if born and 0 <= away[0] - born[0] <= 110 else None
            add('crossing-age', 'A record places %s in %s in %d%s; later records place %s in %s again.' % (
                n, S.the(c['to']), away[0], (', at about %d' % a) if a is not None else '', {'M': 'him', 'F': 'her'}.get(S.sex(pid), 'them'),
                S.the(c['from'])), keys=['birth:' + pid, c['firstAway']])
        elif away and c.get('from') and c.get('to'):
            # the move falls between the last dated record at home and the first one away; where a child was born counts too
            home = moment(S, c['lastHome']) if c.get('lastHome') else None
            lo = (home[0], c['lastHome'], None) if home and born and born[0] < home[0] else None
            hi, births = (away[0], c['firstAway'], None), []
            for k in kin(S, pid)['children']:
                m, f = moment(S, 'birth:' + k), S.fact.get('birth:' + k)
                if m and f: births.append((m[0], 'birth:' + k, k, D.norm(S.country_of(f['placeIds'], f['place']) or '')))
            for y, key, k, where in births:
                if where == D.norm(c['to']) and y < hi[0]: hi = (y, key, k)
            for y, key, k, where in births:
                if where == D.norm(c['from']) and y <= hi[0] and (lo is None or y > lo[0]): lo = (y, key, k)

            def child(t, country):
                return '%s %s %s was born in %s in %d' % (S.his(pid), S.rel(t[2], 'child'), S.name(t[2]), S.the(country), t[0])
            a2 = (hi[0] - born[0]) if born and 0 <= hi[0] - born[0] <= 110 else None
            if lo and lo[0] < hi[0]:
                why = ([child(lo, c['from'])] if lo[2] else []) + ([child(hi, c['to'])] if hi[2] else [])
                add('crossing-age', '%s left %s for %s between %d and %d%s%s.' % (
                    n, S.the(c['from']), S.the(c['to']), lo[0], hi[0], (', at about %d to %d' % (lo[0] - born[0], a2)) if born and a2 is not None else '',
                    (': ' + and_list(why)) if why else ''), [t[2] for t in (lo, hi) if t[2]], ['birth:' + pid, lo[1], hi[1]])
            elif hi[2]:
                add('crossing-age', 'The family of %s was in %s by %d, when %s %s %s was born there%s; nothing dates the move from %s more closely.' % (
                    n, S.the(c['to']), hi[0], S.his(pid), S.rel(hi[2], 'child'), S.name(hi[2]),
                    (' (%s was about %d)' % (S.he(pid), a2)) if a2 is not None else '', S.the(c['from'])), [hi[2]], ['birth:' + pid, hi[1]])
            else:
                add('crossing-age', '%s was in %s by %d%s; nothing dates the move from %s more closely.' % (
                    n, S.the(c['to']), hi[0], (', at about %d' % a2) if a2 is not None else '', S.the(c['from'])), keys=['birth:' + pid, hi[1]])
    if shape == 'war-service' and c.get('firstDated'):
        m = moment(S, c['firstDated'])
        a = whole_years(born, m)
        if m and a and a[0] <= 110:
            words, people, keys = household_then(S, pid, m[0])
            add('service-age', 'In %d, the year of the first dated military record, %s was %s%s.' % (m[0], S.name(pid), age_words(*a), words),
                people, ['birth:' + pid, c['firstDated']] + keys)
    if shape == 'rich-document':
        only = [f for f in c['evidence'] if f['kind'] not in ('document', 'finding') and len(f['docs']) == 1]
        if len(only) >= SOLE_SOURCE_MIN:
            some = ('For %d of the %d facts this record is behind' % (len(only), c['claims'])) if len(only) < c['claims'] else \
                'For all %d facts this record is behind' % c['claims']
            add('only-source', '%s, it is the only source the site has. Among them: %s.' % (some, '; '.join(shorten(f['text'], 70) for f in only[:3])),
                c['subjects'], [f['key'] for f in only])
        gens = generations(S, c['subjects'])
        if gens >= 3:
            add('generations', 'It names %d people across %d generations of one family.' % (len(c['subjects']), gens), c['subjects'],
                [f['key'] for f in S.facts if f['kind'] == 'parent' and set(f['personIds']) <= set(c['subjects'])])
    if shape == 'household':
        y1, y2 = c['years']
        kids = sorted({k for p in about for k in kin(S, p)['children']})
        came = [k for k in kids for m in [moment(S, 'birth:' + k)] if m and y1 <= m[0] <= y2]
        went = [k for k in kids for m in [moment(S, 'death:' + k)] if m and y1 <= m[0] <= y2]
        bits = []
        if came: bits.append('%d child%s on record %s born (%s)' % (len(came), '' if len(came) == 1 else 'ren', 'was' if len(came) == 1 else 'were', and_list([S.name(k) for k in came])))
        if went: bits.append('%d died (%s)' % (len(went), and_list([S.name(k) for k in went])))
        if bits:
            add('household-children', 'In the years the family is on record at %s (%d to %d), %s.' % (c['where'], y1, y2, ' and '.join(bits)),
                came + went, ['birth:' + k for k in came] + ['death:' + k for k in went])
    if shape == 'child-deaths':
        first, y = c['lost'][0][0], c['lost'][0][2]
        ages = [(par, whole_years(moment(S, 'birth:' + par), moment(S, 'death:' + first))) for par in c['parents']]
        ages = ['%s was %s' % (S.name(par), age_words(*a)) for par, a in ages if a and a[0] <= 110]
        if ages:
            add('parents-at-loss', '%s when %s died in %d.' % (and_list(ages), S.name(first), y), [first],
                ['death:' + first] + ['birth:' + par for par in c['parents']])
        both = [k for k in kin(S, c['parents'][0])['children'] if all(k in kin(S, par)['children'] for par in c['parents'])]
        if len(both) > len(c['lost']) and not any(S.hides_a_child(par) for par in c['parents']):
            add('children-survived', '%s had %d children on record; %d of them died under %d.' % (
                and_list([S.name(par) for par in c['parents']]), len(both), len(c['lost']), CHILD_DEATH_MAX_AGE), both, ['birth:' + k for k in both])
    if shape == 'brick-wall' and c.get('parents'):
        seen, row, back, far = set(c['parents']), list(c['parents']), 1, None
        while row:
            for a in row:
                b = moment(S, 'birth:' + a)
                if b and (far is None or b[0] < far[0]): far = (b[0], a, back)
            row = [p for a in row for p in S.parents_of.get(a, []) if S.shown(p) and p not in seen]
            seen |= set(row)
            back += 1
        if far and far[2] >= 2:                              # further back than the parents themselves
            add('line-pushed-back', 'With %s found, the line of %s on the site goes back to %d: %s, %d generation%s back.' % (
                and_list([S.name(p) for p in c['parents']]), S.name(pid), far[0], S.name(far[1]), far[2], '' if far[2] == 1 else 's'),
                sorted(seen), ['birth:' + far[1]] + ['parent:%s:%s' % (pid, p) for p in c['parents']])
    return out


def across_the_family(S):
    """A few sums over everyone the site may show, so a reader sees the whole family before any one story: the longest
    line, the earliest birth, the longest life, the longest marriage, the largest family, the furthest from home and
    where most were born. Each has the claims it came from; a tie goes to the id that sorts first."""
    out, people = [], sorted(p for p in S.by if S.shown(p))

    def add(kind, text, who, keys):
        if not S.withheld_words(text):
            out.append({'kind': kind, 'text': text, 'personIds': [p for p in dict.fromkeys(who) if p in S.public], 'from': sorted({k for k in keys if k in S.fact})})

    def best(rows):
        return sorted(rows, key=lambda r: (-r[0], r[1]))[0] if rows else None
    # the longest line of parent and child
    depth = {}
    def deep(x):
        if x not in depth:
            depth[x] = (1, None)                             # a loop in the data ends here
            up = sorted(((deep(p)[0], p) for p in S.parents_of.get(x, []) if S.shown(p) and p != x), key=lambda t: (-t[0], t[1]))
            if up: depth[x] = (1 + up[0][0], up[0][1])
        return depth[x]
    top = best([(deep(p)[0], p) for p in people])
    if top and top[0] >= FAMILY_MIN_GENERATIONS:
        line = [top[1]]
        while depth[line[-1]][1]: line.append(depth[line[-1]][1])
        first, last = moment(S, 'birth:' + line[-1]), moment(S, 'birth:' + line[0])
        add('longest-line', 'The longest line on record runs %d generations, from %s%s to %s%s.' % (
            top[0], S.name(line[-1]), (' (born %d)' % first[0]) if first else '', S.name(line[0]), (' (born %d)' % last[0]) if last else ''),
            line, ['parent:%s:%s' % (a, b) for a, b in zip(line, line[1:])] + ['birth:' + line[0], 'birth:' + line[-1]])
    births = [(m[0], p) for p in people for m in [moment(S, 'birth:' + p)] if m]
    if births:
        y, p = min(births)
        add('earliest-birth', 'The earliest birth on record is that of %s, in %d%s.' % (
            S.name(p), y, (', in ' + place_of(S, 'birth:' + p)) if place_of(S, 'birth:' + p) else ''), [p], ['birth:' + p])
    lives = [(a[0], p, a[1]) for p in people for a in [whole_years(moment(S, 'birth:' + p), moment(S, 'death:' + p))] if a and a[0] <= 110]
    top = best(lives)
    if top and top[0] >= FAMILY_MIN_LONG_LIFE:
        b, d = moment(S, 'birth:' + top[1]), moment(S, 'death:' + top[1])
        add('longest-life', 'The longest life on record is that of %s, who lived to %s (%d to %d).' % (S.name(top[1]), age_words(top[0], top[2]), b[0], d[0]),
            [top[1]], ['birth:' + top[1], 'death:' + top[1]])
    # the longest marriage: from the wedding to the first death of the two, for a couple with no other marriage in between
    wed = []
    for p in people:
        for sp, mk in kin(S, p)['marriages']:
            if p > sp or frozenset((p, sp)) in S.ended: continue
            w, ends = moment(S, mk), [(moment(S, 'death:' + x), x) for x in (p, sp)]
            if not w or not all(m for m, x in ends): continue
            end, who = min(ends, key=lambda t: (t[0][0], t[0][1] or datetime.date(t[0][0], 12, 31), t[1]))
            a = whole_years(w, end)
            others = [moment(S, k2) for x in (p, sp) for s2, k2 in kin(S, x)['marriages'] if k2 != mk]
            if a and a[0] <= 90 and not any(o is None or w[0] <= o[0] <= end[0] for o in others): wed.append((a[0], mk, a[1], p, sp, w, end, who))
    top = best(wed)
    if top and top[0] >= FAMILY_MIN_LONG_MARRIAGE:
        n, mk, exact, p, sp, w, end, who = top
        add('longest-marriage', 'The longest marriage on record is that of %s and %s: %s years, from the wedding in %d to the death of %s in %d.' % (
            S.name(p), S.name(sp), age_words(n, exact), w[0], S.name(who), end[0]), [p, sp], [mk, 'death:' + who])
    fam = best([(len(kin(S, p)['children']), p) for p in people])
    if fam and fam[0] >= FAMILY_MIN_CHILDREN:
        kids = kin(S, fam[1])['children']
        other = sorted({q for k in kids for q in S.parents_of.get(k, []) if q != fam[1] and S.shown(q)})
        both = other[0] if len(other) == 1 and all(other[0] in S.parents_of.get(k, []) for k in kids) else None
        years = sorted(m[0] for m in (moment(S, 'birth:' + k) for k in kids) if m)
        add('largest-family', 'The largest family on record is that of %s: %d children%s%s.' % (
            and_list([S.name(x) for x in sorted([fam[1]] + ([both] if both else []))]), fam[0], S.on_record(fam[1]).replace(' on record', '', 1),
            (', born %d to %d' % (years[0], years[-1])) if len(years) == len(kids) and years[-1] > years[0] and not S.hides_a_child(fam[1]) else ''),
            [fam[1]] + ([both] if both else []) + kids, ['birth:' + k for k in kids] + ['parent:%s:%s' % (k, fam[1]) for k in kids])
    far = []
    for p in people:
        for k2, verb in (('death:' + p, 'died'), ('burial:' + p, 'was buried')):
            d = km_between(S, 'birth:' + p, k2)
            if d is not None:
                far.append((d, p, k2, verb))
                break
    top = best(far)
    if top and top[0] >= FAR_KM:
        d, p, k2, verb = top
        add('furthest-from-home', 'Nobody on record ended further from where they began than %s, who %s %s from %s birthplace (%s to %s).' % (
            S.name(p), verb, km_words(d), S.his(p), place_of(S, 'birth:' + p), place_of(S, k2)), [p], ['birth:' + p, k2])
    born_at = {}
    for p in people:
        f = S.fact.get('birth:' + p)
        if f and f['placeIds'] and str((S.places.get(f['placeIds'][0]) or {}).get('precision') or '').lower() not in COARSE_PLACES:
            born_at.setdefault(f['placeIds'][0], []).append(p)
    top = best([(len(v), k) for k, v in born_at.items()])
    if top and top[0] >= FAMILY_MIN_BORN_IN_ONE_PLACE:
        who = born_at[top[1]]
        years = sorted(m[0] for m in (moment(S, 'birth:' + p) for p in who) if m)
        add('born-in-one-place', '%d of the %d people with a birthplace on record were born in %s%s.' % (
            top[0], sum(len(v) for v in born_at.values()), S.place_name(top[1]),
            (', between %d and %d' % (years[0], years[-1])) if len(years) >= 2 and years[-1] > years[0] else ''), who, ['birth:' + p for p in who])
    return out


MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


def date_words(v):
    """A claim's date as the data words it, or "5 June 1851" for a date with no words of its own."""
    if str(v.get('display') or '').strip(): return str(v['display']).strip()
    m = ISO_DATE.match(str(v.get('date') or '').strip())
    if not m or not m.group(2) or not 1 <= int(m.group(2)) <= 12: return str(v.get('date') or '').strip()
    return join([str(int(m.group(3))) if m.group(3) else '', MONTHS[int(m.group(2)) - 1], m.group(1)], ' ')


def vitals(S, pid):
    """One sentence of the birth and the death, in the data's own date words and place."""
    def said(kind, verb):
        key = '%s:%s' % (kind, pid)
        v = (S.snap.atoms.get(key) or {}).get('v') or {} if key in S.fact else {}
        when, where = date_words(v), str(v.get('place') or '').strip()
        return ('%s %s' % (verb, join([when, ('in ' + where) if where else ''], ' '))) if (when or where) else ''
    b, d, n = said('birth', 'born'), said('death', 'died'), S.name(pid)
    if b and d: return '%s was %s, and %s.' % (n, b, d)
    if b: return '%s was %s.' % (n, b)
    return ('%s %s.' % (n, d)) if d else ''


def in_brief(S, shape, c, picked):
    """A few plain sentences on what the story is: the birth and death of the person it follows, what each shape found (for
    a life, each of its threads), then the weightiest of what the dates add up to."""
    about = c.get('about') or []
    pid = about[0] if shape in ONE_PERSON_SHAPES and about else None
    lead, used, skip = [vitals(S, pid)] if pid else [], set(), set()

    def take(kind):
        i = next((x for x in picked if x['kind'] == kind and id(x) not in used), None)
        if i: used.add(id(i))
        return [i['text']] if i else []

    def more(names):
        return and_list(names[:4] + (['%d more' % (len(names) - 4)] if len(names) > 4 else []))
    life = shape == 'life'
    for shape_, t in ([(shape, c)] if not life else c['threads']):
        who = pid if life else (t['about'][0] if t.get('about') else None)
        n, own = (S.name(who) if who else ''), []
        if shape_ == 'crossing':
            own = take('crossing-age') or ['The records place %s in %s, then in %s.' % (n, S.the(t['from']), S.the(t['to']))] if t.get('to') else []
            if not life: own.append('A record of the crossing is cited.' if t['strong'] else 'No record of the crossing itself is cited yet.')
        elif shape_ == 'war-service':
            when = (' (%s)' % span_text(*t['years'])) if t.get('years') else ''
            if t.get('draftOnly'): own = ['%s registered for the draft%s; nothing cited yet says %s served.' % (n, when, S.he(who))]
            elif t.get('sources'): own = ['%s is named in %d military record%s%s.' % (n, t['sources'], '' if t['sources'] == 1 else 's', when)]
            else: own = ['The records speak of military service by %s%s.' % (n, when)]
            if not life: own += take('service-age')
        elif shape_ == 'rich-document':
            tally = {}
            for f in t['evidence']:
                if f['kind'] in RECORD_GIVES: tally[f['kind']] = tally.get(f['kind'], 0) + 1
            own = ['One record, "%s", is behind %d facts about %d people: %s.' % (
                shorten(t['document']['title'], 90), t['claims'], len(t['subjects']), more([S.name(p) for p in t['subjects']]))]
            if tally: own.append('It is a source for %s.' % and_list(['%d %s' % (tally[k], RECORD_GIVES[k][tally[k] > 1]) for k in RECORD_GIVES if k in tally]))
            own += take('only-source')
        elif shape_ == 'household':
            if life: own = ['%s is on record at %s in %d records with different years, %s.' % (n, t['where'], t['records'], span_text(*t['years']))]
            else: own = ['%s is home to %s in %d records with different years, %s.' % (
                t['where'], more([S.name(p) for p in t['about']]), t['records'], span_text(*t['years']))] + take('household-children')
        elif shape_ == 'disagreement':
            whats = sorted({'the ' + x['what'] for x in t['conflicts'] if x['what'] != 'correction'})
            fixed = len([x for x in t['conflicts'] if x['what'] == 'correction'])
            own = ['The records do not agree about %s: %s.' % (n, and_list(whats))] if whats else []
            if fixed and (life or whats):
                own.append('The researcher has corrected %s about %s.' % ('one record' if fixed == 1 else '%d records' % fixed, n))
            two = next((x for x in t['conflicts'] if len([y for y in x['says'] if y.get('value')]) >= 2), None)
            if two and not life:
                says = [y['value'] for y in two['says'] if y.get('value')]
                own.append('For the %s, one record gives %s and another gives %s.' % (two['what'], says[0], says[1]))
            fix = next((x for x in t['conflicts'] if x['what'] == 'correction' and x.get('note')), None)
            if fix and not two and not life: own.append('The researcher corrected the record of %s: %s' % (n, fix['note']))
            elif fixed and not own: own.append('The researcher has corrected %s about %s.' % ('one record' if fixed == 1 else '%d records' % fixed, n))
        elif shape_ == 'names':
            own = ['In the records %s is also %s.' % (n, and_list(['"%s"' % x['name'] for x in t['names']]))]
        elif shape_ == 'occupation':
            own = [t['reason']]
            if life and t.get('years'):
                own = ['%s is recorded %s "%s" %s.' % (n, 'as' if t['field'] == 'title' else 'working for', t['label'],
                                                      ('in %d' % t['years'][0]) if t['years'][0] == t['years'][1] else 'from %d to %d' % t['years'])]
        elif shape_ == 'child-deaths':
            own = (take('children-lost') if life else []) or ([t['reason']] + ([] if life else take('parents-at-loss')))
            skip.add('children-lost')
        elif shape_ == 'brick-wall':
            f = S.fact.get((t.get('findings') or [None])[0])
            own = ['What ties %s to %s is a finding by the researcher.' % (n, and_list([S.name(p) for p in t['parents']])) if t.get('parents')
                   else 'The researcher corrected the record of %s.' % n]
            if f and not life: own.append('The finding: %s' % f['text'])
            if not life: own += take('line-pushed-back')
        lead += own
    lead += [i['text'] for i in picked if id(i) not in used and i['kind'] not in skip and i['weight'] >= 2][:3]
    lead = [re.sub(r'\s+', ' ', x).strip() for x in lead if isinstance(x, str) and x.strip()]
    lead = [x if x[-1] in '.!?' else x + '.' for x in lead if not S.withheld_words(x)]
    # after the first sentence the person a one-person story follows is "he" or "she", where the data says which. Not
    # when the name goes on ("Amos Quill (born 1845)" is another man than "Amos Quill")
    if pid and S.sex(pid) in ('M', 'F'):
        name, he = S.name(pid) + ' ', S.he(pid).capitalize() + ' '
        lead = [x if i == 0 or not x.startswith(name) or x[len(name):].startswith('(') else he + x[len(name):] for i, x in enumerate(lead)]
    return ' '.join(lead)


# ---------------------------------------------------------------------------------------------------------------------
# the evidence pack and the score
# ---------------------------------------------------------------------------------------------------------------------
def thread_label(S, shape, c):
    """One thread of a life in a few words, for the life's title."""
    if shape == 'crossing': return ('from %s to %s' % (S.the(c['from']), S.the(c['to']))) if c.get('from') and c.get('to') else 'a crossing'
    if shape == 'war-service': return 'a draft registration' if c.get('draftOnly') else 'military service'
    if shape == 'household': return 'the household at %s' % c['where']
    if shape == 'disagreement': return 'records that disagree'
    if shape == 'names': return 'more than one name'
    if shape == 'occupation': return '"%s"' % c['label']
    if shape == 'child-deaths': return 'children lost young'
    if shape == 'brick-wall': return 'parents found' if c.get('parents') else 'a correction'
    return SHAPE_NAME.get(shape, shape).lower()


def title_for(S, shape, c):
    n = S.name(c['subjects'][0]) if c['subjects'] else ''
    if shape == 'crossing':
        t = '%s: from %s to %s' % (n, S.the(c['from']), S.the(c['to'])) if c.get('from') and c.get('to') else '%s: the crossing' % n
        return t + (', %d' % c['moveYear'] if c.get('moveYear') else '')
    if shape == 'war-service':
        what = 'draft registration' if c.get('draftOnly') else 'military service'
        return '%s: %s%s' % (n, what, (', ' + span_text(*c['years'])) if c.get('years') else '')
    if shape == 'rich-document':
        return 'What one record shows: %s' % shorten(c['document']['title'], 80)
    if shape == 'household':
        return 'The household at %s, %s' % (c['where'], span_text(*c['years']))
    if shape == 'disagreement':
        return '%s: records that disagree' % n
    if shape == 'names':
        return '%s, also recorded as %s' % (n, and_list(['"%s"' % x['name'] for x in c['names'][:3]]))
    if shape == 'occupation':
        who = and_list([S.name(p) for p in c['subjects']])
        return '%s: %s%s' % (who, c['label'], (', ' + span_text(*c['years'])) if c.get('years') else '')
    if shape == 'child-deaths':
        return 'The children of %s who died young, %s' % (and_list([S.name(p) for p in c['parents']]), span_text(*c['years']))
    if shape == 'brick-wall':
        if not c.get('parents'): return '%s: a correction' % n
        return '%s: how %s %s found' % (n, and_list([S.name(p) for p in c['parents']]), 'was' if len(c['parents']) == 1 else 'were')
    if shape == 'life':
        b, d = moment(S, 'birth:' + c['key']), moment(S, 'death:' + c['key'])
        lived = (' (%d to %d)' % (b[0], d[0])) if b and d and not YEAR.search(n) else ''
        return '%s%s: %s' % (n, lived, and_list([thread_label(S, s, t) for s, t in c['threads']]))
    return n


def family_of(S, subjects):
    """The direct links of the candidate's people: parents, partners, children. A living relative is a name and a
    relationship, with no id; a person in a hidden region is not there at all."""
    out, seen = [], set(subjects)
    for s in subjects:
        p = S.by[s]
        spouses = p.get('spouses') if isinstance(p.get('spouses'), list) else []
        links = [('parent', o) for o in ids_in(p, 'parents')] + \
                [('partner' if isinstance(r, dict) and r.get('relation') == 'partner' else 'spouse', D.idof(r)) for r in spouses
                 if isinstance(D.idof(r), str)] + \
                [('child', o) for o in ids_in(p, 'children')]
        for rel, o in links:
            if not o or o in seen or o not in S.by or o in S.hidden: continue
            if o not in S.living and o not in S.public: continue
            seen.add(o)
            sex = S.sex(o)
            word = {'parent': {'M': 'father', 'F': 'mother'}, 'child': {'M': 'son', 'F': 'daughter'},
                    'spouse': {'M': 'husband', 'F': 'wife'}}.get(rel, {}).get(sex, rel)
            relationship = '%s of %s' % (word, S.name(s))
            if o in S.living: out.append({'name': S.name(o), 'relationship': relationship, 'living': True})
            else: out.append({'id': o, 'name': S.name(o), 'relationship': relationship})
    return out


def family_events(S, pid):
    """The deaths of a person's parents and partners and the births and deaths of their children that fell in the person's
    lifetime, each with what that relative was to them: [(claim, 'father')]. Dated claims only."""
    K, born, died = kin(S, pid), moment(S, 'birth:' + pid), moment(S, 'death:' + pid)
    out = []

    def take(key, rel):
        f = S.fact.get(key)
        if not f or f['year'] is None: return
        if (born and f['year'] < born[0]) or (died and f['year'] > died[0]): return
        out.append((f, rel))
    for par in K['parents']: take('death:' + par, S.rel(par, 'parent'))
    for sp, mk in K['marriages']: take('death:' + sp, S.rel(sp, 'spouse'))
    for c in K['children']:
        take('birth:' + c, S.rel(c, 'child'))
        take('death:' + c, S.rel(c, 'child'))
    return out


def pack(S, shape, c):
    subjects, about = c['subjects'], c.get('about') or []
    main = about[0] if shape in ONE_PERSON_SHAPES and about else None      # the person whose life the timeline follows
    ev_keys = {f['key'] for f in c['evidence']}
    facts = {f['key']: f for f in c['evidence']}
    role = {k: 'evidence' for k in facts}
    for pid in subjects:
        for f in S.facts_of.get(pid, []):
            if f['key'] not in facts and (shape in ONE_PERSON_SHAPES or f['kind'] in CORE_KINDS):
                facts[f['key']], role[f['key']] = f, 'context'
    kin_word = {}
    if main:                                                                 # the family's events beside the person's own
        K = kin(S, main)
        kin_word = dict([(x, S.rel(x, 'parent')) for x in K['parents']] + [(x, S.rel(x, 'spouse')) for x, k in K['marriages']] +
                        [(x, S.rel(x, 'child')) for x in K['children']])
        for f, rel in family_events(S, main):
            if f['key'] not in facts: facts[f['key']], role[f['key']] = f, 'family'
    # what the dates add up to: the candidate's own sums, then those of the people it is about, each once, the weightiest first
    seen, sums = set(), []
    for i in shape_insights(S, shape, c) + [i for p in about for i in person_insights(S, p)]:
        k = (i['kind'], tuple(i['from']) or i['text'])
        if k not in seen:
            seen.add(k)
            sums.append(i)
    picked = sorted(sums, key=lambda i: -i['weight'])[:INSIGHTS_MAX]
    for i in picked:                                                         # every claim a sum came from is in the pack
        for k in i['from']:
            if k not in facts: facts[k], role[k] = S.fact[k], 'context'
    facts = sorted(facts.values(), key=lambda f: (f['year'] if f['year'] is not None else 10 ** 6, str(f['date'] or ''), f['key']))
    fact_out = []
    for f in facts:
        item = {'key': f['key'], 'kind': f['kind'], 'role': role[f['key']], 'text': f['text'],
                'personIds': [p for p in f['personIds'] if p in S.public], 'sourceIds': f['sourceIds']}
        if f['sourceText']: item['sourceText'] = f['sourceText']
        if len(f['personIds']) == 1 and f['personIds'][0] in kin_word: item['relation'] = kin_word[f['personIds'][0]]
        for k in ('url', 'confidence', 'date', 'place', 'discoveryId', 'findType'):
            if f.get(k): item[k] = f[k]
        fact_out.append(item)
    sids = sorted({x for f in facts for x in f['sourceIds'] if x in S.sources})
    told = [f for f in facts if role[f['key']] != 'family' or f['key'] in ev_keys]
    imgs = c['images'] if shape == 'rich-document' else images_of(S, told)
    captions = {}
    for f in facts:
        if f['kind'] == 'document' and f.get('file') and ': document, ' in f['text']: captions.setdefault(f['file'], f['text'].split(': document, ', 1)[1])
    own = [f for f in told if main in f['personIds']] if main else told
    years = sorted({y for f in own for y in (years_in(f['date']) or ([f['year']] if f['year'] else []))})
    places, seen = [], set()
    for f in own:
        pid_ = f['placeIds'][0] if f['placeIds'] else None
        nm = S.place_name(pid_) if pid_ else (f['place'] or '')
        k = pid_ or D.norm(nm)
        if not nm or k in seen: continue
        seen.add(k)
        places.append(dict({'name': nm}, **({'id': pid_} if pid_ else {}), **({'country': S.places[pid_]['country']} if pid_ and S.places[pid_].get('country') else {})))
    # the score reads only the evidence: the facts that made the candidate (and, for a name, the names), not the context
    # added for the writer, so a large family does not outscore a well documented story
    ev = [f for f in facts if f['key'] in ev_keys] + [{'docs': [S.canon(x) or 'id:' + x for x in n['sourceIds']], 'date': None, 'year': None,
                                                        'confidence': n.get('confidence'), 'sourceIds': n['sourceIds']} for n in c.get('names') or []]
    docs = sorted({d for f in ev for d in f['docs']})
    ev_years = sorted({y for f in ev for y in (years_in(f['date']) or ([f['year']] if f['year'] else []))})
    ev_imgs = c['images'] if shape == 'rich-document' else \
        images_of(S, [f for f in facts if f['key'] in ev_keys], extra_sources=[x for n in c.get('names') or [] for x in n['sourceIds']])
    conf = {k: 0 for k in ('confirmed', 'probable', 'family tradition', 'unverified', 'not given')}
    for f in ev: conf[f['confidence'] if f['confidence'] in CONFIDENCE_POINTS else 'not given'] += 1
    cover = coverage(S, subjects)
    span = (ev_years[-1] - ev_years[0]) if ev_years else 0
    weight = sum(i['weight'] for i in picked)
    pts = {'sources': min(MAX_SOURCE_POINTS, POINTS_PER_SOURCE * len(docs)),
           'years': min(MAX_YEAR_POINTS, span // YEARS_PER_POINT),
           'images': min(MAX_IMAGE_POINTS, POINTS_PER_IMAGE * len(ev_imgs)),
           'confidence': min(MAX_CONFIDENCE_POINTS, sum(CONFIDENCE_POINTS[k] * n for k, n in conf.items() if k in CONFIDENCE_POINTS)),
           'strong': STRONG_POINTS if c['strong'] else 0,
           'interest': min(MAX_INTEREST_POINTS, INTEREST_POINTS * weight)}
    level = cover['level']
    num, den = COVERED_FACTOR[level]
    total = sum(pts.values()) * num // den
    score = {'basis': '%d evidence fact%s' % (len(ev), '' if len(ev) == 1 else 's'),
             'sources': {'count': len(docs), 'points': pts['sources']},
             'years': {'count': span, 'points': pts['years']},
             'images': {'count': len(ev_imgs), 'points': pts['images']},
             'confidence': dict(conf, points=pts['confidence']),
             'strong': {'yes': bool(c['strong']), 'points': pts['strong']},
             'interest': {'count': len(picked), 'weight': weight, 'points': pts['interest']},
             'alreadyCovered': {'level': level, 'factor': '%d/%d' % (num, den)},
             'total': total}
    conflicts = []
    for pid in [p for p in subjects if p in S.public]:
        for x in conflicts_of(S, pid):
            item = {'personId': pid, 'what': x['what']}
            if x.get('note'): item['note'] = x['note']
            if x['says']: item['says'] = x['says']
            if x.get('sourceIds'): item['sourceIds'] = x['sourceIds']
            conflicts.append(item)
    for x in c.get('names') or []:
        fact_out.append(dict({'key': 'name:%s:%s' % (subjects[0], D.slug(x['name'])), 'kind': 'name', 'role': 'evidence',
                              'text': '%s: %s "%s"' % (S.name(subjects[0]), x['how'], x['name']), 'personIds': [subjects[0]],
                              'sourceIds': x['sourceIds']}, **({'note': x['note']} if x.get('note') else {}),
                            **({'confidence': x['confidence']} if x.get('confidence') else {})))
    sources_out = [dict({'id': x, 'title': S.sources[x].get('title')}, **{k: S.sources[x][k] for k in ('type', 'url') if S.sources[x].get(k)})
                   for x in sids]
    # the timeline: the dated claims in order, each with the age of the person it follows; a researcher's note sits under
    # the claim it is about; pictures are listed with the record images, and a family link that is only context with the family
    in_pack, hosts, under = {f['key'] for f in facts}, {}, set()
    for f in facts:
        if f['kind'] != 'finding': continue
        host = next((k for k in f.get('covers') or [] if k in in_pack and S.fact[k]['date'] and S.fact[k]['kind'] not in ('parent', 'document')), None)
        if host:
            hosts.setdefault(host, []).append(f)
            under.add(f['key'])
    ends = {p: moment(S, 'death:' + p) for p in {q for f in facts for q in f['personIds']}}
    told_as = {(PLACE_EVENT_CLAIM.get(f['kind'], f['kind']), f['year'], p) for f in facts if f['kind'] != 'placeevent' for p in f['personIds']}
    timeline_out, undated = [], []
    for f in facts:
        if f['kind'] == 'document' or f['key'] in under: continue
        if f['kind'] == 'parent' and role[f['key']] != 'evidence': continue
        if f['kind'] == 'placeevent' and f['personIds'] and all((f.get('eventType'), f['year'], p) in told_as for p in f['personIds']): continue
        if main and role[f['key']] == 'context' and f['personIds'] and main not in f['personIds']: continue
        item = {'date': f['date'], 'text': f['text'], 'key': f['key'], 'role': role[f['key']]}
        if len(f['personIds']) == 1 and f['personIds'][0] in kin_word: item['relation'] = kin_word[f['personIds'][0]]
        who = main or (f['personIds'][0] if len(f['personIds']) == 1 else None)
        when = moment(S, f['key'])
        if who and who in S.public and when and f['key'] != 'birth:' + who and f['kind'] != 'burial' and not (ends.get(who) and when[0] > ends[who][0]):
            a = whole_years(moment(S, 'birth:' + who), when)
            if a and a[0] <= 110: item['age'] = {'personId': who, 'years': a[0], 'exact': a[1]}
        if f['key'] in hosts:
            item['notes'] = [dict({'key': x['key'], 'text': x['text']}, **({'discoveryId': x['discoveryId']} if x.get('discoveryId') else {}))
                             for x in hosts[f['key']]]
        (timeline_out if f['date'] else undated).append(item)
    out = {'title': title_for(S, shape, c), 'inBrief': in_brief(S, shape, c, picked),
           'people': [{'id': p, 'name': S.name(p)} for p in subjects], 'about': list(about), 'family': family_of(S, subjects),
           'dateRange': {'from': years[0], 'to': years[-1]} if years else None, 'places': places, 'reason': c['reason'],
           'score': score, 'insights': picked, 'facts': fact_out, 'sources': sources_out,
           'recordImages': [dict({'file': i['file'], 'assetId': i['assetId']}, **({'caption': captions[i['file']]} if i['file'] in captions else {}))
                            for i in imgs],
           'conflicts': conflicts, 'gaps': gaps(S, shape, c, facts, subjects), 'storyCoverage': cover['stories'],
           'timeline': timeline_out, 'undated': undated}
    return out


def images_of(S, facts, extra_sources=()):
    """The record pictures (not photographs) of what these facts cite or show, each once, in path order."""
    canon = {S.canon(x) for f in facts for x in f['sourceIds'] if S.canon(x)} | {S.canon(x) for x in extra_sources if S.canon(x)}
    files = {f['file'] for f in facts if f.get('file')}
    imgs = [i for k, i in sorted(S.images.items()) if k in files or (set(i['sourceIds']) & canon)]
    imgs += [{'file': f, 'assetId': None, 'personIds': [], 'sourceIds': []} for f in sorted(files)
             if f not in S.images and f not in S.not_records and not S.withheld_words(f)]
    return imgs


def coverage(S, subjects):
    hits = [dict(s, people=[p for p in s['people'] if p in subjects]) for s in S.stories if set(s['people']) & set(subjects)]
    named = {p for s in hits for p in s['people']}
    level = 'none' if not named else ('all' if set(subjects) <= named else 'some')
    return {'level': level, 'stories': [{'story': s['story'], 'title': s['title'], 'people': s['people'], **({'draft': True} if s['draft'] else {})}
                                         for s in hits]}


def gaps(S, shape, c, facts, subjects):
    out = []
    kinds = {(f['kind'], f['personIds'][0] if f['personIds'] else None) for f in facts}
    for pid in [p for p in subjects if p in S.public]:
        if ('birth', pid) not in kinds: out.append('No birth date or place for %s.' % S.name(pid))
        if ('death', pid) not in kinds and ('burial', pid) not in kinds: out.append('No death or burial record for %s.' % S.name(pid))
        for q in S.by[pid].get('openQuestions') or []:
            if isinstance(q, dict) and q.get('question') and not S.withheld_words(q['question'], q.get('record')):
                out.append('Open question about %s: %s%s' % (S.name(pid), q['question'].strip(), (' (the record that would answer it: %s)' % q['record'].strip())
                                                                if isinstance(q.get('record'), str) and q['record'].strip() else ''))
    nosrc = [f for f in facts if not f['sourceIds'] and not f['sourceText'] and f['kind'] != 'parent']      # a parent link has a confidence, not sources
    if nosrc: out.append('%d fact%s cite%s no source.' % (len(nosrc), '' if len(nosrc) == 1 else 's', 's' if len(nosrc) == 1 else ''))
    trad = [f for f in facts if f['confidence'] == 'family tradition']
    if trad: out.append('%d fact%s rest%s on family tradition only.' % (len(trad), '' if len(trad) == 1 else 's', 's' if len(trad) == 1 else ''))
    undated = [f for f in facts if f['kind'] == 'finding' and not f['date']]
    if undated: out.append('%d researcher finding%s %s no date of %s own.' % (len(undated), '' if len(undated) == 1 else 's',
                                                                               'has' if len(undated) == 1 else 'have', 'its' if len(undated) == 1 else 'their'))
    for s, t in ([(shape, c)] if shape != 'life' else c['threads']):         # a life has the gaps of each of its threads
        out += [g for g in shape_gaps(S, s, t) if g not in out]
    return out


def shape_gaps(S, shape, c):
    """What a candidate of this shape still lacks."""
    out = []
    if shape == 'crossing' and not c['strong']:
        out.append('No immigration, voyage, passenger list or naturalization record is cited.')
    if shape == 'war-service':
        if c.get('draftOnly'): out.append('Only a draft registration: no record of service is cited.')
        elif not any(MILITARY.search(join([(S.sources.get(x) or {}).get('type'), (S.sources.get(x) or {}).get('title')], ' '))
                     for f in c['evidence'] for x in f['sourceIds']):
            out.append('No service record in sources.json is cited; the service rests on the words of a fact or finding.')
    if shape == 'rich-document' and not c['strong']:
        out.append('The site has no picture of this record.')
    if shape == 'names':
        bare = [x['name'] for x in c['names'] if not x['sourceIds'] and x['how'] == 'variant']
        if bare: out.append('No source for the variant%s %s.' % ('' if len(bare) == 1 else 's', and_list(['"%s"' % b for b in bare])))
    if shape == 'brick-wall':
        p = S.by[c['subjects'][0]]
        if p.get('parentLinkConfidence') in ('probable', 'unverified', 'family tradition'):
            out.append('The link to the parents is %s.' % p['parentLinkConfidence'])
        if not c.get('birthRecords'):
            out.append('No birth or baptism record of %s with a source.' % S.name(c['subjects'][0]))
    if shape == 'child-deaths':
        for k in c['subjects'][len(c['parents']):]:
            if not any(f['kind'] in ('death', 'burial') and f['sourceIds'] for f in S.facts_of.get(k, [])):
                out.append('No source for the death of %s.' % S.name(k))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# running it
# ---------------------------------------------------------------------------------------------------------------------
def detect_lives(S, found):
    """The tenth shape, made from the other nine: a person at the centre of candidates of several shapes. found is what the
    detectors returned, [(shape, candidate)]. A life carries all the evidence of its threads."""
    by, order = {}, [s[0] for s in SHAPES]
    for shape, c in found:
        for pid in c.get('about') or []: by.setdefault(pid, []).append((shape, c))
    out = []
    for pid in sorted(by):
        threads = sorted(by[pid], key=lambda t: (order.index(t[0]), t[1]['id']))
        shapes = [s for i, (s, t) in enumerate(threads) if s not in [x for x, y in threads[:i]]]
        if len(shapes) < LIFE_MIN_THREADS or not S.shown(pid): continue
        ev = {f['key']: f for s, t in threads for f in t['evidence']}
        names = next((t['names'] for s, t in threads if s == 'names'), None)
        out.append(dict({'key': pid, 'subjects': [pid], 'about': [pid], 'evidence': [ev[k] for k in sorted(ev)], 'threads': threads,
                         'strong': len(shapes) >= LIFE_STRONG_THREADS or any(t['strong'] for s, t in threads),
                         'reason': '%s is at the centre of %d candidates of %d shapes: %s.' % (
                             S.name(pid), len(threads), len(shapes), and_list([SHAPE_NAME[s].lower() for s in shapes]))},
                        **({'names': names} if names else {})))
    return out


def candidates(S):
    raw, counts = [], {}
    for shape, fn in DETECTORS:
        got = [c for c in fn(S) if c['subjects'] and c['reason']]
        counts[shape] = len(got)
        raw += [(shape, c) for c in got]
    seen = {}
    for shape, c in sorted(raw, key=lambda t: (t[0], str(t[1]['key']))):       # an id is never used twice
        cid = '%s-%s' % (shape, c['key'])
        seen[cid] = seen.get(cid, 0) + 1
        c['id'] = cid if seen[cid] == 1 else '%s-%d' % (cid, seen[cid])
    found = [dict({'id': c['id'], 'shape': shape, 'partOf': [], 'threads': []}, **pack(S, shape, c)) for shape, c in raw]
    by_id = {c['id']: c for c in found}
    lives = detect_lives(S, raw)
    counts['life'] = len(lives)
    for c in lives:
        c['id'] = 'life-%s' % c['key']
        found.append(dict({'id': c['id'], 'shape': 'life', 'partOf': [], 'threads': [t['id'] for s, t in c['threads']]}, **pack(S, 'life', c)))
        for s, t in c['threads']: by_id[t['id']]['partOf'].append(c['id'])
    found.sort(key=lambda c: (-c['score']['total'], c['shape'] != 'life', c['id']))      # on a tie a life comes before its threads
    for i, c in enumerate(found): c['rank'] = i + 1
    people_of = {c['id']: {p['id'] for p in c['people']} for c in found}
    for c in found:
        c['related'] = [o['id'] for o in found if o['id'] != c['id'] and people_of[o['id']] & people_of[c['id']]]
    order = ('rank', 'id', 'shape', 'title', 'inBrief', 'people', 'about', 'family', 'dateRange', 'places', 'reason', 'score', 'insights', 'threads',
             'partOf', 'facts', 'sources', 'recordImages', 'conflicts', 'gaps', 'storyCoverage', 'timeline', 'undated', 'related')
    return [{k: c[k] for k in order} for c in found], counts


def report(S, engine, commit):
    cands, counts = candidates(S)
    return no_dashes({
        'note': NOTE, 'schemaVersion': SCHEMA_VERSION, 'engine': engine,
        'site': {'name': (S.cfg.get('site') or {}).get('name'), 'commit': commit},
        'inputs': {k: S.inputs[k] for k in sorted(S.inputs)},
        'leftOut': dict({'living people (named only as relatives)': len(S.living - S.hidden), 'people in hidden regions': len(S.hidden)}, **S.left_out),
        'detectors': [{'id': s, 'name': n, 'rule': r, 'candidates': counts.get(s, 0)} for s, n, r in SHAPES],
        'scoring': {'pointsPerSource': POINTS_PER_SOURCE, 'maxSourcePoints': MAX_SOURCE_POINTS, 'yearsPerPoint': YEARS_PER_POINT,
                    'maxYearPoints': MAX_YEAR_POINTS, 'pointsPerImage': POINTS_PER_IMAGE, 'maxImagePoints': MAX_IMAGE_POINTS,
                    'confidencePoints': CONFIDENCE_POINTS, 'maxConfidencePoints': MAX_CONFIDENCE_POINTS, 'strongPoints': STRONG_POINTS,
                    'interestPointsPerWeight': INTEREST_POINTS, 'maxInterestPoints': MAX_INTEREST_POINTS, 'insightWeights': INSIGHT_WEIGHT,
                    'highestPossible': MAX_SOURCE_POINTS + MAX_YEAR_POINTS + MAX_IMAGE_POINTS + MAX_CONFIDENCE_POINTS + STRONG_POINTS + MAX_INTEREST_POINTS,
                    'alreadyCovered': {k: '%d/%d' % v for k, v in COVERED_FACTOR.items()}, 'order': 'total, highest first; on a tie a life first, then by candidate id'},
        'acrossTheFamily': across_the_family(S),
        'candidates': cands})


def cell(s):
    return re.sub(r'\s+', ' ', str(s if s is not None else '')).replace('|', '/').strip()


def markdown(doc, top):
    cands = doc['candidates']
    by_id = {c['id']: c for c in cands}
    out = ['# Story candidates: %s' % cell(doc['site']['name'] or ''), '', '> %s' % doc['note'], '',
           'Engine %s. Site commit %s. %d candidate%s. Made by tools/story-candidates.py; see docs/story-candidates.md in the engine.' % (
               doc['engine'], doc['site']['commit'][:10] if doc['site']['commit'] else 'not known', len(cands), '' if len(cands) == 1 else 's'), '']
    # the summary: the ranked candidates, a thread under the life it is part of, no more of one shape than SUMMARY_MAX_PER_SHAPE allows
    summary, held, per, under = [], {}, {}, 0
    for c in cands:
        if c['partOf']:
            under += 1
            continue
        n = per[c['shape']] = per.get(c['shape'], 0) + 1
        if n > SUMMARY_MAX_PER_SHAPE.get(c['shape'], n): held[c['shape']] = held.get(c['shape'], 0) + 1
        else: summary.append(c)
    if summary:
        out += ['## The short list', '',
                'The strongest of the summary, each in a few sentences. The sentences are put together from the data and from sums over its '
                'dates; none of it is checked against the records yet.', '']
        for c in summary[:SHORT_LIST]:
            out += ['- **%s** (rank %d, %s, score %d). %s' % (cell(c['title']), c['rank'], SHAPE_NAME[c['shape']].lower(), c['score']['total'], cell(c['inBrief'])), '']
    if doc.get('acrossTheFamily'):
        out += ['## Across the family', '', 'Sums over everyone the site shows, worked out from the dated claims and not stated by any record. '
                'Nobody living is counted.', ''] + ['- %s' % x['text'] for x in doc['acrossTheFamily']] + ['']
    out += ['## Detectors', '', '| Shape | Candidates | Rule |', '| --- | --- | --- |']
    out += ['| %s | %d | %s |' % (cell(d['name']), d['candidates'], cell(d['rule'])) for d in doc['detectors']]
    out += ['', '## Summary', '']
    if under:
        out.append('%d candidate%s part of a life: each is told under that life, as one of its threads, and has no row here.' % (under, ' is' if under == 1 else 's are'))
    for shape in sorted(held, key=lambda x: [s[0] for s in SHAPES].index(x)):
        out.append('Only the first %d "%s" candidates are in the summary, so the other shapes show up; the other %d are in the full list at '
                   'the end and, with their evidence packs, in story-candidates.json.' % (SUMMARY_MAX_PER_SHAPE[shape], SHAPE_NAME[shape], held[shape]))
    if held or under: out.append('')
    out += ranked_table(summary)
    shown = summary if top is None else summary[:top]
    if top is not None and top < len(summary):
        out += ['', 'The evidence packs of the first %d in the summary are below; story-candidates.json has all of them.' % top]
    for c in shown: out += section(c, by_id)
    out += ['', '## Full list', '', 'Every candidate, ranked.', ''] + ranked_table(cands)
    return no_dashes('\n'.join(out).rstrip() + '\n')


def section(c, by_id):
    """One candidate, written to be read: what the story is, what the dates add up to, then the evidence."""
    s = c['score']
    names = {p['id']: p['name'] for p in c['people']}
    main = c['about'][0] if c['shape'] in ONE_PERSON_SHAPES and c['about'] else None
    out = ['', '## %d. %s' % (c['rank'], c['title']), '']
    if c['inBrief']: out += [c['inBrief'], '']
    out += ['- Shape: %s (`%s`)' % (SHAPE_NAME[c['shape']], c['id']),
            '- Why it was picked: %s' % c['reason'],
            '- Score: %d = %d for %d source%s + %d for %d year%s + %d for %d record image%s + %d for confidence (%d confirmed, %d probable, '
            '%d family tradition, %d unverified, %d not given) + %d for strong + %d for story interest; already covered: %s, times %s; from %s' % (
                s['total'], s['sources']['points'], s['sources']['count'], '' if s['sources']['count'] == 1 else 's',
                s['years']['points'], s['years']['count'], '' if s['years']['count'] == 1 else 's',
                s['images']['points'], s['images']['count'], '' if s['images']['count'] == 1 else 's',
                s['confidence']['points'], s['confidence']['confirmed'], s['confidence']['probable'], s['confidence']['family tradition'],
                s['confidence']['unverified'], s['confidence']['not given'], s['strong']['points'], s['interest']['points'],
                s['alreadyCovered']['level'], s['alreadyCovered']['factor'], s['basis']),
            '- People: %s' % ', '.join('%s (`%s`)' % (p['name'], p['id']) for p in c['people'])]
    if c['family']:
        out.append('- Family: %s' % '; '.join('%s, %s%s' % (f['name'], f['relationship'], ' (living: name and relationship only)' if f.get('living') else '')
                                                for f in c['family']))
    if c['dateRange']: out.append('- Span: %s' % span_text(c['dateRange']['from'], c['dateRange']['to']))
    if c['places']: out.append('- Places: %s' % '; '.join(p['name'] for p in c['places']))
    if c['partOf']: out.append('- Part of: %s' % ', '.join('%s (`%s`, rank %d)' % (by_id[x]['title'], x, by_id[x]['rank']) for x in c['partOf']))
    if c['threads']:
        out += ['', '### Threads', '', 'The candidates this life joins. Each has a pack of its own in story-candidates.json.', '']
        out += ['- %s, rank %d, score %d (`%s`): %s' % (SHAPE_NAME[t['shape']], t['rank'], t['score']['total'], t['id'], t['reason'])
                for t in (by_id[x] for x in c['threads'])]
    if c['insights']:
        out += ['', '### What the dates add up to', '',
                'Worked out from the dated claims in this pack, not stated by any record. Check each against the records before using it.', '']
        out += ['- %s' % i['text'] for i in c['insights']]
    by_key = {f['key']: f for f in c['facts']}

    def line(t):
        f = by_key.get(t['key']) or {}
        text, age = t['text'], t.get('age')
        me = names.get(main) if main else None
        if me and text.startswith(me + ': '): text = text[len(me) + 2:]
        elif me and f.get('kind') == 'spouse':
            m = re.match(r'(.+?) and (.+?) (married|were partners)\b(.*)$', text, re.S)
            if m and me in (m.group(1), m.group(2)):
                text = '%s %s%s' % ('married' if m.group(3) == 'married' else 'partner of', m.group(2) if m.group(1) == me else m.group(1), m.group(4))
        if t.get('relation'): text = '%s %s' % (t['relation'], text)
        when = t['date'] or ''
        if age:
            years = 'under 1' if age['years'] == 0 else ('%d' if age['exact'] else 'about %d') % age['years']
            if main: when += ', aged %s' % years
            else: text += ' (aged %s)' % years
        cites = [x for x in f.get('sourceIds') or []]
        ref = ('; sources: %s' % ', '.join('`%s`' % x for x in cites)) if cites else (('; source: %s' % f['sourceText']) if f.get('sourceText') else '; no source')
        noted = {x.get('discoveryId') for x in t.get('notes') or []}
        extra = ''.join(['; %s' % f['confidence'] if f.get('confidence') else '',
                         '; finding `%s`' % f['discoveryId'] if f.get('discoveryId') and f['discoveryId'] not in noted else ''])
        rows = ['- %s%s%s%s' % (('%s: ' % when) if when else '', text, ref, extra)]
        rows += ['  - The researcher%s: %s' % ((' (`%s`)' % x['discoveryId']) if x.get('discoveryId') else '', x['text']) for x in t.get('notes') or []]
        return rows
    out += ['', '### Timeline', '']
    if main: out += ['Ages are those of %s.' % names.get(main, 'the person'), '']
    for t in c['timeline']: out += line(t)
    if not c['timeline']: out.append('- Nothing here has a date.')
    notes = [t for t in c['undated'] if (by_key.get(t['key']) or {}).get('kind') == 'finding']
    rest = [t for t in c['undated'] if t not in notes]
    if notes:
        out += ['', '### What the researcher found', '', 'Findings that are not tied to one dated claim above.', '']
        for t in notes: out += line(t)
    if rest:
        out += ['', '### On record with no date', '']
        for t in rest: out += line(t)
    listed_names = [f for f in c['facts'] if f['kind'] == 'name']
    if listed_names:
        out += ['', '### Names', ''] + ['- %s%s' % (f['text'], ('; sources: %s' % ', '.join('`%s`' % x for x in f['sourceIds'])) if f['sourceIds'] else '; no source')
                                         for f in listed_names]
    if c['sources']:
        out += ['', '### Sources', ''] + ['- `%s`: %s%s%s' % (x['id'], x['title'], (' (%s)' % x['type']) if x.get('type') else '',
                                                             (' %s' % x['url']) if x.get('url') else '') for x in c['sources']]
    if c['recordImages']:
        out += ['', '### Record images', ''] + ['- %s%s%s' % (i['file'], (' (asset `%s`)' % i['assetId']) if i['assetId'] else '',
                                                              (': %s' % i['caption']) if i.get('caption') else '') for i in c['recordImages']]
    if c['conflicts']:
        out += ['', '### What disagrees', '']
        for x in c['conflicts']:
            says = '; '.join('%s%s' % (y.get('value') or y.get('stance') or '', (' (%s)' % ', '.join(y['sourceIds'])) if y.get('sourceIds') else '')
                             for y in x.get('says') or [])
            out.append('- %s: %s%s' % (x['what'], says, (' Note: %s' % x['note']) if x.get('note') else ''))
    if c['gaps']:
        out += ['', '### Gaps', ''] + ['- %s' % g for g in c['gaps']]
    out += ['', '### Already covered', '']
    out += ['- %s (%s): %s%s' % (x['story'], x['title'], ', '.join(x['people']), ' (draft)' if x.get('draft') else '') for x in c['storyCoverage']] \
        or ['- No story on the site names these people.']
    if c['related']: out += ['', 'Related candidates: %s' % ', '.join('`%s`' % r for r in c['related'])]
    return out


def ranked_table(cands):
    out = ['| Rank | Shape | Story | Span | Score | Already covered |', '| --- | --- | --- | --- | --- | --- |']
    for c in cands:
        dr = c['dateRange']
        out.append('| %d | %s | %s | %s | %d | %s |' % (c['rank'], SHAPE_NAME[c['shape']], cell(shorten(c['title'], 100)),
                                                      span_text(dr['from'], dr['to']) if dr else '', c['score']['total'],
                                                      {'all': 'yes', 'some': 'partly', 'none': 'no'}[c['score']['alreadyCovered']['level']]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Suggest family stories from what a site\'s research already holds. Suggestions only; changes nothing.')
    ap.add_argument('--site', required=True, help='the site folder (the one with site.config.json)')
    ap.add_argument('--out', help='the output folder (default: %s/ in the site folder, which the build never publishes)' % OUT_NAME)
    ap.add_argument('--top', type=int, help='how many candidates get a full evidence pack in story-candidates.md (default: all)')
    ap.add_argument('--force', action='store_true', help='write over story-candidates.json and story-candidates.md if the folder is already there')
    a = ap.parse_args(argv)
    site = os.path.realpath(a.site)
    if not os.path.isfile(os.path.join(site, 'site.config.json')):
        print('No site.config.json in %s. --site is the folder that holds it.' % site, file=sys.stderr)
        return 2
    if a.top is not None and a.top < 0:
        print('--top must be 0 or more.', file=sys.stderr)
        return 2
    default = os.path.join(site, OUT_NAME)
    out = os.path.realpath(a.out) if a.out else default
    inside = out == site or out.startswith(site + os.sep)
    if inside and out != default:
        print('%s is inside the site folder, so the build would publish it. Use the default (%s/) or a folder outside the site.' % (out, OUT_NAME), file=sys.stderr)
        return 2
    if os.path.exists(out) and not a.force:
        print('%s is already there. Rename it, or use --force to write over the two files in it.' % out, file=sys.stderr)
        return 2
    if os.path.exists(out) and not os.path.isdir(out):
        print('%s is a file, not a folder.' % out, file=sys.stderr)
        return 2
    try:
        S = Site(site)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    except ValueError as e:          # site.config.json that is not JSON
        print('site.config.json in %s could not be read: %s' % (site, e), file=sys.stderr)
        return 2
    with open(os.path.join(ENGINE_ROOT, 'VERSION'), encoding='utf-8') as f: engine = f.read().strip()
    doc = report(S, engine, site_commit(site))
    os.makedirs(out, exist_ok=True)
    if out == default:          # never committed to the site's repository by accident: the folder ignores itself
        with open(os.path.join(out, '.gitignore'), 'w', encoding='utf-8') as f: f.write('# written by tools/story-candidates.py: suggestions, never committed\n*\n')
    with open(os.path.join(out, 'story-candidates.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write('\n')
    with open(os.path.join(out, 'story-candidates.md'), 'w', encoding='utf-8') as f:
        f.write(markdown(doc, a.top))
    print('%d story candidates written to %s' % (len(doc['candidates']), out))
    print('By shape: %s.' % ', '.join('%s %d' % (d['id'], d['candidates']) for d in doc['detectors']))
    lo = doc['leftOut']
    print('Left out: %s.' % '; '.join('%s: %d' % (k, n) for k, n in lo.items() if n) if any(lo.values()) else 'Left out: nothing.')
    print(NOTE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
