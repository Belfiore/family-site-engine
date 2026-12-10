#!/usr/bin/env python3
"""Checks for hiding living relatives (privacy.hideLiving): every living person is shown only as a relationship, nothing
written names them, and a site that leaves it off is built exactly as before.

    python3 tests/test_privacy.py          (needs only Python 3.9 or later)

Everyone here is from the made-up sample family.
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import privacy, sitecfg  # noqa: E402

SAMPLE = os.path.join(ROOT, 'sample')
# the sample's living people, and what each is to the tree's own person (daniel-hartley, who is living too)
LIVING = {'susan-hartley': 'Aunt', 'janet-hartley': 'Mother', 'daniel-hartley': 'Living relative', 'kate-hartley': 'Cousin'}
NAMES = ['Susan Hartley', 'Janet Hartley', 'Daniel Hartley', 'Kate Hartley', 'Susan', 'Janet', 'Daniel', 'Kate']


def build(site, out):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def read(path):
    with open(path, encoding='utf-8') as f: return f.read()


def text_files(root):
    for d, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(privacy.TEXT_EXT) and os.path.relpath(d, root).split(os.sep)[0] != 'engine':
                yield os.path.join(d, f)


def files(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            with open(p, 'rb') as h: out[os.path.relpath(p, root)] = h.read()
    return out


class HideLiving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.site = os.path.join(cls.tmp, 'site')
        shutil.copytree(SAMPLE, cls.site)
        p = os.path.join(cls.site, 'site.config.json')
        cfg = json.loads(read(p)); cfg['privacy'] = {'hideLiving': True}
        with open(p, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1)
        cls.out = os.path.join(cls.tmp, 'out')
        cls.code, cls.log = build(cls.site, cls.out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_build_passes(self):
        self.assertEqual(self.code, 0, self.log)
        self.assertIn('privacy: 4 living people shown by relationship only', self.log)

    def test_living_people_are_shown_by_relationship_only(self):
        people = json.loads(read(os.path.join(self.out, 'data', 'people.json')))['people']
        living = [p for p in people if p.get('isLiving')]
        self.assertEqual(sorted(p['displayName'] for p in living), sorted(LIVING.values()))
        for p in living:
            self.assertRegex(p['id'], r'^living-\d+$')
            for k in ('givenNames', 'surname', 'birth', 'death', 'photo', 'media', 'story', 'summary', 'disambiguator', 'residences', 'facts', 'timeline', 'nameVariants', 'occupations'):
                self.assertNotIn(k, p, k)
            for s in p.get('spouses') or []:
                self.assertEqual(set(s) - {'id', 'relation', 'order'}, set())

    def test_a_marriage_to_a_living_person_keeps_only_the_link(self):
        people = json.loads(read(os.path.join(self.out, 'data', 'people.json')))['people']
        ids = {p['id'] for p in people if p.get('isLiving')}
        for p in people:
            for s in p.get('spouses') or []:
                if isinstance(s, dict) and s.get('id') in ids:
                    self.assertEqual(set(s) - {'id', 'relation', 'order'}, set(), p['id'])

    def test_no_living_name_or_old_id_is_in_anything_written(self):
        bad = []
        for path in text_files(self.out):
            t = read(path)
            for n in NAMES + list(LIVING):
                if re.search(r'(?<![\w-])' + re.escape(n) + r'(?![\w-])', t): bad.append((os.path.relpath(path, self.out), n))
        self.assertEqual(bad, [])

    def test_the_site_folder_itself_is_not_changed(self):
        self.assertIn('Daniel Hartley', read(os.path.join(self.site, 'data', 'people.json')))

    def test_the_build_says_so_and_cleans_up(self):
        info = json.loads(read(os.path.join(self.out, 'engine-build.json')))
        self.assertEqual(info['privacy'], {'hideLiving': True, 'people': 4})
        self.assertNotIn(tempfile.gettempdir() + os.sep + 'hide-living-', self.log)


class LeakCheck(unittest.TestCase):
    def test_a_full_name_left_in_a_page_stops_the_build(self):
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, 'out'); os.makedirs(out)
            with open(os.path.join(out, 'page.html'), 'w', encoding='utf-8') as f: f.write('<p>Kate Hartley</p>')
            info = {'people': [{'id': 'living-4', 'names': ['Kate Hartley'], 'old': 'kate-hartley'}]}
            errs = privacy.check(out, info)
            self.assertEqual(len(errs), 1)
            self.assertIn('living-4', errs[0])
            self.assertNotIn('Kate', errs[0])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Relationships(unittest.TestCase):
    def fam(self):
        P = lambda i, sex, parents=(), spouses=(): {'id': i, 'sex': sex, 'parents': list(parents), 'children': [], 'spouses': [{'id': s} for s in spouses]}
        return [P('gp', 'M'), P('gm', 'F'), P('dad', 'M', ['gp', 'gm'], ['mum']), P('mum', 'F', [], ['dad']), P('me', 'M', ['dad', 'mum'], ['wife']),
                P('wife', 'F', [], ['me']), P('sis', 'F', ['dad', 'mum'], ['bil']), P('bil', 'M', [], ['sis']), P('son', 'M', ['me', 'wife']),
                P('dil', 'F', [], ['son']), P('gs', 'M', ['son', 'dil']), P('ggd', 'F', ['gs']), P('niece', 'F', ['sis', 'bil']),
                P('uncle', 'M', ['gp', 'gm']), P('cousin', 'U', ['uncle']), P('wifedad', 'M'), P('far', 'U')]

    def test_labels(self):
        people = self.fam()
        for p in people:
            if p['id'] == 'wife': p['parents'] = ['wifedad']
        want = {'dad': 'Father', 'mum': 'Mother', 'gp': 'Grandfather', 'wife': 'Wife', 'sis': 'Sister', 'bil': 'Brother-in-law', 'son': 'Son',
                'dil': 'Daughter-in-law', 'gs': 'Grandson', 'ggd': 'Great-granddaughter', 'niece': 'Niece', 'uncle': 'Uncle', 'cousin': 'Cousin',
                'wifedad': 'Father-in-law', 'far': 'Living relative', 'me': 'Living relative'}
        got = {p['id']: privacy.label(people, 'me', p) for p in people if p['id'] in want}
        self.assertEqual(got, want)

    def test_german(self):
        people = self.fam()
        self.assertEqual(privacy.label(people, 'me', next(p for p in people if p['id'] == 'ggd'), 'de'), 'Urenkelin')

    def test_no_tree_owner_gives_the_plain_label(self):
        people = self.fam()
        self.assertEqual(privacy.label(people, '', people[0]), 'Living relative')


class Off(unittest.TestCase):
    def test_off_unless_true(self):
        for v in (None, {}, {'hideLiving': False}, {'hideLiving': 'yes'}, True):
            self.assertFalse(privacy.enabled({'privacy': v} if v is not None else {}), v)
        self.assertTrue(privacy.enabled({'privacy': {'hideLiving': True}}))

    def test_a_site_without_the_setting_builds_as_before(self):
        tmp = tempfile.mkdtemp()
        try:
            a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
            self.assertEqual(build(SAMPLE, a)[0], 0)
            site = os.path.join(tmp, 'site'); shutil.copytree(SAMPLE, site)
            p = os.path.join(site, 'site.config.json')
            cfg = json.loads(read(p)); cfg['privacy'] = {'hideLiving': False}
            with open(p, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1)
            self.assertEqual(build(site, b)[0], 0)
            fa, fb = files(a), files(b)
            for k in ('engine-build.json',): fa.pop(k, None); fb.pop(k, None)
            self.assertEqual(sorted(fa), sorted(fb))
            self.assertEqual([k for k in fa if fa[k] != fb[k]], [])
            self.assertIn('Daniel Hartley', read(os.path.join(a, 'data', 'people.json')))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_no_long_dashes(self):
        for rel in ('build/privacy.py', 'tests/test_privacy.py'):
            t = read(os.path.join(ROOT, rel))
            self.assertFalse(chr(0x2014) in t or chr(0x2013) in t, rel)


if __name__ == '__main__':
    unittest.main(verbosity=1)
