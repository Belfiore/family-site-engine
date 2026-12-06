#!/usr/bin/env python3
"""The research tools for highlights: recovering painted boxes as regions (tools/regions-from-baked.py), the contact
sheet (tools/check-highlights.py), the looser name match (tools/suggest-highlights.py), and the sample's census page
(tools/make-sample-census.py).

    python3 tests/test_highlight_tools.py

Every picture here is drawn by the test: a made-up ruled page, and the sample family. The tests that open a picture
need Pillow (python3 -m pip install pillow) and are skipped, saying so, without it; the site build never needs it.
"""
import base64, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, HERE)
import media, sitecfg, validate  # noqa: E402
import media_fixtures  # noqa: E402

try:
    from PIL import Image, ImageDraw
    PILLOW = True
except ImportError:
    PILLOW = False
NEEDS = 'needs Pillow: python3 -m pip install pillow'
RECOVER = os.path.join(ROOT, 'tools', 'regions-from-baked.py')
SHEET = os.path.join(ROOT, 'tools', 'check-highlights.py')
SUGGEST = os.path.join(ROOT, 'tools', 'suggest-highlights.py')
CENSUS = os.path.join(ROOT, 'tools', 'make-sample-census.py')
W, H = 1200, 900
BOXES = [(60, 300, 1140, 340), (60, 346, 1140, 386), (400, 640, 800, 700)]       # two on neighbouring lines, one elsewhere


def run(script, *args):
    p = subprocess.run([sys.executable, script] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def digest(path):
    with open(path, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()


def page():
    """A made-up ruled page: paper, a heading band, ruled lines, and dark blocks where the writing would be."""
    im = Image.new('RGB', (W, H), (242, 236, 222))
    d = ImageDraw.Draw(im)
    d.rectangle((40, 120, W - 40, H - 60), outline=(40, 32, 26), width=2)
    d.line((40, 200, W - 40, 200), fill=(40, 32, 26), width=2)
    for i, x in enumerate(range(80, W - 120, 150)):
        d.rectangle((x, 150, x + 90, 164), fill=(60, 50, 40))                   # the column headings
    for row, y in enumerate(range(246, H - 60, 46)):
        d.line((40, y, W - 40, y), fill=(170, 160, 140), width=1)
        for i, x in enumerate(range(80, W - 120, 150)):
            d.rectangle((x, y - 30, x + 40 + ((row * 7 + i * 13) % 60), y - 18), fill=(50, 42, 36))
    return im


def marked(clean, boxes=BOXES, tint=True):
    im = clean.copy()
    d = ImageDraw.Draw(im, 'RGBA')
    for i, b in enumerate(boxes):
        d.rectangle(b, outline=(204, 32, 32, 255), width=4, fill=(255, 230, 0, 80) if tint and i == len(boxes) - 1 else None)
    return im


def fractions(b):
    return {'x': b[0] / W, 'y': b[1] / H, 'w': (b[2] + 1 - b[0]) / W, 'h': (b[3] + 1 - b[1]) / H}


@unittest.skipUnless(PILLOW, NEEDS)
class TestRecover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='hl-tools-')
        self.clean = os.path.join(self.tmp, 'page.png')
        self.baked = os.path.join(self.tmp, 'page-boxed.png')
        self.out = os.path.join(self.tmp, 'page.regions.json')
        self.im = page()
        self.im.save(self.clean)
        marked(self.im).save(self.baked)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def regions(self, *extra, baked=None, clean=None):
        code, out, err = run(RECOVER, '--baked', baked or self.baked, '--clean', clean or self.clean, '--out', self.out, *extra)
        self.assertEqual(code, 0, out + err)
        with open(self.out, encoding='utf-8') as f: return json.load(f)

    def close_to(self, doc, boxes=BOXES):
        got = [h['region'] for h in doc['highlights']]
        self.assertEqual(len(got), len(boxes), got)
        for rg, b in zip(got, boxes):
            want = fractions(b)
            self.assertEqual(rg['type'], 'rect')
            for k in 'xywh':
                self.assertAlmostEqual(rg[k], want[k], delta=0.004, msg='%s of %s: %s, wanted %s' % (k, b, rg, want))

    def test_the_boxes_come_back_where_they_were_painted(self):
        doc = self.regions()
        self.close_to(doc)
        self.assertEqual(doc['size'], [W, H])
        self.assertEqual([h['id'] for h in doc['highlights']], ['recovered-1', 'recovered-2', 'recovered-3'], 'from the top of the page down')

    def test_two_boxes_on_neighbouring_lines_stay_two(self):
        rs = [h['region'] for h in self.regions()['highlights']]
        self.assertLess(rs[0]['y'] + rs[0]['h'], rs[1]['y'] + 0.001, 'the first ends before the second begins')

    def test_new_regions_are_unchecked_unless_the_owner_is_named(self):
        for h in self.regions()['highlights']:
            self.assertEqual(h['verification'], 'unchecked')
            self.assertNotIn('verifiedBy', h)
            self.assertEqual(h['method'], 'recovered-from-published-marked-copy')
        for h in self.regions('--verified-by', 'The Sample Owner')['highlights']:
            self.assertEqual((h['verification'], h['verifiedBy'], h['method']), ('verified', 'The Sample Owner', 'recovered-from-published-marked-copy'))

    def test_what_it_writes_is_what_assets_json_takes(self):
        doc = self.regions('--verified-by', 'The Sample Owner')
        root = validate.schema('family-data.schema.json')
        c = validate.Checker(root)
        c.check({'assets': [{'id': 'page', 'file': 'page.png', 'highlights': doc['highlights']}]}, root['$defs']['assetsFile'], 'assets.json')
        self.assertEqual(c.errors + c.warnings, [])
        for h in doc['highlights']:
            self.assertIsNone(media.region_problem(h['region']))
            self.assertEqual((h['label'], h['transcription'], h['supports']), ('', '', {}), 'it knows where a box is, not what it marks')

    def test_a_marked_copy_saved_again_as_a_jpeg_still_works(self):
        jpg, cj = os.path.join(self.tmp, 'page-boxed.jpg'), os.path.join(self.tmp, 'page.jpg')
        marked(self.im).save(jpg, quality=80)
        self.close_to(self.regions(baked=jpg))
        self.im.save(cj, quality=90)
        self.close_to(self.regions(baked=jpg, clean=cj))

    def test_it_changes_neither_picture_and_writes_one_file(self):
        before = (digest(self.baked), digest(self.clean), sorted(os.listdir(self.tmp)))
        self.regions()
        self.assertEqual((digest(self.baked), digest(self.clean)), before[:2])
        self.assertEqual(sorted(os.listdir(self.tmp)), sorted(before[2] + ['page.regions.json']))

    def refused(self, words, baked=None, clean=None):
        code, out, err = run(RECOVER, '--baked', baked or self.baked, '--clean', clean or self.clean, '--out', self.out)
        self.assertEqual(code, 2, out + err)
        self.assertIn('Refused.', err)
        self.assertIn(words, err)
        self.assertFalse(os.path.exists(self.out), 'nothing is written when it refuses')

    def test_it_refuses_pictures_of_different_sizes(self):
        half = os.path.join(self.tmp, 'half.png')
        self.im.resize((W // 2, H // 2)).save(half)
        self.refused('not the same size', clean=half)

    def test_it_refuses_two_pictures_that_do_not_differ(self):
        self.refused('do not differ', baked=self.clean)

    def test_a_box_round_the_whole_page_is_never_recovered(self):
        frame = os.path.join(self.tmp, 'frame.png')
        marked(self.im, [(8, 8, W - 9, H - 9)], tint=False).save(frame)
        self.refused('marks the whole page', baked=frame)
        # with real boxes as well, the real ones come back and the page box is named and left out
        both = os.path.join(self.tmp, 'both.png')
        marked(self.im, [(8, 8, W - 9, H - 9)] + BOXES[2:], tint=False).save(both)
        doc = self.regions(baked=both)
        self.close_to(doc, BOXES[2:])
        self.assertTrue(any('whole page' in n for n in doc['notes']), doc['notes'])

    def test_it_refuses_marks_that_are_not_boxes(self):
        im = self.im.copy()
        d = ImageDraw.Draw(im)
        d.line((300, 420, 700, 420), fill=(204, 32, 32), width=5)                       # an underline
        d.line((820, 300, 850, 340, 910, 250), fill=(204, 32, 32), width=6)             # a tick
        p = os.path.join(self.tmp, 'underlined.png')
        im.save(p)
        self.refused('not box shaped', baked=p)

    def test_it_refuses_a_different_page(self):
        other = Image.new('RGB', (W, H), (242, 236, 222))
        d = ImageDraw.Draw(other)
        for row, y in enumerate(range(60, H - 40, 37)):
            for i, x in enumerate(range(50, W - 100, 130)):
                d.rectangle((x, y, x + 30 + ((row * 11 + i * 17) % 70), y + 11), fill=(50, 42, 36))
        p = os.path.join(self.tmp, 'other.png')
        other.save(p)
        self.refused('not the same capture', baked=p)


@unittest.skipUnless(PILLOW, NEEDS)
class TestContactSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='hl-sheet-')
        self.site = os.path.join(self.tmp, 'site')
        shutil.copytree(os.path.join(ROOT, 'sample'), self.site)
        self.out = os.path.join(self.tmp, 'sheet.html')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def assets(self, fn):
        p = os.path.join(self.site, 'data', 'assets.json')
        with open(p, encoding='utf-8') as f: doc = json.load(f)
        fn(doc)
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)

    def sheet(self, *extra):
        code, out, err = run(SHEET, '--site', self.site, '--out', self.out, *extra)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, '')
        with open(self.out, encoding='utf-8') as f: return f.read(), out

    def test_one_card_for_each_region_with_what_to_check_it_against(self):
        page, said = self.sheet()
        self.assertIn('3 regions on 1 picture; 0 flagged', said)
        self.assertEqual(page.count('<div class="card'), 3)
        crops = re.findall(r'src="data:image/jpeg;base64,([^"]+)"', page)
        self.assertEqual(len(crops), 3, 'the sheet is one file: every crop is inside it')
        self.assertNotIn('src="http', page)
        for words in ('census-1881-park-row', 'images/records/census-1881-park-row.png', 'row-thomas', 'row-mary-ann', 'row-ellen',
                      'supports thomas-hartley', 'supports ellen-hartley', '4% of the picture', 'verified',
                      'Thomas Hartley, Head, Mar., 33, Wool Merchant, Yorks. Leeds', 'Should contain'):
            self.assertIn(words, page)
        self.assertNotIn('No band of column headings', page, 'the ruled page has its headings above each crop')
        im = Image.open(io.BytesIO(base64.b64decode(crops[0])))
        full = Image.open(os.path.join(self.site, 'images', 'records', 'census-1881-park-row.png'))
        self.assertGreater(im.size[0], 1000)
        self.assertGreater(im.size[1], 3 * 50, 'the region, a line above, a line below, and the headings')
        self.assertLess(im.size[1], 0.3 * full.size[1], 'a crop, not the page')
        px = im.convert('RGB').resize((200, 60)).tobytes()                               # r, g, b for each pixel in turn
        red = sum(1 for i in range(0, len(px), 3) if px[i] > 150 and px[i + 1] < 90 and px[i + 2] < 90)
        self.assertGreater(red, 20, 'the region is outlined on the crop')

    def test_the_site_picture_is_never_touched(self):
        f = os.path.join(self.site, 'images', 'records', 'census-1881-park-row.png')
        before = digest(f)
        self.sheet()
        self.assertEqual(digest(f), before)

    def test_it_flags_and_never_fails(self):
        def fn(d):
            hs = d['assets'][0]['highlights']
            hs[0]['region'] = {'type': 'rect', 'x': 0, 'y': 0, 'w': 1, 'h': 1}
            hs[1]['transcription'] = ''
            hs[2]['region'] = {'type': 'rect', 'x': 0.5, 'y': 0.5}
            hs.append({'id': 'row-nobody', 'label': 'Hartley, a line', 'region': {'type': 'rect', 'x': 0.1, 'y': 0.6, 'w': 0.5, 'h': 0.04}, 'transcription': 'Hartley'})
        self.assets(fn)
        page, said = self.sheet()
        self.assertIn('4 regions on 1 picture; 4 flagged', said)
        for words in ('covers 100% of the picture (the limit is 85%): never drawn', 'no transcription: nothing to check the crop against',
                      'the region is not usable', 'marks a person but has no supports.personId'):
            self.assertIn(words, page)
            self.assertIn(words, said)
        self.assertEqual(page.count('class="card flag"'), 4)

    def test_a_region_about_a_living_person_has_no_crop_and_no_words(self):
        self.assets(lambda d: d['assets'][0]['highlights'][0].update(supports={'personId': 'susan-hartley'}, transcription='SECRET WORDS OF THE LIVING'))
        page, said = self.sheet()
        self.assertEqual(len(re.findall(r'src="data:image', page)), 2)
        self.assertNotIn('SECRET WORDS', page)
        self.assertIn('supports a living or hidden person (susan-hartley)', said)
        self.assertNotIn('Susan', page + said, 'the id, never the name')

    def test_one_asset_or_none(self):
        page, said = self.sheet('--asset', 'census-1881-park-row')
        self.assertEqual(page.count('<div class="card'), 3)
        os.remove(self.out)
        code, out, err = run(SHEET, '--site', self.site, '--out', self.out, '--asset', 'marriage-1874')
        self.assertEqual(code, 0)
        self.assertIn('No regions to check', out)
        self.assertFalse(os.path.exists(self.out))

    def test_a_site_that_cannot_be_read_is_still_exit_0(self):
        code, out, err = run(SHEET, '--site', os.path.join(self.tmp, 'nowhere'), '--out', self.out)
        self.assertEqual(code, 0, err)
        self.assertIn('No contact sheet was written', out)

    def test_recovered_regions_can_be_checked_before_they_are_in_the_data(self):
        clean = os.path.join(self.site, 'images', 'records', 'census-1881-park-row.png')
        im = Image.open(clean).convert('RGB')
        d = ImageDraw.Draw(im)
        d.rectangle((64, 423, 1736, 473), outline=(204, 32, 32), width=4)
        baked = os.path.join(self.tmp, 'census-boxed.png')
        im.save(baked)
        regions = os.path.join(self.tmp, 'census.regions.json')
        code, out, err = run(RECOVER, '--baked', baked, '--clean', clean, '--out', regions)
        self.assertEqual(code, 0, out + err)
        page, said = self.sheet('--regions', regions)
        self.assertIn('1 region on 1 picture', said)
        self.assertIn('recovered-1', page)
        self.assertIn('census-1881-park-row', page, 'it knows which asset the clean file is')
        self.assertIn('no transcription', page, 'the words are still to be filled in, and the sheet says so')

    def test_the_tools_files_are_never_published(self):
        for name in ('highlights.check.html', 'page.regions.json', os.path.join('images', 'records', 'census.regions.json')):
            with open(os.path.join(self.site, name), 'w') as f: f.write('{}')
        out = os.path.join(self.tmp, 'built')
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'build_site.py'), '--site', self.site, '--out', out, '--previous', 'none'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for name in ('highlights.check.html', 'page.regions.json', os.path.join('images', 'records', 'census.regions.json')):
            self.assertFalse(os.path.exists(os.path.join(out, name)), name)


class TestLooseMatch(unittest.TestCase):
    """Case and accents never count; a longer name may be a letter or two out; a short one must match."""
    def test_the_rule(self):
        for a, b in (('Hartley', 'HARTLEY,'), ('Hartley', 'hartly'), ('Müller', 'Muller'), ('Moreau', 'Moréau'), ('Pemberton', 'Pembertan'),
                     ('Pemberton', 'Pemberon'), ('Smith', 'Smyth'), ('Hoffmann', 'Hoffman'), ('Weiß', 'Weiss')):
            self.assertTrue(media.loosely(a, b), (a, b))
        for a, b in (('Lee', 'Leo'), ('Hart', 'Hurt'), ('Hartley', 'Bartlett'), ('Moreau', 'Moore'), ('Smith', ''), ('', ''), ('Hartley', 'Hardcastle')):
            self.assertFalse(media.loosely(a, b), (a, b))

    def test_the_suggestion_tool_uses_it_and_still_only_suggests(self):
        spec = importlib.util.spec_from_file_location('suggest_highlights', SUGGEST)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tmp = tempfile.mkdtemp(prefix='hl-suggest-')
        try:
            site = media_fixtures.make(os.path.join(tmp, 'site'), assets=False)
            # what OCR might make of the page: the surname in capitals with a letter dropped, and a neighbour's name
            mod.ocr_words = lambda path: [('HARTLY,', 200, 300, 160, 30, 2000, 1300), ('Pickles', 200, 400, 150, 30, 2000, 1300)]
            items = mod.suggest(site, sitecfg.load(site))
            hs = [h for i in items for h in i['highlights']]
            self.assertTrue(hs, 'a surname read a letter out is still found')
            for h in hs:
                self.assertEqual((h['verification'], h['locatedBy']), ('unchecked', 'suggestion'))
                self.assertEqual(h['transcription'], 'HARTLY,')
                self.assertNotEqual(h['supports']['personId'], 'susan-hartley', 'never a living person')
            before = {f: digest(os.path.join(site, 'data', f)) for f in os.listdir(os.path.join(site, 'data'))}
            code, out, err = run(SUGGEST, '--site', site, '--no-ocr')
            self.assertEqual(code, 0, out + err)
            self.assertEqual({f: digest(os.path.join(site, 'data', f)) for f in os.listdir(os.path.join(site, 'data'))}, before, 'it edits no data file')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_record_flagged_as_needing_no_regions_is_not_suggested(self):
        spec = importlib.util.spec_from_file_location('suggest_highlights', SUGGEST)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        site = os.path.join(ROOT, 'sample')
        items = mod.suggest(site, sitecfg.load(site), use_ocr=False)
        self.assertEqual([i['asset'] for i in items if i['asset'] in ('census-1881-leeds', 'marriage-1874', 'passenger-list-1899')], [])


class TestSampleCensus(unittest.TestCase):
    """The sample's census page: the regions in its data are the rows the page was drawn with, and its report is clean."""
    def test_the_regions_in_the_data_are_the_rows_of_the_page(self):
        code, out, err = run(CENSUS, '--check')
        self.assertEqual(code, 0, out + err)
        self.assertIn('the 3 regions agree with the page', out)

    def test_the_sample_has_regions_or_a_reason_for_every_document(self):
        site = os.path.join(ROOT, 'sample')
        cfg = sitecfg.load(site)
        assets, report = media.public(site, cfg)
        self.assertEqual((report['documents'], report['done'], report['notNeeded'], report['missing'], report['bakedFiles'], report['living']), (4, 1, 3, [], [], []))
        self.assertEqual(report['awaiting'] + report['withheld'], [])
        hs = assets['images/records/census-1881-park-row.png']['highlights']
        self.assertEqual([h['id'] for h in hs], ['row-thomas', 'row-mary-ann', 'row-ellen'])
        for h in hs:
            self.assertLess(media.region_area(h['region']), 0.05, 'a row, not the page')
        people = {p['id']: p for p in json.load(open(os.path.join(site, 'data', 'people.json'), encoding='utf-8'))['people']}
        for h in hs:
            self.assertFalse(people[h['supports']['personId']].get('isLiving'), 'no region on anyone living')
        r = validate.validate_site(site, cfg)
        self.assertEqual(r['errors'] + r['warnings'], [])

    @unittest.skipUnless(PILLOW, NEEDS)
    def test_the_picture_in_the_sample_is_the_one_the_tool_draws(self):
        tmp = tempfile.mkdtemp(prefix='hl-census-')
        try:
            out = os.path.join(tmp, 'page.png')
            code, said, err = run(CENSUS, '--out', out)
            self.assertEqual(code, 0, said + err)
            mine, theirs = Image.open(out), Image.open(os.path.join(ROOT, 'sample', 'images', 'records', 'census-1881-park-row.png'))
            self.assertEqual(mine.size, theirs.size)
            self.assertEqual(mine.size, (1800, 1240), 'the regions are fractions of this size')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
