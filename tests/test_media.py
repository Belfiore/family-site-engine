#!/usr/bin/env python3
"""Archival media: the asset table, data/assets.json and its checks, the highlight rules, privacy, the review report,
the suggestion tool, the words, and "off means unchanged" (build/media.py, docs/archival-media.md).

    python3 tests/test_media.py

Made-up data only: the sample family (tests/media_fixtures.py).
"""
import filecmp, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, HERE)
import media, sitecfg, validate  # noqa: E402
import media_fixtures  # noqa: E402

BUILD = os.path.join(ROOT, 'build', 'build_site.py')


def build(site, out):
    p = subprocess.run([sys.executable, BUILD, '--site', site, '--out', out, '--previous', 'none', '--now', '2026-12-02T00:00:00Z'], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def read(*p):
    with open(os.path.join(*p), encoding='utf-8') as f: return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='media-test-')
        self.site = media_fixtures.make(os.path.join(self.tmp, 'site'))
        self.out = os.path.join(self.tmp, 'out')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cfg(self):
        return sitecfg.load(self.site)

    def assets(self, fn):
        p = os.path.join(self.site, 'data', 'assets.json')
        with open(p, encoding='utf-8') as f: doc = json.load(f)
        fn(doc)
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)

    def config(self, fn, site=None):
        p = os.path.join(site or self.site, 'site.config.json')
        with open(p, encoding='utf-8') as f: c = json.load(f)
        fn(c)
        with open(p, 'w', encoding='utf-8') as f: json.dump(c, f, indent=1)

    def people(self, fn, site=None):
        p = os.path.join(site or self.site, 'data', 'people.json')
        with open(p, encoding='utf-8') as f: doc = json.load(f)
        fn({x['id']: x for x in doc['people']})
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)

    def check(self):
        cfg = self.cfg()
        return validate.validate_site(self.site, cfg)

    def bad(self, fn, words):
        self.assets(fn)
        r = self.check()
        self.assertTrue(any(words in e for e in r['errors']), (words, r['errors']))


# ---------------------------------------------------------------------------------------------- the table
class TestTable(Case):
    def test_one_asset_per_file_with_everyone_it_is_attached_to(self):
        t = media.derive(self.site, self.cfg())
        a = t['images/records/census-1881-leeds-large.png']
        self.assertEqual(a['id'], 'census-1881-leeds-large')
        for pid in ('thomas-hartley', 'mary-ann-briggs', 'susan-hartley'):
            self.assertIn(pid, a['personIds'])
        self.assertEqual(len(a['personIds']), len(set(a['personIds'])), 'the same file on three people is one asset with each person once')
        self.assertEqual(sum(1 for k in t if k == 'images/records/census-1881-leeds-large.png'), 1)

    def test_derived_from_what_exists_without_assets_json(self):
        os.remove(os.path.join(self.site, 'data', 'assets.json'))
        t = media.derive(self.site, self.cfg())
        a = t['images/records/census-1881-leeds-large.png']
        self.assertEqual(a['title'], '1881 census, Leeds, made up', 'the caption of the media entry')
        self.assertIn('Thomas Hartley, head', a['transcription'])
        self.assertEqual(a['sourceIds'], ['census-1881-leeds'])
        self.assertNotIn('highlights', a)
        self.assertNotIn('establishes', a, 'nothing is made up')
        s = t['images/records/passenger-list-1899.png']
        self.assertEqual(s['sourceIds'], ['passenger-list-1899'], 'a source with a file is an asset too')

    def test_assets_json_wins(self):
        a = media.derive(self.site, self.cfg())['images/records/census-1881-leeds-large.png']
        self.assertEqual(a['title'], '1881 census, Leeds (made up)')
        self.assertEqual(a['date'], '1881-04-03')
        self.assertEqual(a['title_de'], 'Volkszählung 1881, Leeds (erfunden)')

    def test_a_baked_file_is_known_by_its_name(self):
        self.assets(lambda d: d['assets'].pop(1))
        a = media.derive(self.site, self.cfg())['images/records/census-1881-leeds-large-highlighted.png'] if 'images/records/census-1881-leeds-large-highlighted.png' in media.derive(self.site, self.cfg()) else None
        self.assertIsNone(a, 'a file in no data is not an asset')
        self.assets(lambda d: d['assets'].append({'id': 'x', 'file': 'images/records/census-1881-leeds-large-highlighted.png'}))
        a = media.derive(self.site, self.cfg())['images/records/census-1881-leeds-large-highlighted.png']
        self.assertTrue(a['bakedHighlight'])

    def test_a_boxed_file_is_baked_too_unless_the_data_says_otherwise(self):
        rec = os.path.join(self.site, 'images', 'records')
        for name in ('census-1881-leeds-boxed.png', 'census-1881-leeds-BOXED-2.png', 'postbox-photo.png'):
            shutil.copy(os.path.join(rec, 'census-1881-leeds.png'), os.path.join(rec, name))
        self.assets(lambda d: d['assets'].extend([
            {'id': 'boxed', 'file': 'images/records/census-1881-leeds-boxed.png'},
            {'id': 'boxed-upper', 'file': 'images/records/census-1881-leeds-BOXED-2.png'},
            {'id': 'postbox', 'file': 'images/records/postbox-photo.png'}]))
        t = media.derive(self.site, self.cfg())
        self.assertTrue(t['images/records/census-1881-leeds-boxed.png']['bakedHighlight'])
        self.assertTrue(t['images/records/census-1881-leeds-BOXED-2.png']['bakedHighlight'], 'whatever the case of the name')
        self.assertTrue(t['images/records/census-1881-leeds-large-highlighted.png']['bakedHighlight'], 'the older name still counts')
        self.assertNotIn('bakedHighlight', t['images/records/postbox-photo.png'], 'only the whole word boxed, not a name that happens to hold box')
        # a clean file that happens to carry the name: the data says so, and the name no longer decides
        self.assets(lambda d: d['assets'][2].update(bakedHighlight=False))
        t = media.derive(self.site, self.cfg())
        self.assertIs(t['images/records/census-1881-leeds-boxed.png']['bakedHighlight'], False)
        assets, _ = media.public(self.site, self.cfg(), t)
        self.assertFalse(assets['images/records/census-1881-leeds-boxed.png'].get('bakedHighlight'), 'and the browser is not told it is baked')


# ---------------------------------------------------------------------------------------------- the checks
class TestChecks(Case):
    def test_the_fixture_is_clean_but_for_the_baked_warning(self):
        r = self.check()
        self.assertEqual([e for e in r['errors']], [])
        self.assertEqual([w for w in r['warnings'] if 'new painted image' in w], [],
                         'a fixture with no git history is not treated as if its baked file were new')


    def hl(self, d): return d['assets'][0]['highlights'][0]

    def test_a_region_that_runs_off_the_picture(self):
        self.bad(lambda d: self.hl(d)['region'].update(x=0.9, w=0.3), 'runs off the picture')

    def test_a_polygon_point_outside(self):
        self.bad(lambda d: d['assets'][0]['highlights'][1]['region'].update(points=[[0, 0], [1.2, 0], [1, 1]]), 'between 0 and 1')

    def test_a_missing_file_with_highlights_stops_the_build(self):
        self.bad(lambda d: d['assets'][0].update(file='images/records/nowhere.png'), 'is not in the site')

    def test_a_missing_file_without_highlights_is_a_warning(self):
        self.assets(lambda d: d['assets'].append({'id': 'gone', 'file': 'images/gone.png'}))
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertTrue(any('images/gone.png is not in the site' in w for w in r['warnings']))

    def test_an_unknown_person(self):
        self.bad(lambda d: d['assets'][0]['personIds'].append('nobody-at-all'), 'no one with the id nobody-at-all')

    def test_an_unknown_person_in_a_highlight(self):
        self.bad(lambda d: self.hl(d)['supports'].update(personId='nobody-at-all'), 'supports.personId')

    def test_an_unknown_source(self):
        self.bad(lambda d: d['assets'][0]['sourceIds'].append('no-such-source'), 'not in sources.json')

    def test_verified_needs_who_and_how(self):
        self.bad(lambda d: self.hl(d).pop('method'), 'verified needs verifiedBy and method')

    def test_ids_are_unique(self):
        self.bad(lambda d: d['assets'].append(dict(d['assets'][1], file='images/records/marriage-1874.png')), 'the id is used twice')

    def test_a_highlight_needs_a_region_of_a_known_type(self):
        self.bad(lambda d: self.hl(d).update(region={'type': 'circle'}), 'rect or polygon')

    def test_baked_with_overlay_highlights_is_a_warning(self):
        self.assets(lambda d: d['assets'][1].update(highlights=[{'id': 'h', 'region': {'type': 'rect', 'x': 0, 'y': 0, 'w': 0.5, 'h': 0.1}}]))
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertTrue(any('bakedHighlight' in w for w in r['warnings']))

    def test_the_schema_is_checked(self):
        self.bad(lambda d: d['assets'][0].update(type='painting'), 'type')


# ---------------------------------------------------------------------------------------------- the size cap
class TestSizeCap(Case):
    """A region marks the evidence, never the page: one that covers 85% of the picture or more is never drawn, the
    build says which, and nothing stops. The rule runs on every site, with or without data/assets.json."""
    BIG = {'id': 'h-page', 'label': 'The whole page', 'region': {'type': 'rect', 'x': 0.02, 'y': 0.02, 'w': 0.96, 'h': 0.96},
           'verification': 'verified', 'verifiedBy': 'the sample owner', 'method': 'read against the page'}

    def test_the_helper(self):
        rect = lambda w, h: {'type': 'rect', 'x': 0, 'y': 0, 'w': w, 'h': h}
        self.assertAlmostEqual(media.region_area(rect(0.5, 0.2)), 0.1)
        self.assertFalse(media.too_large(rect(0.9, 0.9)), '81% is under the limit')
        self.assertTrue(media.too_large(rect(1, 0.85)), 'the limit itself is too large')
        self.assertTrue(media.too_large(rect(1, 1)))
        tri = {'type': 'polygon', 'points': [[0, 0], [1, 0], [1, 1]]}
        self.assertEqual(media.region_area(tri), 1, 'a polygon is measured by the box around it')
        self.assertTrue(media.too_large(tri))
        for broken in (None, {}, {'type': 'rect', 'x': 0, 'y': 0, 'w': 2, 'h': 2}, {'type': 'circle'}):
            self.assertIsNone(media.region_area(broken))
            self.assertFalse(media.too_large(broken), 'a region that is not usable is a different problem, with its own message')
        self.assertTrue(media.too_large(rect(0.8, 0.8), 0.5), 'a site can set its own limit')

    def test_the_browser_keeps_the_same_number(self):
        import re
        js = read(ROOT, 'engine', 'media-viewer.js')
        m = re.search(r'var MAX_AREA = ([0-9.]+);', js)
        self.assertTrue(m, 'FamilyHighlights keeps the limit in MAX_AREA')
        self.assertEqual(float(m.group(1)), media.HIGHLIGHT_MAX_AREA)

    def test_too_large_is_not_passed_on_and_the_build_says_which(self):
        self.assets(lambda d: d['assets'][0]['highlights'].append(dict(self.BIG)))
        r = self.check()
        self.assertEqual(r['errors'], [], 'a warning, never an error')
        w = [x for x in r['warnings'] if 'h-page' in x]
        self.assertEqual(len(w), 1, r['warnings'])
        for words in ('census-1881-leeds-large', 'h-page', '92%', '85%', 'not drawn'):
            self.assertIn(words, w[0])
        assets, _ = media.public(self.site, self.cfg())
        ids = [h['id'] for h in assets['images/records/census-1881-leeds-large.png']['highlights']]
        self.assertEqual(ids, ['h-thomas', 'h-mary'], 'the others are drawn as before')
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('warning: assets.json census-1881-leeds-large.highlights.h-page', log)
        self.assertNotIn('h-page', read(self.out, 'media-assets.json'))

    def test_a_site_can_set_its_own_limit(self):
        self.config(lambda c: c['media'].update(highlightMaxArea=0.01))
        r = self.check()
        self.assertTrue(any('h-thomas' in w and 'limit is 1%' in w for w in r['warnings']), r['warnings'])
        assets, _ = media.public(self.site, self.cfg())
        ids = [h['id'] for h in assets['images/records/census-1881-leeds-large.png'].get('highlights') or []]
        self.assertNotIn('h-thomas', ids)
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('"maxArea": 0.01', read(self.out, 'site-config.js'), 'the browser is told, for the boxes it draws from people.json')
        self.config(lambda c: c['media'].update(highlightMaxArea=7))
        r = self.check()
        self.assertTrue(any('media.highlightMaxArea' in w for w in r['warnings']), r['warnings'])
        self.assertEqual(media.max_area(self.cfg()), media.HIGHLIGHT_MAX_AREA, 'a number that makes no sense is not used')

    def test_a_site_without_the_setting_has_no_new_key(self):
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertNotIn('"highlights"', read(self.out, 'site-config.js'))

    def test_the_look_of_a_highlight_is_marker_unless_the_site_asks_for_gold(self):
        self.assertEqual(media.HIGHLIGHT_STYLES[0], 'marker', 'the first is the default')
        self.assertEqual(media.highlight_style(self.cfg()), 'marker')
        self.assertEqual(media.browser_highlights(self.cfg()), {}, 'the default is not written down')
        self.config(lambda c: c['media'].update(highlightStyle='gold'))
        self.assertEqual(self.check()['errors'], [])
        self.assertEqual(media.browser_highlights(self.cfg()), {'style': 'gold'})
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('"style": "gold"', read(self.out, 'site-config.js'))
        self.config(lambda c: c['media'].update(highlightStyle='marker'))
        self.assertEqual(media.browser_highlights(self.cfg()), {}, 'marker said aloud is the same as not said')
        self.config(lambda c: c['media'].update(highlightStyle='neon'))
        r = self.check()
        self.assertTrue(any('media.highlightStyle' in w and 'marker, gold' in w for w in r['warnings']), r['warnings'])
        self.assertEqual(media.browser_highlights(self.cfg()), {}, 'a look the engine does not have is said, and not used')
        self.assertEqual(media.highlight_style({'media': {'highlightStyle': 'neon'}}), 'marker')

    def test_the_stylesheet_has_both_looks_and_reads_the_two_variables(self):
        import re
        css = read(ROOT, 'engine', 'media-viewer.css')
        self.assertRegex(css, r'(?m)^:root \{ --fse-hl-line: [^;]+; --fse-hl-fill: [^;]+; --fse-hl-page-line: [^;]+; \}$')
        self.assertRegex(css, r'(?m)^html\.fse-hl-gold \{ --fse-hl-line: [^;]+; --fse-hl-fill: [^;]+; --fse-hl-page-line: [^;]+; \}$')
        self.assertIn('var(--mv-hl-line, var(--fse-hl-line))', css)
        self.assertIn('var(--mv-hl-fill, var(--fse-hl-fill))', css)
        self.assertNotRegex(css, r'(?m)^\s*--mv-hl-(line|fill):', 'the engine never sets the two variables itself: they are a heritage style\'s to set')
        self.assertEqual(len(re.findall(r'non-scaling-stroke', css)), 2, 'in the viewer and on the page, a line never grows with the picture')

    def test_the_box_on_an_occupation_is_checked_with_no_assets_json(self):
        """media.check ran only for a site with data/assets.json. No live site has one, so nothing was checked."""
        os.remove(os.path.join(self.site, 'data', 'assets.json'))
        r = self.check()
        self.assertEqual([w for w in r['warnings'] if 'not drawn' in w], [], 'the sample\'s own box is a small one')
        def whole(by):
            ev = [e for o in by['thomas-hartley']['occupations'] for e in o.get('evidence') or [] if (e.get('image') or {}).get('highlight')]
            self.assertTrue(ev, 'the sample has an occupation with a box on its evidence')
            ev[0]['image']['highlight'] = {'x': 0, 'y': 0, 'w': 1, 'h': 1}
        self.people(whole)
        r = self.check()
        self.assertEqual(r['errors'], [])
        w = [x for x in r['warnings'] if 'not drawn' in x]
        self.assertEqual(len(w), 1, r['warnings'])
        for words in ('thomas-hartley.occupations[', 'image.highlight', 'asset images-records-census-1881-leeds', '100%'):
            self.assertIn(words, w[0])
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('image.highlight (asset images-records-census-1881-leeds)', log)


# ---------------------------------------------------------------------------------------------- the data model
class TestDataModel(Case):
    """highlightsNeeded, highlightNote and recordType on an asset; a region that marks a person says who; not too many."""
    def test_the_new_fields_are_in_the_schema(self):
        self.assets(lambda d: d['assets'][1].update(highlightsNeeded=False, highlightNote='single entry certificate', recordType='certificate'))
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertEqual([w for w in r['warnings'] if 'unknown field' in w], [])
        self.bad(lambda d: d['assets'][1].update(recordType='scroll'), 'recordType')
        self.bad(lambda d: d['assets'][1].update(recordType='census', highlightsNeeded='no'), 'highlightsNeeded')

    def test_no_regions_needed_must_say_why(self):
        self.bad(lambda d: d['assets'][1].update(highlightsNeeded=False), 'highlightNote must say why')
        self.bad(lambda d: d['assets'][1].update(highlightsNeeded=False, highlightNote='   '), 'highlightNote must say why')
        self.assets(lambda d: d['assets'][1].update(highlightNote='letter, the whole page is relevant'))
        self.assertEqual(self.check()['errors'], [])

    def test_no_regions_needed_but_regions_given_is_a_warning(self):
        self.assets(lambda d: d['assets'][0].update(highlightsNeeded=False, highlightNote='single entry'))
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertTrue(any('census-1881-leeds-large' in w and 'needs no regions' in w for w in r['warnings']), r['warnings'])

    def test_the_researchers_fields_never_reach_the_browser(self):
        self.assets(lambda d: d['assets'][1].update(highlightsNeeded=False, highlightNote='single entry certificate', recordType='certificate'))
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        table = read(self.out, 'media-assets.json')
        for word in ('highlightsNeeded', 'highlightNote', 'single entry certificate', 'recordType'):
            self.assertNotIn(word, table)

    def test_a_region_that_marks_a_person_says_who(self):
        def fn(d):
            d['assets'][0]['highlights'] += [
                {'id': 'h-field', 'label': 'Line 9', 'region': {'type': 'rect', 'x': 0.1, 'y': 0.6, 'w': 0.5, 'h': 0.03}, 'supports': {'field': 'occupation'}},
                {'id': 'h-named', 'label': 'Thomas Härtley, head', 'region': {'type': 'rect', 'x': 0.1, 'y': 0.64, 'w': 0.5, 'h': 0.03}},
                {'id': 'h-words', 'label': 'Line 11', 'transcription': 'HARTLEY, Mary A.', 'region': {'type': 'rect', 'x': 0.1, 'y': 0.68, 'w': 0.5, 'h': 0.03}},
                {'id': 'h-stamp', 'label': 'The registrar\'s stamp', 'region': {'type': 'rect', 'x': 0.8, 'y': 0.05, 'w': 0.1, 'h': 0.05}},
                {'id': 'h-partly', 'label': 'Chartley Street', 'region': {'type': 'rect', 'x': 0.1, 'y': 0.8, 'w': 0.3, 'h': 0.03}}]
        self.assets(fn)
        r = self.check()
        self.assertEqual(r['errors'], [])
        w = [x for x in r['warnings'] if 'supports.personId' in x]
        named = sorted(x.split('.highlights.')[1].split(':')[0] for x in w)
        self.assertEqual(named, ['h-field', 'h-named', 'h-words'], w)
        self.assertNotIn('h-thomas', ' '.join(w), 'a region that says who is fine')
        for x in w:
            self.assertNotIn('Hartley', x, 'ids only: no name in a warning')
            self.assertNotIn('Härtley', x)

    def test_more_than_eight_regions_on_one_picture_is_a_warning(self):
        def fn(n):
            def go(d):
                d['assets'][0]['highlights'] = [{'id': 'r%d' % i, 'label': 'Line %d' % i, 'region': {'type': 'rect', 'x': 0.1, 'y': 0.05 + i * 0.04, 'w': 0.5, 'h': 0.03}} for i in range(n)]
            return go
        self.assets(fn(media.MAX_REGIONS))
        self.assertEqual([w for w in self.check()['warnings'] if 'regions on one picture' in w], [])
        self.assets(fn(media.MAX_REGIONS + 1))
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertEqual(len([w for w in r['warnings'] if '9 regions on one picture' in w and 'census-1881-leeds-large' in w]), 1, r['warnings'])

    def test_regions_on_a_photograph_or_a_record_about_a_living_person_are_named(self):
        r = self.check()
        w = [x for x in r['warnings'] if 'living person' in x]
        self.assertEqual(len(w), 1, r['warnings'])
        self.assertIn('susan-hartley', w[0])
        self.assertNotIn('Susan', w[0], 'the id, never the name')
        self.assets(lambda d: d['assets'][0].update(type='photo'))
        self.assertTrue(any('a photograph has no regions' in x for x in self.check()['warnings']))

    def test_the_kind_of_record(self):
        src = {'c': {'type': 'Census'}, 'm': {'type': 'passenger manifest'}, 'r': {'type': 'civil register'}, 'b': {'type': 'burial register'}, 'v': {'type': 'vital record'},
               'd': {'type': 'draft card'}, 'e': {'type': 'electoral register'}, 'n': {'type': 'obituary'}, 'g': {'type': 'headstone'}, 'f': {'type': 'family document'},
               'p': {'type': 'photograph'}, 'w': {'type': 'web'}, 'i': {'type': 'death index'}}
        kind = lambda a: media.record_type(a, src)
        for sid, want in (('c', 'census'), ('m', 'manifest'), ('r', 'register'), ('b', 'register'), ('v', 'certificate'), ('d', 'service'), ('e', 'directory'),
                          ('n', 'newspaper'), ('g', 'memorial'), ('f', 'papers'), ('p', 'photo'), ('w', 'other'), ('i', 'register')):
            self.assertEqual(kind({'file': 'a.jpg', 'sourceIds': [sid]}), want, sid)
        self.assertEqual(kind({'file': 'a.jpg', 'type': 'photo', 'sourceIds': ['c']}), 'photo', 'a photograph is a photograph whatever it is filed under')
        self.assertEqual(kind({'file': 'a.jpg', 'type': 'clipping'}), 'newspaper')
        self.assertEqual(kind({'file': 'images/1881-census-leeds.jpg'}), 'census', 'with no source, the name of the file')
        self.assertEqual(kind({'file': 'a.jpg', 'title': 'Marriage certificate, 1874'}), 'certificate', 'or its title')
        self.assertEqual(kind({'file': 'scan-0042.jpg'}), 'other', 'nothing to go on is other, never a made-up kind')
        self.assertEqual(kind({'file': 'a.jpg', 'sourceIds': ['c'], 'recordType': 'directory'}), 'directory', 'what the asset says wins')
        self.assertEqual(kind({'file': 'a.jpg', 'sourceIds': ['c'], 'recordType': 'scroll'}), 'census', 'an unknown kind is not used')
        for k in set(kind({'file': 'a.jpg', 'sourceIds': [s]}) for s in src):
            self.assertIn(k, media.RECORD_TYPES)
        schema = json.loads(read(ROOT, 'schema', 'family-data.schema.json'))
        self.assertEqual(tuple(schema['$defs']['asset']['properties']['recordType']['enum']), media.RECORD_TYPES, 'the schema and the build keep one list')


# ---------------------------------------------------------------------------------------------- what the browser gets
class TestPublic(Case):
    def test_only_verified_highlights_and_never_on_a_living_person(self):
        assets, report = media.public(self.site, self.cfg())
        a = assets['images/records/census-1881-leeds-large.png']
        self.assertEqual([h['id'] for h in a['highlights']], ['h-thomas', 'h-mary'])
        by = {h['id']: h for h in a['highlights']}
        self.assertEqual(by['h-thomas'].get('translation'), 'Thomas Hartley, head of the household, aged 30, a wool merchant', 'a translation of the words reaches the viewer')
        self.assertNotIn('translation', by['h-mary'], 'and a region without one has none')
        self.assertEqual(sorted(i['highlight'] for i in report['awaiting']), ['h-disputed', 'h-unchecked'])
        self.assertEqual([i['highlight'] for i in report['withheld']], ['h-living'])
        for h in a['highlights']:
            self.assertNotIn('verifiedBy', h)
            self.assertNotIn('verification', h)

    def test_a_living_person_by_name_only(self):
        assets, _ = media.public(self.site, self.cfg())
        people = {p['id']: p for p in assets['images/records/census-1881-leeds-large.png']['people']}
        self.assertEqual(set(people['susan-hartley']), {'id', 'name', 'living', 'tree'})
        self.assertIn('born', people['thomas-hartley'])

    def test_a_hidden_person_is_not_named(self):
        def fn(d): d['assets'][0]['personIds'].append('auguste-de-moreau')          # in the hidden "legend" region
        self.assets(fn)
        assets, _ = media.public(self.site, self.cfg())
        self.assertNotIn('auguste-de-moreau', [p['id'] for p in assets['images/records/census-1881-leeds-large.png']['people']])

    def test_no_highlights_on_a_baked_image_or_a_photograph(self):
        self.assets(lambda d: d['assets'][1].update(highlights=[{'id': 'h', 'region': {'type': 'rect', 'x': 0, 'y': 0, 'w': 0.5, 'h': 0.1}, 'verification': 'verified', 'verifiedBy': 'a', 'method': 'b'}]))
        assets, report = media.public(self.site, self.cfg())
        self.assertNotIn('highlights', assets['images/records/census-1881-leeds-large-highlighted.png'])
        self.assertEqual(len(report['baked']), 1)
        self.assets(lambda d: d['assets'][0].update(type='photo'))
        assets, _ = media.public(self.site, self.cfg())
        self.assertNotIn('highlights', assets['images/records/census-1881-leeds-large.png'])

    def test_the_review_report_is_in_the_build_log(self):
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('media: 2 regions awaiting review', log)
        self.assertIn('census-1881-leeds-large h-unchecked  (unchecked)', log)
        self.assertIn('census-1881-leeds-large h-living  (supports susan-hartley)', log)
        self.assertNotIn('A line not yet checked', log, 'a label is the site\'s own words and may hold a name: the log has ids only')


# ---------------------------------------------------------------------------------------------- the missing highlights report
class TestMissingReport(Case):
    """Every document picture has verified regions or a reason. The build lists the ones with neither, by kind of
    record, as a warning and never as an error; with ids and file names, and no one's name."""
    def report(self):
        return media.public(self.site, self.cfg())[1]

    def missing(self):
        return sorted(i['asset'] for i in self.report()['missing'])

    def test_every_document_is_in_exactly_one_place(self):
        r = self.report()
        self.assertEqual(r['documents'], 5)
        self.assertEqual(r['photos'], 3, 'photographs never get regions, so they are never missing any')
        self.assertEqual(r['done'], 1, 'the large census page has verified regions')
        self.assertEqual([i['asset'] for i in r['bakedFiles']], ['census-1881-leeds-large-highlighted'])
        self.assertEqual(self.missing(), ['images-records-census-1881-leeds', 'images-records-marriage-1874', 'images-records-passenger-list-1899'])
        self.assertEqual(r['documents'], r['done'] + r['notNeeded'] + len(r['bakedFiles']) + len(r['living']) + len(r['missing']))
        self.assertEqual({i['asset']: i['kind'] for i in r['missing']},
                         {'images-records-census-1881-leeds': 'census', 'images-records-marriage-1874': 'register', 'images-records-passenger-list-1899': 'manifest'})

    def test_a_reason_takes_a_document_off_the_list(self):
        self.assets(lambda d: d['assets'].append({'id': 'marriage-1874', 'file': 'images/records/marriage-1874.png', 'highlightsNeeded': False, 'highlightNote': 'single entry certificate'}))
        r = self.report()
        self.assertNotIn('marriage-1874', self.missing())
        self.assertEqual(len(r['missing']), 2)
        self.assertEqual(r['notNeeded'], 1)
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertNotIn('marriage-1874', log)
        self.assertIn('1 flagged as needing none', log)

    def test_a_reason_with_no_words_does_not_count(self):
        self.assets(lambda d: d['assets'].append({'id': 'marriage-1874', 'file': 'images/records/marriage-1874.png', 'highlightsNeeded': False}))
        self.assertIn('marriage-1874', self.missing())

    def test_verified_regions_take_a_document_off_the_list_and_unchecked_ones_do_not(self):
        region = {'type': 'rect', 'x': 0.1, 'y': 0.3, 'w': 0.6, 'h': 0.1}
        self.assets(lambda d: d['assets'].append({'id': 'passenger-list', 'file': 'images/records/passenger-list-1899.png', 'highlights': [{'id': 'p1', 'label': 'Line 14', 'region': region}]}))
        r = self.report()
        item = [i for i in r['missing'] if i['asset'] == 'passenger-list'][0]
        self.assertEqual(item['waiting'], 1)
        self.assertIn('passenger-list  images/records/passenger-list-1899.png  (1 region waiting for approval)', '\n'.join(media.report_lines(r)))
        self.assets(lambda d: d['assets'][-1]['highlights'][0].update(verification='verified', verifiedBy='the sample owner', method='read against the page'))
        self.assertNotIn('passenger-list', self.missing())
        # a verified region that is never drawn (it covers the page) is not a region the document has
        self.assets(lambda d: d['assets'][-1]['highlights'][0].update(region={'type': 'rect', 'x': 0, 'y': 0, 'w': 1, 'h': 1}))
        self.assertIn('passenger-list', self.missing())

    def test_a_record_about_a_living_person_is_not_asked_for_regions(self):
        self.assets(lambda d: d['assets'][0].update(highlights=[]))
        r = self.report()
        self.assertEqual([(i['asset'], i['people']) for i in r['living']], [('census-1881-leeds-large', ['susan-hartley'])])
        self.assertNotIn('census-1881-leeds-large', self.missing())

    def test_a_photograph_and_a_file_that_is_not_a_picture_are_not_documents(self):
        def fn(d):
            d['assets'].append({'id': 'a-pdf', 'file': 'images/records/passenger-list-1899.pdf', 'type': 'document'})
            d['assets'].append({'id': 'a-photo', 'file': 'images/records/marriage-1874.png', 'type': 'photo'})
        self.assets(fn)
        r = self.report()
        self.assertNotIn('a-pdf', self.missing())
        self.assertNotIn('a-photo', self.missing())
        self.assertEqual(r['photos'], 4)

    def test_it_runs_with_no_assets_json_and_with_the_viewer_off(self):
        for on in (True, False):
            site = media_fixtures.make(os.path.join(self.tmp, 'bare-%s' % on), on=on, assets=False)
            out = os.path.join(self.tmp, 'bare-out-%s' % on)
            code, log = build(site, out)
            self.assertEqual(code, 0, log)
            self.assertIn('warning: media: 3 document pictures have neither verified regions nor "highlightsNeeded": false', log)
            # (the picture with boxes in its pixels is on no person and no source here, so it is not an asset at all)
            self.assertIn('note: media: highlights on 4 document pictures (3 photographs not counted): 0 with verified regions, 0 flagged as needing none, 0 with boxes in the pixels, 1 about a living person, 3 with neither regions nor a reason', log)
            self.assertIn('by kind of record (census 1, manifest 1, register 1):', log)
            self.assertIn('note:     images-records-marriage-1874  images/records/marriage-1874.png', log)
            self.assertIn('note:     images-records-census-1881-leeds-large  images/records/census-1881-leeds-large.png  (susan-hartley)', log)

    def test_a_baked_picture_is_listed_apart(self):
        lines = media.report_lines(self.report())
        at = [i for i, l in enumerate(lines) if 'with boxes in the pixels, clean original needed' in l]
        self.assertEqual(len(at), 1, lines)
        self.assertEqual(lines[at[0] + 1].strip(), 'census-1881-leeds-large-highlighted  images/records/census-1881-leeds-large-highlighted.png  (census)  clean original needed')

    def test_counts_first_then_items(self):
        lines = media.report_lines(self.report())
        self.assertTrue(lines[0].startswith('media: highlights on 5 document pictures'), lines[0])
        self.assertTrue(lines[1].startswith('media: 3 document pictures with neither'), lines[1])
        self.assertIn('census 1, manifest 1, register 1', lines[1])
        kinds = [l.strip().rstrip(':') for l in lines if l.startswith('  ') and not l.startswith('    ')]
        self.assertEqual(kinds, ['census', 'manifest', 'register'], 'grouped by kind of record, in the order of the list of kinds')

    def test_no_name_of_anyone_is_in_the_report_or_the_log(self):
        """Ids and file names only. The fixture has a living person (Susan Hartley) on a record with a region about her."""
        people = json.loads(read(self.site, 'data', 'people.json'))['people']
        names = set()
        for p in people:
            for n in (p.get('displayName'), p.get('givenNames'), p.get('surname')):
                for part in str(n or '').split(' '):
                    if len(part) > 2: names.add(part)
        self.assertIn('Susan', names)
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        report = [l for l in log.splitlines() if 'media:' in l or l.startswith('note:   ') or 'assets.json' in l]
        self.assertTrue(len(report) > 8, log)
        for line in report:
            for n in names:
                self.assertNotRegex(line, r'(?<![a-z-])%s(?![a-z-])' % n, 'a name in the build log: ' + line)

    def test_it_is_a_warning_and_never_an_error(self):
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertEqual(len([w for w in r['warnings'] if 'neither verified regions nor' in w]), 1)
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)

    def test_nothing_is_said_when_nothing_is_missing(self):
        def fn(d):
            for i, f in enumerate(('census-1881-leeds.png', 'marriage-1874.png', 'passenger-list-1899.png')):
                d['assets'].append({'id': 'n%d' % i, 'file': 'images/records/' + f, 'highlightsNeeded': False, 'highlightNote': 'single entry'})
        self.assets(fn)
        self.assertEqual([w for w in self.check()['warnings'] if 'neither verified regions nor' in w], [])
        self.assertIsNone(media.missing_warning(self.report()))

    def test_the_command_line_prints_the_same_report(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'media.py'), '--site', self.site], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip().splitlines(), media.report_lines(self.report()))



# ---------------------------------------------------------------------------------------------- the owner's switch, and the row on the Settings page
class TestSwitchAndSettingsRow(Case):
    """media.highlights: false switches every highlight off for a site. The visitor's own choice has a row on the
    Settings page, only on a site that draws at least one box."""
    ROW = 'name="highlights"'

    def settings_page(self, site=None, out=None):
        code, log = build(site or self.site, out or self.out)
        self.assertEqual(code, 0, log)
        return read(out or self.out, 'settings.html'), log

    def no_occupation_box(self, site):
        def strip(by):
            for p in by.values():
                for o in p.get('occupations') or []:
                    for e in o.get('evidence') or []:
                        if isinstance(e.get('image'), dict): e['image'].pop('highlight', None)
        self.people(strip, site)

    def test_the_row_is_there_when_the_viewer_draws_a_region(self):
        page, _ = self.settings_page()
        self.assertIn(self.ROW, page)
        self.assertIn('data-stg-highlights', page)
        self.assertIn('Highlights on records', page)
        self.assertIn('id="stg-highlights-on"', page)
        self.assertIn('id="stg-highlights-off"', page)
        self.assertIn('text size, motion, highlights and language', page, 'the reset says what it resets')
        self.assertLess(page.index('id="appearance"'), page.index(self.ROW))
        self.assertLess(page.index(self.ROW), page.index('id="privacy"'), 'under Appearance')

    def test_no_row_on_a_site_with_no_box_to_turn_off(self):
        site = media_fixtures.plain(os.path.join(self.tmp, 'plain'))
        self.no_occupation_box(site)
        page, _ = self.settings_page(site, os.path.join(self.tmp, 'plain-out'))
        self.assertNotIn(self.ROW, page)
        self.assertNotIn('highlights', page.lower(), 'the page says nothing about them, as before')
        self.assertIn('text size, motion and language', page)

    def test_the_box_on_an_occupation_is_enough_for_the_row(self):
        site = media_fixtures.plain(os.path.join(self.tmp, 'plain'))
        page, _ = self.settings_page(site, os.path.join(self.tmp, 'plain-out'))
        self.assertIn(self.ROW, page, 'the sample has a box on the evidence of an occupation')

    def test_regions_the_viewer_does_not_draw_are_not_enough(self):
        self.config(lambda c: c.pop('media'))           # the viewer off: the table is not published, so nothing is drawn from it
        self.no_occupation_box(self.site)
        page, _ = self.settings_page()
        self.assertNotIn(self.ROW, page)

    def test_only_unverified_regions_are_not_enough(self):
        def unverify(d):
            for h in d['assets'][0]['highlights']: h['verification'] = 'unchecked'
        self.assets(unverify)
        self.no_occupation_box(self.site)
        page, _ = self.settings_page()
        self.assertNotIn(self.ROW, page)

    def test_the_owner_can_switch_every_highlight_off(self):
        self.assertTrue(media.highlights_on(self.cfg()))
        self.assertTrue(any('neither verified regions' in w for w in self.check()['warnings']), 'the fixture has documents with neither')
        self.config(lambda c: c['media'].update(highlights=False))
        self.assertFalse(media.highlights_on(self.cfg()))
        self.assertEqual(media.browser_highlights(self.cfg()), {'off': True})
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertFalse(any('neither verified regions' in w for w in r['warnings']), 'a site with highlights off is not asked for regions')
        page, log = self.settings_page()
        self.assertNotIn(self.ROW, page, 'nothing for a visitor to choose')
        self.assertIn('"off": true', read(self.out, 'site-config.js'), 'the browser is told')
        self.assertIn('highlights are switched off for this site', log)
        self.assertNotIn('with neither regions nor a reason', log)
        table = json.loads(read(self.out, 'media-assets.json'))['assets']
        self.assertEqual([h['id'] for h in table['images/records/census-1881-leeds-large.png']['highlights']], ['h-thomas', 'h-mary'],
                         'the verified findings are still listed in words; it is the drawing that is off')

    def test_true_or_missing_is_the_same(self):
        self.config(lambda c: c['media'].update(highlights=True))
        self.assertEqual(self.check()['errors'], [])
        self.assertEqual(media.browser_highlights(self.cfg()), {})
        self.assertTrue(media.highlights_on({}))
        self.assertTrue(media.highlights_on({'media': {'viewer': True}}))
        self.assertTrue(media.highlights_on(None))

    def test_the_occupation_box_has_the_same_two_looks(self):
        import re
        viewer, occ = read(ROOT, 'engine', 'media-viewer.css'), read(ROOT, 'engine', 'occupations.css')
        for start in (':root { --fse-hl-line:', 'html.fse-hl-gold { --fse-hl-line:'):
            a = [l for l in viewer.split('\n') if l.startswith(start)]
            b = [l for l in occ.split('\n') if l.startswith(start)]
            self.assertEqual(len(a), 1, start)
            self.assertEqual(a, b, 'occupations.css carries the same rule as media-viewer.css')
        box = re.search(r'(?m)^\.occ-hl \{[^}]*\}', occ).group(0)
        self.assertIn('var(--mv-hl-line, var(--fse-hl-page-line))', box)
        self.assertIn('var(--mv-hl-fill, var(--fse-hl-fill))', box)
        self.assertIn('html.fse-hl-off .occ-hl', occ, 'and follows the visitor\'s choice')



# ---------------------------------------------------------------------------------------------- a clean original, always switchable
class TestCleanOriginalRule(Case):
    """Every document image is the clean original. A new painted image is a warning; an existing baked file keeps
    working and is listed as needing a clean original. The build never fails for this."""
    BAKED = 'images/records/census-1881-leeds-large-highlighted.png'

    def test_a_new_painted_image_is_a_warning(self):
        report = media.public(self.site, self.cfg())[1]
        w = media.baked_warnings(self.site, report, on_base=set())
        self.assertEqual(w, ['media: census-1881-leeds-large-highlighted  %s  is a new painted image, clean original required' % self.BAKED])
        errs, warns = media.check(self.site, self.cfg(), on_base=set())
        self.assertEqual(errs, [])
        self.assertIn(w[0], warns)

    def test_a_baked_image_already_on_the_base_is_not_a_new_warning(self):
        report = media.public(self.site, self.cfg())[1]
        self.assertEqual(media.baked_warnings(self.site, report, on_base={self.BAKED}), [])
        errs, warns = media.check(self.site, self.cfg(), on_base={self.BAKED})
        self.assertEqual(errs, [])
        self.assertEqual([x for x in warns if 'new painted image' in x], [])

    def test_without_a_merge_base_there_is_no_new_painted_warning(self):
        report = media.public(self.site, self.cfg())[1]
        self.assertEqual(media.baked_warnings(self.site, report), [], 'the fixture is not a git repository')
        self.assertIsNone(media.paths_on_base(self.site, [self.BAKED]))

    def test_a_name_that_is_only_baked_counts_too(self):
        rec = os.path.join(self.site, 'images', 'records')
        shutil.copy(os.path.join(rec, 'census-1881-leeds.png'), os.path.join(rec, 'marriage-1874-boxed.png'))
        self.assets(lambda d: d['assets'].append({'id': 'marriage-boxed', 'file': 'images/records/marriage-1874-boxed.png'}))
        report = media.public(self.site, self.cfg())[1]
        files = {i['file'] for i in report['bakedFiles']}
        self.assertIn('images/records/marriage-1874-boxed.png', files)
        w = media.baked_warnings(self.site, report, on_base={self.BAKED})
        self.assertEqual(len(w), 1, w)
        self.assertIn('marriage-boxed', w[0])
        self.assertIn('new painted image, clean original required', w[0])

    def git(self, cwd, *args):
        env = os.environ.copy()
        env.update(GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='test@example.com',
                   GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='test@example.com',
                   GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null')
        subprocess.run(['git', '-C', cwd, '-c', 'init.defaultBranch=main'] + list(args), check=True, env=env, capture_output=True)

    def test_git_warns_only_for_a_file_not_on_main(self):
        site = self.site
        self.git(site, 'init')
        self.git(site, 'checkout', '-B', 'main')
        self.git(site, 'add', 'site.config.json', 'data', 'images/records/census-1881-leeds-large-highlighted.png')
        self.git(site, 'commit', '-m', 'base')
        rec = os.path.join(site, 'images', 'records')
        shutil.copy(os.path.join(rec, 'census-1881-leeds.png'), os.path.join(rec, 'page-highlighted.png'))
        self.assets(lambda d: d['assets'].append({'id': 'page-highlighted', 'file': 'images/records/page-highlighted.png'}))
        self.git(site, 'checkout', '-b', 'add-painted')
        self.git(site, 'add', 'data/assets.json', 'images/records/page-highlighted.png')
        self.git(site, 'commit', '-m', 'a new painted image')
        report = media.public(site, self.cfg())[1]
        w = media.baked_warnings(site, report)
        self.assertEqual(w, ['media: page-highlighted  images/records/page-highlighted.png  is a new painted image, clean original required'], w)
        self.assertEqual(media.baked_warnings(site, report, env={'FSE_MEDIA_BASE': media.merge_base(site)}), w)
        # on main itself, the existing baked file is not new
        self.git(site, 'checkout', 'main')
        # assets.json on main has only the original baked file
        report = media.public(site, self.cfg())[1]
        self.assertEqual(media.baked_warnings(site, report), [])

    def test_it_is_a_warning_and_never_an_error_in_the_build(self):
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('clean original needed', log)
        self.assertNotIn('new painted image', log, 'the fixture has no merge base, so the baked file is not called new')


# ---------------------------------------------------------------------------------------------- the rule, written down
class TestTheRule(unittest.TestCase):
    """The rule for highlights is in two places a researcher reads: the guide, and the engine's CLAUDE.md."""
    HEADS = ('Every document gets regions or a reason.', 'Box the evidence, never the page.', 'Clean file, regions in data.',
             'Placed, checked, then approved.', 'People.')

    def rule(self):
        doc = read(ROOT, 'docs', 'archival-media.md')
        start, end = '<!-- the rule: start -->', '<!-- the rule: end -->'
        self.assertEqual((doc.count(start), doc.count(end)), (1, 1))
        return doc[doc.index(start) + len(start):doc.index(end)].strip()

    def test_the_guide_has_the_five_paragraphs_under_the_rules_for_the_researcher(self):
        doc, rule = read(ROOT, 'docs', 'archival-media.md'), self.rule()
        paragraphs = [p for p in rule.split('\n\n') if p.strip()]
        self.assertEqual(len(paragraphs), 5)
        for p, head in zip(paragraphs, self.HEADS):
            self.assertTrue(p.startswith('**%s**' % head), p[:60])
        self.assertLess(doc.index('## Highlights: the rules for the researcher'), doc.index('<!-- the rule: start -->'))
        self.assertLess(doc.index('<!-- the rule: end -->'), doc.index('## The handoff'))

    def test_claude_md_has_the_same_words(self):
        claude = read(ROOT, 'CLAUDE.md')
        self.assertIn(self.rule(), claude, 'the rule in CLAUDE.md and in docs/archival-media.md must be word for word the same')
        self.assertLess(claude.index('## Archival media'), claude.index(self.rule()))

    def test_the_rule_names_what_the_engine_really_has(self):
        rule = self.rule()
        for name in ('highlightsNeeded', 'highlightNote', 'supports.personId', 'verifiedBy', 'method', 'transcription', 'tools/check-highlights.py'):
            self.assertIn(name, rule)
        self.assertTrue(os.path.exists(os.path.join(ROOT, 'tools', 'check-highlights.py')))
        for word in ('highlight', 'boxed'):
            self.assertIn('`%s`' % word, rule)
            self.assertTrue(media.BAKED_NAME.search('page-%s.jpg' % word), word)
        asset = validate.schema('family-data.schema.json')['$defs']['asset']['properties']
        for field in ('highlightsNeeded', 'highlightNote'):
            self.assertIn(field, asset)


# ---------------------------------------------------------------------------------------------- the build
class TestBuild(Case):
    def test_on_writes_the_table_the_settings_and_marks_the_pictures(self):
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        doc = json.loads(read(self.out, 'media-assets.json'))
        self.assertIn('images/records/census-1881-leeds-large.png', doc['assets'])
        self.assertNotIn('h-unchecked', read(self.out, 'media-assets.json'))
        self.assertNotIn('verifiedBy', read(self.out, 'media-assets.json'))
        cfg = read(self.out, 'site-config.js')
        self.assertIn('"media"', cfg)
        self.assertIn('media-assets.json?v=', cfg)
        page = read(self.out, 'archive.html')
        self.assertIn('media-viewer.js', page)
        self.assertIn('media-viewer.css', page)
        self.assertIn('data-asset="census-1881-leeds-large"', page)
        self.assertIn('media-viewer.js', read(self.out, 'map.html'))
        self.assertIn('media-viewer.js', read(self.out, 'story-the-census.html'))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'engine', read(ROOT, 'VERSION').strip(), 'media-selectors.json')))

    def test_off_means_unchanged(self):
        """With media.viewer off, a site builds the same as with no media code at all: no table, no tag, no key.
        Only the tree page loads the viewer (its documents open in it for every site)."""
        off = media_fixtures.make(os.path.join(self.tmp, 'off'), on=False)
        code, log = build(off, self.out)
        self.assertEqual(code, 0, log)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'media-assets.json')))
        self.assertNotIn('"media"', read(self.out, 'site-config.js'))
        for name in ('archive.html', 'index.html', 'story-the-census.html', 'moreau.html'):
            page = read(self.out, name)
            self.assertNotIn('media-viewer', page, name)
            self.assertNotIn('data-asset=', page, name)
        tree = read(self.out, 'family-tree.html')
        self.assertIn('media-viewer.js', tree)
        self.assertNotIn('id="lightbox"', tree, 'the viewer makes its own markup')
        # the map: no stylesheet and no marked picture either. It has the script only on a site whose occupation evidence
        # has a box on its picture (the sample has one), because the rule for that box (FamilyHighlights) is in that script.
        page = read(self.out, 'map.html')
        self.assertNotIn('media-viewer.css', page)
        self.assertNotIn('data-asset=', page)
        self.assertEqual(page.count('media-viewer.js'), 1)
        self.assertLess(page.index('media-viewer.js'), page.index('occupations.js'))

    def test_off_and_no_box_on_any_occupation_leaves_the_map_as_it_was(self):
        off = media_fixtures.make(os.path.join(self.tmp, 'off'), on=False)
        def no_boxes(by):
            for person in by.values():
                for o in person.get('occupations') or []:
                    for e in o.get('evidence') or []:
                        (e.get('image') or {}).pop('highlight', None)
        self.people(no_boxes, off)
        code, log = build(off, self.out)
        self.assertEqual(code, 0, log)
        page = read(self.out, 'map.html')
        self.assertIn('occupations.js', page)
        self.assertNotIn('media-viewer', page)

    def test_off_with_no_assets_json_is_the_same_as_no_media_setting_at_all(self):
        """A site with no media key and no assets.json (the sample without its own archival example) builds every
        page byte for byte as the same site with the viewer switched off by name, so nothing changes for a site that
        has not opted in."""
        a, b = os.path.join(self.tmp, 'a'), os.path.join(self.tmp, 'b')
        s1 = media_fixtures.plain(os.path.join(self.tmp, 's1'))
        self.assertNotIn('media', json.loads(read(s1, 'site.config.json')))
        self.assertFalse(os.path.exists(os.path.join(s1, 'data', 'assets.json')))
        code, log = build(s1, a)
        self.assertEqual(code, 0, log)
        s2 = media_fixtures.plain(os.path.join(self.tmp, 's2'))
        self.config(lambda c: c.update(media={'viewer': False}), s2)
        code, log = build(s2, b)
        self.assertEqual(code, 0, log)
        diff = []
        def walk(d):
            cmp = filecmp.dircmp(os.path.join(a, d), os.path.join(b, d))
            diff.extend(os.path.join(d, x) for x in cmp.diff_files + cmp.left_only + cmp.right_only)
            for sub in cmp.common_dirs: walk(os.path.join(d, sub))
        walk('')
        self.assertEqual([x for x in diff if x not in ('engine-build.json',)], [])


# ---------------------------------------------------------------------------------------------- the rest
class TestRest(Case):
    def test_the_selectors_are_one_list(self):
        s = media.selectors()
        for c in ('a.record-link', 'figure.record', '.document-image', 'figure.figure', '.gallery-link', '.tl-thumb-link', '.cp-text'):
            self.assertIn(c, s['containers'])
        self.assertTrue(any('data-archival' in x for x in s['images']))
        self.assertIn('[data-archival="false"]', s['never'])
        js = read(ROOT, 'engine', 'media-viewer.js')
        self.assertNotIn('record-link', js.split('// ------------------------------------------------------------------ the site\'s pages')[1].split('function itemFrom')[0],
                         'the browser takes the list from the build, it does not keep its own')

    def test_every_viewer_word_in_english_and_german(self):
        import re
        en = json.load(open(os.path.join(ROOT, 'engine', 'i18n', 'en.json')))
        de = json.load(open(os.path.join(ROOT, 'engine', 'i18n', 'de.json')))
        used = set(re.findall(r"I\.t\('(media\.[a-zA-Z]+)'", read(ROOT, 'engine', 'media-viewer.js')))
        self.assertTrue(used)
        for k in used:
            self.assertIn(k, en, k)
            self.assertIn(k, de, k)
        for k in [k for k in en if k.startswith('media.')]:
            for d in (en, de):
                self.assertNotIn(chr(0x2014), d[k]); self.assertNotIn(chr(0x2013), d[k])

    def test_the_suggestion_tool_writes_only_its_file(self):
        before = {f: read(self.site, 'data', f) for f in os.listdir(os.path.join(self.site, 'data'))}
        out = os.path.join(self.tmp, 'suggest.json')
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'suggest-highlights.py'), '--site', self.site, '--out', out, '--no-ocr'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        after = {f: read(self.site, 'data', f) for f in os.listdir(os.path.join(self.site, 'data'))}
        self.assertEqual(before, after, 'no data file is touched')
        doc = json.load(open(out))
        for s in doc['suggestions']:
            self.assertNotIn('susan-hartley', s['people'], 'no living person')
            for h in s['highlights']:
                self.assertEqual(h['verification'], 'unchecked')
        self.assertTrue(all(not s['highlights'] for s in doc['suggestions']), 'without OCR no box is guessed')

    def test_the_suggestions_are_never_published(self):
        with open(os.path.join(self.site, 'highlights.suggestions.json'), 'w') as f: f.write('{}')
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'highlights.suggestions.json')))


if __name__ == '__main__':
    unittest.main()
