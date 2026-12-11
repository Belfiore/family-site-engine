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

# A coverage answer and the sheet id it must produce. ~1900 means the 1890 to 1910 window, kept as "about 1900".
def _years(*years):
    return {'features': [{'attributes': {'Year': y}} for y in years]}


PICKS = [
    [_years(1893, 1906, 1884, 1924), 'usgs-1900~1900'],
    [_years(1890), 'usgs-1900~1900'],
    [_years(1910, 1952), 'usgs-1900~1900'],
    [_years(1889, 1911), 'usgs-1889:1889'],
    [_years(1884), 'usgs-1884:1884'],
    [_years(1926, 1956, 1985), 'usgs-1926:1926'],
    [_years(1952), 'usgs-1952:1952'],
    [_years(1944, 1960), 'usgs-1944:1944'],
    [_years(1919), 'usgs-1919:1919'],
    [_years(1937), 'usgs-1937:1937'],
    [_years(1945), 'usgs-1945:1945'],
    [_years(1921), 'usgs-1921:1921'],
    [{'features': [{'attributes': {'Year': '1919'}}]}, 'usgs-1919:1919'],
    [{'features': []}, None],
    [{'features': [{'attributes': {}}, {'attributes': {'Year': None}}]}, None],
    [{'error': {'code': 400, 'message': 'no'}}, None],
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
            "const picks = JSON.parse(process.argv[3]);\n"
            "const out = cases.map(function (c) {\n"
            "  const s = H.sheet(c[0], c[1]);\n"
            "  return s ? s.id + (s.needsCheck ? '*' : '') : null;\n"
            "});\n"
            "const picked = picks.map(function (p) {\n"
            "  const s = H.usgsPick(p[0]);\n"
            "  return s ? s.id + (s.about ? '~1900' : ':' + s.year) : null;\n"
            "});\n"
            "const near = H.usgsTileUrl(12, 1205, 1540, 'near1900');\n"
            "const later = H.usgsTileUrl(12, 1205, 1540, '1926');\n"
            "const bad = H.usgsTileUrl(12, 1205, 1540, 'Year=1 OR 1=1');\n"
            "const cover = H.usgsCoverageUrl(40.911, -73.782);\n"
            "function decoded(url) { try { return decodeURIComponent(url); } catch (e) { return url; } }\n"
            "process.stdout.write(JSON.stringify({\n"
            "  out: out, picked: picked,\n"
            "  nearMosaic: near.indexOf(encodeURIComponent(H.USGS_MOSAIC)) >= 0,\n"
            "  laterYear: decoded(later).indexOf('Year=1926') >= 0,\n"
            "  laterWindow: decoded(later).indexOf('1890') >= 0,\n"
            "  badSafe: bad.indexOf(encodeURIComponent(H.USGS_MOSAIC)) >= 0,\n"
            "  key: /[?&]key=/.test(near) || /[?&]key=/.test(later) || /[?&]key=/.test(cover),\n"
            "  service: near.indexOf('USGS_Historical_Topographic_Maps') >= 0 && later.indexOf('USGS_Historical_Topographic_Maps') >= 0,\n"
            "  where: cover.indexOf('Year') >= 0 && cover.indexOf('1890') < 0 && cover.indexOf('returnCountOnly') < 0\n"
            "}));\n"
        )
        r = subprocess.run([node, '-e', script, os.path.join(ROOT, 'engine', 'historic-maps.js'), json.dumps(CASES), json.dumps(PICKS)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for case, answer in zip(CASES, got['out']):
            self.assertEqual(answer, case[2], case)
        for pick, answer in zip(PICKS, got['picked']):
            self.assertEqual(answer, pick[1], pick[0])
        self.assertTrue(got['nearMosaic'], 'a 1900 place still asks for the 1900 mosaic')
        self.assertTrue(got['laterYear'], 'a later sheet asks for that year')
        self.assertFalse(got['laterWindow'], 'a later sheet is not limited to 1890-1910')
        self.assertTrue(got['badSafe'], 'a mode that is not a year stays on the 1900 mosaic')
        self.assertFalse(got['key'], 'the USGS tile must not carry a key')
        self.assertTrue(got['service'], 'Then stays on the USGS historical service')
        self.assertTrue(got['where'], 'the coverage query asks for every year, not only 1890 to 1910')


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
