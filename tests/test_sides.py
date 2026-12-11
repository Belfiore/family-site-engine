#!/usr/bin/env python3
"""Tests for "Show side" (sides.enabled): who is on a side, which sides are offered, the settings checks, and that a
site without it is built exactly as before. Run from the engine checkout:

    python3 tests/test_sides.py

Only the made-up sample family is used (sample/, tests/sides_fixtures.py). The side rules live in engine/sides.js, the
one place that decides them; these tests run that file in Node, so what is checked here is what the browser runs.
The pages themselves are checked in a browser by tests/check-sides.js.
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import build_site, sitecfg, validate  # noqa: E402
import sides_fixtures as FX  # noqa: E402

TMP = tempfile.mkdtemp(prefix='sides-tests-')
VERSION = open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().strip()
NOW = '2026-11-26T10:00:00Z'
EM_DASH, EN_DASH = chr(0x2014), chr(0x2013)


def read(path, mode='r'):
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as f:
        return f.read()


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
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            rc = build_site.main(['--site', site, '--out', out, '--previous', 'none', '--now', NOW] + list(extra))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
            buf.write(str(e.code))
    return rc, buf.getvalue()


def site(name, **kw):
    return FX.make(os.path.join(TMP, name), **kw)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


# ------------------------------------------------------------------ engine/sides.js, run in Node
NODE = r"""
const fs = require('fs'), path = require('path');
const [engine, siteDir] = process.argv.slice(1, 3), cases = JSON.parse(process.argv[3]);
const cfg = JSON.parse(fs.readFileSync(path.join(siteDir, 'site.config.json'), 'utf8'));
const doc = JSON.parse(fs.readFileSync(path.join(siteDir, 'data', 'people.json'), 'utf8'));
// the words are not under test here: a key and its values stand for the sentence
const I = { t: (k, v) => k + (v ? ':' + Object.keys(v).sort().map(n => v[n]).join(',') : ''), localize: x => x };
global.window = { FamilySite: { sides: { enabled: true }, map: cfg.map || {} }, FamilyI18n: I };
global.document = { currentScript: null };
for (const f of ['kinship.js', 'sides.js']) (0, eval)(fs.readFileSync(path.join(engine, f), 'utf8'));
const meta = Object.assign({}, doc.meta || {}, cfg.tree || {});
const people = window.FamilyKinship.pruneHidden(doc.people, meta);
const names = p => ({ name: p.displayName.split(' ')[0], poss: p.displayName.split(' ')[0] + "'s" });
const out = cases.map(c => {
    const m = window.FamilySides.compute(people, Object.assign({ list: [] }, c.sides || {}), c.families === undefined ? (cfg.map || {}).families : c.families, c.vp || null, names);
    return { total: m.total, options: m.options.map(o => ({ id: o.id, kind: o.kind, label: o.label, count: o.count, roots: o.roots, people: Object.keys(o.set).sort() })) };
});
console.log(JSON.stringify(out));
"""


def sides(cases, site_dir=None):
    """What engine/sides.js offers for each case: { vp, sides, families }."""
    r = subprocess.run(['node', '-e', NODE, os.path.join(ROOT, 'engine'), site_dir or os.path.join(ROOT, 'sample'), json.dumps(cases)],
                       capture_output=True, text=True)
    if r.returncode: raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def one(vp=None, **kw):
    return sides([dict(kw, vp=vp)])[0]


def by_id(result):
    return {o['id']: o for o in result['options']}


ARTHUR = {'alice-turner', 'arthur-hartley', 'daniel-hartley', 'ellen-hartley', 'george-turner', 'james-hartley', 'janet-hartley',
          'kate-hartley', 'marguerite-moreau', 'mary-ann-briggs', 'peter-hartley', 'sarah-turner', 'susan-hartley',
          'thomas-hartley', 'william-hartley'}
MARGOT = {'arthur-hartley', 'claire-moreau', 'daniel-hartley', 'edith-clarke', 'henri-moreau', 'janet-hartley', 'jean-baptiste-moreau',
          'kate-hartley', 'louise-fabre', 'marguerite-moreau', 'peter-hartley', 'susan-hartley'}


class TestWhoIsOnASide(unittest.TestCase):
    """Blood (the root, every ancestor, every descendant of any of them), then who married in, then include and exclude."""

    def test_the_sample_family(self):
        r = one()
        o = by_id(r)
        self.assertEqual(r['total'], 22, 'the hidden regions are in no count')
        self.assertEqual(set(o['arthur']['people']), ARTHUR)
        self.assertEqual(set(o['margot']['people']), MARGOT)

    def test_someone_reached_from_two_sides_is_on_both(self):
        both = ARTHUR & MARGOT
        self.assertEqual(both, {'arthur-hartley', 'marguerite-moreau', 'peter-hartley', 'susan-hartley', 'daniel-hartley', 'kate-hartley', 'janet-hartley'})

    def test_someone_reached_from_no_side_is_on_neither(self):
        r = one()
        on = set().union(*[set(o['people']) for o in r['options']])
        self.assertEqual(r['total'] - len(on), 2)
        self.assertNotIn('unknown-sitter', on)
        self.assertNotIn('pierre-moreau', on)      # a possible cousin: beside the tree, joined to nobody
        self.assertNotIn('auguste-de-moreau', on)  # a hidden region
        self.assertNotIn('edwin-pratt', on)        # a business associate, hidden from the tree

    def test_married_in_people_are_on_the_side_unless_the_site_says_not(self):
        on, off = by_id(one()), by_id(one(sides={'marriedIn': False}))
        self.assertIn('janet-hartley', on['arthur']['people'])          # Peter's wife
        self.assertIn('mary-ann-briggs', on['arthur']['people'])        # an ancestor is blood, not married in
        self.assertIn('marguerite-moreau', on['arthur']['people'])
        self.assertNotIn('janet-hartley', off['arthur']['people'])
        self.assertNotIn('marguerite-moreau', off['arthur']['people'])
        self.assertIn('mary-ann-briggs', off['arthur']['people'])
        self.assertEqual((off['arthur']['count'], off['margot']['count']), (13, 10))

    def test_a_partner_of_someone_who_married_in_is_not_pulled_in(self):
        """Married in is one step from blood: Margot is on Arthur's side, her parents are not."""
        self.assertNotIn('henri-moreau', ARTHUR)
        self.assertNotIn('edith-clarke', ARTHUR)

    def test_include_and_exclude(self):
        lst = [{'id': 'a', 'label': 'A', 'roots': ['arthur-hartley'], 'include': ['pierre-moreau', 'nobody-here'], 'exclude': ['janet-hartley', 'arthur-hartley']},
               {'id': 'm', 'label': 'M', 'roots': ['marguerite-moreau']}]
        o = by_id(one(sides={'list': lst}))
        self.assertEqual(set(o['a']['people']), (ARTHUR | {'pierre-moreau'}) - {'janet-hartley', 'arthur-hartley'})
        self.assertEqual(set(o['m']['people']), MARGOT)

    def test_a_side_made_only_of_include(self):
        o = by_id(one(sides={'list': [{'id': 'sitter', 'label': 'S', 'include': ['unknown-sitter']}]}))
        self.assertEqual(o['sitter']['people'], ['unknown-sitter'])


class TestWhichSidesAreOffered(unittest.TestCase):
    def ids(self, r):
        return [(o['id'], o['kind'], o['count']) for o in r['options']]

    def test_no_visitor_gets_the_sites_sides_with_their_labels(self):
        r = one({'id': 'daniel-hartley', 'me': False, 'chosen': False})        # only the tree's own root person: nobody chose them
        self.assertEqual(self.ids(r), [('arthur', 'site', 15), ('margot', 'site', 12)])
        self.assertEqual([o['label'] for o in r['options']], ["Arthur's family", "Margot's family"])
        self.assertEqual(self.ids(one(None)), self.ids(r))

    def test_the_entry_called_both_and_entries_with_two_roots_are_left_out(self):
        fams = [{'id': 'both', 'label': 'B', 'roots': ['arthur-hartley']}, {'id': 'two', 'label': 'T', 'roots': ['arthur-hartley', 'marguerite-moreau']},
                {'id': 'm', 'label': 'M', 'roots': ['marguerite-moreau']}]
        self.assertEqual(self.ids(one(families=fams)), [('m', 'site', 12)])

    def test_the_sites_own_list_wins_over_map_families(self):
        r = one(sides={'list': FX.OWN_LIST})
        self.assertEqual(self.ids(r), [('hartley', 'site', 13), ('moreau', 'site', 12), ('sitter', 'site', 1)])

    def test_a_visitor_who_is_a_side_root_gets_the_sites_sides(self):
        r = one({'id': 'arthur-hartley', 'me': True, 'chosen': True})
        self.assertEqual(self.ids(r), [('arthur', 'site', 15), ('margot', 'site', 12)])
        self.assertEqual([o['label'] for o in r['options']], ["Arthur's family", "Margot's family"])

    def test_a_visitor_whose_parents_are_the_side_roots_gets_my_fathers_and_my_mothers_under_the_sites_ids(self):
        r = one({'id': 'susan-hartley', 'me': True, 'chosen': True})
        self.assertEqual(self.ids(r), [('arthur', 'father', 15), ('margot', 'mother', 12)])
        self.assertEqual([o['label'] for o in r['options']], ['side.myFather', 'side.myMother'])
        self.assertEqual(set(r['options'][0]['people']), ARTHUR)

    def test_a_visitor_further_down_gets_their_own_two_sides_and_then_the_sites(self):
        r = one({'id': 'daniel-hartley', 'me': True, 'chosen': True})
        self.assertEqual(self.ids(r), [('my-father', 'father', 20), ('my-mother', 'mother', 3), ('arthur', 'site', 15), ('margot', 'site', 12)])
        o = by_id(r)
        self.assertEqual(set(o['my-mother']['people']), {'janet-hartley', 'peter-hartley', 'daniel-hartley'})
        self.assertEqual(set(o['my-father']['people']), (ARTHUR | MARGOT))
        self.assertEqual(o['arthur']['label'], "Arthur's family")

    def test_a_visitor_from_one_side_gets_that_parents_side_and_the_other_roots_by_label(self):
        """With the site's own list: Arthur's father's side is the site's "hartley"; Margot's family keeps its label."""
        r = one({'id': 'arthur-hartley', 'me': True, 'chosen': True}, sides={'list': FX.OWN_LIST})
        self.assertEqual(self.ids(r), [('hartley', 'father', 13), ('my-mother', 'mother', 11), ('moreau', 'site', 12), ('sitter', 'site', 1)])
        o = by_id(r)
        self.assertEqual(o['hartley']['label'], 'side.myFather')
        self.assertEqual(o['moreau']['label'], "Margot's family")

    def test_no_side_is_offered_for_a_parent_who_is_missing(self):
        r = one({'id': 'kate-hartley', 'me': True, 'chosen': True})         # only her mother is in the data
        kinds = [o['kind'] for o in r['options']]
        self.assertEqual(kinds, ['mother', 'site', 'site'])
        self.assertNotIn('father', kinds)

    def test_a_visitor_with_no_parents_in_the_data_gets_the_sites_sides(self):
        r = one({'id': 'janet-hartley', 'me': True, 'chosen': True})
        self.assertEqual(self.ids(r), [('arthur', 'site', 15), ('margot', 'site', 12)])

    def test_two_parents_with_nobody_further_back_tell_nothing_apart(self):
        r = one({'id': 'ellen-hartley', 'me': True, 'chosen': True})        # both her parents' sides hold the same people
        self.assertEqual([o['kind'] for o in r['options']], ['site', 'site'])

    def test_a_person_chosen_under_relationships_to_is_named(self):
        r = one({'id': 'peter-hartley', 'me': False, 'chosen': True})
        self.assertEqual(self.ids(r), [('arthur', 'father', 15), ('margot', 'mother', 12)])
        self.assertEqual(r['options'][0]['label'], "side.theirFather:Peter,Peter's")

    def test_it_does_not_assume_two_sides(self):
        self.assertEqual(len(one(families=[{'id': 'm', 'label': 'M', 'roots': ['marguerite-moreau']}])['options']), 1)
        three = [{'id': 'a', 'label': 'A', 'roots': ['thomas-hartley']}, {'id': 'b', 'label': 'B', 'roots': ['george-turner']}, {'id': 'c', 'label': 'C', 'roots': ['jean-baptiste-moreau']}]
        self.assertEqual([o['id'] for o in one(sides={'list': three})['options']], ['a', 'b', 'c'])
        self.assertEqual(one(families=[])['options'], [], 'no sides and nobody chosen: nothing is offered, so nothing is shown')

    def test_a_side_with_everyone_nobody_or_the_same_people_as_another_is_not_offered(self):
        everyone = [p for p in ARTHUR | MARGOT] + ['unknown-sitter', 'pierre-moreau']
        lst = [{'id': 'all-of-us', 'label': 'E', 'include': everyone}, {'id': 'none', 'label': 'N', 'roots': ['nobody-here']},
               {'id': 'a', 'label': 'A', 'roots': ['arthur-hartley']}, {'id': 'a2', 'label': 'A2', 'roots': ['william-hartley', 'alice-turner']}]
        self.assertEqual([o['id'] for o in one(sides={'list': lst})['options']], ['a'])

    def test_the_ids_the_engine_makes_say_nothing_about_who_the_visitor_is(self):
        for who in ('daniel-hartley', 'kate-hartley', 'susan-hartley'):
            for o in one({'id': who, 'me': True, 'chosen': True})['options']:
                self.assertNotIn(who.split('-')[0], o['id'])


# ------------------------------------------------------------------ the build
def settings_of(out):
    """window.FamilySite, as the build wrote it."""
    js = read(os.path.join(out, 'site-config.js'))
    return json.loads(js[js.index('{'):js.rindex('}') + 1])


def html_with(out, needle):
    return sorted(k for k, v in files(out).items() if k.endswith('.html') and needle in v)


class TestOffMeansUnchanged(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain = os.path.join(TMP, 'plain-out')
        rc, text = build(os.path.join(ROOT, 'sample'), cls.plain)
        assert rc == 0, text

    def test_a_site_that_never_mentions_sides_has_no_trace_of_it(self):
        fs = files(self.plain)
        self.assertEqual([k for k in fs if 'sides' in os.path.basename(k)], [])
        for k, v in fs.items():
            if k.endswith('.html'):
                self.assertNotIn(b'sides.js', v, k)
                self.assertNotIn(b'sides.css', v, k)
        self.assertNotIn('sides', settings_of(self.plain))

    def test_enabled_false_builds_byte_for_byte_the_same(self):
        """The block is in the settings, with a list, but not turned on."""
        dest = site('off', enabled=False, own_list=True, visitor=False)
        out = os.path.join(TMP, 'off-out')
        rc, text = build(dest, out)
        self.assertEqual(rc, 0, text)
        a, b = files(self.plain), files(out)
        self.assertEqual(sorted(a), sorted(b))
        # engine-build.json records the time of the build, so two builds a second apart differ only there
        for name in ('engine-build.json',):
            for side in (a, b):
                d = json.loads(side[name])
                d.pop('built', None)
                side[name] = json.dumps(d, sort_keys=True).encode()
        self.assertEqual([k for k in a if a[k] != b[k]], [])

    def test_the_sample_does_not_turn_it_on_and_the_setting_is_optional(self):
        self.assertNotIn('sides', json.loads(read(os.path.join(ROOT, 'sample', 'site.config.json'))))
        schema = json.loads(read(os.path.join(ROOT, 'schema', 'site-config.schema.json')))
        self.assertIn('sides', schema['properties'])
        self.assertNotIn('sides', schema.get('required', []))
        self.assertIsNone(sitecfg.load(os.path.join(ROOT, 'sample')).get('_sides'))


class TestOn(unittest.TestCase):
    def test_the_files_the_setting_and_the_tags(self):
        dest = site('on', visitor=False)
        out = os.path.join(TMP, 'on-out')
        rc, text = build(dest, out)
        self.assertEqual(rc, 0, text)
        self.assertNotIn('unknown field', text)
        for f in ('sides.js', 'sides.css'):
            self.assertTrue(os.path.exists(os.path.join(out, 'engine', VERSION, f)), f)
        # the sample has a tree and a map, and no Discovery Timeline
        self.assertEqual(html_with(out, b'sides.js'), ['family-tree.html', 'map.html'])
        self.assertEqual(html_with(out, b'sides.css'), ['family-tree.html', 'map.html'])
        self.assertEqual(settings_of(out)['sides'], {'enabled': True, 'pages': ['tree', 'map'], 'marriedIn': True})

    def test_the_script_comes_after_kinship_and_before_the_page_script(self):
        out = os.path.join(TMP, 'on-out')
        if not os.path.exists(out): build(site('on', visitor=False), out)
        for page, last in (('family-tree.html', 'tree-canvas.js'), ('map.html', 'map-ui.js')):
            order = re.findall(r'<script src="engine/[^/]+/([^"]+)"', read(os.path.join(out, page)))
            self.assertLess(order.index('kinship.js'), order.index('sides.js'), page)
            self.assertLess(order.index('sides.js'), order.index(last), page)
            self.assertEqual(order.count('kinship.js'), 1, page)

    def test_the_words_are_written_into_the_script(self):
        out = os.path.join(TMP, 'on-out')
        if not os.path.exists(out): build(site('on', visitor=False), out)
        js = read(os.path.join(out, 'engine', VERSION, 'sides.js'))
        self.assertIn('"side.label":"Show side"', js)
        self.assertNotIn('@i18n', js.split('\n', 1)[0])

    def test_pages_limits_where_it_goes(self):
        out = os.path.join(TMP, 'map-only-out')
        rc, text = build(site('map-only', pages=['map'], visitor=False), out)
        self.assertEqual(rc, 0, text)
        self.assertEqual(html_with(out, b'sides.js'), ['map.html'])
        self.assertEqual(settings_of(out)['sides']['pages'], ['map'])

    def test_no_page_to_put_it_on_means_nothing_is_sent(self):
        out = os.path.join(TMP, 'tl-only-out')
        rc, text = build(site('tl-only', pages=['timeline'], visitor=False), out)       # the sample has no timeline
        self.assertEqual(rc, 0, text)
        self.assertEqual(html_with(out, b'sides.js'), [])
        self.assertFalse(os.path.exists(os.path.join(out, 'engine', VERSION, 'sides.js')))

    def test_the_sites_own_list_and_its_other_languages_reach_the_browser(self):
        out = os.path.join(TMP, 'list-out')
        rc, text = build(site('list', own_list=True, married_in=False, visitor=False), out)
        self.assertEqual(rc, 0, text)
        got = settings_of(out)['sides']
        self.assertEqual(got['marriedIn'], False)
        self.assertEqual([s['id'] for s in got['list']], ['hartley', 'moreau', 'sitter'])
        self.assertEqual(got['list'][1]['label_de'], 'Margots Familie')

    def test_the_timeline_page_gets_kinship_too(self):
        made = FX.make_timeline(os.path.join(TMP, 'tl-src'), visitor=False)
        prev, out = 'none', None
        for name, folder, now in made[:2]:
            out = os.path.join(TMP, 'tl-out', name)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = build_site.main(['--site', folder, '--out', out, '--previous', prev, '--now', now])
            self.assertEqual(rc, 0, buf.getvalue())
            prev = out
        page = json.loads(read(os.path.join(out, 'engine-build.json')))['timeline']['file']
        order = re.findall(r'<script src="engine/[^/]+/([^"]+)"', read(os.path.join(out, page)))
        self.assertLess(order.index('kinship.js'), order.index('sides.js'))
        self.assertLess(order.index('sides.js'), order.index('timeline.js'))
        self.assertEqual(settings_of(out)['sides']['pages'], ['tree', 'map', 'timeline'])
        # the page itself carries nothing new about anyone: who a finding is about stays in the public history file
        self.assertNotIn('data-people', read(os.path.join(out, page)))


class TestSettingsChecks(unittest.TestCase):
    def problems(self, block):
        dest = site('check', visitor=False)
        cfg_path = os.path.join(dest, 'site.config.json')
        cfg = json.loads(read(cfg_path))
        cfg['sides'] = block
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f)
        cfg = sitecfg.load(dest)
        a, b = validate.check_config(cfg), validate.validate_site(dest, cfg)
        return dest, a['errors'] + b['errors'], a['warnings'] + b['warnings']

    def test_the_sample_and_the_fixtures_have_no_errors(self):
        for kw in ({}, {'own_list': True}, {'enabled': False, 'own_list': True}, {'married_in': False, 'pages': ['tree']}):
            dest = site('clean', visitor=False, **kw)
            cfg = sitecfg.load(dest)
            a, b = validate.check_config(cfg), validate.validate_site(dest, cfg)
            self.assertEqual(a['errors'] + b['errors'], [], kw)
            self.assertEqual([w for w in a['warnings'] + b['warnings'] if 'sides' in w], [], kw)

    def test_a_person_who_is_not_in_the_data(self):
        _, errors, _ = self.problems({'enabled': True, 'list': [{'id': 'a', 'label': 'A', 'roots': ['nobody-here'], 'include': ['no-one'], 'exclude': ['not-them']}]})
        for where, pid in (('roots', 'nobody-here'), ('include', 'no-one'), ('exclude', 'not-them')):
            self.assertTrue(any('sides.list[0].%s' % where in e and pid in e for e in errors), errors)

    def test_two_sides_with_one_id(self):
        _, errors, _ = self.problems({'enabled': True, 'list': [{'id': 'a', 'label': 'A', 'roots': ['arthur-hartley']}, {'id': 'a', 'label': 'B', 'roots': ['marguerite-moreau']}]})
        self.assertTrue(any('sides.list[1]' in e and 'more than one side' in e for e in errors), errors)

    def test_a_page_it_does_not_work_on(self):
        _, errors, _ = self.problems({'enabled': True, 'pages': ['tree', 'ask']})
        self.assertTrue(any('sides.pages' in e and 'ask' in e for e in errors), errors)

    def test_ids_the_engine_keeps_and_a_side_with_no_root(self):
        _, errors, _ = self.problems({'enabled': True, 'list': [{'id': 'all', 'label': 'A', 'roots': ['arthur-hartley']}, {'id': 'my-father', 'label': 'B', 'roots': ['arthur-hartley']}, {'id': 'c', 'label': 'C'}]})
        self.assertTrue(any('sides.list[0]' in e and 'kept for the engine' in e for e in errors), errors)
        self.assertTrue(any('sides.list[1]' in e and 'kept for the engine' in e for e in errors), errors)
        self.assertTrue(any('sides.list[2]' in e and 'at least one person' in e for e in errors), errors)

    def test_a_misspelt_setting_is_reported(self):
        _, errors, warnings = self.problems({'enabled': True, 'marriedin': False})
        self.assertTrue(any('marriedin' in m for m in errors + warnings), errors + warnings)

    def test_a_wrong_person_stops_the_build(self):
        dest, _, _ = self.problems({'enabled': True, 'list': [{'id': 'a', 'label': 'A', 'roots': ['nobody-here']}]})
        rc, text = build(dest, os.path.join(TMP, 'bad-out'))
        self.assertNotEqual(rc, 0, text)
        self.assertIn('nobody-here', text)

    def test_nothing_to_offer_is_a_warning_not_an_error(self):
        dest = site('nothing', visitor=False)
        cfg_path = os.path.join(dest, 'site.config.json')
        cfg = json.loads(read(cfg_path))
        cfg['map']['families'] = [f for f in cfg['map']['families'] if f['id'] == 'both']
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f)
        cfg = sitecfg.load(dest)
        b = validate.validate_site(dest, cfg)
        self.assertEqual(b['errors'], [])
        self.assertTrue(any('sides.enabled' in w for w in b['warnings']), b['warnings'])


class TestWordsAndFiles(unittest.TestCase):
    NEW = ('engine/sides.js', 'engine/sides.css', 'docs/sides.md', 'tests/sides_fixtures.py', 'tests/test_sides.py', 'tests/check-sides.js')

    def test_no_long_dashes(self):
        for f in self.NEW:
            p = os.path.join(ROOT, f)
            if not os.path.exists(p): continue
            text = read(p)
            self.assertNotIn(EM_DASH, text, f)
            self.assertNotIn(EN_DASH, text, f)

    def test_every_word_the_script_shows_is_in_both_dictionaries(self):
        asked = set(re.findall(r"'(side\.[A-Za-z]+)'", read(os.path.join(ROOT, 'engine', 'sides.js'))))
        self.assertGreater(len(asked), 15)
        for lang in ('en', 'de'):
            d = json.loads(read(os.path.join(ROOT, 'engine', 'i18n', lang + '.json')))
            have = {k for k in d if k.startswith('side.')}
            self.assertEqual(asked - have, set(), lang)
            self.assertEqual(have - asked, set(), '%s: words nothing asks for' % lang)

    def test_the_pages_ask_the_one_script_and_hold_no_side_words_of_their_own(self):
        for f in ('tree-canvas.js', 'map-ui.js', 'timeline.js'):
            self.assertEqual(re.findall(r"'side\.[A-Za-z]+'", read(os.path.join(ROOT, 'engine', f))), [], f)

    def test_the_visitor_is_read_through_the_viewpoint_and_never_written(self):
        js = read(os.path.join(ROOT, 'engine', 'sides.js'))
        self.assertIn('K.viewpoint', js)
        self.assertNotIn("'fs.visitor", js)
        self.assertNotIn('viewpoint.save', js)
        self.assertNotIn('VP.save(', js)
        self.assertNotIn('FamilyVisitor.id', js)

    def test_only_the_made_up_family_is_named(self):
        """The docs and the tests name people from sample/ only."""
        known = {p['id'] for p in json.loads(read(os.path.join(ROOT, 'sample', 'data', 'people.json')))['people']}
        for f in ('docs/sides.md', 'tests/sides_fixtures.py', 'tests/test_sides.py'):
            ids = set(re.findall(r"\b[a-z]+(?:-[a-z]+)*-(?:hartley|moreau|turner|briggs|clarke|fabre|pratt|sitter)\b", read(os.path.join(ROOT, f))))
            self.assertEqual(ids - known - {'pierre-moreau'} - {'auguste-de-moreau'}, set(), f)


if __name__ == '__main__':
    unittest.main()
