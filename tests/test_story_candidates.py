#!/usr/bin/env python3
"""Checks for tools/story-candidates.py: one case for each story shape, what the dates add up to (every sum against a
family whose answers are known), the life that joins one person's threads, the timeline with its ages and family events,
living people (a name and a relationship only, never counted, dated or named in a sum), hidden regions (left out
entirely), stories that already cover a candidate, missing and broken files, two runs giving the same bytes, the site's
own files left as they were, the output folder's refusals, no long dashes, and a build that never publishes the output
folder.

    python3 tests/test_story_candidates.py

All data is made up (tests/story_fixtures.py, built from sample/).
"""
import contextlib, datetime, hashlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import build_site  # noqa: E402
import story_fixtures as FX  # noqa: E402

spec = importlib.util.spec_from_file_location('story_candidates', os.path.join(ROOT, 'tools', 'story-candidates.py'))
SC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SC)

TMP = tempfile.mkdtemp(prefix='story-candidates-tests-')
DASHES = (chr(0x2012), chr(0x2013), chr(0x2014), chr(0x2015))


def run(*args):
    """(exit code, what it printed, what it complained about)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = SC.main(list(args))
    return rc, out.getvalue(), err.getvalue()


def read(path, mode='r'):
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as f:
        return f.read()


def tree_hashes(root, skip=()):
    out = {}
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if os.path.relpath(os.path.join(d, x), root) not in skip]
        for f in fs:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = hashlib.sha256(read(p, 'rb')).hexdigest()
    return out


def fixture(name, **kw):
    return FX.make(os.path.join(TMP, name), **kw)


def candidates_of(site, *extra):
    out = os.path.join(TMP, 'out-' + os.path.basename(site) + '-' + str(len(os.listdir(TMP))))
    rc, text, err = run('--site', site, '--out', out, *extra)
    assert rc == 0, err
    return json.loads(read(os.path.join(out, 'story-candidates.json'))), read(os.path.join(out, 'story-candidates.md')), out


class Shapes(unittest.TestCase):
    """Every detector fires on the case made for it, says why, and nothing else is invented."""

    @classmethod
    def setUpClass(cls):
        cls.site = fixture('shapes')
        cls.doc, cls.md, _ = candidates_of(cls.site)
        cls.by = {c['id']: c for c in cls.doc['candidates']}

    def cand(self, cid):
        self.assertIn(cid, self.by, 'expected %s among %s' % (cid, sorted(self.by)))
        return self.by[cid]

    def test_crossing(self):
        c = self.cand('crossing-jean-baptiste-moreau')
        self.assertIn('born in France', c['reason'])
        self.assertIn('England', c['reason'])
        self.assertTrue(c['score']['strong']['yes'])      # an immigration record and a passenger list
        self.assertIn('Passenger list', c['reason'])

    def test_war_service(self):
        c = self.cand('war-service-william-hartley')
        self.assertIn('1 military source cited', c['reason'])
        self.assertIn('service-record-1916', [s['id'] for s in c['sources']])

    def test_a_draft_card_alone_is_not_service(self):
        c = self.cand('war-service-george-turner')
        self.assertIn('a draft registration only', c['reason'])
        self.assertIn('draft registration', c['title'])
        self.assertFalse(c['score']['strong']['yes'])
        self.assertIn('Only a draft registration: no record of service is cited.', c['gaps'])
        self.assertNotIn('war-service-sarah-turner', self.by)           # named on someone else's card, for her address only

    def test_rich_document(self):
        c = self.cand('rich-document-census-1881-leeds')
        self.assertIn('1881 census, Park Row, Leeds', c['title'])
        ev = [f for f in c['facts'] if f['role'] == 'evidence']
        self.assertGreaterEqual(len(ev), SC.RICH_DOC_MIN_FACTS)
        self.assertTrue(all('census-1881-leeds' in f['sourceIds'] for f in ev))

    def test_rich_document_counts_only_its_own_pictures(self):
        c = self.cand('rich-document-census-1881-leeds')
        ev = [f for f in c['facts'] if f['role'] == 'evidence']
        self.assertTrue(any('marriage-hartley-briggs' in f['sourceIds'] for f in ev))     # a fact also cites the marriage record...
        files = [i['file'] for i in c['recordImages']]
        self.assertNotIn('images/records/marriage-1874.png', files)                      # ...whose picture is not a picture of the census
        self.assertEqual(files, ['images/records/census-1881-leeds.png', 'images/records/census-1881-park-row.png'])
        self.assertEqual(c['score']['images']['count'], 2)
        self.assertEqual(c['score']['images']['points'], 2 * SC.POINTS_PER_IMAGE)
        other = self.cand('occupation-wool-merchant-thomas-hartley')                    # other shapes still show every cited picture
        self.assertIn('images/records/marriage-1874.png', [i['file'] for i in other['recordImages']])

    def test_household(self):
        c = self.cand('household-14-park-row-leeds')
        self.assertIn('3 records with different years, 1871 to 1891', c['reason'])
        self.assertEqual({p['id'] for p in c['people']}, {'thomas-hartley', 'mary-ann-briggs'})

    def test_disagreement(self):
        c = self.cand('disagreement-claire-moreau')
        self.assertIn('birth date', c['reason'])
        what = [x for x in c['conflicts'] if x['what'] == 'birth date'][0]
        self.assertEqual(len(what['says']), 2)          # the date given and the alternate, each with what says it
        self.assertTrue(all(s['sourceIds'] for s in what['says']))

    def test_names(self):
        c = self.cand('names-mary-ann-briggs')
        self.assertIn('"Mary Ann Briggs"', c['reason'])
        self.assertTrue(any(f['kind'] == 'name' for f in c['facts']))

    def test_occupation(self):
        c = self.cand('occupation-wool-merchant-thomas-hartley')
        self.assertIn('Wool merchant', c['reason'])
        self.assertGreaterEqual(c['score']['years']['count'], SC.OCCUPATION_MIN_SPAN_YEARS)

    def test_child_deaths(self):
        c = self.cand('child-deaths-mary-ann-briggs-and-thomas-hartley')
        self.assertIn('James Hartley (age 1, 1881)', c['reason'])
        self.assertIn('Agnes Hartley (age 3, 1886)', c['reason'])

    def test_brick_wall(self):
        c = self.cand('brick-wall-edith-clarke')
        self.assertIn('Robert Clarke', c['title'])
        f = [x for x in c['facts'] if x.get('discoveryId') == 'found-edith-father' and x['kind'] == 'finding']
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]['findType'], 'connection')
        link = [x for x in c['facts'] if x['key'] == 'parent:edith-clarke:robert-clarke'][0]
        self.assertEqual(link['discoveryId'], 'found-edith-father')        # the claim the finding covers names it
        self.assertIn('The link to the parents is probable.', c['gaps'])

    def test_brick_wall_takes_the_birth_and_baptism_records(self):
        c = self.cand('brick-wall-edith-clarke')
        ev = {f['key']: f for f in c['facts'] if f['role'] == 'evidence'}
        self.assertIn('birth:edith-clarke', ev)                     # the birth, with its source
        self.assertIn('fact:edith-clarke:baptism', ev)              # a fact labelled Baptism, with its source
        self.assertEqual(ev['fact:edith-clarke:baptism']['sourceIds'], ['baptism-register-1883'])
        self.assertIn("record of Edith Moreau's baptism and birth", c['reason'])
        self.assertNotIn('No birth or baptism record of Edith Moreau with a source.', c['gaps'])
        self.assertGreaterEqual(c['score']['sources']['count'], 3)  # the finding's census, the birth's census and the baptism register
        # the links to her parents are evidence; her link to her own child is not
        self.assertIn('parent:edith-clarke:robert-clarke', ev)
        self.assertNotIn('parent:marguerite-moreau:edith-clarke', ev)
        # nothing is taken from the words of a finding: its headline names a baptism register, and it stays a finding
        self.assertEqual([k for k in ev if k.startswith('note:')], ['note:found-edith-father'])

    def test_brick_wall_without_a_birth_record_says_so_and_ranks_lower(self):
        site = fixture('no-birth-record')
        pp = os.path.join(site, 'data', 'people.json')
        doc = json.loads(read(pp))
        e = [p for p in doc['people'] if p['id'] == 'edith-clarke'][0]
        e['birth'].pop('sourceIds', None)                            # a birth with no source is a date, not a record
        e['facts'] = [f for f in e['facts'] if f.get('label') != 'Baptism'] + [{'label': 'Baptism', 'value': 'family memory'}]
        with open(pp, 'w', encoding='utf-8') as f: json.dump(doc, f)
        out, _, _ = candidates_of(site)
        c = [x for x in out['candidates'] if x['id'] == 'brick-wall-edith-clarke'][0]
        ev = {f['key'] for f in c['facts'] if f['role'] == 'evidence'}
        self.assertNotIn('birth:edith-clarke', ev)
        self.assertNotIn('fact:edith-clarke:baptism', ev)
        self.assertIn('No birth or baptism record of Edith Moreau with a source.', c['gaps'])
        self.assertNotIn('birth', c['reason'])
        self.assertLess(c['score']['total'], self.cand('brick-wall-edith-clarke')['score']['total'])

    def test_every_shape_counted(self):
        counts = {d['id']: d['candidates'] for d in self.doc['detectors']}
        self.assertEqual(set(counts), {s[0] for s in SC.SHAPES})
        for shape, n in counts.items():
            self.assertGreaterEqual(n, 1, shape)
            self.assertEqual(n, sum(1 for c in self.doc['candidates'] if c['shape'] == shape), shape)

    def test_sample_alone_has_no_war_household_child_deaths_or_brick_wall(self):
        doc, _, _ = candidates_of(os.path.join(ROOT, 'sample'))
        counts = {d['id']: d['candidates'] for d in doc['detectors']}
        for shape in ('war-service', 'household', 'child-deaths', 'brick-wall'):
            self.assertEqual(counts[shape], 0, shape)

    def test_score_breakdown_adds_up_and_order(self):
        for c in self.doc['candidates']:
            s = c['score']
            raw = s['sources']['points'] + s['years']['points'] + s['images']['points'] + s['confidence']['points'] + s['strong']['points'] + \
                s['interest']['points']
            num, den = (int(x) for x in s['alreadyCovered']['factor'].split('/'))
            self.assertEqual(s['total'], raw * num // den, c['id'])
            self.assertLessEqual(s['total'], self.doc['scoring']['highestPossible'])
        keys = [(-c['score']['total'], c['shape'] != 'life', c['id']) for c in self.doc['candidates']]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual([c['rank'] for c in self.doc['candidates']], list(range(1, len(keys) + 1)))

    def test_facts_are_the_data(self):
        """Every fact's sources exist; the timeline holds only what the data dates, and the rest is listed as undated."""
        sources = {s['id'] for s in json.loads(read(os.path.join(self.site, 'data', 'sources.json')))['sources']}
        for c in self.doc['candidates']:
            keys = {f['key'] for f in c['facts']}
            for f in c['facts']:
                self.assertTrue(set(f['sourceIds']) <= sources, f)
            self.assertTrue(all(t['date'] for t in c['timeline']), c['id'])
            self.assertTrue(all(t['date'] is None for t in c['undated']), c['id'])
            self.assertTrue({t['key'] for t in c['timeline'] + c['undated']} <= keys, c['id'])

    def test_output_files_and_note(self):
        self.assertEqual(self.doc['schemaVersion'], 2)
        self.assertEqual(self.doc['note'], SC.NOTE)
        self.assertTrue(self.md.splitlines()[2].startswith('> Suggestions only'))
        self.assertEqual(self.doc['site']['name'], 'Hartley & Moreau')
        self.assertEqual(self.doc['engine'], read(os.path.join(ROOT, 'VERSION')).strip())

    def test_no_long_dashes(self):
        out = json.dumps(self.doc, ensure_ascii=False) + self.md
        self.assertIn('Service record - made-up regiment', out)         # an em dash in the data becomes a plain hyphen
        for d in DASHES:
            self.assertNotIn(d, out)


class Sums(unittest.TestCase):
    """What the dates add up to, on a family whose answers are known (story_fixtures.make_sums)."""

    @classmethod
    def setUpClass(cls):
        cls.site = FX.make_sums(os.path.join(TMP, 'sums'))
        cls.S = SC.Site(cls.site)
        cls.doc, cls.md, _ = candidates_of(cls.site)
        cls.by = {c['id']: c for c in cls.doc['candidates']}

    def sums(self, pid, kind):
        return [i['text'] for i in SC.person_insights(self.S, pid) if i['kind'] == kind]

    def test_a_full_date_gives_an_exact_age_and_a_year_an_about(self):
        self.assertEqual(SC.moment(self.S, 'birth:clara-quill'), (1851, datetime.date(1851, 6, 5), True))
        self.assertEqual(SC.moment(self.S, 'birth:ruth-reed'), (1870, None, False))       # the data calls it "about 1870"
        self.assertIsNone(SC.moment(self.S, 'death:walter-reed'))                         # "before 1960" is no one date
        self.assertEqual(SC.moment(self.S, 'birth:dinah-reed'), (1846, None, False))      # a full date the data words as "about May 1846"
        self.assertEqual(self.sums('walter-quill', 'short-life'), ['Walter Quill died at 30, in 1851.'])
        self.assertEqual(self.sums('hester-quill', 'short-life'), ['Hester Quill died at 29, in 1851.'])
        self.assertEqual(self.sums('clara-quill', 'long-life'), ['Clara Quill lived to 89 (1851 to 1940).'])
        self.assertEqual(self.sums('amos-quill-ii', 'marriage'), ['Amos Quill (born 1845) married Dinah Reed in 1866 at 20; Dinah Reed was about 20.'])
        self.assertEqual(self.sums('walter-reed', 'long-life') + self.sums('walter-reed', 'short-life'), [])      # no death date to count from

    def test_parents_lost(self):
        self.assertEqual(self.sums('clara-quill', 'born-after-father-died'), ['Clara Quill was born about 5 months after her father, Walter Quill, died.'])
        self.assertEqual(self.sums('clara-quill', 'parent-died'), ['Clara Quill was under 1 when her mother, Hester Quill, died in 1851.'])
        self.assertEqual(self.sums('clara-quill', 'orphaned'), ['Both parents of Clara Quill had died before her first birthday.'])
        self.assertEqual(sorted(self.sums('amos-quill-ii', 'parent-died')), [
            'Amos Quill (born 1845) was 5 when his father, Walter Quill, died in 1851.',
            'Amos Quill (born 1845) was 6 when his mother, Hester Quill, died in 1851.'])
        self.assertEqual(self.sums('amos-quill-ii', 'orphaned'), ['Both parents of Amos Quill (born 1845) had died by the time he was 6.'])
        self.assertEqual(self.sums('amos-quill', 'parent-died'), [])                      # he died before either parent
        self.assertEqual(self.sums('ruth-reed', 'parent-died'), ['Ruth Reed was about 5 when her father, Silas Reed, died in 1875.'])

    def test_the_end_of_a_marriage(self):
        self.assertEqual(self.sums('hester-quill', 'died-after-a-birth'), ['Hester Quill died 10 days after the birth of her daughter Clara Quill.'])
        self.assertEqual(self.sums('hester-quill', 'died-close-together'), ['Hester Quill and Walter Quill died about 5 months apart (1851).'])
        self.assertEqual(self.sums('hester-quill', 'widowed') + self.sums('hester-quill', 'widowed-with-children'), [])
        self.assertEqual(self.sums('clara-quill', 'widowed-with-children'), [
            'Clara Quill was widowed at 23 when Silas Reed died in 1875, and lived 65 more years, with 2 of her children under 14 on record, '
            'not counting anyone living.'])
        self.assertEqual(self.sums('amos-quill-ii', 'widowed'), ['Amos Quill (born 1845) was widowed at about 54 when Dinah Reed died in 1899.'])

    def test_a_marriage_the_data_says_ended_is_given_no_widowhood_and_no_length(self):
        site = FX.make_sums(os.path.join(TMP, 'sums-ended'))
        pp = os.path.join(site, 'data', 'people.json')
        doc = json.loads(read(pp))
        amos = [p for p in doc['people'] if p['id'] == 'amos-quill-ii'][0]
        amos['spouses'][0]['note'] = 'A made-up note: this marriage ended in divorce.'
        with open(pp, 'w', encoding='utf-8') as f: json.dump(doc, f)
        S = SC.Site(site)
        for pid in ('amos-quill-ii', 'dinah-reed'):
            kinds = [i['kind'] for i in SC.person_insights(S, pid)]
            self.assertNotIn('widowed', kinds)
            self.assertIn('marriage', kinds)                                             # the wedding itself is still a dated claim
        self.assertIn('widowed', [i['kind'] for i in SC.person_insights(self.S, 'amos-quill-ii')])
        self.assertNotIn('longest-marriage', [x['kind'] for x in SC.across_the_family(S)])
        self.assertIn('longest-marriage', [x['kind'] for x in SC.across_the_family(self.S)])
        self.assertNotIn('divorce', json.dumps(candidates_of(site)[0]))                   # the note holds a sum back and is never quoted
        # "married to ... for" becomes a plain count of years since the wedding
        self.assertEqual(SC.household_then(self.S, 'amos-quill-ii', 1870)[0], ', married to Dinah Reed for about 4 years')
        self.assertEqual(SC.household_then(S, 'amos-quill-ii', 1870)[0], ', 4 years after marrying Dinah Reed')

    def test_marriages(self):
        self.assertEqual(self.sums('clara-quill', 'marriage-of-note'), ['Clara Quill married Silas Reed in 1868 at 17; Silas Reed was 38, 21 years the older.'])
        self.assertEqual(self.sums('silas-reed', 'marriage-of-note'), ['Silas Reed married Clara Quill in 1868 at 38; Clara Quill was 17, 21 years the younger.'])
        self.assertEqual(self.sums('walter-quill', 'married-far-from-home'), [
            'Walter Quill and Hester Quill were born about 6 km (3 miles) apart (Oldtown, Northland and Nearby, Northland), and married '
            'about 560 km (350 miles) away, in Farport, Southland.'])
        self.assertEqual(self.sums('clara-quill', 'siblings-married-siblings'), [
            'Clara Quill married Silas Reed, and her brother Amos Quill (born 1845) married his sister Dinah Reed.'])

    def test_children(self):
        self.assertEqual(self.sums('walter-quill', 'children-lost'), ['Walter Quill outlived 1 of his 3 children on record: Amos Quill (1843, aged 2).'])
        self.assertEqual(self.sums('walter-quill', 'children'), [
            'Walter Quill had 3 children on record, born 1841 to 1851; he was about 21 at the first; the last was born after his death.'])
        self.assertEqual(self.sums('hester-quill', 'children'), [
            'Hester Quill had 3 children on record, born 1841 to 1851; she was about 19 at the first and about 29 at the last.'])
        self.assertEqual(self.sums('clara-quill', 'eldest-or-youngest'), ['Clara Quill was the youngest of the 3 children on record of Hester Quill and Walter Quill.'])
        self.assertEqual(self.sums('amos-quill-ii', 'birth-order'), ['Amos Quill (born 1845) was the second of the 3 children on record of Hester Quill and Walter Quill.'])

    def test_names_handed_down(self):
        self.assertEqual(self.sums('amos-quill-ii', 'named-after-sibling'), [
            'Amos Quill (born 1845) has the same first name as his brother Amos Quill, who died in 1843, before he was born.'])
        self.assertEqual(self.sums('walter-reed', 'named-after-grandparent'), ['Walter Reed has the same first name as his grandfather, Walter Quill.'])
        self.assertEqual(self.sums('amos-quill', 'named-after-sibling'), [])              # the elder is not named after the younger

    def test_distances(self):
        self.assertAlmostEqual(SC.km_between(self.S, 'birth:walter-quill', 'birth:hester-quill'), 5.56, places=2)
        self.assertIsNone(SC.km_between(self.S, 'birth:clara-quill', 'death:ruth-reed'))  # "Southland" is too wide to measure from
        self.assertEqual([SC.two_figures(x) for x in (5.56, 43.4, 345, 555.97, 2740, 5149)], [6, 43, 350, 560, 2700, 5100])
        self.assertEqual(self.sums('clara-quill', 'far-from-home'), [
            'Clara Quill died about 560 km (350 miles) from where she was born (Oldtown, Northland to Farport, Southland).'])
        self.assertEqual(self.sums('ruth-reed', 'far-from-home'), [])
        self.assertEqual(self.sums('ruth-reed', 'born-abroad-first'), ['Ruth Reed was born in Southland; both her parents were born in Northland.'])

    def test_work_homes_and_gaps(self):
        self.assertEqual(self.sums('silas-reed', 'trades'), ['Silas Reed is recorded as Carter (1860), then Innkeeper (1870).'])
        self.assertEqual(self.sums('silas-reed', 'homes'), ['Silas Reed is recorded living at 3 different addresses or places between 1860 and 1870.'])
        self.assertEqual(self.sums('clara-quill', 'record-gap'), ['Nothing dated places Clara Quill between 1873 and 1935: 62 years.'])

    def test_a_crossing_is_bounded_by_where_a_child_was_born(self):
        got = {i['kind']: i for i in self.by['crossing-clara-quill']['insights']}['crossing-age']
        self.assertEqual(got['text'], 'Clara Quill left Northland for Southland between 1868 and 1870, at about 17 to 19: '
                                      'her daughter Ruth Reed was born in Southland in 1870.')
        self.assertEqual(got['from'], ['birth:clara-quill', 'birth:ruth-reed', 'spouse:clara-quill:silas-reed'])
        # a record abroad between records at home is not called a move
        back = {i['kind']: i for i in self.by['crossing-walter-quill']['insights']}['crossing-age']
        self.assertEqual(back['text'], 'A record places Walter Quill in Southland in 1840, at about 20; later records place him in Northland again.')

    def test_a_brick_wall_says_how_far_back_the_line_now_goes(self):
        got = {i['kind']: i for i in self.by['brick-wall-ruth-reed']['insights']}['line-pushed-back']
        self.assertEqual(got['text'], 'With Clara Quill found, the line of Ruth Reed on the site goes back to 1820: Walter Quill, 2 generations back.')
        self.assertEqual(got['personIds'], ['ruth-reed', 'clara-quill', 'hester-quill', 'walter-quill'])

    def test_the_living_are_never_counted_dated_or_named(self):
        text = json.dumps(self.doc, ensure_ascii=False) + self.md
        self.assertNotIn(FX.SUMS_LIVING, text)
        self.assertNotIn('1874', text)                                                   # her year of birth
        named = [f for c in self.doc['candidates'] for f in c['family'] if f['name'] == 'Nora Reed']
        self.assertTrue(named)
        self.assertTrue(all(set(f) == {'name', 'relationship', 'living'} for f in named))
        said = [c['inBrief'] for c in self.doc['candidates']] + [x['text'] for x in self.doc['acrossTheFamily']] + \
               [i['text'] for c in self.doc['candidates'] for i in c['insights']] + \
               [t['text'] for c in self.doc['candidates'] for t in c['timeline'] + c['undated']] + \
               [i['text'] for p in self.S.by for i in SC.person_insights(self.S, p)]
        self.assertFalse([t for t in said if 'Nora' in t])
        self.assertEqual(SC.person_insights(self.S, FX.SUMS_LIVING), [])
        # her parents' children are counted without her, and the count says so; nothing is said about who came first or last
        self.assertEqual(self.sums('clara-quill', 'children'), ['Clara Quill had 2 children on record, not counting anyone living.'])
        self.assertEqual(self.sums('silas-reed', 'children'), ['Silas Reed had 2 children on record, not counting anyone living.'])
        for pid in ('ruth-reed', 'walter-reed'):
            self.assertEqual(self.sums(pid, 'eldest-or-youngest') + self.sums(pid, 'birth-order'), [])

    def test_every_sum_says_where_it_came_from(self):
        seen = set()
        for c in self.doc['candidates']:
            keys = {f['key'] for f in c['facts']}
            public = {p['id'] for p in c['people']} | {f['id'] for f in c['family'] if 'id' in f} | \
                     {q for f in c['facts'] for q in f['personIds']}
            self.assertLessEqual(len(c['insights']), SC.INSIGHTS_MAX)
            self.assertEqual([i['weight'] for i in c['insights']], sorted((i['weight'] for i in c['insights']), reverse=True))
            for i in c['insights']:
                seen.add(i['kind'])
                self.assertTrue(i['from'], i)
                self.assertTrue(set(i['from']) <= keys, i)                               # each claim it came from is in the pack
                self.assertTrue(set(i['personIds']) <= public, i)
                self.assertEqual(i['weight'], SC.INSIGHT_WEIGHT[i['kind']])
        self.assertGreaterEqual(len(seen), 12)
        for i in (x for p in self.S.by for x in SC.person_insights(self.S, p)):
            self.assertTrue(i['from'] and set(i['from']) <= set(self.S.fact), i)

    def test_interest_is_in_the_score(self):
        for c in self.doc['candidates']:
            weight = sum(i['weight'] for i in c['insights'])
            self.assertEqual(c['score']['interest'], {'count': len(c['insights']), 'weight': weight,
                                                      'points': min(SC.MAX_INTEREST_POINTS, SC.INTEREST_POINTS * weight)})
        self.assertEqual(self.by['life-clara-quill']['score']['interest']['points'], SC.MAX_INTEREST_POINTS)
        self.assertEqual(self.doc['scoring']['insightWeights'], SC.INSIGHT_WEIGHT)

    def test_across_the_family(self):
        self.assertEqual([x['text'] for x in self.doc['acrossTheFamily']], [
            'The longest line on record runs 3 generations, from Hester Quill (born 1822) to Ruth Reed (born 1870).',
            'The earliest birth on record is that of Enoch Reed, in 1800, in Oldtown, Northland.',
            'The longest life on record is that of Clara Quill, who lived to 89 (1851 to 1940).',
            'The longest marriage on record is that of Amos Quill (born 1845) and Dinah Reed: about 33 years, from the wedding in 1866 '
            'to the death of Dinah Reed in 1899.',
            'Nobody on record ended further from where they began than Clara Quill, who died about 560 km (350 miles) from her birthplace '
            '(Oldtown, Northland to Farport, Southland).',
            '7 of the 10 people with a birthplace on record were born in Oldtown, Northland, between 1800 and 1851.'])
        for x in self.doc['acrossTheFamily']:
            self.assertTrue(x['from'] and set(x['from']) <= set(self.S.fact), x)
            self.assertNotIn(FX.SUMS_LIVING, x['personIds'])
        self.assertIn('\n## Across the family\n', self.md)


class Telling(unittest.TestCase):
    """What a reader meets: the short list, the few sentences in brief, the life that joins a person's threads, and a
    timeline with ages, the family's events and the researcher's notes."""

    @classmethod
    def setUpClass(cls):
        cls.site = fixture('telling')
        cls.doc, cls.md, _ = candidates_of(cls.site)
        cls.by = {c['id']: c for c in cls.doc['candidates']}
        cls.sums, cls.sums_md, _ = candidates_of(FX.make_sums(os.path.join(TMP, 'telling-sums')))
        cls.sby = {c['id']: c for c in cls.sums['candidates']}

    def test_in_brief(self):
        for c in self.doc['candidates'] + self.sums['candidates']:
            self.assertTrue(c['inBrief'].strip() and c['inBrief'].rstrip()[-1] in '.!?', c['id'])
        brief = self.sby['life-clara-quill']['inBrief']
        self.assertTrue(brief.startswith('Clara Quill was born 5 June 1851 in Oldtown, Northland, and died 8 August 1940 in Farport, Southland. '
                                         'She left Northland for Southland between 1868 and 1870'), brief)
        self.assertIn('In the records Clara Quill is also "Clara Reed".', brief)
        self.assertIn('She was born about 5 months after her father, Walter Quill, died.', brief)
        george = self.by['war-service-george-turner']['inBrief']
        self.assertIn('He registered for the draft (1917); nothing cited yet says he served.', george)
        self.assertIn('In 1917, the year of the first dated military record, George Turner was about 67, married to Sarah Turner for about 43 years.', george)
        rich = self.by['rich-document-census-1881-leeds']['inBrief']
        self.assertTrue(rich.startswith('One record, "1881 census, Park Row, Leeds", is behind 11 facts about 7 people'), rich)

    def test_a_life_joins_the_threads_of_one_person(self):
        life = self.by['life-thomas-hartley']
        self.assertEqual(life['shape'], 'life')
        self.assertEqual(life['about'], ['thomas-hartley'])
        self.assertEqual(sorted(life['threads']), ['child-deaths-mary-ann-briggs-and-thomas-hartley', 'household-14-park-row-leeds',
                                                   'occupation-wool-merchant-thomas-hartley'])
        self.assertTrue(life['score']['strong']['yes'])                                  # three shapes
        self.assertIn('3 candidates of 3 shapes', life['reason'])
        ev = {f['key'] for f in life['facts'] if f['role'] == 'evidence'}
        for tid in life['threads']:
            t = self.by[tid]
            self.assertIn('life-thomas-hartley', t['partOf'])
            self.assertTrue({f['key'] for f in t['facts'] if f['role'] == 'evidence' and f['kind'] != 'name'} <= ev, tid)
        two = self.sby['life-clara-quill']
        self.assertEqual(two['threads'], ['crossing-clara-quill', 'names-clara-quill'])
        self.assertTrue(two['score']['strong']['yes'])                                   # two shapes, one of them strong (a name with a source)
        for doc in (self.doc, self.sums):                            # a life has all the evidence of its threads: it never ranks below one
            by = {c['id']: c for c in doc['candidates']}
            for life in (c for c in doc['candidates'] if c['shape'] == 'life'):
                threads = [by[t] for t in life['threads']]
                self.assertEqual(life['score']['strong']['yes'], len({t['shape'] for t in threads}) >= SC.LIFE_STRONG_THREADS or
                                 any(t['score']['strong']['yes'] for t in threads), life['id'])
                for t in threads:
                    self.assertGreaterEqual(life['score']['total'], t['score']['total'], (life['id'], t['id']))
                    self.assertLess(life['rank'], t['rank'])
        self.assertEqual(two['title'], 'Clara Quill (1851 to 1940): from Northland to Southland and more than one name')
        self.assertTrue(any(f['kind'] == 'name' for f in two['facts']))
        alone = [c for c in self.doc['candidates'] if c['shape'] != 'life' and not c['partOf']]
        self.assertTrue(alone)
        self.assertTrue(all(c['threads'] == [] for c in alone))
        self.assertNotIn('life-jean-baptiste-moreau', self.by)                           # one shape is not a life

    def test_a_thread_is_told_under_its_life_in_the_summary(self):
        summary, _, full = self.md.partition('\n## Full list\n')
        head = summary.split('\n## Summary\n')[1].split('\n## 1. ')[0]
        threads = [c for c in self.doc['candidates'] if c['partOf']]
        self.assertIn('%d candidates are part of a life' % len(threads), head)
        for c in threads:
            self.assertNotIn('| %d | %s |' % (c['rank'], SC.SHAPE_NAME[c['shape']]), head)
            self.assertNotIn('\n## %d. ' % c['rank'], summary)                           # no section of its own
            self.assertIn('| %d | %s |' % (c['rank'], SC.SHAPE_NAME[c['shape']]), full)   # still in the full list
        self.assertIn('\n### Threads\n', summary)
        self.assertIn('- Household over time, rank %d, score %d (`household-14-park-row-leeds`)' % (
            self.by['household-14-park-row-leeds']['rank'], self.by['household-14-park-row-leeds']['score']['total']), summary)

    def test_timeline_has_ages_and_the_family(self):
        t = {x['key']: x for x in self.sby['life-clara-quill']['timeline']}
        self.assertEqual([x['date'] for x in self.sby['life-clara-quill']['timeline']], sorted(x['date'] for x in t.values()))
        self.assertNotIn('age', t['birth:clara-quill'])
        self.assertEqual(t['spouse:clara-quill:silas-reed']['age'], {'personId': 'clara-quill', 'years': 17, 'exact': True})
        self.assertEqual(t['residence:clara-quill:farport:1935']['age'], {'personId': 'clara-quill', 'years': 84, 'exact': False})
        self.assertEqual(t['death:clara-quill']['age'], {'personId': 'clara-quill', 'years': 89, 'exact': True})
        for key, rel, age in (('death:hester-quill', 'mother', 0), ('birth:ruth-reed', 'daughter', 19), ('birth:walter-reed', 'son', 22),
                              ('death:silas-reed', 'husband', 23)):
            self.assertEqual((t[key]['role'], t[key]['relation'], t[key]['age']['years']), ('family', rel, age), key)
        self.assertEqual(t['death:walter-quill']['relation'], 'father')                  # five months before she was born:
        self.assertNotIn('age', t['death:walter-quill'])                                 # told, with no age
        self.assertNotIn('birth:silas-reed', t)                                          # the basis of a sum, not an event of her life
        self.assertIn('birth:silas-reed', {f['key'] for f in self.sby['life-clara-quill']['facts']})
        self.assertNotIn('death:amos-quill', t)
        md = self.sums_md.split('\n## %d. Clara Quill (1851 to 1940)' % self.sby['life-clara-quill']['rank'])[1].split('\n## ')[0]
        self.assertIn('Ages are those of Clara Quill.', md)
        self.assertIn('- 1868-07-07, aged 17: married Silas Reed, 7 July 1868, Oldtown, Northland; sources: `parish-book`; confirmed', md)
        self.assertIn('- 1875-02-02, aged 23: husband Silas Reed: died 2 February 1875, Farport, Southland', md)
        self.assertIn('- 1851-06-15, aged under 1: mother Hester Quill: died 15 June 1851', md)
        self.assertIn('- 1935, aged about 84: lived at 1 Quay Street, Farport, Southland (1935)', md)
        # a timeline of several people gives each one's own age
        rich = self.sums_md.split('\n## %d. What one record shows' % self.sby['rich-document-parish-book']['rank'])[1].split('\n## ')[0]
        self.assertIn('- 1843-03-03: Amos Quill: died 3 March 1843, Oldtown, Northland (aged 2)', rich)
        self.assertIn('- 1960: Walter Reed: died before 1960;', rich)                    # no one date, no age

    def test_a_finding_sits_under_the_claim_it_is_about(self):
        life = self.by['life-thomas-hartley']
        died = [x for x in life['timeline'] if x['key'] == 'death:thomas-hartley'][0]
        self.assertEqual(died['notes'], [{'key': 'note:found-thomas-death', 'discoveryId': 'found-thomas-death',
                                          'text': 'A made-up death index gives 2 March 1912 for the death of Thomas Hartley'}])
        self.assertNotIn('note:found-thomas-death', [x['key'] for x in life['timeline'] + life['undated']])
        self.assertIn('note:found-thomas-death', [f['key'] for f in life['facts']])
        self.assertIn('  - The researcher (`found-thomas-death`): A made-up death index gives 2 March 1912', self.md)
        # a finding about a link between people has no date of its own: it is listed, not dated
        wall = self.by['brick-wall-edith-clarke']
        self.assertIn('note:found-edith-father', [x['key'] for x in wall['undated']])
        self.assertNotIn('note:found-edith-father', [x['key'] for x in wall['timeline']])
        self.assertIn('\n### What the researcher found\n', self.md)

    def test_pictures_are_listed_with_what_they_show(self):
        files = {i['file']: i for c in self.doc['candidates'] for i in c['recordImages']}
        self.assertTrue(any(i.get('caption') for i in files.values()))
        for c in self.doc['candidates']:
            self.assertFalse([x for x in c['timeline'] + c['undated'] if x['key'].startswith('document:')], c['id'])

    def test_markdown_is_laid_out_for_reading(self):
        order = ['## The short list', '## Across the family', '## Detectors', '## Summary', '## 1. ', '## Full list']
        at = [self.md.index('\n' + h) for h in order]
        self.assertEqual(at, sorted(at))
        short = self.md.split('\n## The short list\n')[1].split('\n## Across the family\n')[0]
        told = [l for l in short.splitlines() if l.startswith('- **')]
        self.assertEqual(len(told), SC.SHORT_LIST)
        top = [c for c in self.doc['candidates'] if not c['partOf']][0]
        self.assertTrue(told[0].startswith('- **%s** (rank %d, ' % (top['title'], top['rank'])), told[0])
        self.assertIn(top['inBrief'], told[0])
        first = self.md.split('\n## 1. ')[1].split('\n## ')[0]
        for h in ('- Why it was picked: ', '\n### What the dates add up to\n', 'Worked out from the dated claims in this pack, not stated by any record.',
                  '\n### Timeline\n', '\n### Sources\n', '\n### Already covered\n'):
            self.assertIn(h, first)
        self.assertIn(' for story interest; already covered: ', first)

    def test_no_sum_counts_or_names_anyone_withheld(self):
        S = SC.Site(self.site)
        people = {p['id']: p for p in json.loads(read(os.path.join(self.site, 'data', 'people.json')))['people']}
        withheld = [p for p in people.values() if p.get('isLiving') or p['id'] in FX.HIDDEN]
        self.assertGreaterEqual(len(withheld), 6)
        said = [x for x in self.doc['acrossTheFamily']] + [i for c in self.doc['candidates'] for i in c['insights']] + \
               [i for p in S.by for i in SC.person_insights(S, p)]
        self.assertTrue(said)
        for p in withheld:
            self.assertEqual(SC.person_insights(S, p['id']), [], p['id'])
            for i in said:
                self.assertNotIn(p['id'], i['personIds'])
                self.assertNotIn(p['displayName'], i['text'])
                self.assertFalse([k for k in i['from'] if p['id'] in k.split(':')], i)
            for c in self.doc['candidates']:
                self.assertNotIn(p['displayName'], c['inBrief'])
                self.assertNotIn(p['id'], c['about'])
                self.assertFalse([t for t in c['timeline'] + c['undated'] if p['displayName'] in t['text']])
            self.assertNotIn('life-' + p['id'], [c['id'] for c in self.doc['candidates']])
        # a parent of someone living: the count leaves them out and says so
        for p in (q for q in people.values() if q.get('isLiving') and q['id'] != FX.HIDDEN_LIVING):
            for par in p.get('parents') or []:
                for i in SC.person_insights(S, par):
                    if i['kind'] in ('children', 'many-children', 'children-lost'): self.assertIn('not counting anyone living', i['text'], i)
                    self.assertNotIn(i['kind'], ('eldest-or-youngest', 'birth-order'))
                for sib in (people[par].get('children') or []):
                    self.assertFalse([i for i in SC.person_insights(S, sib) if i['kind'] in ('eldest-or-youngest', 'birth-order')], sib)

    def test_a_date_with_no_words_is_put_in_words(self):
        self.assertEqual(SC.date_words({'date': '1851-06-05'}), '5 June 1851')
        self.assertEqual(SC.date_words({'date': '1851-06'}), 'June 1851')
        self.assertEqual(SC.date_words({'date': '1851'}), '1851')
        self.assertEqual(SC.date_words({'date': '1851-06-05', 'display': 'about June 1851'}), 'about June 1851')
        self.assertEqual(SC.date_words({}), '')


class Privacy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = fixture('privacy')
        cls.doc, cls.md, _ = candidates_of(cls.site)
        cls.text = json.dumps(cls.doc, ensure_ascii=False) + cls.md
        cls.people = {p['id']: p for p in json.loads(read(os.path.join(cls.site, 'data', 'people.json')))['people']}

    def test_living_person_is_a_name_and_a_relationship(self):
        living = [p for p in self.people.values() if p.get('isLiving') and p['id'] != FX.HIDDEN_LIVING]
        for p in living:
            self.assertNotIn(p['id'], self.text)            # an id can carry a year
        seen = False
        for c in self.doc['candidates']:
            self.assertFalse(any(p['id'] in [q['id'] for q in c['people']] for p in living))
            for f in c['family']:
                if f.get('living'):
                    seen = True
                    self.assertEqual(set(f), {'name', 'relationship', 'living'})
            for f in c['facts']:
                self.assertFalse(set(f['personIds']) & {p['id'] for p in living})
        self.assertTrue(seen)
        self.assertIn({'name': 'Janet Hartley', 'relationship': 'wife of Peter Hartley', 'living': True},
                      [f for c in self.doc['candidates'] for f in c['family']])

    def test_living_records_never_appear(self):
        for words in ('Suzanne', 'Made-up ferry', 'Army nurse', 'pension-susan', 'crossed to France', 'passport', '1938', FX.NAMES_LIVING_TEXT):
            self.assertNotIn(words, self.text)
        self.assertNotIn('crossing-' + FX.LIVING, [c['id'] for c in self.doc['candidates']])
        self.assertGreaterEqual(self.doc['leftOut']['facts naming a withheld person'], 1)

    def test_short_forms_of_a_withheld_name_are_left_out(self):
        """The research writes a withheld name in shorter forms than the display name. Those are left out. A first name
        that a deceased person also uses, and a month, are not matched on their own."""
        for words in ('Clara Young', 'Clara Jo Young', 'Clara B.', 'Nell came', 'Helen Porter', 'Helena Porter',
                      'Ruthie', 'Ruth Keene', 'William Keene', 'May Keene', 'Susan wrote', 'Janet wrote', 'Pierre wrote',
                      'William (Porter) Keene'):
            self.assertNotIn(words, self.text, words)
        # the family line keeps the display name, brackets and all
        self.assertIn({'name': 'Clara Jo (Shaw) Young', 'relationship': 'wife of Peter Hartley', 'living': True},
                      [f for c in self.doc['candidates'] for f in c['family']])
        self.assertIn('(living: name and relationship only)', self.md)
        # William Hartley is deceased. "William" alone is his name too, so it stays, and so does his service.
        self.assertIn('William wrote from Leeds in 1962', self.text)
        self.assertIn('war-service-william-hartley', [c['id'] for c in self.doc['candidates']])
        self.assertIn('Served 1916', self.text)
        self.assertIn('Peter Hartley', self.text)
        self.assertIn('Jean-Baptiste Moreau', self.text)
        # "May" is a month. The date stays; the person "May Keene" does not.
        self.assertIn('Recorded in May 1891 at Leeds', self.text)

    def test_hidden_regions_are_left_out_entirely(self):
        for pid in FX.HIDDEN + [FX.HIDDEN_LIVING]:
            self.assertNotIn(pid, self.text)
            self.assertNotIn(self.people[pid]['displayName'], self.text)
        for words in ('legend', 'Legend', 'Pierre de Moreau', 'legend-roll'):
            self.assertNotIn(words, self.text)
        self.assertEqual(self.doc['leftOut']['people in hidden regions'], 4)

    def test_show_regions_does_not_release_anyone_here(self):
        site = fixture('show-regions')
        cp = os.path.join(site, 'site.config.json')
        cfg = json.loads(read(cp))
        cfg['timeline'] = {'showRegions': ['legend', 'associates']}
        with open(cp, 'w', encoding='utf-8') as f: json.dump(cfg, f)
        doc, md, _ = candidates_of(site)
        text = json.dumps(doc, ensure_ascii=False) + md
        for pid in FX.HIDDEN: self.assertNotIn(pid, text)


class NameForms(unittest.TestCase):
    """The phrases themselves, without building a site. Made-up names only."""

    def phrases(self, people, withheld):
        return set(SC.private_name_phrases(people, withheld))

    def test_shared_first_name_month_and_surname(self):
        people = [
            {'id': 'william-hartley', 'displayName': 'William Hartley', 'givenNames': 'William', 'surname': 'Hartley'},
            {'id': 'william-keene', 'displayName': 'William (Porter) Keene', 'givenNames': 'William', 'surname': 'Keene'},
            {'id': 'may-keene', 'displayName': 'May Keene', 'givenNames': 'May', 'surname': 'Keene'},
            {'id': 'clara', 'displayName': 'Clara Jo (Shaw) Young', 'givenNames': 'Clara Jo', 'surname': 'Young'},
            {'id': 'helen', 'displayName': 'Helen "Nell" Porter', 'givenNames': 'Helen', 'surname': 'Porter',
             'nameVariants': [{'name': 'Helena Porter'}]},
            {'id': 'ruth', 'displayName': 'Ruth Keene', 'givenNames': 'Ruth', 'surname': 'Keene', 'knownAs': 'Ruthie'},
            {'id': 'bob', 'displayName': 'Robert “Bob” Keene', 'givenNames': 'Robert', 'surname': 'Keene'},
            {'id': 'mary', 'displayName': 'Mary (born Briggs) Young', 'givenNames': 'Mary', 'surname': 'Young'},
            {'id': 'mary-ann', 'displayName': 'Mary Ann Hartley', 'givenNames': 'Mary Ann', 'surname': 'Briggs'},
        ]
        got = self.phrases(people, {'william-keene', 'may-keene', 'clara', 'helen', 'ruth', 'bob', 'mary'})
        self.assertIn('william keene', got)
        self.assertIn('william porter', got)
        self.assertNotIn('william', got)                 # William Hartley is not withheld
        self.assertNotIn('william hartley', got)
        self.assertIn('may keene', got)
        self.assertNotIn('may', got)                     # a month
        self.assertIn('clara young', got)                # middle name and the bracketed maiden name left out
        self.assertIn('clara jo young', got)
        self.assertIn('clara shaw', got)
        self.assertIn('clara', got)
        self.assertNotIn('jo', got)                      # two letters
        self.assertNotIn('young', got)                  # a surname on its own
        self.assertNotIn('shaw', got)
        self.assertNotIn('keene', got)
        self.assertNotIn('porter', got)
        self.assertIn('nell', got)                       # quoted, and there is no knownAs
        self.assertIn('nell porter', got)
        self.assertIn('helen porter', got)
        self.assertIn('helena porter', got)              # a nameVariant
        self.assertIn('ruthie', got)                     # knownAs
        self.assertIn('ruthie keene', got)
        self.assertIn('bob', got)                        # curly quotes
        self.assertIn('mary young', got)
        self.assertNotIn('mary briggs', got)             # Mary Ann Hartley's surname is Briggs, so "Mary Briggs" is hers too
        self.assertNotIn('mary', got)                    # and so is the bare first name
        self.assertNotIn('born', got)

    def test_order_is_fixed(self):
        people = [
            {'id': 'a', 'displayName': 'Ada Lowe', 'givenNames': 'Ada', 'surname': 'Lowe'},
            {'id': 'b', 'displayName': 'Bea Lowe', 'givenNames': 'Bea', 'surname': 'Lowe'},
        ]
        one = SC.private_name_phrases(people, {'a', 'b'})
        two = SC.private_name_phrases(list(reversed(people)), {'b', 'a'})
        self.assertEqual(one, two)
        self.assertEqual(one, tuple(sorted(one, key=lambda s: (-len(s), s))))


class Covered(unittest.TestCase):
    def test_already_covered_lowers_the_score_and_says_so(self):
        plain, _, _ = candidates_of(fixture('not-covered'))
        doc, md, _ = candidates_of(fixture('covered', covered=True))
        a = {c['id']: c for c in plain['candidates']}['crossing-jean-baptiste-moreau']
        b = {c['id']: c for c in doc['candidates']}['crossing-jean-baptiste-moreau']
        self.assertEqual(b['score']['alreadyCovered']['level'], 'all')
        self.assertEqual(b['score']['total'], a['score']['total'] // 2)
        stories = sorted(s['story'] for s in b['storyCoverage'])
        self.assertEqual(stories, ['content/stories/the-crossing.md', 'moreau.html'])
        self.assertGreater(b['rank'], a['rank'])
        self.assertIn('| yes |', md)

    def test_partly_covered(self):
        doc, _, _ = candidates_of(fixture('covered-partly', covered=True))
        c = {c['id']: c for c in doc['candidates']}['rich-document-census-1881-soho']
        self.assertEqual(c['score']['alreadyCovered']['level'], 'some')
        self.assertEqual(c['score']['alreadyCovered']['factor'], '3/4')


class Files(unittest.TestCase):
    def test_missing_files(self):
        site = fixture('missing')
        for name in ('places.json', 'assets.json', 'discoveries.json', 'sources.json'):
            os.remove(os.path.join(site, 'data', name))
        doc, md, _ = candidates_of(site)
        for name in ('places.json', 'assets.json', 'discoveries.json', 'sources.json'):
            self.assertEqual(doc['inputs']['data/' + name], 'missing')
        self.assertEqual(doc['inputs']['content/stories/'], 'missing')
        self.assertTrue(doc['candidates'])

    def test_no_data_at_all(self):
        site = os.path.join(TMP, 'bare')
        os.makedirs(site)
        shutil.copy(os.path.join(ROOT, 'sample', 'site.config.json'), site)
        doc, md, _ = candidates_of(site)
        self.assertEqual(doc['candidates'], [])
        self.assertEqual(doc['inputs']['data/people.json'], 'missing')
        self.assertIn('Story candidates', md)

    def test_broken_file_and_odd_fields(self):
        site = fixture('broken')
        with open(os.path.join(site, 'data', 'assets.json'), 'w', encoding='utf-8') as f: f.write('{not json')
        pp = os.path.join(site, 'data', 'people.json')
        doc = json.loads(read(pp))
        doc['people'][0]['residences'] = 'not a list'
        doc['people'][1]['nameVariants'] = [None, 'x', {'note': 'no name'}]
        doc['people'].append({'displayName': 'No id'})
        doc['people'][2]['parents'] = 'not a list'
        doc['people'][3]['children'] = {'odd': True}
        for i, p in enumerate(doc['people'][:12]):                   # fields the sums read (a date is always words: the engine's own reader needs that)
            p['sex'] = [['M'], {'x': 1}, 7, None][i % 4]
            p['givenNames'] = [['Thomas'], {'x': 1}, 7, ''][i % 4]
            if isinstance(p.get('birth'), dict): p['birth']['dateQualifier'] = [3, ['about'], {'x': 1}, 'ABOUT'][i % 4]
            if isinstance(p.get('death'), dict): p['death'].update(date=['1912-13-45', '1912-00', '19xx', '1912-02-30'][i % 4], display=[None, 'about', '?', ''][i % 4])
            for sp in p.get('spouses') if isinstance(p.get('spouses'), list) else []:
                if isinstance(sp, dict): sp.update(note=[5, None, ['divorce'], 'x'][i % 4], marriageDate=['1874-99-99', '1874-00-00', None, '1874'][i % 4])
        with open(pp, 'w', encoding='utf-8') as f: json.dump(doc, f)
        plp = os.path.join(site, 'data', 'places.json')
        places = json.loads(read(plp))
        for i, pl in enumerate(places['places']):
            pl.update(lat=['53.8', None, True, 'x'][i % 4], lng=[[1], {}, 0, None][i % 4], precision=[5, None, ['town'], 'Town'][i % 4], country=[None, 'England', 5, ''][i % 4])
        with open(plp, 'w', encoding='utf-8') as f: json.dump(places, f)
        out, _, _ = candidates_of(site)
        self.assertTrue(out['inputs']['data/assets.json'].startswith('unreadable'))
        self.assertTrue(out['candidates'])

    def test_no_site_config(self):
        rc, _, err = run('--site', TMP)
        self.assertEqual(rc, 2)
        self.assertIn('No site.config.json', err)
        bad = os.path.join(TMP, 'bad-config')
        os.makedirs(bad)
        with open(os.path.join(bad, 'site.config.json'), 'w') as f: f.write('{nope')
        rc, _, err = run('--site', bad)
        self.assertEqual(rc, 2)
        self.assertIn('could not be read', err)

    def test_two_runs_give_the_same_bytes(self):
        site = fixture('twice', covered=True)
        a = os.path.join(TMP, 'twice-a')
        b = os.path.join(TMP, 'twice-b')
        self.assertEqual(run('--site', site, '--out', a)[0], 0)
        self.assertEqual(run('--site', site, '--out', b)[0], 0)
        for name in ('story-candidates.json', 'story-candidates.md'):
            self.assertEqual(read(os.path.join(a, name), 'rb'), read(os.path.join(b, name), 'rb'), name)

    def test_two_processes_give_the_same_bytes(self):
        """Python orders a set of words differently in each process, so the same run in one process proves little."""
        tool = os.path.join(ROOT, 'tools', 'story-candidates.py')
        for name, site in (('seeds', fixture('seeds', covered=True)), ('seeds-sums', FX.make_sums(os.path.join(TMP, 'seeds-sums')))):
            got = []
            for seed in ('1', '2', '3'):
                out = os.path.join(TMP, '%s-out-%s' % (name, seed))
                r = subprocess.run([sys.executable, tool, '--site', site, '--out', out], env=dict(os.environ, PYTHONHASHSEED=seed),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(r.returncode, 0, r.stderr)
                got.append([read(os.path.join(out, f), 'rb') for f in ('story-candidates.json', 'story-candidates.md')])
            self.assertEqual(got[0], got[1], name)
            self.assertEqual(got[0], got[2], name)

    def test_site_files_unchanged_and_only_the_folder_added(self):
        site = fixture('untouched', covered=True)
        before = tree_hashes(site)
        rc, text, err = run('--site', site)
        self.assertEqual(rc, 0, err)
        self.assertEqual(tree_hashes(site, skip=('story-candidates',)), before)
        self.assertEqual(sorted(os.listdir(os.path.join(site, 'story-candidates'))), ['.gitignore', 'story-candidates.json', 'story-candidates.md'])
        self.assertIn('*', read(os.path.join(site, 'story-candidates', '.gitignore')).splitlines())

    def test_refusals_and_force(self):
        site = fixture('refuse')
        rc, _, err = run('--site', site, '--out', os.path.join(site, 'data', 'ideas'))
        self.assertEqual(rc, 2)
        self.assertIn('the build would publish it', err)
        self.assertFalse(os.path.exists(os.path.join(site, 'data', 'ideas')))
        out = os.path.join(TMP, 'refuse-out')
        os.makedirs(out)
        with open(os.path.join(out, 'mine.txt'), 'w') as f: f.write('keep')
        rc, _, err = run('--site', site, '--out', out)
        self.assertEqual(rc, 2)
        self.assertIn('--force', err)
        self.assertEqual(os.listdir(out), ['mine.txt'])
        rc, _, _ = run('--site', site, '--out', out, '--force')
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(os.listdir(out)), ['mine.txt', 'story-candidates.json', 'story-candidates.md'])      # no .gitignore outside the site
        self.assertEqual(run('--site', site, '--top', '-1')[0], 2)

    def test_summary_caps_rich_documents(self):
        self.assertEqual(SC.SUMMARY_MAX_PER_SHAPE, {'rich-document': 3})
        site = fixture('cap')
        saved = SC.SUMMARY_MAX_PER_SHAPE
        SC.SUMMARY_MAX_PER_SHAPE = {'rich-document': 1}             # the fixture has 3 rich documents: hold back 2
        try:
            doc, md, _ = candidates_of(site)
        finally:
            SC.SUMMARY_MAX_PER_SHAPE = saved
        rich = [c for c in doc['candidates'] if c['shape'] == 'rich-document']
        self.assertEqual(len(rich), 3)                               # the JSON keeps every one, ranks unchanged
        self.assertEqual(len(rich), {d['id']: d['candidates'] for d in doc['detectors']}['rich-document'])
        self.assertTrue(all(c['facts'] and c['recordImages'] is not None for c in rich))
        self.assertEqual([c['rank'] for c in doc['candidates']], list(range(1, len(doc['candidates']) + 1)))
        summary, _, full = md.partition('\n## Full list\n')
        head = summary.split('\n## Summary\n')[1].split('\n## %d. ' % doc['candidates'][0]['rank'])[0]
        self.assertIn('Only the first 1 "One rich document" candidates are in the summary', head)
        self.assertEqual(head.count('| One rich document |'), 1)    # the summary table
        self.assertEqual(summary.count('- Shape: One rich document'), 1)    # and its evidence packs
        self.assertIn('| %d | One rich document |' % rich[0]['rank'], head)
        for c in rich[1:]:
            self.assertNotIn('`%s`)' % c['id'], summary)
        self.assertEqual(full.count('| One rich document |'), 3)    # the full list has them all
        for c in doc['candidates']:
            self.assertIn('\n| %d | %s |' % (c['rank'], SC.SHAPE_NAME[c['shape']]), full)
        for c in doc['candidates']:                                  # every other candidate is in the summary, or under the life it is part of
            if c['shape'] == 'rich-document': continue
            row = '| %d | %s |' % (c['rank'], SC.SHAPE_NAME[c['shape']])
            if c['partOf']:
                self.assertNotIn(row, head)
                self.assertIn('(`%s`)' % c['id'], summary.split('\n### Threads\n', 1)[1])
            else:
                self.assertIn(row, head)
        self.assertIn('| A life in several threads |', head)

    def test_top_limits_the_packs_in_the_summary(self):
        doc, md, _ = candidates_of(fixture('top'), '--top', '3')
        self.assertEqual(md.count('\n### Timeline'), 3)
        self.assertGreater(len(doc['candidates']), 3)
        self.assertTrue(all(c['facts'] for c in doc['candidates']))      # the JSON keeps every pack
        self.assertIn('\n| %d | ' % len(doc['candidates']), md)          # the ranked table still lists them all


class Build(unittest.TestCase):
    def test_the_build_never_publishes_the_folder(self):
        site = fixture('built')
        plain = os.path.join(TMP, 'built-plain')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_site.main(['--site', site, '--out', plain, '--now', '2026-11-26T10:00:00Z']), 0)
        self.assertEqual(run('--site', site)[0], 0)
        withf = os.path.join(TMP, 'built-with')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_site.main(['--site', site, '--out', withf, '--now', '2026-11-26T10:00:00Z']), 0)
        self.assertFalse(os.path.exists(os.path.join(withf, 'story-candidates')))
        a, b = tree_hashes(plain), tree_hashes(withf)
        a.pop('engine-build.json'), b.pop('engine-build.json')      # holds the time of the build
        self.assertEqual(a, b)


if __name__ == '__main__':
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
