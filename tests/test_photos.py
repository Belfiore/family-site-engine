#!/usr/bin/env python3
"""The Photos page (pages.photos): which pictures it shows, one tile for each, their years, the search index, privacy,
the thumbnails, the words, and "off means unchanged" (build/photos.py, tools/make-thumbs.py, docs/photos.md).

    python3 tests/test_photos.py

Made-up data only: the sample family and pictures drawn by tests/photos_fixtures.py. The tests of tools/make-thumbs.py
need Pillow (python3 -m pip install pillow) and are skipped, saying so, without it; the site build never needs it.
"""
import hashlib, html, json, os, re, shutil, struct, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, HERE)
import photos  # noqa: E402
import photos_fixtures  # noqa: E402

try:
    from PIL import Image
    PILLOW = True
except ImportError:
    PILLOW = False
NEEDS = 'needs Pillow: python3 -m pip install pillow'
BUILD = os.path.join(ROOT, 'build', 'build_site.py')
THUMBS = os.path.join(ROOT, 'tools', 'make-thumbs.py')
G = photos_fixtures.G


def build(site, out):
    p = subprocess.run([sys.executable, BUILD, '--site', site, '--out', out, '--previous', 'none', '--now', '2026-12-02T00:00:00Z'], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def read(*p):
    with open(os.path.join(*p), encoding='utf-8') as f: return f.read()


def files(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            with open(p, 'rb') as h: out[os.path.relpath(p, root).replace(os.sep, '/')] = hashlib.sha256(h.read()).hexdigest()
    return out


def change(site, fn):
    c = json.loads(read(site, 'site.config.json'))
    fn(c)
    with open(os.path.join(site, 'site.config.json'), 'w', encoding='utf-8') as f: json.dump(c, f, indent=1)


class Built(unittest.TestCase):
    """One build, read by many tests."""
    flags = {}

    @classmethod
    def setUpClass(cls):
        if cls is Built: raise unittest.SkipTest('the base of the tests below')
        cls.tmp = tempfile.mkdtemp(prefix='photos-test-')
        cls.site = photos_fixtures.make(os.path.join(cls.tmp, 'site'), **cls.flags)
        cls.out = os.path.join(cls.tmp, 'out')
        cls.code, cls.log = build(cls.site, cls.out)
        if cls.code: raise AssertionError(cls.log)
        cls.page = read(cls.out, 'photos.html')
        cls.index = json.loads(read(cls.out, 'photos-index.json'))
        cls.items = {i['i']: i for i in cls.index['items']}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(getattr(cls, 'tmp', ''), ignore_errors=True)

    def item(self, name):
        return self.items['images-gallery-' + name]

    def names(self, it):
        return [self.index['people'][k]['n'] for k in it.get('p', [])]


class TestWhichPictures(Built):
    def test_each_picture_is_in_the_index_once_and_every_tile_says_which(self):
        ids = [i['i'] for i in self.index['items']]
        links = re.findall(r'<li class="ph-tile" id="photo=([^"]+)"[^>]*><a href="#photo=\1"', self.page)          # the link leads to the tile, without JavaScript too
        self.assertEqual(sorted(links), sorted(ids), 'one id for each picture, however many people are on it')
        self.assertEqual(len(ids), len(set(ids)))
        for n, i in re.findall(r'<li class="ph-tile"[^>]* data-n="(\d+)"[^>]*><a href="#photo=([^"]+)"', self.page): self.assertEqual(ids[int(n)], i)
        shown = [i['f'] for i in self.index['items']]
        self.assertEqual(len(shown), len(set(shown)), 'no file has two tiles')

    def test_a_thumbnail_is_never_a_tile(self):
        self.assertFalse([i['f'] for i in self.index['items'] if '/thumbs/' in i['f']])

    def test_a_page_that_shows_only_the_small_copy_gives_the_whole_picture(self):
        it = self.item('barge-1902')
        self.assertEqual((it['f'], it['g']), (G + 'barge-1902.png', G + 'thumbs/barge-1902.png'))
        self.assertEqual(it['o'], ['images-gallery-barge-1902-boxed'])
        self.assertFalse([i for i in self.items if 'thumbs' in i])

    def test_other_cuts_of_a_record_are_one_tile(self):
        it = self.item('census-1881')
        self.assertEqual(it['f'], G + 'census-1881.png', 'the clean whole page stands for the record')
        self.assertEqual(sorted(it['o']), ['images-gallery-census-1881-crop', 'images-gallery-census-1881-highlighted'], 'their links still open it')
        self.assertNotIn('images-gallery-census-1881-crop', self.items)
        self.assertIn('close', it['w'].split(), 'and their words are searched')

    def test_the_same_bytes_twice_are_one_tile_with_everyone(self):
        self.assertEqual(self.names(self.item('copy-a')), ['Thomas Hartley', 'Mary Ann Hartley'])
        self.assertNotIn('images-gallery-copy-b', self.items)

    def test_the_site_can_say_two_files_are_the_same_picture(self):
        self.assertNotIn('images-gallery-twin-two', self.items)
        self.assertIn('zeppelin', self.item('twin-one')['w'].split())

    def test_a_picture_only_on_a_page_keeps_its_words(self):
        it = self.item('porch-1950')
        self.assertEqual((it['t'], it['a']), ('The porch at Scarborough, summer 1950', 'Two chairs on a porch'))

    def test_what_is_left_out(self):
        every = json.dumps(self.index) + self.page
        for f in ('excluded', 'on-disk', 'review/sheet', 'unpublished', 'pratt'):
            self.assertNotIn(G + f, every, f)
        for why in ('named in pages.photos.exclude (1)', 'in a review, test or notes folder (1)', 'only of people the site does not show (1)'):
            self.assertIn(why, self.log)

    def test_a_document_of_pages_is_one_tile_with_a_count(self):
        it = self.item('minutes-p1')
        self.assertEqual([p['f'] for p in it['s']], [G + 'minutes-p%d.png' % i for i in (1, 2, 3)])
        self.assertEqual(it['t'], 'Chapel minutes, 1912')
        self.assertIn('organ', it['s'][1]['w'].split(), 'each page is found by its own words')
        book = self.items['the-mill-notebook']
        self.assertEqual((len(book['s']), book['t'], book['t_de']), (6, 'The mill notebook', 'Das Notizbuch der Mühle'))
        self.assertEqual(book['s'][1]['c'], 'Leaf 2 Notes on barges.', 'a break in a caption is a space')
        self.assertIn('>6 pages<', self.page)
        self.assertIn('data-label-de="6 Seiten"', self.page)
        self.assertEqual(sum(1 for i in self.items.values() if 'notebook' in i['f']), 1)

    def test_the_kinds_and_their_counts(self):
        kinds = [photos.KINDS[i['k']] for i in self.index['items']]
        self.assertEqual(photos.KINDS[self.item('clipping-1931')['k']], 'newspaper')
        self.assertEqual(photos.KINDS[self.item('census-1881')['k']], 'document')
        self.assertEqual(photos.KINDS[self.item('porch-1950')['k']], 'photo')
        for k in photos.KINDS:
            self.assertRegex(self.page, r'data-kind="%s"[^>]*>.*?<span class="ph-n">%d</span>' % (k, kinds.count(k)))


class TestTiles(Built):
    def test_the_grid_shows_small_files_with_their_size(self):
        tiles = re.findall(r'<li class="ph-tile" id="[^"]+" data-n="\d+" style="--r:([\d.]+)"><a [^>]*><span class="ph-pic"><img data-src="([^"]+)" alt="([^"]*)" width="(\d+)" height="(\d+)"', self.page)
        self.assertEqual(len(tiles), len(self.items))
        for r, src, alt, w, h in tiles:
            self.assertTrue(alt, src + ' has alt text')
            size = photos.image_size(os.path.join(self.out, src))
            self.assertEqual((int(w), int(h)), size, src)
            self.assertAlmostEqual(float(r), size[0] / size[1], 2)
        srcs = [t[1] for t in tiles]
        self.assertIn(G + 'thumbs/thomas-1890.png', srcs)
        self.assertIn(G + 'mary-ann.png', srcs, 'a thumbnail that is a crop would cut the picture')
        self.assertNotIn(G + 'thumbs/mary-ann.png', srcs)

    def test_two_lines_under_a_tile(self):
        li = next(x for x in self.page.split('<li ') if 'photo=images-gallery-copy-a"' in x)
        self.assertIn('<span class="ph-title">The Leeds outing</span>', li)
        self.assertIn('<span class="ph-who">Thomas Hartley, Mary Ann Hartley</span>', li)
        li = next(x for x in self.page.split('<li ') if 'photo=images-gallery-thomas-1890"' in x)
        self.assertIn('data-label-de="Thomas in der Fabrik, 1890"', li)
        self.assertIn('1890</span></span></a>', li)

    def people(self):
        return self.page.split('data-view="people">\n<section')[1].split('<div class="ph-view" data-view="time"')[0]

    def test_everyone_on_a_picture_by_family_name_with_their_pictures(self):
        heads = re.findall(r'data-person="([^"]+)".*?<span>([^<]+)</span>(?: <span class="ph-life">([^<]+)</span>)? <span class="ph-n">(\d+)</span>', self.people(), re.S)
        self.assertEqual([h[0] for h in heads], ['mary-ann-briggs', 'thomas-hartley', 'susan-hartley', 'henri-moreau', 'marguerite-moreau'], 'by family name, then by age')
        self.assertEqual(heads[1][1:3], ('Thomas Hartley', '1848-1912'))
        self.assertEqual(heads[2][1:3], ('Susan Hartley', ''), 'a living person is a name only')
        for part in self.people().split('<section')[0:]:
            who = re.search(r'data-person="([^"]+)"', part)
            tiles = re.findall(r'data-n="(\d+)"', part)
            if who:
                k = next(n for n, p in enumerate(self.index['people']) if p['i'] == who.group(1))
                self.assertEqual(sorted(map(int, tiles)), [n for n, i in enumerate(self.index['items']) if k in i.get('p', [])], who.group(1))
        self.assertEqual(self.people().count('href="#photo=images-gallery-copy-a"'), 2, 'a picture of two people is under both')

    def test_the_pictures_of_nobody_come_last(self):
        last = self.people().split('id="ph-other"')[1]
        self.assertIn('data-label-de="Weitere Bilder"', last)
        self.assertNotIn('data-person', last)
        for i in self.index['items']: self.assertEqual('href="#photo=%s"' % i['i'] in last, 'p' not in i, i['i'])
        self.assertIn('5 people', self.log)

    def test_a_name_in_a_title_does_not_tie_a_picture_to_a_person(self):
        self.assertNotIn('p', self.item('namesake'))

    def test_the_strip_has_each_family_once(self):
        self.assertEqual(re.findall(r'class="ph-jump" data-group="(f-[^"]+|other)"[^>]*>([^<]+)<', self.page), [('f-briggs', 'Briggs'), ('f-hartley', 'Hartley'), ('f-moreau', 'Moreau'), ('other', 'Other pictures')])

    def test_decades_in_order_with_undated_last(self):
        time = self.page.split('<div class="ph-view" data-view="time" hidden>')[1]
        groups = re.findall(r'<section class="ph-group(?: is-one)?" id="ph-([^"]+)"[^>]* data-from="(\d+)"', time)
        self.assertEqual([g for g, _ in groups], ['1870', '1880', '1890', '1900', '1910', '1920', '1930', '1950', 'undated'])
        self.assertNotIn('ph-tile', time, 'the browser copies the tiles from the page')
        starts = [int(n) for _, n in groups]
        self.assertEqual((starts[0], starts), (0, sorted(starts)))
        years = [i['w'] for i in self.index['items']]
        self.assertTrue(all('1890s' in w.split() for w in years[starts[2]:starts[3]]))
        self.assertIn(self.items['images-gallery-undated'], self.index['items'][starts[-1]:])
        self.assertIn('data-label-de="Ohne Jahr"', time)
        self.assertIn('data-label-de="5 Personen · ', self.page)

    def test_it_is_an_engine_page(self):
        self.assertIn('href="photos.html"', read(self.out, 'index.html'), 'in the bar of every page')
        for s in ('photos.js', 'photos.css', 'media-viewer.js', 'archive-search.js'): self.assertIn(s, self.page)
        self.assertNotRegex(self.page, r'(?:src|href)="https?://(?!fonts\.)')
        self.assertNotIn(chr(0x2014), self.page)


class TestPrivacy(Built):
    def test_a_living_person_is_a_name_only(self):
        p = next(p for p in self.index['people'] if p['i'] == 'susan-hartley')
        self.assertEqual(set(p), {'i', 'n', 'w'})
        self.assertEqual(p['w'], 'hartley susan', 'not her other names')
        self.assertNotIn('1961', json.dumps(self.index))
        self.assertNotIn('quillfeather', json.dumps(self.index).lower())

    def test_a_dead_person_has_years_and_every_name(self):
        p = next(p for p in self.index['people'] if p['i'] == 'henri-moreau')
        self.assertEqual(p['l'], ['1879', '1944'])
        for w in ('henry', 'morrow', 'muller', 'mueller'): self.assertIn(w, p['w'].split())

    def test_nothing_of_a_hidden_person(self):
        self.assertNotIn('pratt', (json.dumps(self.index) + self.page).lower())


class TestHideLiving(Built):
    flags = {'hide': True}

    def test_a_picture_only_of_a_living_person_is_not_there(self):
        text = json.dumps(self.index) + self.page
        self.assertNotIn('susan', text.lower())
        self.assertNotIn('garden party', text)


class TestNobody(Built):
    flags = {'nobody': True}

    def test_a_site_whose_pictures_have_no_people_is_by_time_alone(self):
        self.assertFalse([i for i in self.index['items'] if 'p' in i])
        self.assertNotIn('data-view="people"', self.page)
        self.assertNotIn('ph-by', self.page)
        self.assertIn('<div class="ph-view" data-view="time">', self.page)
        self.assertEqual(self.page.count('<li class="ph-tile"'), len(self.items))


class TestYears(unittest.TestCase):
    def test_a_year_clearly_written(self):
        for s, y in (('Wedding, 1898', 1898), ('Yard in 1890 and 1890', 1890), ('Census 1881, page 4', 1881), ('12 May 1912', 1912), ('About 1905', 1905)):
            self.assertEqual(photos.year_in_text(s), y, s)

    def test_not_a_year_or_not_clear(self):
        for s in ('1890 or 1891', 'Portrait, born 1850', 'Thomas, died 1920', 'image 696 of 1607', 'page 1812', 'act 1743', 'Shared by a cousin, 16 December 2026',
                  'the 1890s', 'The mill at 1850 Mill Road', 'plot 1702/3', 'no. 1899', 'nothing at all', ''):
            self.assertIsNone(photos.year_in_text(s), s)

    def test_a_file_name(self):
        for s, y in (('a/1911-census-p1904.jpg', 1911), ('a/census-1881-leeds.png', 1881), ('a/act-1853.jpg', None), ('a/IMG_1950.jpg', None), ('a/scan-2019.jpg', None),
                     ('a/1880-1890.jpg', 1880), ('a/yard-1880-1890.jpg', None), ('a/2026-index-search.png', None)):
            self.assertEqual(photos.year_in_name(s), y, s)

    def test_the_data_comes_first(self):
        t = {'file': 'a/1911-yard.jpg', 'title': 'The yard, 1912', 'people': []}
        self.assertEqual(photos.year_of(dict(t, date='1899-05')), 1899)
        self.assertIsNone(photos.year_of(dict(t, dateDisplay='between 1899 and 1904')), 'the data says it is not one year')
        self.assertEqual(photos.year_of(t), 1911)
        self.assertEqual(photos.year_of({'file': 'a/yard.jpg', 'title': 'The yard', 'source': {'date': '1899'}}), 1899)
        self.assertIsNone(photos.year_of({'file': 'a/yard.jpg', 'title': 'The yard', 'date': '2026-11-27', 'source': {'date': '2026-11-27', 'type': 'family papers'}}), 'the day papers were shared')


class TestSizes(unittest.TestCase):
    def write(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, 'wb') as f: f.write(data)
        return p

    def setUp(self): self.tmp = tempfile.mkdtemp()
    def tearDown(self): shutil.rmtree(self.tmp)

    def test_the_size_of_each_kind_of_file(self):
        frame = lambda w, h: b'\xff\xc0' + struct.pack('>HBHHB', 11, 8, h, w, 1) + b'\0\0\0'
        exif = b'Exif\0\0MM\0*\0\0\0\x08' + struct.pack('>HHHIHH', 1, 0x0112, 3, 1, 6, 0) + b'\0\0\0\0'
        self.assertEqual(photos.image_size(self.write('a.jpg', b'\xff\xd8' + frame(300, 200))), (300, 200))
        self.assertEqual(photos.image_size(self.write('b.jpg', b'\xff\xd8\xff\xe1' + struct.pack('>H', len(exif) + 2) + exif + frame(300, 200))), (200, 300), 'a phone held sideways')
        self.assertEqual(photos.image_size(self.write('c.gif', b'GIF89a' + struct.pack('<HH', 7, 9) + b'\0' * 9)), (7, 9))
        self.assertEqual(photos.image_size(self.write('d.webp', b'RIFF\0\0\0\0WEBPVP8X' + struct.pack('<II', 10, 0) + (299).to_bytes(3, 'little') + (199).to_bytes(3, 'little') + b'\0' * 9)), (300, 200))
        self.assertEqual(photos.image_size(self.write('e.svg', b'<svg xmlns="x" viewBox="0 0 640 480"><rect/></svg>')), (640, 480))
        self.assertIsNone(photos.image_size(self.write('f.jpg', b'not a picture')))
        self.assertIsNone(photos.image_size(os.path.join(self.tmp, 'missing.png')))

    def test_which_thumbnail_will_do(self):
        full = (1200, 800, 900000)
        self.assertIsNone(photos.usable_thumb('t', (300, 200, 20000), full))
        self.assertEqual(photos.usable_thumb('t', None, full), 'missing')
        self.assertEqual(photos.usable_thumb('t', (300, 300, 20000), full), 'another shape')
        self.assertEqual(photos.usable_thumb('t', (300, 200, 400000), full), 'heavy')


class TestSwitch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='photos-test-')
        self.site, self.out = os.path.join(self.tmp, 'site'), os.path.join(self.tmp, 'out')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_off_is_the_site_without_it(self):
        photos_fixtures.make(self.site, on=False)
        self.assertEqual(build(self.site, self.out)[0], 0)
        change(self.site, lambda c: c['pages'].update(photos=False))
        code, log = build(self.site, self.out + '-false')
        self.assertEqual(code, 0, log)
        a, b = files(self.out), files(self.out + '-false')
        for x in (a, b): self.assertTrue(x.pop('engine-build.json'))         # it holds the time of the build
        self.assertEqual(a, b, 'false and missing are the same build')
        for f in a: self.assertNotIn('photos', os.path.basename(f), 'no file of the Photos page is sent')
        self.assertNotIn('photos.', log)
        self.assertNotIn('note: photos', log)

    def test_only_its_own_files_are_added(self):
        photos_fixtures.make(self.site, on=False)
        build(self.site, self.out)
        # the page itself, its settings in the bar of every other page, and what the shared files say about the bar
        change(self.site, lambda c: c['pages'].update(photos=True))
        code, log = build(self.site, self.out + '-on')
        self.assertEqual(code, 0, log)
        a, b = files(self.out), files(self.out + '-on')
        v = os.listdir(os.path.join(self.out, 'engine'))[0]
        self.assertEqual(sorted(set(b) - set(a)), sorted(['engine/%s/content-pages.css' % v, 'engine/%s/photos.css' % v, 'engine/%s/photos.js' % v, 'photos-index.json', 'photos.html']))
        self.assertFalse(set(a) - set(b))
        for f in ('media-assets.json', 'data/people.json', 'data/sources.json'): self.assertEqual(a[f], b[f], f)

    def test_it_needs_the_viewer(self):
        photos_fixtures.make(self.site)
        change(self.site, lambda c: c.pop('media'))
        code, log = build(self.site, self.out)
        self.assertEqual(code, 1)
        self.assertIn('it needs "media": { "viewer": true }', log)

    def test_it_never_writes_over_a_page_of_the_site(self):
        photos_fixtures.make(self.site)
        with open(os.path.join(self.site, 'photos.html'), 'w') as f: f.write('<p>mine</p>')
        code, log = build(self.site, self.out)
        self.assertEqual(code, 1)
        self.assertIn('already has photos.html', log)

    def test_a_site_with_no_pictures_says_so(self):
        import media_fixtures
        media_fixtures.plain(self.site)
        shutil.rmtree(os.path.join(self.site, 'images'))
        change(self.site, lambda c: c.update(media={'viewer': True}, pages=dict(c['pages'], photos=True)))
        code, log = build(self.site, self.out)
        self.assertEqual(code, 0, log)
        self.assertIn('There are no pictures on this site yet.', html.unescape(read(self.out, 'photos.html')))


class TestWords(unittest.TestCase):
    def test_both_languages_without_dashes(self):
        en, de = (json.loads(read(ROOT, 'engine', 'i18n', l + '.json')) for l in ('en', 'de'))
        keys = [k for k in en if k.startswith('photos.')]
        self.assertTrue(keys)
        self.assertEqual(sorted(keys), sorted(k for k in de if k.startswith('photos.')))
        used = set(re.findall(r"I\.t\('(photos\.\w+)'", read(ROOT, 'engine', 'photos.js')))
        for k in used: self.assertIn(k, en)
        for f in ('engine/photos.js', 'engine/photos.css', 'build/photos.py', 'templates/photos.html', 'tools/make-thumbs.py', 'docs/photos.md', 'engine/i18n/en.json', 'engine/i18n/de.json'):
            for c in (0x2014, 0x2013): self.assertNotIn(chr(c), read(ROOT, *f.split('/')), f)

    def test_words_are_read_alike(self):
        self.assertEqual(photos.fold("O'Brien's Müller-Weiß, Łódź 1905"), ['obrien', 'muller', 'weiss', 'lodz', '1905'])
        self.assertEqual(photos.tokens(['Müller']), ['mueller', 'muller'])


@unittest.skipUnless(PILLOW, NEEDS)
class TestThumbnails(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='photos-thumbs-')
        self.site = photos_fixtures.make(os.path.join(self.tmp, 'site'))
        self.dir = os.path.join(self.site, 'images', 'gallery')
        im = Image.effect_noise((1600, 1000), 80).convert('RGB')           # heavy, and only on a page
        exif = Image.Exif(); exif[0x0112] = 6; exif[0x010F] = 'A camera'
        im.save(os.path.join(self.dir, 'porch-1950.png'))
        im.save(os.path.join(self.dir, 'mary-ann.jpg'), exif=exif, quality=95)
        os.remove(os.path.join(self.dir, 'mary-ann.png'))
        p = os.path.join(self.site, 'data', 'people.json')
        s = read(p).replace(G + 'mary-ann.png', G + 'mary-ann.jpg')
        with open(p, 'w', encoding='utf-8') as f: f.write(s)
        with open(os.path.join(self.dir, 'thumbs', 'porch-1950.jpg'), 'wb') as f: f.write(b'something else that was here')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, *args):
        p = subprocess.run([sys.executable, THUMBS, '--site', self.site] + list(args), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout

    def test_only_what_is_missing_is_made_and_nothing_else_is_touched(self):
        before = files(self.site)
        code, log = build(self.site, os.path.join(self.tmp, 'before'))
        self.assertIn('2 pictures have no thumbnail', log)
        self.assertIn('Run tools/make-thumbs.py', log)
        self.assertIn('2 thumbnails to make', self.run_tool('--dry-run'))
        self.assertEqual(files(self.site), before, 'a dry run changes nothing')
        self.assertIn('2 thumbnails made', self.run_tool())
        after = files(self.site)
        new = {G + 'thumbs/mary-ann.jpg', G + 'thumbs/porch-1950-2.jpg'}
        self.assertEqual(set(after) - set(before) - {'data/assets.json'}, new)
        self.assertEqual({f: h for f, h in after.items() if f in before and f != 'data/assets.json'}, {f: h for f, h in before.items() if f != 'data/assets.json'}, 'no original changed')
        doc = json.loads(read(self.site, 'data', 'assets.json'))
        self.assertEqual(doc['thumbs'], {G + 'mary-ann.jpg': G + 'thumbs/mary-ann.jpg', G + 'porch-1950.png': G + 'thumbs/porch-1950-2.jpg'})
        with Image.open(os.path.join(self.site, *(G + 'thumbs/mary-ann.jpg').split('/'))) as t:
            self.assertEqual(t.size, (300, 480), 'turned upright, 480 on the long edge')
            self.assertFalse(dict(t.getexif()), 'nothing the camera wrote')
        # the page uses them, the other pages do not change, and there is nothing more to do
        out = os.path.join(self.tmp, 'after')
        code, log = build(self.site, out)
        self.assertEqual(code, 0, log)
        self.assertNotIn('no thumbnail', log)
        page = read(out, 'photos.html')
        self.assertIn('data-src="%sthumbs/mary-ann.jpg"' % G, page)
        self.assertEqual(files(os.path.join(self.tmp, 'before'))['media-assets.json'], files(out)['media-assets.json'])
        self.assertIn('0 thumbnails made', self.run_tool())
        self.assertEqual(files(self.site), after)

    def test_a_thumbnail_somebody_made_is_noted_not_made_again(self):
        with Image.open(os.path.join(self.dir, 'mary-ann.jpg')) as im: small = im.rotate(-90, expand=True).resize((250, 400))
        p = os.path.join(self.dir, 'thumbs', 'mary-ann.jpg')
        small.save(p)
        with open(p, 'rb') as f: was = f.read()
        self.assertIn('1 there already', self.run_tool())
        with open(p, 'rb') as f: self.assertEqual(f.read(), was)

    def test_it_says_when_the_page_is_off(self):
        change(self.site, lambda c: c['pages'].pop('photos'))
        p = subprocess.run([sys.executable, THUMBS, '--site', self.site], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('no Photos page', p.stderr)


if __name__ == '__main__':
    unittest.main()
