#!/usr/bin/env python3
"""Which vintage sheet covers a place, and that a site with historic maps off is sent no extra file.

    python3 tests/test_historic_maps.py

The browser side (the Then button, Britain, Ireland, the United States, Italy and Canada) is in
check-historic-maps.js. Needs Node for the sheet checks.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, 'sample')
sys.path.insert(0, os.path.join(ROOT, 'build'))
import build_site  # noqa: E402

VERSION = open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().strip()
BASE = 'engine/%s/' % VERSION

# place, year, the sheet id (or None). A star on the id means the browser must still ask USGS.
CASES = [
    [None, 1900, 'uk-osgb10k1888'],
    [{'lat': 51.5136, 'lng': -0.1316, 'country': 'England'}, 1881, 'uk-osgb63k1885'],
    [{'lat': 51.5136, 'lng': -0.1316}, 1900, 'uk-oslondon1k1893'],
    [{'lat': 51.52, 'lng': -0.12, 'country': 'England'}, 1925, 'uk-osgb1919'],
    [{'lat': 51.52, 'lng': -0.12}, 1940, 'uk-osgb25k1937'],
    [{'lat': 51.52, 'lng': -0.12}, 1960, 'uk-osgb63k1955'],
    [{'lat': 53.8, 'lng': -0.75, 'country': 'United Kingdom'}, 1900, 'uk-osgb10k1888'],
    [{'lat': 56.118, 'lng': -3.936}, 1910, 'uk-osgb10k1888'],
    [{'lat': 52.578, 'lng': 1.727}, 1900, 'uk-osgb10k1888'],
    [{'lat': 53.349, 'lng': -6.261}, 1900, 'uk-baire250k1940'],
    [{'lat': 53.349, 'lng': -6.261, 'country': 'Ireland'}, 1900, 'uk-baire250k1940'],
    [{'lat': 53.349, 'lng': -6.261, 'country': 'IE'}, 1900, 'uk-baire250k1940'],
    [{'lat': 54.6, 'lng': -5.93, 'country': 'Northern Ireland'}, 1900, 'uk-baire250k1940'],
    [{'lat': 52.654, 'lng': -7.252, 'country': 'Ireland'}, 1940, 'uk-baire250k1940'],
    [{'lat': 40.911, 'lng': -73.782, 'country': 'United States'}, 1900, 'usgs-1900*'],
    [{'lat': 40.911, 'lng': -73.782, 'country': 'US'}, 1900, 'usgs-1900*'],
    [{'lat': 61.218, 'lng': -149.9, 'country': 'United States'}, 1900, 'usgs-1900*'],
    [{'lat': 40.852, 'lng': 14.268, 'country': 'Italy'}, 1900, None],
    [{'lat': 41.416, 'lng': 15.016, 'country': 'Italy'}, 1900, None],
    [{'lat': 37.5, 'lng': 14.0, 'country': 'IT'}, 1900, None],
    [{'lat': 45.501, 'lng': -73.567, 'country': 'Canada'}, 1900, None],
    [{'lat': 45.501, 'lng': -73.567, 'country': 'CA'}, 1900, None],
    [{'lat': 43.837, 'lng': -66.117, 'country': 'Canada'}, 1900, None],
    [{'lat': 43.837, 'lng': -66.117}, 1900, None],
    [{'lat': 45.279, 'lng': -66.059}, 1900, None],
    [{'lat': 48.856, 'lng': 2.352, 'country': 'France'}, 1900, None],
    [{'lat': -33.925, 'lng': 18.424}, 1900, None],
    [{'lat': 49.494, 'lng': 0.108, 'country': 'France'}, 1900, None],
]


def run_build(site, out):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out],
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


class TestSheet(unittest.TestCase):
    def test_the_sheet_follows_the_place(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        script = (
            "const H = require(process.argv[1]);\n"
            "const cases = JSON.parse(process.argv[2]);\n"
            "const out = cases.map(function (c) {\n"
            "  const s = H.sheet(c[0], c[1]);\n"
            "  return s ? s.id + (s.needsCheck ? '*' : '') : null;\n"
            "});\n"
            "const url = H.usgsTileUrl(12, 1205, 1540);\n"
            "process.stdout.write(JSON.stringify({ out: out, mosaic: url.indexOf(encodeURIComponent(H.USGS_MOSAIC)) >= 0,\n"
            "  key: /[?&]key=/.test(url), where: H.usgsCoverageUrl(40.911, -73.782).indexOf('Year') >= 0 }));\n"
        )
        r = subprocess.run([node, '-e', script, os.path.join(ROOT, 'engine', 'historic-maps.js'), json.dumps(CASES)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for case, answer in zip(CASES, got['out']):
            self.assertEqual(answer, case[2], case)
        self.assertTrue(got['mosaic'], 'the USGS tile asks for the 1900 mosaic')
        self.assertFalse(got['key'], 'the USGS tile must not carry a key')
        self.assertTrue(got['where'])


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.site = os.path.join(self.tmp, 'site')
        shutil.copytree(SAMPLE, self.site)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def config(self, value):
        p = os.path.join(self.site, 'site.config.json')
        with open(p, encoding='utf-8') as f:
            cfg = json.load(f)
        cfg['map']['historicMaps'] = value
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(cfg, f)

    def test_off_sends_no_historic_map_script(self):
        out = os.path.join(self.tmp, 'off')
        code, text = run_build(self.site, out)
        self.assertEqual(code, 0, text)
        self.assertFalse(os.path.exists(os.path.join(out, BASE, 'historic-maps.js')))
        page = read(os.path.join(out, 'map.html'))
        self.assertNotIn('historic-maps.js', page)

    def test_null_and_a_missing_key_build_the_same_map_page(self):
        """historicMaps null, which the sample already has, is the same as leaving the key out."""
        out_null = os.path.join(self.tmp, 'null')
        code, text = run_build(self.site, out_null)
        self.assertEqual(code, 0, text)
        p = os.path.join(self.site, 'site.config.json')
        with open(p, encoding='utf-8') as f:
            cfg = json.load(f)
        del cfg['map']['historicMaps']
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(cfg, f)
        out_missing = os.path.join(self.tmp, 'missing')
        code, text = run_build(self.site, out_missing)
        self.assertEqual(code, 0, text)
        for folder in (out_null, out_missing):
            self.assertNotIn('historic-maps.js', read(os.path.join(folder, 'map.html')))
            self.assertFalse(os.path.exists(os.path.join(folder, BASE, 'historic-maps.js')))

    def test_vintage_and_uk_os_send_the_script_ahead_of_the_map(self):
        for value in ('vintage', 'uk-os'):
            self.config(value)
            out = os.path.join(self.tmp, value)
            code, text = run_build(self.site, out)
            self.assertEqual(code, 0, text)
            self.assertTrue(os.path.exists(os.path.join(out, BASE, 'historic-maps.js')), value)
            page = read(os.path.join(out, 'map.html'))
            self.assertLess(page.index('historic-maps.js'), page.index('map-ui.js'), value)

    def test_an_unknown_value_is_refused(self):
        self.config('mars')
        out = os.path.join(self.tmp, 'bad')
        code, text = run_build(self.site, out)
        self.assertNotEqual(code, 0)
        self.assertIn('historicMaps', text)


if __name__ == '__main__':
    unittest.main()
