#!/usr/bin/env python3
"""Checks for occupations: the rules in build/occupations.py, the settings and data checks, that the browser script
(engine/occupations.js) gives the same answers as the build, that a site with no occupations (or with them switched
off) builds without any of it, the Ask Stuart index, the Discovery Timeline, and the backfill tool.

    python3 tests/test_occupations.py       (needs Python 3.9 or later; the parity test also needs Node, and is skipped without it)

The browser side (the field, the evidence panel, the map pin, German) is in check-occupations.js.
All data is made up (tests/occupation_fixtures.py, built from sample/).
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import build_site, discoveries as D, occupations as O, sitecfg, validate  # noqa: E402
import occupation_fixtures as FX  # noqa: E402

EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)
TMP = tempfile.mkdtemp(prefix='occ-tests-')


def read(path, mode='r'):
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as f:
        return f.read()


def jload(path):
    return json.loads(read(path))


def files(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = read(p, 'rb')
    return out


def build(site, out, *extra):
    """Run a build in this process. Returns (exit code, what it printed)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = build_site.main(['--site', site, '--out', out, '--now', '2026-11-26T10:00:00Z'] + list(extra))
    return rc, buf.getvalue()


def site(name, **kw):
    dest = os.path.join(TMP, name)
    FX.make(dest, **kw)
    return dest


def people(dest):
    return {p['id']: p for p in jload(os.path.join(dest, 'data', 'people.json'))['people']}


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


# ------------------------------------------------------------------ the rules
class TestRules(unittest.TestCase):
    def test_a_confirmed_occupation_with_a_source_is_documented(self):
        self.assertEqual(O.state({'title': 'Tailor', 'confidence': 'confirmed', 'sourceIds': ['a']}), 'documented')
        self.assertEqual(O.state({'title': 'Tailor', 'confidence': 'probable', 'sourceIds': ['a']}), 'documented')

    def test_family_tradition_and_unverified_are_uncertain_even_with_a_source(self):
        self.assertEqual(O.state({'title': 'Tailor', 'confidence': 'family tradition', 'sourceIds': ['a']}), 'uncertain')
        self.assertEqual(O.state({'title': 'Tailor', 'confidence': 'unverified', 'sourceIds': ['a']}), 'uncertain')

    def test_no_source_is_uncertain_whatever_the_confidence_says(self):
        self.assertEqual(O.state({'title': 'Tailor', 'confidence': 'confirmed'}), 'uncertain')
        self.assertEqual(O.state({'title': 'Tailor'}), 'uncertain')

    def test_a_record_that_disagrees_makes_it_conflicting(self):
        o = {'title': 'Tailor', 'confidence': 'confirmed', 'sourceIds': ['a'], 'evidence': [{'sourceId': 'b', 'stance': 'conflicts'}]}
        self.assertEqual(O.state(o), 'conflicting')
        self.assertEqual(O.state({'title': 'Tailor', 'verification': 'disputed', 'sourceIds': ['a']}), 'conflicting')

    def test_only_a_conflicting_record_is_not_support(self):
        o = {'title': 'Tailor', 'evidence': [{'sourceId': 'b', 'stance': 'conflicts'}]}
        self.assertEqual(O.state(o), 'conflicting')

    def test_evidence_includes_sources_without_their_own_entry_once(self):
        o = {'sourceIds': ['a', 'b'], 'evidence': [{'sourceId': 'b', 'transcription': 'x'}, {'sourceId': 'c'}]}
        ev = O.evidence_of(o)
        self.assertEqual([e['sourceId'] for e in ev], ['b', 'c', 'a'])
        self.assertEqual([e['implicit'] for e in ev], [False, False, True])
        self.assertEqual(O.source_ids(o), ['b', 'c', 'a'])

    def test_order_is_by_date_then_years_then_the_records_and_undated_last_in_written_order(self):
        srcs = {'s1': {'date': '1920'}}
        person = {'occupations': [
            {'title': 'undated one'},
            {'title': 'by years', 'years': 'about 1890 to 1895'},
            {'title': 'by date', 'date': '1880-05'},
            {'title': 'by record', 'sourceIds': ['s1']},
            {'title': 'undated two'},
            {'title': ''},
        ]}
        self.assertEqual([o['title'] for o in O.ordered(person, srcs)], ['by date', 'by years', 'by record', 'undated one', 'undated two'])

    def test_a_person_with_none_has_none(self):
        self.assertEqual(O.ordered({}), [])
        self.assertEqual(O.ordered({'occupations': []}), [])
        self.assertEqual(O.ordered({'occupations': [{'title': '  '}]}), [])


# ------------------------------------------------------------------ the data checks
class TestChecks(unittest.TestCase):
    def run_check(self, occ, person=None):
        p = dict(person or {}, occupations=occ)
        return O.check('p1', p, {}, None, TMP)

    def test_a_clean_record_says_nothing(self):
        errors, warnings = self.run_check([{'title': 'Tailor', 'recorded': 'Tlr', 'confidence': 'confirmed', 'sourceIds': ['a'], 'date': '1881'}])
        self.assertEqual((errors, warnings), ([], []))

    def test_end_before_start_is_an_error(self):
        errors, _ = self.run_check([{'title': 'Tailor', 'date': '1905', 'dateEnd': '1901'}])
        self.assertTrue(any('dateEnd' in e for e in errors))

    def test_a_highlight_needs_a_picture_and_must_stay_on_it(self):
        errors, _ = self.run_check([{'title': 'T', 'sourceIds': ['a'], 'evidence': [{'sourceId': 'a', 'image': {'highlight': {'x': .1, 'y': .1, 'w': .1, 'h': .1}}}]}])
        self.assertTrue(any('needs the picture' in e for e in errors))
        errors, _ = self.run_check([{'title': 'T', 'sourceIds': ['a'], 'evidence': [{'sourceId': 'a', 'image': {'file': 'x.png', 'highlight': {'x': .8, 'y': .1, 'w': .5, 'h': .1}}}]}])
        self.assertTrue(any('runs off' in e for e in errors))

    def test_warnings(self):
        _, w = self.run_check([{'title': 'T', 'confidence': 'confirmed'}])
        self.assertTrue(any('cites no source' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'verification': 'verified'}])
        self.assertTrue(any('verified but cites no source' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'verification': 'disputed', 'sourceIds': ['a']}])
        self.assertTrue(any('disputed' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'sourceIds': ['a'], 'evidence': [{'sourceId': 'b', 'stance': 'conflicts'}]}])
        self.assertTrue(any('no `uncertainty`' in x for x in w))
        _, w = self.run_check([{'title': 'Tailor', 'recorded': 'tailor'}])
        self.assertTrue(any('same as `title`' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'years': '1900'}, {'title': 't', 'years': '1900'}])
        self.assertTrue(any('the same occupation' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'date': '1950'}], {'death': {'date': '1920'}})
        self.assertTrue(any('after the death' in x for x in w))
        _, w = self.run_check([{'title': 'T', 'sourceIds': ['a'], 'evidence': [{'sourceId': 'a', 'image': {'file': 'images/missing.png'}}]}])
        self.assertTrue(any('is not in the site' in x for x in w))

    def test_the_sample_and_the_fixtures_validate_with_no_errors_and_no_occupation_warnings(self):
        for name, kw in (('sample', None), ('fx', {})):
            dest = os.path.join(ROOT, 'sample') if kw is None else site(name, **kw)
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'validate.py'), '--site', dest], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn('occupations[', r.stdout + r.stderr, name)

    def validate_with(self, name, occ):
        dest = site(name)
        pp = os.path.join(dest, 'data', 'people.json')
        doc = jload(pp)
        doc['people'][0]['occupations'] = occ
        json.dump(doc, open(pp, 'w', encoding='utf-8'))
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'validate.py'), '--site', dest], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_the_schema_refuses_bad_dates_and_bad_verification_and_warns_of_unknown_fields(self):
        rc, text = self.validate_with('bad1', [{'title': 'T', 'date': '19th century'}])
        self.assertNotEqual(rc, 0)
        self.assertIn('not in the expected form', text)
        rc, text = self.validate_with('bad2', [{'title': 'T', 'verification': 'maybe'}])
        self.assertNotEqual(rc, 0)
        rc, text = self.validate_with('bad3', [{'title': 'T', 'evidence': [{'sourceId': 'x', 'stance': 'perhaps'}]}])
        self.assertNotEqual(rc, 0)
        rc, text = self.validate_with('bad4', [{'title': 'T', 'colour': 'red'}])
        self.assertIn('unknown field "colour"', text)

    def test_a_record_that_conflicts_and_a_highlight_off_the_picture_stop_the_build(self):
        rc, text = self.validate_with('bad5', [{'title': 'T', 'sourceIds': ['census-1881-leeds'], 'evidence': [
            {'sourceId': 'census-1881-leeds', 'image': {'file': 'images/records/census-1881-leeds.png', 'highlight': {'x': .9, 'y': .1, 'w': .5, 'h': .1}}}]}])
        self.assertNotEqual(rc, 0)
        self.assertIn('runs off the picture', text)


# ------------------------------------------------------------------ the browser script gives the same answers
JS_PARITY = r"""
const vm = require('vm'), fs = require('fs');
const [,, scriptPath, dataPath] = process.argv;
const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
const byId = {}; data.people.forEach(p => byId[p.id] = p);
const srcs = {}; data.sources.forEach(s => srcs[s.id] = s);
const win = { matchMedia: () => ({ matches: false }) };
win.FamilyI18n = { t: k => k, n: k => k, lang: 'en' };
const doc = { addEventListener() {}, removeEventListener() {}, getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], createElement: () => ({ style: {}, setAttribute() {}, addEventListener() {}, classList: { add() {}, remove() {} } }), body: { appendChild() {} }, documentElement: {} };
win.addEventListener = () => {}; win.document = doc; win.innerWidth = 1200; win.innerHeight = 800;
const ctx = vm.createContext({ window: win, document: doc, navigator: {}, setTimeout, clearTimeout, requestAnimationFrame: f => f() });
vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx);
const OC = win.FamilyOccupations;
OC.configure({ person: id => byId[id], source: id => srcs[id] });
const out = {};
data.people.forEach(p => { out[p.id] = OC.items(p).map(it => ({ title: it.title, state: it.state })); });
process.stdout.write(JSON.stringify(out));
"""


class TestBrowserScriptAgreesWithTheBuild(unittest.TestCase):
    def test_same_order_and_same_state_for_every_person_in_the_fixtures(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        dest = site('parity')
        ppl = jload(os.path.join(dest, 'data', 'people.json'))['people']
        srcs = jload(os.path.join(dest, 'data', 'sources.json'))['sources']
        dp = os.path.join(TMP, 'parity.json')
        json.dump({'people': ppl, 'sources': srcs}, open(dp, 'w'))
        sp = os.path.join(TMP, 'parity.js')
        open(sp, 'w').write(JS_PARITY)
        r = subprocess.run([node, sp, os.path.join(ROOT, 'engine', 'occupations.js'), dp], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        js = json.loads(r.stdout)
        by = {s['id']: s for s in srcs}
        checked = 0
        for p in ppl:
            want = [{'title': o['title'], 'state': O.state(o)} for o in O.ordered(p, by)]
            self.assertEqual(js[p['id']], want, p['id'])
            checked += len(want)
        self.assertGreaterEqual(checked, 10)
        # the cases that matter are really in the data
        states = {x['state'] for v in js.values() for x in v}
        self.assertEqual(states, {'documented', 'uncertain', 'conflicting'})
        self.assertEqual([x['title'] for x in js['william-hartley']], ['Apprentice printer', 'Journeyman printer', 'Master printer'])


# ------------------------------------------------------------------ a site with none, or with it off, builds without any of it
class TestOffMeansUnchanged(unittest.TestCase):
    def check_without(self, out, what):
        fs = files(out)
        bad = [k for k in fs if 'occupations' in k and k != 'archive/index.json']
        self.assertEqual(bad, [], what)
        for k, v in fs.items():
            if k.endswith(('.html', '.js', '.css')) and not k.startswith('engine/'):
                self.assertNotIn(b'occupations.js', v, '%s in %s' % (k, what))
                self.assertNotIn(b'occupations.css', v, '%s in %s' % (k, what))
        cfgjs = fs.get('site-config.js', b'') + fs.get('engine-build.json', b'')
        self.assertNotIn(b'"occupations"', cfgjs)
        self.assertNotIn(b'occupations.suggestions.json', b''.join(fs.values()))

    def test_a_site_with_no_occupations_gets_none_of_the_files_or_tags(self):
        dest = site('none', none=True)
        out = os.path.join(TMP, 'none-out')
        rc, text = build(dest, out)
        self.assertEqual(rc, 0, text)
        self.check_without(out, 'no occupations')
        self.assertFalse(O.wanted(dest, sitecfg.load(dest)))

    def test_a_site_that_switches_them_off_gets_none_of_the_files_or_tags(self):
        dest = site('off', off=True)
        out = os.path.join(TMP, 'off-out')
        rc, text = build(dest, out)
        self.assertEqual(rc, 0, text)
        self.check_without(out, 'occupations.enabled false')
        self.assertFalse(O.wanted(dest, sitecfg.load(dest)))

    def test_off_and_none_give_the_same_pages(self):
        a, b = os.path.join(TMP, 'a-out'), os.path.join(TMP, 'b-out')
        build(site('none2', none=True), a)
        build(site('off2', off=True), b)
        fa, fb = files(a), files(b)
        def same(b):
            return re.sub(rb'\?v=[0-9a-f]+', b'', b)
        for k in fa:
            if k.endswith('.html'):
                self.assertEqual(same(fa[k]), same(fb[k]), k)

    def test_a_site_with_occupations_gets_the_scripts_on_the_tree_and_the_map_only(self):
        dest = site('on')
        out = os.path.join(TMP, 'on-out')
        rc, text = build(dest, out)
        self.assertEqual(rc, 0, text)
        self.assertTrue(O.wanted(dest, sitecfg.load(dest)))
        ver = read(os.path.join(ROOT, 'VERSION')).strip()
        for f in ('occupations.js', 'occupations.css', 'source-preview.js', 'source-preview.css'):
            self.assertTrue(os.path.exists(os.path.join(out, 'engine', ver, f)), f)
        cfg = sitecfg.load(dest)
        tree = os.path.join(out, cfg['pages']['tree']['file']) if isinstance(cfg['pages'].get('tree'), dict) and cfg['pages']['tree'].get('file') else os.path.join(out, 'tree.html')
        self.assertIn('occupations.js', read(tree))
        self.assertIn('occupations.css', read(tree))
        has = sorted(k for k, v in files(out).items() if k.endswith('.html') and b'occupations.js' in v)
        self.assertEqual(len(has), 2, has)
        self.assertIn('map.html', has)

    def test_a_site_with_data_and_default_settings_has_no_new_settings_to_write(self):
        """`occupations` is optional in the settings: the sample's own config does not mention it."""
        self.assertNotIn('occupations', jload(os.path.join(ROOT, 'sample', 'site.config.json')))
        schema = jload(os.path.join(ROOT, 'schema', 'site-config.schema.json'))
        self.assertIn('occupations', schema['properties'])
        self.assertNotIn('occupations', schema.get('required', []))

    def test_the_suggestions_file_is_never_published(self):
        dest = site('sugg')
        open(os.path.join(dest, 'occupations.suggestions.json'), 'w').write('{"suggestions": []}')
        out = os.path.join(TMP, 'sugg-out')
        build(dest, out)
        self.assertFalse(os.path.exists(os.path.join(out, 'occupations.suggestions.json')))


# ------------------------------------------------------------------ Ask Stuart
class TestStuartIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dest = site('stuart')
        cls.out = os.path.join(TMP, 'stuart-out')
        rc, text = build(cls.dest, cls.out)
        assert rc == 0, text
        cls.entries = {}
        for d, _, fs in os.walk(os.path.join(cls.out, 'archive')):
            for f in fs:
                if f.endswith('.json'):
                    doc = jload(os.path.join(d, f))
                    for p in (doc.get('people') if isinstance(doc, dict) else None) or []:
                        cls.entries[p.get('id')] = p

    def occ(self, pid):
        return (self.entries.get(pid) or {}).get('occupations') or []

    def test_every_occupation_is_in_the_index_with_its_sources(self):
        self.assertTrue(self.entries, 'no people in the archive index')
        self.assertEqual([o['title'] for o in self.occ('william-hartley')], [o['title'] for o in people(self.dest)['william-hartley']['occupations']])
        for o in self.occ('william-hartley'):
            self.assertTrue(o['sources'])

    def test_what_the_record_wrote_and_the_meaning_travel_with_it(self):
        o = [x for x in self.occ('pierre-moreau') if x['title'] == 'Chandler'][0]
        self.assertTrue(o.get('explanation'))
        o = self.occ('jean-baptiste-moreau')[0]
        self.assertEqual(o.get('recorded'), 'Silk Wvr')

    def test_only_what_is_not_documented_carries_a_status(self):
        self.assertNotIn('status', self.occ('thomas-hartley')[0])
        self.assertEqual(self.occ('alice-turner')[0].get('status'), 'conflicting')
        self.assertEqual(self.occ('arthur-hartley')[0].get('status'), 'uncertain')

    def test_a_person_with_none_has_an_empty_list(self):
        self.assertEqual(self.occ('ellen-hartley'), [])


# ------------------------------------------------------------------ the Discovery Timeline
class TestDiscoveryTimeline(unittest.TestCase):
    def make(self, name, edit=None):
        dest = site(name)
        cp = os.path.join(dest, 'site.config.json')
        cfg = jload(cp)
        cfg['timeline'] = {'enabled': True}
        json.dump(cfg, open(cp, 'w'), indent=1)
        if edit:
            pp = os.path.join(dest, 'data', 'people.json')
            doc = jload(pp)
            edit({p['id']: p for p in doc['people']})
            json.dump(doc, open(pp, 'w'), indent=1)
        return dest

    def finds(self, out):
        return jload(os.path.join(out, 'discoveries', 'history.json'))['entries']

    def test_the_same_occupation_seen_again_is_not_a_new_find(self):
        a = self.make('t-a')
        o1 = os.path.join(TMP, 't-a-1')
        rc, text = build(a, o1, '--previous', 'none')
        self.assertEqual(rc, 0, text)
        o2 = os.path.join(TMP, 't-a-2')
        rc, text = build(a, o2, '--previous', o1)
        self.assertEqual(rc, 0, text)
        self.assertEqual(self.finds(o2), self.finds(o1))

    def test_a_new_record_for_an_existing_occupation_is_not_a_duplicate_find(self):
        a = self.make('t-b')
        o1 = os.path.join(TMP, 't-b-1')
        build(a, o1, '--previous', 'none')
        b = self.make('t-b2', lambda by: by['thomas-hartley']['occupations'][0].setdefault('evidence', []).append(
            {'sourceId': 'census-1891-leeds', 'recordedAs': 'Wool Merchant', 'date': '1891'}))
        o2 = os.path.join(TMP, 't-b-2')
        rc, text = build(b, o2, '--previous', o1)
        self.assertEqual(rc, 0, text)
        wool = [e for e in self.finds(o2) if 'wool' in e['headline'].lower() and 'merchant' in e['headline'].lower()]
        self.assertLessEqual(len(wool), 1, [e['headline'] for e in wool])

    def test_a_new_occupation_is_one_find_and_names_what_the_record_wrote(self):
        a = self.make('t-c')
        o1 = os.path.join(TMP, 't-c-1')
        build(a, o1, '--previous', 'none')
        b = self.make('t-c2', lambda by: by['ellen-hartley'].__setitem__('occupations', [
            {'title': 'Scholar', 'recorded': 'Scholr', 'confidence': 'confirmed', 'sourceIds': ['census-1891-leeds'], 'date': '1891'}]))
        o2 = os.path.join(TMP, 't-c-2')
        rc, text = build(b, o2, '--previous', o1)
        self.assertEqual(rc, 0, text)
        new = [e for e in self.finds(o2) if e not in self.finds(o1)]
        mine = [e for e in new if 'scholar' in e['headline'].lower()]
        self.assertEqual(len(mine), 1, [e['headline'] for e in new])
        self.assertIn('Scholr', mine[0]['headline'])
        self.assertNotIn(EM_DASH, mine[0]['headline'])

    def test_a_living_persons_occupation_never_reaches_the_timeline(self):
        a = self.make('t-d')
        o1 = os.path.join(TMP, 't-d-1')
        build(a, o1, '--previous', 'none')

        def edit(by):
            by['ellen-hartley']['isLiving'] = True
            by['ellen-hartley']['occupations'] = [{'title': 'Zebra keeper', 'confidence': 'confirmed', 'sourceIds': ['census-1891-leeds']}]
        b = self.make('t-d2', edit)
        o2 = os.path.join(TMP, 't-d-2')
        build(b, o2, '--previous', o1)
        text = json.dumps(self.finds(o2)).lower()
        self.assertNotIn('zebra', text)


# ------------------------------------------------------------------ the backfill tool
class TestBackfill(unittest.TestCase):
    def run_it(self, dest):
        out = os.path.join(TMP, os.path.basename(dest) + '-sugg.json')
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'backfill-occupations.py'), '--site', dest, '--out', out], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return jload(out)

    def prepared(self, name):
        dest = site(name)
        pp = os.path.join(dest, 'data', 'people.json')
        doc = jload(pp)
        by = {p['id']: p for p in doc['people']}
        by['ellen-hartley']['facts'] = [{'label': 'Occupation', 'value': 'Dressmaker', 'sourceIds': ['census-1891-leeds', 'not-a-source']}]
        by['ellen-hartley']['timeline'] = [{'date': '1900', 'event': 'Worked as a milliner in Leeds.', 'sourceIds': ['census-1901-leeds']}]
        by['ellen-hartley']['occupations'] = [{'title': 'Seamstress', 'confidence': 'probable', 'sourceIds': ['census-1891-leeds']}]
        living = dict(by['ellen-hartley'], id='living-one', displayName='Living One', isLiving=True)
        living['facts'] = [{'label': 'Occupation', 'value': 'Baker', 'sourceIds': ['census-1891-leeds']}]
        doc['people'].append(living)
        json.dump(doc, open(pp, 'w'), indent=1)
        return dest, pp

    def test_it_suggests_what_the_research_already_says_and_cites_only_what_is_cited(self):
        dest, _ = self.prepared('bf1')
        doc = self.run_it(dest)
        mine = {s['suggest']['title']: s for s in doc['suggestions'] if s['personId'] == 'ellen-hartley'}
        self.assertIn('Dressmaker', mine)
        self.assertIn('Milliner', mine)
        self.assertEqual(mine['Dressmaker']['suggest']['sourceIds'], ['census-1891-leeds'])
        for s in doc['suggestions']:
            self.assertEqual(s['suggest']['confidence'], 'unverified')
            self.assertEqual(s['suggest']['verification'], 'unchecked')

    def test_it_leaves_out_living_people_and_never_edits_the_data(self):
        dest, pp = self.prepared('bf2')
        before = files(os.path.join(dest, 'data'))
        doc = self.run_it(dest)
        self.assertNotIn('Baker', json.dumps(doc))
        self.assertNotIn('living-one', json.dumps(doc))
        self.assertGreaterEqual(doc['skipped'], 1)
        self.assertEqual(files(os.path.join(dest, 'data')), before)

    def test_it_does_not_suggest_what_the_person_already_has(self):
        dest, _ = self.prepared('bf3')
        doc = self.run_it(dest)
        titles = [s['suggest']['title'].lower() for s in doc['suggestions'] if s['personId'] == 'thomas-hartley']
        self.assertNotIn('wool merchant', titles)

    def test_it_lists_occupations_that_cite_a_source_without_a_transcription(self):
        dest, _ = self.prepared('bf4')
        doc = self.run_it(dest)
        self.assertTrue(any(x['personId'] == 'ellen-hartley' for x in doc['citeButNoTranscription']))
        self.assertFalse(any(x['personId'] == 'thomas-hartley' for x in doc['citeButNoTranscription']))

    def test_the_same_data_gives_the_same_suggestions(self):
        dest, _ = self.prepared('bf5')
        self.assertEqual(self.run_it(dest), self.run_it(dest))


# ------------------------------------------------------------------ words
class TestWords(unittest.TestCase):
    def test_no_long_dashes_in_the_new_files(self):
        paths = ['build/occupations.py', 'engine/occupations.js', 'engine/occupations.css', 'tools/backfill-occupations.py',
                 'tests/occupation_fixtures.py', 'tests/test_occupations.py', 'tests/check-occupations.js',
                 'docs/occupations.md', 'sample/data/people.json', 'sample/data/sources.json']
        for rel in paths:
            p = os.path.join(ROOT, rel)
            if not os.path.exists(p):
                continue
            text = read(p)
            for bad in (EM_DASH, EN_DASH):
                # this file names the two characters by code, so it never contains them
                self.assertNotIn(bad, text, rel)

    def test_the_new_interface_text_has_no_long_dashes_and_both_languages(self):
        en, de = jload(os.path.join(ROOT, 'engine', 'i18n', 'en.json')), jload(os.path.join(ROOT, 'engine', 'i18n', 'de.json'))
        keys = [k for k in en if k.startswith('occ.')]
        self.assertGreater(len(keys), 20)
        for k in keys:
            self.assertIn(k, de)
            for bad in (EM_DASH, EN_DASH):
                self.assertNotIn(bad, en[k], k)
                self.assertNotIn(bad, de[k], k)

    def test_the_evidence_panel_uses_only_words_from_the_dictionary(self):
        js = read(os.path.join(ROOT, 'engine', 'occupations.js'))
        en = jload(os.path.join(ROOT, 'engine', 'i18n', 'en.json'))
        used = set(re.findall(r"I\.(?:t|n)\('(occ\.[A-Za-z.]*[A-Za-z])'", js))
        used |= {'occ.state.' + x for x in ('documented', 'uncertain', 'conflicting')}
        for k in used:
            self.assertTrue(k in en or (k + '_one') in en, k)


if __name__ == '__main__':
    unittest.main()
