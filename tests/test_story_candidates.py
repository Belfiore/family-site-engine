#!/usr/bin/env python3
"""Checks for tools/story-candidates.py: one case for each story shape, living people (a name and a relationship only),
hidden regions (left out entirely), stories that already cover a candidate, missing and broken files, two runs giving the
same bytes, the site's own files left as they were, the output folder's refusals, no long dashes, and a build that never
publishes the output folder.

    python3 tests/test_story_candidates.py

All data is made up (tests/story_fixtures.py, built from sample/).
"""
import contextlib, hashlib, importlib.util, io, json, os, shutil, sys, tempfile, unittest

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
            raw = s['sources']['points'] + s['years']['points'] + s['images']['points'] + s['confidence']['points'] + s['strong']['points']
            num, den = (int(x) for x in s['alreadyCovered']['factor'].split('/'))
            self.assertEqual(s['total'], raw * num // den, c['id'])
        keys = [(-c['score']['total'], c['id']) for c in self.doc['candidates']]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual([c['rank'] for c in self.doc['candidates']], list(range(1, len(keys) + 1)))

    def test_facts_are_the_data(self):
        """Every fact's sources exist, and every fact the data does not date sits undated at the end of the timeline."""
        sources = {s['id'] for s in json.loads(read(os.path.join(self.site, 'data', 'sources.json')))['sources']}
        for c in self.doc['candidates']:
            for f in c['facts']:
                self.assertTrue(set(f['sourceIds']) <= sources, f)
            dated = [t['date'] is not None for t in c['timeline']]
            self.assertEqual(dated, sorted(dated, reverse=True))

    def test_output_files_and_note(self):
        self.assertEqual(self.doc['schemaVersion'], 1)
        self.assertEqual(self.doc['note'], SC.NOTE)
        self.assertTrue(self.md.splitlines()[2].startswith('> Suggestions only'))
        self.assertEqual(self.doc['site']['name'], 'Hartley & Moreau')
        self.assertEqual(self.doc['engine'], read(os.path.join(ROOT, 'VERSION')).strip())

    def test_no_long_dashes(self):
        out = json.dumps(self.doc, ensure_ascii=False) + self.md
        self.assertIn('Service record - made-up regiment', out)         # an em dash in the data becomes a plain hyphen
        for d in DASHES:
            self.assertNotIn(d, out)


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
        with open(pp, 'w', encoding='utf-8') as f: json.dump(doc, f)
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
        others = {c['shape'] for c in doc['candidates']} - {'rich-document'}
        for shape in others:                                         # every other shape is in the summary
            self.assertIn('| %s |' % SC.SHAPE_NAME[shape], head)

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
