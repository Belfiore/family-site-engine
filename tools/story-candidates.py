#!/usr/bin/env python3
"""Suggest family stories that a site's research already holds the evidence for.

    python3 tools/story-candidates.py --site path/to/site [--out DIR] [--top N] [--force]

It reads one site (people, sources, places, assets, the researcher's notes in data/discoveries.json, the stories it
already has) and looks for nine shapes of story: a crossing, war service, one rich document, a household over time,
records that disagree, a name that changed, an occupation over decades, children lost young, and a brick wall broken.
Each candidate comes with an evidence pack: the facts in date order, the sources, the record pictures, what disagrees,
what is missing, and whether a story on the site already covers it.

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
    missing is listed as a gap, never filled in;
  * standard library only, no network, no model: the same data always gives the same files, byte for byte.
"""
import argparse, json, os, re, subprocess, sys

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

# brick wall broken: the child's own birth or baptism record joins the evidence when the data has one with a source. Read
# only from fields: the birth, a "baptised" place event, or a fact or timeline item whose label says baptism or christening
BAPTISM = re.compile(r'\b(baptis\w*|baptiz\w*|christen\w*)', re.I)

# the Markdown summary: at most this many candidates of a shape get a row and an evidence pack there, so one shape does not
# fill it. Every candidate stays in the full list at the end of story-candidates.md and in story-candidates.json
SUMMARY_MAX_PER_SHAPE = {'rich-document': 3}
# 9 Brick wall broken: researcher findings of these types (connection: tied to a parent; correction: of a person or a parent link).

# The score: points per signal, each capped, then the total. Already covered: the total is multiplied by a fraction.
POINTS_PER_SOURCE, MAX_SOURCE_POINTS = 3, 30
YEARS_PER_POINT, MAX_YEAR_POINTS = 5, 20
POINTS_PER_IMAGE, MAX_IMAGE_POINTS = 2, 20
CONFIDENCE_POINTS = {'confirmed': 2, 'probable': 1, 'family tradition': 0, 'unverified': 0}
MAX_CONFIDENCE_POINTS = 20
STRONG_POINTS = 10
COVERED_FACTOR = {'all': (1, 2), 'some': (3, 4), 'none': (1, 1)}

SCHEMA_VERSION = 1
OUT_NAME = 'story-candidates'          # the default output folder in the site; build/build_site.py never publishes it
NOTE = 'Suggestions only. Not published. Review every fact against its record before using any of this.'
FIXED_NOW = '1970-01-01T00:00:00Z'      # the researcher's notes are read without a clock, so a second run gives the same files
CORE_KINDS = ('birth', 'death', 'burial', 'spouse')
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
        self.facts_of = {}
        for f in self.facts:
            for pid in f['personIds']: self.facts_of.setdefault(pid, []).append(f)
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
            return '%s: %s %s' % (who, verb, join([v.get('display') or v.get('date'), v.get('place')])), v.get('date'), v.get('place'), {}
        if k == 'parent':
            return '%s is a child of %s' % (self.name(v['child']), self.name(v['parent'])), None, None, {}
        if k == 'spouse':
            what = 'married' if (v.get('rel') or 'marriage') == 'marriage' else 'were partners'
            ww = join([v.get('display') or v.get('date'), v.get('place')])
            return '%s and %s %s%s' % (names[0], names[-1], what, (', ' + ww) if ww else ''), v.get('date'), v.get('place'), {}
        if k == 'residence':
            where = join([v.get('address'), v.get('place')])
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
                    dated = sorted((first_year(x['v'].get('date')), x['v'].get('date')) for x in covered if first_year(x['v'].get('date')))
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
            reason = '%s was born in %s; %d later record%s place%s them in %s.' % (
                S.name(pid), born_in, len(later), '' if len(later) == 1 else 's', 's' if len(later) == 1 else '', and_list(countries))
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
        out.append({'key': pid, 'subjects': [pid], 'evidence': ev, 'reason': reason, 'strong': strong,
                    'from': born_in, 'to': countries[0] if countries else None, 'moveYear': min([f['year'] for f in moves if f['year']] or [0]) or None})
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
        years = sorted(y for f in ev for y in years_in(f['date']) or ([f['year']] if f['year'] else []))
        out.append({'key': pid, 'subjects': [pid], 'evidence': ev, 'reason': '%s: %s.' % (S.name(pid), '; '.join(bits)),
                    'strong': bool(service), 'draftOnly': not service, 'years': (years[0], years[-1]) if years else None})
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
        out.append({'key': sid or 'cite-' + D.sha(key), 'subjects': people, 'evidence': facts, 'reason': reason, 'strong': bool(files),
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
        out.append({'key': D.slug(where)[:60] or D.sha(k), 'subjects': people, 'evidence': facts, 'reason': reason, 'strong': len(srcs) >= 3,
                    'where': where, 'years': (years[0], years[-1])})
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
        out.append({'key': pid, 'subjects': [pid], 'evidence': ev, 'strong': strong,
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
        out.append({'key': pid, 'subjects': [pid], 'evidence': [], 'names': names,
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
                out.append({'key': '%s-%s' % (D.slug(label)[:40], comp[0]), 'subjects': comp, 'evidence': ev, 'strong': gens,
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
        out.append({'key': '-and-'.join(parents), 'subjects': list(parents) + kids, 'evidence': ev, 'strong': len(best) >= 3,
                    'parents': list(parents), 'years': (best[0][0], best[-1][0]),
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
        out.append({'key': c, 'subjects': [c] + pars, 'evidence': ev, 'strong': any(f['confidence'] == 'confirmed' for f in fs),
                    'parents': pars, 'birthRecords': [f['key'] for f in born], 'reason': (reason[:1].upper() + reason[1:] + '.') if reason else ''})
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
# the evidence pack and the score
# ---------------------------------------------------------------------------------------------------------------------
def title_for(S, shape, c):
    n = S.name(c['subjects'][0]) if c['subjects'] else ''
    if shape == 'crossing':
        t = '%s: from %s to %s' % (n, c['from'], c['to']) if c.get('from') and c.get('to') else '%s: the crossing' % n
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
            sex = S.by[o].get('sex')
            word = {'parent': {'M': 'father', 'F': 'mother'}, 'child': {'M': 'son', 'F': 'daughter'},
                    'spouse': {'M': 'husband', 'F': 'wife'}}.get(rel, {}).get(sex, rel)
            relationship = '%s of %s' % (word, S.name(s))
            if o in S.living: out.append({'name': S.name(o), 'relationship': relationship, 'living': True})
            else: out.append({'id': o, 'name': S.name(o), 'relationship': relationship})
    return out


def pack(S, shape, c):
    subjects = c['subjects']
    ev_keys = {f['key'] for f in c['evidence']}
    facts = {f['key']: f for f in c['evidence']}
    context_people = subjects if shape not in ('rich-document',) else []
    for pid in subjects:
        for f in S.facts_of.get(pid, []):
            if f['key'] in facts: continue
            if pid in context_people and shape in ('crossing', 'war-service', 'disagreement', 'names', 'brick-wall'):
                facts[f['key']] = f
            elif f['kind'] in CORE_KINDS:
                facts[f['key']] = f
    facts = sorted(facts.values(), key=lambda f: (f['year'] if f['year'] is not None else 10 ** 6, str(f['date'] or ''), f['key']))
    fact_out = []
    for f in facts:
        item = {'key': f['key'], 'kind': f['kind'], 'role': 'evidence' if f['key'] in ev_keys else 'context', 'text': f['text'],
                'personIds': [p for p in f['personIds'] if p in S.public], 'sourceIds': f['sourceIds']}
        if f['sourceText']: item['sourceText'] = f['sourceText']
        for k in ('url', 'confidence', 'date', 'place', 'discoveryId', 'findType'):
            if f.get(k): item[k] = f[k]
        fact_out.append(item)
    sids = sorted({x for f in facts for x in f['sourceIds'] if x in S.sources})
    imgs = c['images'] if shape == 'rich-document' else images_of(S, facts)
    years = sorted({y for f in facts for y in (years_in(f['date']) or ([f['year']] if f['year'] else []))})
    places, seen = [], set()
    for f in facts:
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
    pts = {'sources': min(MAX_SOURCE_POINTS, POINTS_PER_SOURCE * len(docs)),
           'years': min(MAX_YEAR_POINTS, span // YEARS_PER_POINT),
           'images': min(MAX_IMAGE_POINTS, POINTS_PER_IMAGE * len(ev_imgs)),
           'confidence': min(MAX_CONFIDENCE_POINTS, sum(CONFIDENCE_POINTS[k] * n for k, n in conf.items() if k in CONFIDENCE_POINTS)),
           'strong': STRONG_POINTS if c['strong'] else 0}
    level = cover['level']
    num, den = COVERED_FACTOR[level]
    total = sum(pts.values()) * num // den
    score = {'basis': '%d evidence fact%s' % (len(ev), '' if len(ev) == 1 else 's'),
             'sources': {'count': len(docs), 'points': pts['sources']},
             'years': {'count': span, 'points': pts['years']},
             'images': {'count': len(ev_imgs), 'points': pts['images']},
             'confidence': dict(conf, points=pts['confidence']),
             'strong': {'yes': bool(c['strong']), 'points': pts['strong']},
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
    if shape == 'names':
        for x in c['names']:
            fact_out.append(dict({'key': 'name:%s:%s' % (subjects[0], D.slug(x['name'])), 'kind': 'name', 'role': 'evidence',
                                  'text': '%s: %s "%s"' % (S.name(subjects[0]), x['how'], x['name']), 'personIds': [subjects[0]],
                                  'sourceIds': x['sourceIds']}, **({'note': x['note']} if x.get('note') else {}),
                                **({'confidence': x['confidence']} if x.get('confidence') else {})))
    sources_out = [dict({'id': x, 'title': S.sources[x].get('title')}, **{k: S.sources[x][k] for k in ('type', 'url') if S.sources[x].get(k)})
                   for x in sids]
    timeline_out = [{'date': f['date'], 'text': f['text'], 'key': f['key']} for f in facts if f['date']] + \
                   [{'date': None, 'text': f['text'], 'key': f['key']} for f in facts if not f['date']]
    return {'title': title_for(S, shape, c), 'people': [{'id': p, 'name': S.name(p)} for p in subjects], 'family': family_of(S, subjects),
            'dateRange': {'from': years[0], 'to': years[-1]} if years else None, 'places': places, 'reason': c['reason'],
            'score': score, 'facts': fact_out, 'sources': sources_out,
            'recordImages': [{'file': i['file'], 'assetId': i['assetId']} for i in imgs],
            'conflicts': conflicts, 'gaps': gaps(S, shape, c, facts, subjects), 'storyCoverage': cover['stories'], 'timeline': timeline_out}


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
        p = S.by[subjects[0]]
        if p.get('parentLinkConfidence') in ('probable', 'unverified', 'family tradition'):
            out.append('The link to the parents is %s.' % p['parentLinkConfidence'])
        if not c.get('birthRecords'):
            out.append('No birth or baptism record of %s with a source.' % S.name(subjects[0]))
    if shape == 'child-deaths':
        for k in subjects[len(c['parents']):]:
            if not any(f['kind'] in ('death', 'burial') and f['sourceIds'] for f in S.facts_of.get(k, [])):
                out.append('No source for the death of %s.' % S.name(k))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# running it
# ---------------------------------------------------------------------------------------------------------------------
def candidates(S):
    found, counts = [], {}
    for shape, fn in DETECTORS:
        got = fn(S)
        counts[shape] = len(got)
        for c in got:
            if not c['subjects'] or not c['reason']: continue
            found.append(dict({'id': '%s-%s' % (shape, c['key']), 'shape': shape}, **pack(S, shape, c)))
    seen = {}
    for c in sorted(found, key=lambda c: c['id']):            # an id is never used twice
        n = seen.get(c['id'], 0)
        seen[c['id']] = n + 1
        if n: c['id'] = '%s-%d' % (c['id'], n + 1)
    found.sort(key=lambda c: (-c['score']['total'], c['id']))
    for i, c in enumerate(found): c['rank'] = i + 1
    people_of = {c['id']: {p['id'] for p in c['people']} for c in found}
    for c in found:
        c['related'] = [o['id'] for o in found if o['id'] != c['id'] and people_of[o['id']] & people_of[c['id']]]
    order = ('rank', 'id', 'shape', 'title', 'people', 'family', 'dateRange', 'places', 'reason', 'score', 'facts', 'sources', 'recordImages',
             'conflicts', 'gaps', 'storyCoverage', 'timeline', 'related')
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
                    'alreadyCovered': {k: '%d/%d' % v for k, v in COVERED_FACTOR.items()}, 'order': 'total, highest first; ties by candidate id'},
        'candidates': cands})


def cell(s):
    return re.sub(r'\s+', ' ', str(s if s is not None else '')).replace('|', '/').strip()


def markdown(doc, top):
    out = ['# Story candidates: %s' % cell(doc['site']['name'] or ''), '', '> %s' % doc['note'], '',
           'Engine %s. Site commit %s. %d candidate%s. Made by tools/story-candidates.py; see docs/story-candidates.md in the engine.' % (
               doc['engine'], doc['site']['commit'][:10] if doc['site']['commit'] else 'not known', len(doc['candidates']),
               '' if len(doc['candidates']) == 1 else 's'), '']
    out += ['## Detectors', '', '| Shape | Candidates | Rule |', '| --- | --- | --- |']
    out += ['| %s | %d | %s |' % (cell(d['name']), d['candidates'], cell(d['rule'])) for d in doc['detectors']]
    # the summary: the ranked candidates, with no more of one shape than SUMMARY_MAX_PER_SHAPE allows
    summary, held, per = [], {}, {}
    for c in doc['candidates']:
        n = per[c['shape']] = per.get(c['shape'], 0) + 1
        if n > SUMMARY_MAX_PER_SHAPE.get(c['shape'], n): held[c['shape']] = held.get(c['shape'], 0) + 1
        else: summary.append(c)
    out += ['', '## Summary', '']
    for shape in sorted(held, key=lambda x: [s[0] for s in SHAPES].index(x)):
        out.append('Only the first %d "%s" candidates are in the summary, so the other shapes show up; the other %d are in the full list at '
                   'the end and, with their evidence packs, in story-candidates.json.' % (SUMMARY_MAX_PER_SHAPE[shape], SHAPE_NAME[shape], held[shape]))
    if held: out.append('')
    out += ranked_table(summary)
    shown = summary if top is None else summary[:top]
    if top is not None and top < len(summary):
        out += ['', 'The evidence packs of the first %d in the summary are below; story-candidates.json has all of them.' % top]
    for c in shown:
        s = c['score']
        out += ['', '## %d. %s' % (c['rank'], c['title']), '',
                '- Shape: %s (`%s`)' % (SHAPE_NAME[c['shape']], c['id']),
                '- Why: %s' % c['reason'],
                '- Score: %d, from %s (sources %d: %d points; years %d: %d; record images %d: %d; confidence %d confirmed, %d probable, '
                '%d family tradition, %d unverified, %d not given: %d; strong: %d; already covered: %s, times %s)' % (
                    s['total'], s['basis'], s['sources']['count'], s['sources']['points'], s['years']['count'], s['years']['points'], s['images']['count'],
                    s['images']['points'], s['confidence']['confirmed'], s['confidence']['probable'], s['confidence']['family tradition'],
                    s['confidence']['unverified'], s['confidence']['not given'], s['confidence']['points'], s['strong']['points'],
                    s['alreadyCovered']['level'], s['alreadyCovered']['factor']),
                '- People: %s' % ', '.join('%s (`%s`)' % (p['name'], p['id']) for p in c['people'])]
        if c['family']:
            out.append('- Family: %s' % '; '.join('%s, %s%s' % (f['name'], f['relationship'], ' (living: name and relationship only)' if f.get('living') else '')
                                                    for f in c['family']))
        if c['dateRange']: out.append('- Span: %s' % span_text(c['dateRange']['from'], c['dateRange']['to']))
        if c['places']: out.append('- Places: %s' % '; '.join(p['name'] for p in c['places']))
        out += ['', '### Timeline', '']
        by_key = {f['key']: f for f in c['facts']}
        for t in c['timeline']:
            f = by_key.get(t['key']) or {}
            cites = [x for x in f.get('sourceIds') or []]
            ref = ('; sources: %s' % ', '.join('`%s`' % x for x in cites)) if cites else (('; source: %s' % f['sourceText']) if f.get('sourceText') else '; no source')
            extra = ''.join(['; %s' % f['confidence'] if f.get('confidence') else '', '; finding `%s`' % f['discoveryId'] if f.get('discoveryId') else ''])
            out.append('- %s%s%s%s' % (('%s: ' % t['date']) if t['date'] else 'Undated: ', t['text'], ref, extra))
        names = [f for f in c['facts'] if f['kind'] == 'name']
        if names:
            out += ['', '### Names', ''] + ['- %s%s' % (f['text'], ('; sources: %s' % ', '.join('`%s`' % x for x in f['sourceIds'])) if f['sourceIds'] else '; no source')
                                             for f in names]
        if c['sources']:
            out += ['', '### Sources', ''] + ['- `%s`: %s%s%s' % (x['id'], x['title'], (' (%s)' % x['type']) if x.get('type') else '',
                                                                 (' %s' % x['url']) if x.get('url') else '') for x in c['sources']]
        if c['recordImages']:
            out += ['', '### Record images', ''] + ['- %s%s' % (i['file'], (' (asset `%s`)' % i['assetId']) if i['assetId'] else '') for i in c['recordImages']]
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
    out += ['', '## Full list', '', 'Every candidate, ranked.', ''] + ranked_table(doc['candidates'])
    return no_dashes('\n'.join(out).rstrip() + '\n')


def ranked_table(cands):
    out = ['| Rank | Shape | People | Span | Score | Already covered |', '| --- | --- | --- | --- | --- | --- |']
    for c in cands:
        dr = c['dateRange']
        out.append('| %d | %s | %s | %s | %d | %s |' % (c['rank'], SHAPE_NAME[c['shape']], cell(shorten(and_list([p['name'] for p in c['people']]), 80)),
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
