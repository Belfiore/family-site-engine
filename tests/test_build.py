#!/usr/bin/env python3
"""Checks for the build, the data checker and the migration, run against the sample site.

    python3 tests/test_build.py          (needs only Python 3.9 or later)

Each check builds a copy of the sample site in a temporary folder, so the sample itself is never changed.
"""
import copy, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, 'sample')
sys.path.insert(0, os.path.join(ROOT, 'build'))
import build_site, chat_index, migrate, sitecfg, validate  # noqa: E402

VERSION = open(os.path.join(ROOT, 'VERSION')).read().strip()
BASE = 'engine/%s/' % VERSION


def run_build(site, out):
    """Build quietly; the exit code and what it printed."""
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out],
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class SampleCopy:
    """A throwaway copy of the sample site, with its settings or data changed for one check."""
    def __init__(self, tmp):
        self.dir = os.path.join(tmp, 'site')
        shutil.copytree(SAMPLE, self.dir)

    def path(self, *p):
        return os.path.join(self.dir, *p)

    def edit_json(self, rel, fn):
        p = self.path(rel)
        with open(p, encoding='utf-8') as f: doc = json.load(f)
        fn(doc)
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f, ensure_ascii=False, indent=1)

    def person(self, doc, pid):
        return next(p for p in doc['people'] if p['id'] == pid)


def read(path):
    with open(path, encoding='utf-8') as f: return f.read()


def jload(path):
    with open(path, encoding='utf-8') as f: return json.load(f)


DASHES = re.compile('[%s%s]' % (chr(0x2013), chr(0x2014)))   # en and em dash
NAV_RE = re.compile(r'<nav\b[^>]*\bclass="main-nav"[^>]*>.*?</nav>', re.S)


class TestBuiltSample(unittest.TestCase):
    """The sample, built once, and what the build made from it."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, '_site')
        code, cls.log = run_build(SAMPLE, cls.out)
        assert code == 0, cls.log
        cls.pages = {n: read(os.path.join(cls.out, n)) for n in os.listdir(cls.out) if n.endswith('.html')}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_sample_data_is_clean(self):
        cfg = sitecfg.load(SAMPLE)
        a, b = validate.check_config(cfg), validate.validate_site(SAMPLE, cfg)
        self.assertEqual(a['errors'] + b['errors'], [])
        self.assertEqual(a['warnings'] + b['warnings'], [], 'the sample should have no warnings either')

    def test_engine_and_settings_are_in_place(self):
        for f in ('tree-canvas.js', 'map-ui.js', 'stuart.js', 'nav.js', 'nav.css', 'tokens.css', 'vendor/maplibre-gl-5.24.1/maplibre-gl.js'):
            self.assertTrue(os.path.exists(os.path.join(self.out, BASE, f)), f)
        info = jload(os.path.join(self.out, 'engine-build.json'))
        self.assertEqual(info['engine'], VERSION)
        self.assertEqual(sorted(info['enginePages']), ['ask.html', 'family-tree.html', 'map.html', 'settings.html'])
        self.assertEqual(sorted(info['sitePages']), ['index.html', 'moreau.html'])
        js = read(os.path.join(self.out, 'site-config.js'))
        settings = json.loads(js[js.index('=') + 1:].strip().rstrip(';'))
        self.assertEqual(settings['engine'], {'version': VERSION, 'base': BASE})
        for k in ('people', 'sources', 'places'):
            self.assertRegex(settings['data'][k], r'^data/%s\.json\?v=[0-9a-f]{10}$' % k)
        self.assertTrue(os.path.exists(os.path.join(self.out, settings['archive'])))
        self.assertEqual([a['id'] for a in settings['stuart']['anchors']], ['arthur-hartley', 'marguerite-moreau'])
        self.assertIn('--gold: #8a6a2f;', read(os.path.join(self.out, 'site-theme.css')))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'site.config.json')), 'the settings file is not published')
        self.assertFalse(os.path.exists(os.path.join(self.out, 'README.md')), 'publish.exclude is honoured')

    def test_one_navigation_bar_everywhere(self):
        bars = {}
        for name, html in self.pages.items():
            navs = NAV_RE.findall(html)
            self.assertEqual(len(navs), 1, '%s has %d navigation bars' % (name, len(navs)))
            lit = re.findall(r'<a href="([^"]+)" class="active" aria-current="page">', navs[0])
            lit += re.findall(r'<a class="nav-settings active" href="([^"]+)" aria-current="page">', navs[0])     # the gear lights on Settings
            self.assertEqual(lit, [name], '%s lights %s' % (name, lit))
            bars[name] = navs[0].replace(' class="active" aria-current="page"', '').replace('nav-settings active" href="settings.html" aria-current="page"', 'nav-settings" href="settings.html"')
        self.assertEqual(len(set(bars.values())), 1, 'the bar differs between pages')
        self.assertIn('aria-controls="navLinks"', next(iter(bars.values())))

    def test_every_local_link_and_file_resolves(self):
        missing = []
        for name, html in self.pages.items():
            for attr, url in re.findall(r'\b(href|src)="([^"]+)"', html):
                f = validate.local_page(url)
                if f and not os.path.exists(os.path.join(self.out, f)):
                    missing.append('%s: %s' % (name, url))
        self.assertEqual(missing, [])

    def test_engine_files_load_only_from_the_versioned_folder(self):
        names = pages_engine_names()
        stray = []
        for name, html in self.pages.items():
            for url in re.findall(r'\b(?:href|src)="([^"]+)"', html):
                f = url.split('?')[0]
                if os.path.basename(f) in names and not f.startswith(BASE): stray.append('%s: %s' % (name, url))
        self.assertEqual(stray, [])

    def test_settings_and_scripts_order(self):
        for name, html in self.pages.items():
            head = html[:html.lower().index('</head>')]
            sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', head)
            self.assertTrue(sheets and sheets[-1] == BASE + 'nav.css', '%s: nav.css should be the last stylesheet, got %s' % (name, sheets[-3:]))
            self.assertEqual(len(re.findall(r'src="site-config\.js\?v=[0-9a-f]{10}"', html)), 1, name)
            self.assertEqual(html.count(BASE + 'nav.js'), 1, name)

    def test_the_theme_comes_after_the_engine_styles(self):
        # a site's theme only wins if it loads after the engine's own colours
        for name, sheet in (('family-tree.html', 'tree-canvas.css'), ('map.html', 'map.css'), ('ask.html', 'stuart.css')):
            html = self.pages[name]
            self.assertLess(html.index(BASE + sheet), html.index('site-theme.css'), name)

    def test_stuart_button_on_site_pages_only(self):
        for name, html in self.pages.items():
            widgets = re.findall(r'<script src="%sstuart\.js"[^>]*\bdata-widget\b' % re.escape(BASE), html)
            if name == 'ask.html':
                self.assertEqual(widgets, [], 'no button on Stuart\'s own page')
                self.assertIn('Content-Security-Policy', html)
            else:
                self.assertEqual(len(widgets), 1, name)

    def test_engine_pages_have_their_titles(self):
        self.assertIn('<title>Family Tree Canvas | Hartley &amp; Moreau</title>', self.pages['family-tree.html'])
        self.assertIn('<title>Ask Stuart | Hartley &amp; Moreau</title>', self.pages['ask.html'])
        self.assertIn('Daniel&#x27;s direct line', self.pages['family-tree.html'])
        self.assertIn('<option value="margot">Margot&#x27;s family (Moreau)</option>', self.pages['map.html'])
        self.assertNotIn('{{', ''.join(self.pages.values()))

    def test_stuart_index(self):
        man = jload(os.path.join(self.out, 'archive', 'manifest.json'))
        kb = jload(os.path.join(self.out, 'archive', man['kb']))
        ids = {p['id'] for p in kb['people']}
        self.assertNotIn('auguste-de-moreau', ids, 'a hidden region is left out')
        self.assertIn('pierre-moreau', ids, 'a suspected relative is kept')
        self.assertEqual({p['id'] for p in kb['people'] if p.get('living')}, {'susan-hartley', 'janet-hartley', 'daniel-hartley', 'kate-hartley'})
        daniel = next(p for p in kb['people'] if p['id'] == 'daniel-hartley')
        self.assertEqual(daniel['parents'], ['peter-hartley', 'janet-hartley'], 'living people keep their family links')
        self.assertEqual(kb['site']['anchors'][0]['id'], 'arthur-hartley')
        self.assertEqual(len(kb['examples']), 4, 'the four starter questions in the settings')
        self.assertGreaterEqual(len(kb['sections']), 8)

    def test_the_sample_has_no_chat(self):
        # the chat is off unless a site turns it on, and then the build matches a build from before it
        self.assertFalse(os.path.exists(os.path.join(self.out, BASE, 'chat.js')))
        self.assertFalse(os.path.exists(os.path.join(self.out, BASE, 'chat.css')))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'chat')))
        self.assertNotIn('chat', jload(os.path.join(self.out, 'engine-build.json')))
        for name, html in self.pages.items():
            self.assertNotIn('chat.js', html, name)
            self.assertNotIn('chat.css', html, name)

    def test_a_map_with_places_has_no_empty_note_in_the_page(self):
        # the note is added by the script only when places.json is empty, so a site that has places keeps this page
        html = self.pages['map.html']
        self.assertNotIn('id="emptyNote"', html)
        self.assertNotIn('is-empty', html)
        self.assertNotIn('emptyNote', read(os.path.join(self.out, 'site-config.js')))


def pages_engine_names():
    import pages
    return (pages.ENGINE_CSS_GONE | pages.ENGINE_JS_GONE | pages.ENGINE_SHARED) - {'site-config.js'}


class TestBuildChanges(unittest.TestCase):
    """Builds of a changed copy of the sample."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.site = SampleCopy(self.tmp)
        self.out = os.path.join(self.tmp, '_site')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_a_broken_link_stops_the_build_and_leaves_the_last_build(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, 'marker'), 'w') as f: f.write('the last good build')
        self.site.edit_json('data/people.json', lambda d: self.site.person(d, 'arthur-hartley')['parents'].append('nobody-at-all'))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 1)
        self.assertIn('arthur-hartley.parents: no one with the id nobody-at-all', log)
        self.assertTrue(os.path.exists(os.path.join(self.out, 'marker')), 'a failed build must not touch the output')

    def test_data_errors_are_reported(self):
        def break_it(d):
            d['people'].append(copy.deepcopy(d['people'][0]))                       # an id used twice
            self.site.person(d, 'ellen-hartley')['confidence'] = 'certain'         # not on the scale
            self.site.person(d, 'james-hartley')['birth']['date'] = '1880-13'      # not a date
            del self.site.person(d, 'claire-moreau')['sex']                         # required
        self.site.edit_json('data/people.json', break_it)
        cfg = sitecfg.load(self.site.dir)
        errs = '\n'.join(validate.validate_site(self.site.dir, cfg)['errors'])
        self.assertIn('the id thomas-hartley is used twice', errs)
        self.assertIn("'certain' is not one of", errs)
        self.assertIn("'1880-13' is not in the expected form", errs)
        self.assertIn('missing sex', errs)

    def test_unknown_fields_only_warn(self):
        self.site.edit_json('data/people.json', lambda d: self.site.person(d, 'thomas-hartley').update(favouriteColour='green'))
        cfg = sitecfg.load(self.site.dir)
        r = validate.validate_site(self.site.dir, cfg)
        self.assertEqual(r['errors'], [])
        self.assertTrue(any('unknown field "favouriteColour"' in w for w in r['warnings']), r['warnings'])

    def test_settings_naming_people_who_are_not_there(self):
        def bad(c):
            c['tree']['sides']['left'] = 'arthur-hartly'
            c['stuart']['anchors'][1]['id'] = 'margot'
            c['nav'].append({'href': 'gallery.html', 'label': 'Gallery'})
            c['tree']['cardPhotos'] = 'all'
        self.site.edit_json('site.config.json', bad)
        cfg = sitecfg.load(self.site.dir)
        errs = '\n'.join(validate.check_config(cfg)['errors'] + validate.validate_site(self.site.dir, cfg)['errors'])
        self.assertIn('tree.sides.left: no one with the id arthur-hartly', errs)
        self.assertIn('stuart.anchors[1]: no one with the id margot', errs)
        self.assertIn('nav[5] links to gallery.html, which the site does not have', errs)
        self.assertIn("tree.cardPhotos: 'all' is not one of", errs)

    def test_known_as_is_a_name_and_not_unknown(self):
        self.site.edit_json('data/people.json', lambda d: self.site.person(d, 'thomas-hartley').update(knownAs='Tom'))
        cfg = sitecfg.load(self.site.dir)
        r = validate.validate_site(self.site.dir, cfg)
        self.assertEqual(r['errors'], [])
        self.assertFalse(any('knownAs' in w for w in r['warnings']), r['warnings'])
        self.site.edit_json('data/people.json', lambda d: self.site.person(d, 'thomas-hartley').update(knownAs=''))
        errs = '\n'.join(validate.validate_site(self.site.dir, cfg)['errors'])
        self.assertIn('knownAs', errs)

    def test_a_business_associate_must_stay_off_the_tree(self):
        def bad(c):
            c['map']['associates']['people']['arthur-hartley'] = 'marguerite-moreau'
            c['map']['associates']['people']['pierre-moreau'] = 'jean-baptiste-moreau'
        self.site.edit_json('site.config.json', bad)
        cfg = sitecfg.load(self.site.dir)
        errs = '\n'.join(validate.check_config(cfg)['errors'] + validate.validate_site(self.site.dir, cfg)['errors'])
        self.assertIn('map.associates.people: arthur-hartley must be in a hidden region', errs)
        self.assertIn('map.associates.people: pierre-moreau is also a suspected relative', errs)

    def test_a_site_without_map_or_stuart(self):
        def off(c):
            c['pages']['map'] = None
            c['pages']['ask'] = None
            c['nav'] = [i for i in c['nav'] if i['href'] not in ('map.html', 'ask.html')]
        self.site.edit_json('site.config.json', off)
        os.remove(self.site.path('data', 'places.json'))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        names = os.listdir(self.out)
        self.assertNotIn('map.html', names)
        self.assertNotIn('ask.html', names)
        self.assertNotIn('archive', names)
        for n in ('index.html', 'family-tree.html', 'moreau.html'):
            html = read(os.path.join(self.out, n))
            self.assertNotIn('stuart.js', html, n)
            self.assertNotIn('stuart.css', html, n)
            self.assertNotIn('map.html', html.split('<nav')[1].split('</nav>')[0], n)
        js = read(os.path.join(self.out, 'site-config.js'))
        self.assertIn('"map": null', js)
        self.assertIn('"ask": null', js)

    def test_a_map_with_no_places_yet(self):
        # places.json with no places, while people.json still names places: one warning, and the build carries on
        self.site.edit_json('data/places.json', lambda d: d.update(places=[]))
        self.site.edit_json('site.config.json', lambda c: c['map'].update(
            emptyNote='The places are being collected.', emptyNote_de='Die Orte werden noch gesammelt.'))
        cfg = sitecfg.load(self.site.dir)
        checked = validate.check_config(cfg)
        self.assertEqual(checked['errors'], [], checked)
        self.assertFalse(any('emptyNote' in w for w in checked['warnings']), checked['warnings'])
        r = validate.validate_site(self.site.dir, cfg)
        self.assertEqual(r['errors'], [])
        place_warnings = [w for w in r['warnings'] if 'places.json' in w]
        self.assertEqual(len(place_warnings), 1, place_warnings)
        self.assertIn('places.json has no places yet', place_warnings[0])
        self.assertNotIn('\u2014', place_warnings[0])
        self.assertNotIn('\u2013', place_warnings[0])
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        html = read(os.path.join(self.out, 'map.html'))
        # the note is not in the page: the script adds it only when it finds no places
        self.assertNotIn('id="emptyNote"', html)
        js = read(os.path.join(self.out, 'site-config.js'))
        self.assertIn('The places are being collected.', js)
        self.assertIn('Die Orte werden noch gesammelt.', js)
        self.assertIn('No places are on the map yet.', read(os.path.join(self.out, 'engine', VERSION, 'map-data.js')))

    def test_a_map_pin_needs_a_street_view_object(self):
        # a place with coordinates is a pin, whatever drawAs it uses. Missing or null streetView stops the build.
        self.assertTrue(all(validate.is_map_pin(p) for p in jload(self.site.path('data', 'places.json'))['places']))
        self.assertFalse(validate.is_map_pin({'lat': None, 'lng': 1}))
        self.assertFalse(validate.is_map_pin({'lat': 1, 'lng': None}))
        self.assertFalse(validate.is_map_pin({'lat': 1}))
        self.assertFalse(validate.is_map_pin({'lat': True, 'lng': 1}))
        self.assertFalse(validate.is_map_pin({'lat': '51.5', 'lng': 0}))
        self.assertTrue(validate.is_map_pin({'lat': 0, 'lng': 0}))

        def drop(d):
            d['places'][0]['streetView'] = None
            del d['places'][1]['streetView']
            d['places'].append({'id': 'not-on-the-map', 'name': 'A place with no coordinates', 'lat': None, 'lng': None,
                                'streetView': None, 'events': []})
        self.site.edit_json('data/places.json', drop)
        cfg = sitecfg.load(self.site.dir)
        errs = validate.validate_site(self.site.dir, cfg)['errors']
        self.assertIn('places.json leeds: a map pin with coordinates needs a streetView object', errs)
        self.assertIn('places.json bradford: a map pin with coordinates needs a streetView object', errs)
        self.assertFalse(any('not-on-the-map' in e for e in errs), errs)
        self.assertFalse(any('\u2014' in e or '\u2013' in e for e in errs))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 1)
        self.assertIn('places.json leeds: a map pin with coordinates needs a streetView object', log)

        # the map is off, so nothing is drawn and a null streetView is not an error
        def off(c):
            c['pages']['map'] = None
            c['nav'] = [i for i in c['nav'] if i.get('href') != 'map.html']
        self.site.edit_json('site.config.json', off)
        cfg = sitecfg.load(self.site.dir)
        r = validate.validate_site(self.site.dir, cfg)
        self.assertEqual(r['errors'], [], r['errors'])

    def test_a_missing_place_still_warns_on_its_own_when_the_map_has_places(self):
        # a site that has places keeps one warning per unknown place, as before
        self.site.edit_json('data/people.json', lambda d: self.site.person(d, 'arthur-hartley')['birth'].update(placeId='no-such-place'))
        cfg = sitecfg.load(self.site.dir)
        r = validate.validate_site(self.site.dir, cfg)
        self.assertTrue(any('place no-such-place is not in places.json' in w for w in r['warnings']), r['warnings'])
        self.assertFalse(any('no places yet' in w for w in r['warnings']))

    def test_tree_show_confidence_reaches_the_browser_only_when_set(self):
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        self.assertNotIn('showConfidence', read(os.path.join(self.out, 'site-config.js')))
        self.site.edit_json('site.config.json', lambda c: c['tree'].update(showConfidence=True))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('"showConfidence": true', read(os.path.join(self.out, 'site-config.js')))

    def test_nav_to_a_page_that_is_off(self):
        self.site.edit_json('site.config.json', lambda c: c['pages'].update(map=None))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 1)
        self.assertIn('nav[2] links to map.html, but pages.map is off', log)

    def test_old_pages_are_brought_in_line(self):
        # a page from before the engine: its own copy of the bar, engine files at the top level, its own Stuart tag
        old = ('<!DOCTYPE html><html><head><link rel="stylesheet" href="nav.css"><link rel="stylesheet" href="records.css">'
               '<link rel="stylesheet" href="styles.css"></head><body>'
               '<nav class="main-nav"><div class="nav-inner"><a href="index.html">Old</a><a href="moreau.html" class="active">M</a></div></nav>'
               '<p>Text</p><script src="records.js"></script><script src="config.js"></script>'
               '<script src="stuart.js" data-widget data-avoid=".x"></script></body></html>')
        with open(self.site.path('old.html'), 'w') as f: f.write(old)
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        html = read(os.path.join(self.out, 'old.html'))
        self.assertNotIn('href="nav.css"', html)
        self.assertNotIn('src="config.js"', html)
        self.assertIn('href="%srecords.css"' % BASE, html)
        self.assertIn('src="%srecords.js"' % BASE, html)
        self.assertIn('<a href="moreau.html" class="active" aria-current="page">The Moreaus</a>', html, 'the lit link is kept')
        self.assertEqual(html.count('stuart.js'), 1)
        self.assertIn('data-avoid=".x"', html, 'the page\'s own placement for the button is kept')
        self.assertIn('<link rel="stylesheet" href="styles.css">', html, 'the site\'s own files are left alone')

    def test_pages_the_build_leaves_alone(self):
        with open(self.site.path('raw.html'), 'w') as f: f.write('<html><body><nav class="main-nav">mine</nav></body></html>')
        self.site.edit_json('site.config.json', lambda c: c.update(process={'exclude': ['raw.html']}))
        code, log = run_build(self.site.dir, self.out)
        self.assertEqual(code, 0, log)
        self.assertEqual(read(os.path.join(self.out, 'raw.html')), '<html><body><nav class="main-nav">mine</nav></body></html>')


class TestMigration(unittest.TestCase):
    def test_version_0_comes_up_to_version_1(self):
        tmp = tempfile.mkdtemp()
        try:
            site = SampleCopy(tmp)
            # turn the sample back into version 0: tree settings in people.json meta, "living", "inEngland"
            tree_bits = {}
            def to_v0_config(c):
                for k in ('familyLabel', 'rootPersonId', 'directLineLabel', 'generations', 'sides'):
                    tree_bits[k] = c['tree'].pop(k)
            site.edit_json('site.config.json', to_v0_config)
            def to_v0_people(d):
                d['meta'].pop('schemaVersion')
                d['meta'].update(tree_bits)
                site.person(d, 'kate-hartley')['living'] = True
                site.person(d, 'thomas-hartley')['living'] = False
            site.edit_json('data/people.json', to_v0_people)
            site.edit_json('data/places.json', lambda d: [pl.update(inEngland=pl.pop('inHomeRegion')) for pl in d['places']])
            cfg = sitecfg.load(site.dir)
            self.assertTrue(any('no schemaVersion' in w for w in validate.validate_site(site.dir, cfg)['warnings']))

            with open(os.devnull, 'w') as null:
                stdout, sys.stdout = sys.stdout, null
                try: migrate.migrate(site.dir, write=True)
                finally: sys.stdout = stdout
            after = jload(site.path('data', 'people.json'))
            self.assertEqual(list(after['meta'])[0], 'schemaVersion')
            self.assertEqual(after['meta']['schemaVersion'], 1)
            self.assertFalse(any(k in after['meta'] for k in tree_bits))
            self.assertFalse(any('living' in p for p in after['people']))
            cfg_after = jload(site.path('site.config.json'))
            for k, v in tree_bits.items():
                self.assertEqual(cfg_after['tree'][k], v, k)
            places = jload(site.path('data', 'places.json'))['places']
            self.assertTrue(all('inHomeRegion' in p and 'inEngland' not in p for p in places))
            # and the result is the sample again, as far as the build is concerned
            self.assertEqual(jload(site.path('data', 'people.json')), jload(os.path.join(SAMPLE, 'data', 'people.json')))
            cfg = sitecfg.load(site.dir)
            r = validate.validate_site(site.dir, cfg)
            self.assertEqual(r['errors'] + r['warnings'], [])
        finally:
            shutil.rmtree(tmp)


class TestConverter(unittest.TestCase):
    """family-data.js, the format some of the first sites used, into the engine's format."""
    SOURCE = """// The Testers. Comments, single quotes, apostrophes in double quotes and trailing commas.
const FAMILY_DATA = {
    rootPersonId: 'tom_tester',
    people: [
        { id: 'old_tester', firstName: 'Old', lastName: 'Tester', birthYear: 1850, birthYearApprox: true,
          deathYear: 1920, isLiving: false, confidence: 'low', generation: -1, notes: "The family's founder. Sold bread.",
          source: 'Family testimony', },
        { id: 'ann_tester', firstName: 'Ann', lastName: 'Tester', aka: 'n\u00e9e Baker', birthYear: 1855,
          birthDate: '2 March 1855', birthPlace: 'Leeds', deathYear: null, isLiving: false, confidence: 'verified',
          generation: -1, notes: 'Baker by birth.', source: '1881 census', },
        { id: 'tom_tester', firstName: 'Tom', lastName: 'Tester', birthYear: 1880, isLiving: false, confidence: 'high',
          generation: 0, notes: '', source: '1881 census' },
    ],
    relationships: [
        { type: 'spouse', fromPersonId: 'old_tester', toPersonId: 'ann_tester', startYear: 1878 },
        { type: 'parent_child', fromPersonId: 'old_tester', toPersonId: 'tom_tester' },
        { type: 'parent_child', fromPersonId: 'ann_tester', toPersonId: 'tom_tester' },
    ],
};
if (typeof module !== 'undefined') module.exports = FAMILY_DATA;
"""

    def test_convert(self):
        import convert_family_data, jsdata
        name, data = jsdata.read_assignment(self.SOURCE)
        self.assertEqual(name, 'FAMILY_DATA')
        people, sources, root, notes = convert_family_data.convert(data)
        by = {p['id']: p for p in people['people']}
        self.assertEqual(root, 'tom-tester')
        self.assertEqual(by['old-tester']['generation'], 0, 'generations start at 0')
        self.assertEqual(by['old-tester']['birth']['display'], 'about 1850')
        self.assertEqual(by['ann-tester']['birth']['date'], '1855-03-02')
        self.assertEqual(by['ann-tester']['nameVariants'][0], {'name': 'Ann Baker', 'note': 'maiden name', 'sourceIds': ['1881-census']})
        self.assertEqual([by[i]['confidence'] for i in ('old-tester', 'ann-tester', 'tom-tester')], ['unverified', 'confirmed', 'probable'])
        self.assertEqual(by['tom-tester']['parents'], ['old-tester', 'ann-tester'])
        self.assertEqual(by['ann-tester']['spouses'][0]['marriageDate'], '1878')
        self.assertTrue(all(by[i]['isDirectLine'] for i in by))
        self.assertEqual(by['old-tester']['summary'], "The family's founder.")
        self.assertEqual(sorted(s['id'] for s in sources['sources']), ['1881-census', 'family-testimony'])
        # and the result passes the data checker
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, 'data'))
            for fn, doc in (('people.json', people), ('sources.json', sources)):
                with open(os.path.join(tmp, 'data', fn), 'w') as f: json.dump(doc, f)
            with open(os.path.join(tmp, 'index.html'), 'w') as f: f.write('<html></html>')
            with open(os.path.join(tmp, 'site.config.json'), 'w') as f:
                json.dump({'schemaVersion': 1, 'site': {'name': 'Testers'}, 'pages': {'tree': 'family-tree.html', 'map': None, 'ask': None},
                           'nav': [{'href': 'index.html', 'label': 'Home'}], 'tree': {'rootPersonId': root}}, f)
            r = validate.validate_site(tmp, sitecfg.load(tmp))
            self.assertEqual(r['errors'], [])
        finally:
            shutil.rmtree(tmp)

    def test_code_is_not_data(self):
        import jsdata
        with self.assertRaises(ValueError):
            jsdata.read_assignment("const FAMILY_DATA = { people: fetchPeople() };")


class TestChat(unittest.TestCase):
    """The optional chat: off adds nothing, on reads the site and refuses a key in the address."""

    def test_which_addresses_can_be_published(self):
        self.assertTrue(chat_index.endpoint_ok('https://answers.example/chat'))
        self.assertTrue(chat_index.endpoint_ok('http://127.0.0.1:8765/chat'))
        self.assertTrue(chat_index.endpoint_ok('http://localhost:8765/chat'))
        self.assertFalse(chat_index.endpoint_ok('http://example.com/chat'))
        self.assertFalse(chat_index.endpoint_ok('https://example.com/chat?key=abc'))
        self.assertFalse(chat_index.endpoint_ok('https://user:pass@example.com/chat'))
        self.assertFalse(chat_index.endpoint_ok(''))

    def test_chat_needs_an_endpoint_and_leaves_the_last_build(self):
        tmp = tempfile.mkdtemp()
        try:
            site, out = SampleCopy(tmp), os.path.join(tmp, '_site')
            os.makedirs(out)
            with open(os.path.join(out, 'marker'), 'w') as f: f.write('kept')
            site.edit_json('site.config.json', lambda c: c.update(chat={'enabled': True}))
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 1)
            self.assertIn('https address', log)
            self.assertNotIn('key=abc', log)
            self.assertTrue(os.path.exists(os.path.join(out, 'marker')))
            site.edit_json('site.config.json', lambda c: c.update(chat={'enabled': True, 'endpoint': 'http://example.com/chat'}))
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 1)
            self.assertIn('https address', log)
            self.assertTrue(os.path.exists(os.path.join(out, 'marker')))
            site.edit_json('site.config.json', lambda c: c.update(chat={'enabled': True, 'endpoint': 'https://user:secret@example.com/chat'}))
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 1)
            self.assertNotIn('secret', log)
            self.assertTrue(os.path.exists(os.path.join(out, 'marker')))
        finally:
            shutil.rmtree(tmp)

    def test_chat_on_writes_an_index_and_a_button(self):
        tmp = tempfile.mkdtemp()
        try:
            site, out = SampleCopy(tmp), os.path.join(tmp, '_site')
            site.edit_json('site.config.json', lambda c: c.update(chat={
                'enabled': True, 'name': 'Guide', 'endpoint': 'http://127.0.0.1:9/chat',
                'greeting': 'Hello from the sample.'}))
            home_src = read(site.path('index.html')).replace(
                '</main>', '<p>Daniel Hartley was born in Leeds in 2015 and lives at 9 Test Lane.</p>\n</main>', 1)
            with open(site.path('index.html'), 'w', encoding='utf-8') as f:
                f.write(home_src)
            os.makedirs(site.path('content', 'stories'))
            with open(site.path('content', 'stories', 'wool.md'), 'w', encoding='utf-8') as f:
                f.write('---\ntitle: The wool trade\n---\nThomas Hartley sold wool in Leeds for many years.\n\n'
                        'Susan Hartley was born in 1938 and lived at 4 Mill Street.\n')
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 0, log)
            self.assertIn('chat: ', log)
            idx = jload(os.path.join(out, 'chat', 'index.json'))
            self.assertEqual(idx['name'], 'Guide')
            self.assertEqual(idx['greeting'], 'Hello from the sample.')
            self.assertEqual(idx['endpoint'], 'http://127.0.0.1:9/chat')
            ids = {p['id'] for p in idx['passages']}
            self.assertIn('person:thomas-hartley', ids)
            self.assertIn('person:pierre-moreau', ids, 'a suspected relative stays, as on the tree')
            self.assertIn('person:daniel-hartley', ids, 'a living person stays, by name and relationship')
            self.assertNotIn('person:auguste-de-moreau', ids, 'a hidden region is left out of the data')
            self.assertNotIn('person:edwin-pratt', ids, 'an associate in a hidden region is left out of the data')
            blob = json.dumps(idx)
            self.assertIn('Park Row', blob)
            self.assertNotIn('Edwin Pratt', blob)
            self.assertNotIn('Count Auguste', blob, 'a hidden name is left out of the pages as well as the data')
            self.assertNotIn('2015', blob)
            self.assertNotIn('Test Lane', blob)
            self.assertNotIn('4 Mill Street', blob)
            self.assertTrue(any('wool in Leeds' in p['text'] for p in idx['passages']), 'a published story is read')
            self.assertTrue(any(p['url'] == 'index.html#h-arthur' for p in idx['passages']))
            self.assertTrue(any(p['url'] == 'moreau.html#m-lyon' for p in idx['passages']))
            susan = next(p for p in idx['passages'] if p['id'] == 'person:susan-hartley')
            self.assertIn('Is living.', susan['text'])
            self.assertIn('Arthur Hartley', susan['text'])
            self.assertIn('Kate Hartley', susan['text'])
            self.assertNotIn('1938', susan['text'])
            self.assertNotIn('Leeds', susan['text'])
            self.assertNotIn('Margot', susan['text'])
            daniel = next(p for p in idx['passages'] if p['id'] == 'person:daniel-hartley')
            self.assertIn('Is living.', daniel['text'])
            self.assertIn('Peter Hartley', daniel['text'])
            self.assertNotIn('2015', daniel['text'])
            self.assertFalse(DASHES.search(blob))
            info = jload(os.path.join(out, 'engine-build.json'))
            self.assertEqual(info['chat']['passages'], len(idx['passages']))
            cfg_js = read(os.path.join(out, 'site-config.js'))
            self.assertNotIn('"chat"', cfg_js)
            self.assertTrue(os.path.exists(os.path.join(out, BASE, 'chat.js')))
            for name in os.listdir(out):
                if not name.endswith('.html'): continue
                html = read(os.path.join(out, name))
                self.assertEqual(html.count('chat.js'), 1, name)
                self.assertIn('data-chat="chat/index.json?v=', html)
                head = html[:html.lower().index('</head>')]
                self.assertLess(head.index(BASE + 'chat.css'), head.index(BASE + 'nav.css'), name)
            ask = read(os.path.join(out, 'ask.html'))
            self.assertIn("connect-src 'self' http://127.0.0.1:9", ask)
            home = read(os.path.join(out, 'index.html'))
            self.assertNotIn('Content-Security-Policy', home)
        finally:
            shutil.rmtree(tmp)

    def test_a_german_site_uses_german_words_for_a_living_person(self):
        tmp = tempfile.mkdtemp()
        try:
            site, out = SampleCopy(tmp), os.path.join(tmp, '_site')
            site.edit_json('site.config.json', lambda c: c.update(
                language={'default': 'de', 'available': ['de']},
                chat={'enabled': True, 'endpoint': 'http://127.0.0.1:9/chat'}))
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 0, log)
            idx = jload(os.path.join(out, 'chat', 'index.json'))
            susan = next(p for p in idx['passages'] if p['id'] == 'person:susan-hartley')
            self.assertIn('Lebt.', susan['text'])
            self.assertIn('Eltern:', susan['text'])
            self.assertNotIn('Is living.', susan['text'])
            self.assertNotIn('1938', susan['text'])
            self.assertNotIn('greeting', idx, 'the engine greeting is chosen in the browser, in the visitor\'s language')
        finally:
            shutil.rmtree(tmp)

    def test_a_relationship_label_is_not_an_ordinary_kinship_word(self):
        self.assertTrue(chat_index.names_label('Mother was born in 1920.', 'Mother'))
        self.assertFalse(chat_index.names_label('His mother was born in 1842.', 'Mother'))
        self.assertFalse(chat_index.names_label('Seine Mutter wurde 1842 geboren.', 'Mutter'))
        self.assertTrue(chat_index.names_label('Mutter wurde 1938 geboren.', 'Mutter'))
        kept = chat_index.scrub(
            'His mother was born in 1842. Mother was born in 1920 and lived at 4 Mill Street.',
            [], ['Mother'], True)
        self.assertIn('1842', kept)
        self.assertNotIn('Mill Street', kept)
        self.assertNotIn('1920', kept)

    def test_hide_living_keeps_names_and_dates_out_of_the_chat(self):
        # the index is built from the anonymous copy, so it can only say what the rest of the site shows
        tmp = tempfile.mkdtemp()
        try:
            site, out = SampleCopy(tmp), os.path.join(tmp, '_site')
            site.edit_json('site.config.json', lambda c: c.update(
                privacy={'hideLiving': True},
                chat={'enabled': True, 'endpoint': 'http://127.0.0.1:9/chat'}))
            home = read(site.path('index.html')).replace(
                '</main>',
                '<p>Daniel Hartley was born in Leeds in 2015 and lives at 9 Test Lane.</p>\n'
                '<p>His mother was born in Leeds in 1842 and kept the blue ledger.</p>\n</main>', 1)
            with open(site.path('index.html'), 'w', encoding='utf-8') as f:
                f.write(home)
            os.makedirs(site.path('content', 'stories'))
            with open(site.path('content', 'stories', 'wool.md'), 'w', encoding='utf-8') as f:
                f.write('---\ntitle: The wool trade\n---\nThomas Hartley sold wool in Leeds for many years.\n\n'
                        'Susan Hartley was born in 1938 and lived at 4 Mill Street.\n')
            def add_story(d):
                p = site.person(d, 'arthur-hartley')
                # the year sits at the front, so a later clip cannot be what removes it
                p['story'] = ('Susan Hartley was born in 1938 and lived at 4 Mill Street. '
                              'Arthur mended the red loom in Leeds. ' + (p.get('story') or ''))
            site.edit_json('data/people.json', add_story)
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 0, log)
            hidden = ('Susan Hartley', 'Janet Hartley', 'Daniel Hartley', 'Kate Hartley',
                      'susan-hartley', 'janet-hartley', 'daniel-hartley', 'kate-hartley')
            for secret in hidden:
                self.assertNotIn(secret, log, secret)
            self.assertIn('Susan Hartley', read(site.path('data', 'people.json')), 'the site folder itself is not changed')
            idx = jload(os.path.join(out, 'chat', 'index.json'))
            blob = json.dumps(idx)
            for secret in hidden + ('2015', 'Test Lane', '4 Mill Street', '1938'):
                self.assertNotIn(secret, blob, secret)
            for first in ('Susan', 'Janet', 'Daniel', 'Kate'):
                self.assertIsNone(re.search(r'(?<![\w-])' + first + r'(?![\w-])', blob), first)
            self.assertIn('kept the blue ledger', blob, 'an ordinary "his mother" sentence stays')
            self.assertIn('red loom', blob, 'the rest of a biography stays')
            self.assertIn('wool in Leeds', blob)
            self.assertIn('Park Row', blob)
            self.assertIn('Thomas Hartley', blob)
            self.assertNotIn('Edwin Pratt', blob)
            self.assertNotIn('Count Auguste', blob)
            ids = {p['id'] for p in idx['passages']}
            self.assertIn('person:pierre-moreau', ids, 'a suspected relative stays')
            self.assertIn('person:thomas-hartley', ids)
            self.assertNotIn('person:auguste-de-moreau', ids)
            living = [p for p in idx['passages'] if p['id'].startswith('person:living-')]
            self.assertEqual(sorted(p['title'] for p in living), ['Aunt', 'Cousin', 'Living relative', 'Mother'])
            by_title = {p['title']: p['text'] for p in living}
            for text in by_title.values():
                self.assertIn('Is living.', text)
                self.assertIsNone(re.search(r'\b(?:1[5-9]\d{2}|20\d{2})\b', text), text)
                self.assertNotIn('Leeds', text)
            self.assertIn('Arthur Hartley', by_title['Aunt'])
            self.assertIn('Marguerite Hartley', by_title['Aunt'])
            self.assertIn('Cousin', by_title['Aunt'])
            self.assertNotIn('Kate', by_title['Aunt'])
            self.assertIn('Peter Hartley', by_title['Mother'])
            self.assertIn('Living relative', by_title['Mother'])
            self.assertIn('Mother', by_title['Living relative'])
            self.assertIn('Peter Hartley', by_title['Living relative'])
            self.assertIn('Aunt', by_title['Cousin'])
            info = jload(os.path.join(out, 'engine-build.json'))
            self.assertEqual(info['privacy'], {'hideLiving': True, 'people': 4})
            self.assertEqual(info['chat']['passages'], len(idx['passages']))
            self.assertFalse(DASHES.search(blob))
        finally:
            shutil.rmtree(tmp)

    def test_hide_living_on_a_german_site_uses_the_german_relationship(self):
        tmp = tempfile.mkdtemp()
        try:
            site, out = SampleCopy(tmp), os.path.join(tmp, '_site')
            site.edit_json('site.config.json', lambda c: c.update(
                language={'default': 'de', 'available': ['de']},
                privacy={'hideLiving': True},
                chat={'enabled': True, 'endpoint': 'http://127.0.0.1:9/chat'}))
            home = read(site.path('index.html')).replace(
                '</main>',
                '<p>Janet Hartley wurde 1938 geboren und wohnte in der Muehlengasse.</p>\n'
                '<p>Seine Mutter wurde 1842 geboren und fuehrte das blaue Buch der Familie.</p>\n</main>', 1)
            with open(site.path('index.html'), 'w', encoding='utf-8') as f:
                f.write(home)
            code, log = run_build(site.dir, out)
            self.assertEqual(code, 0, log)
            for secret in ('Susan Hartley', 'Janet Hartley', 'Daniel Hartley', 'Kate Hartley', 'susan-hartley', 'janet-hartley'):
                self.assertNotIn(secret, log, secret)
            idx = jload(os.path.join(out, 'chat', 'index.json'))
            blob = json.dumps(idx)
            self.assertNotIn('Janet Hartley', blob)
            self.assertNotIn('Susan Hartley', blob)
            self.assertNotIn('Muehlengasse', blob, 'a year attached to the relationship is left out')
            self.assertNotIn('1938', blob)
            self.assertIn('blaue Buch', blob, 'seine Mutter is the ordinary word, and the sentence stays')
            living = [p for p in idx['passages'] if p['id'].startswith('person:living-')]
            self.assertEqual(sorted(p['title'] for p in living), ['Cousine', 'Lebende Verwandte', 'Mutter', 'Tante'])
            self.assertTrue(all('Lebt.' in p['text'] for p in living))
            self.assertNotIn('Is living.', blob)
        finally:
            shutil.rmtree(tmp)


class TestHousekeeping(unittest.TestCase):
    def test_no_em_or_en_dashes(self):
        bad = []
        for top in ('build', 'engine', 'templates', 'schema', 'docs', 'sample', 'tests', '.github', 'tools'):
            for root, dirs, files in os.walk(os.path.join(ROOT, top)):
                dirs[:] = [d for d in dirs if d not in ('vendor', 'fonts', '__pycache__', 'map-styles')]
                for f in files:
                    if not f.endswith(('.py', '.js', '.css', '.html', '.json', '.md', '.yml', '.mjs', '.txt')): continue
                    p = os.path.join(root, f)
                    if DASHES.search(read(p)): bad.append(os.path.relpath(p, ROOT))
        for f in ('README.md', 'CHANGELOG.md', 'channels.json', 'LICENSE'):
            p = os.path.join(ROOT, f)
            if os.path.exists(p) and DASHES.search(read(p)): bad.append(f)
        self.assertEqual(bad, [])

    def test_schemas_are_valid_json_and_documented(self):
        for name in ('family-data.schema.json', 'site-config.schema.json'):
            s = jload(os.path.join(ROOT, 'schema', name))
            self.assertEqual(s['$schema'], 'https://json-schema.org/draft/2020-12/schema')


if __name__ == '__main__':
    unittest.main(verbosity=1)
