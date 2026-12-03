"""Findings grouped by source: one source, one parent discovery; many facts from it, many findings under it.

Run: python3 tests/test_findings.py

The rules (build/findings.py), the history (discoveries/history.json keeps every finding), the page (one card for each
source, its findings stacked under it, a big group folded), a finding's own passage, a profile's Discoveries, the
data-findings blocks in a site's own pages, and privacy. Made-up data only (tests/findings_fixtures.py).
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, HERE)
import findings as F  # noqa: E402
import findings_fixtures as FX  # noqa: E402

BUILD = os.path.join(ROOT, 'build', 'build_site.py')


def build(site, out, previous, now):
    r = subprocess.run([sys.executable, BUILD, '--site', site, '--out', out, '--previous', previous, '--now', now], capture_output=True, text=True)
    if r.returncode: raise AssertionError(r.stdout + r.stderr)
    return r.stdout


def read(p):
    with open(p, encoding='utf-8') as f: return f.read()


def jload(p):
    with open(p, encoding='utf-8') as f: return json.load(f)


def cards_of(page):
    out = []
    for m in re.finditer(r'<li class="tl-card', page):
        depth = 0
        for t in re.finditer(r'<li\b|</li>', page[m.start():]):
            depth += 1 if t.group(0) == '<li' else -1
            if depth == 0:
                out.append(page[m.start():m.start() + t.end()])
                break
    return out


def e(id_, headline, src=None, url=None, sid=None, people=('p1',), found='2026-11-20', pub=None, image=None, kind='record'):
    d = {'id': id_, 'headline': headline, 'type': kind, 'personIds': list(people), 'focus': people[0] if people else None, 'found': found,
         'published': pub or found + 'T10:00:00Z', 'lines': ['a']}
    if src or url: d['source'] = {'text': src or '', 'url': url}
    if sid: d['sourceId'] = sid
    if image: d['image'] = image
    return d


# ------------------------------------------------------------------ which document a finding comes from
class Identity(unittest.TestCase):
    def test_four_addresses_for_one_ancestry_record_are_one_record(self):
        keys = {F.url_identity(u)[0] for u in FX.OBIT_URLS}
        self.assertEqual(keys, {'ancestry:9999:4242'})
        self.assertTrue(all(F.url_identity(u)[1] for u in FX.OBIT_URLS))

    def test_two_records_of_one_collection_are_two(self):
        a = F.url_identity('https://www.ancestry.com/search/collections/7777/records/1')[0]
        b = F.url_identity('https://www.ancestry.com/search/collections/7777/records/2')[0]
        self.assertNotEqual(a, b)

    def test_record_ids_of_other_archives(self):
        self.assertEqual(F.url_identity('https://www.familysearch.org/ark:/61903/1:1:abcd-12x?lang=en')[0], 'familysearch:1:1:ABCD-12X')
        self.assertEqual(F.url_identity('https://www.findagrave.com/memorial/123456/someone-made-up')[0], 'findagrave:123456')
        self.assertEqual(F.url_identity('https://www.newspapers.com/article/the-made-up-times/987/')[0], F.url_identity('https://www.newspapers.com/clip/987/name/')[0])

    def test_tracking_and_order_of_an_address_do_not_matter_but_its_page_does(self):
        self.assertEqual(F.url_identity('https://example.org/a/b/?id=3&utm_source=x')[0], F.url_identity('https://example.org/a/b?id=3')[0])
        self.assertNotEqual(F.url_identity('https://example.org/doc.pdf#page=5')[0], F.url_identity('https://example.org/doc.pdf#page=6')[0])
        self.assertEqual(F.url_identity('https://example.org/doc#top')[0], F.url_identity('https://example.org/doc')[0])

    def test_the_address_of_a_whole_website_says_nothing(self):
        for u in ('https://1950census.archives.gov/', 'https://www.deutsche-digitale-bibliothek.de/newspaper', 'https://geocoding.geo.census.gov/geocoder/'):
            self.assertTrue(F.general_url(F.url_identity(u)[0]), u)
        for u in ('https://www.oadbyremembers.org.uk/roll-of-honour/j-h-fitzmaurice/', 'https://news.example.org/veridian/?a=d&d=paper19470404'):
            self.assertFalse(F.general_url(F.url_identity(u)[0]), u)
        srcs = {'portal': {'id': 'portal', 'title': 'A weekly, 1923', 'url': 'https://papers.example.org/newspaper'}}
        groups, by, _ = F.group_findings([e('x1', 'A', src='An advertisement, 8 September 1923', url='https://papers.example.org/newspaper'),
                                          e('x2', 'B', src='A notice, 15 December 1923', url='https://papers.example.org/newspaper')], srcs)
        self.assertNotEqual(by['x1'], by['x2'])          # each is a source of its own, by its own words
        self.assertTrue(all(g['sourceId'] is None for g in groups))

    def test_a_bare_repository_name_says_nothing(self):
        for t in ('Ancestry', 'FamilySearch', 'Find a Grave', 'findmypast'):
            self.assertIsNone(F.text_identity(t), t)
        self.assertIsNotNone(F.text_identity('The Hartley family Bible'))

    def test_a_citation_that_names_a_source_is_that_source(self):
        groups, by, _ = F.group_findings([e('x1', 'A', src='1881 Census, Leeds!'), e('x2', 'B', sid='c')],
                                         {'c': {'id': 'c', 'title': '1881 census, Leeds'}})
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['sourceId'], 'c')
        self.assertEqual(groups[0]['title'], '1881 census, Leeds')

    def test_two_sources_with_one_title_are_not_merged_by_their_title(self):
        srcs = {'a': {'id': 'a', 'title': '1911 census'}, 'b': {'id': 'b', 'title': '1911 census'}}
        groups, by, _ = F.group_findings([e('x1', 'A', src='1911 census'), e('x2', 'B', src='1911 census')], srcs)
        self.assertEqual(by, {})          # the words cannot say which of the two, so neither finding is grouped

    def test_two_entries_for_one_record_in_sources_json_are_one_source(self):
        srcs = {'a': {'id': 'a', 'title': 'Obituary', 'url': FX.OBIT_URLS[0]}, 'b': {'id': 'b', 'title': 'Obituary, copy', 'url': FX.OBIT_URLS[2]}}
        groups, by, _ = F.group_findings([e('x1', 'A', sid='a'), e('x2', 'B', sid='b')], srcs)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['count'], 2)

    def test_a_shared_address_ties_two_citations_together(self):
        groups, by, _ = F.group_findings([e('x1', 'A', src='Roll of honour, page 59', url=FX.OBIT_URLS[0]),
                                          e('x2', 'B', src='De Ruvigny, vol 5', url=FX.OBIT_URLS[1]),
                                          e('x3', 'C', src='De Ruvigny, vol 5')], {})
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['count'], 3)

    def test_two_photographs_in_one_collection_are_two_artifacts(self):
        srcs = {'photos': {'id': 'photos', 'title': 'The family photographs', 'type': 'photograph'}}
        groups, by, _ = F.group_findings([e('p1', 'A photo of A', sid='photos', image='a.jpg', kind='photo'),
                                          e('p2', 'A photo of B', sid='photos', image='b.jpg', kind='photo')], srcs)
        self.assertEqual(sorted(g['count'] for g in groups), [1, 1])

    def test_a_finding_with_no_source_is_grouped_only_by_its_picture(self):
        groups, by, _ = F.group_findings([e('n1', 'A', image='x.jpg'), e('n2', 'B', image='x.jpg'), e('n3', 'C')], {})
        self.assertEqual(len(groups), 1)
        self.assertNotIn('n3', by)


class Grouping(unittest.TestCase):
    def test_identical_findings_are_shown_once_and_both_stay_in_the_data(self):
        groups, by, dup = F.group_findings([e('d1', 'Same words.', src='Minutes'), e('d2', 'Same  words', src='Minutes', found='2026-11-21')], {})
        self.assertEqual(dup, {'d2': 'd1'})          # the earlier one stays
        self.assertEqual(groups[0]['findings'], ['d1'])
        self.assertEqual(groups[0]['duplicates'], {'d1': ['d2']})

    def test_the_same_words_about_different_people_are_two_findings(self):
        groups, by, dup = F.group_findings([e('d1', 'Same words.', src='Minutes', people=('p1',)), e('d2', 'Same words.', src='Minutes', people=('p2',))], {})
        self.assertEqual(dup, {})
        self.assertEqual(groups[0]['count'], 2)

    def test_newest_first_and_the_card_sits_on_the_day_of_its_newest_finding(self):
        groups, by, _ = F.group_findings([e('a', 'A', src='S', found='2026-11-20'), e('b', 'B', src='S', found='2026-11-27'), e('c', 'C', src='S', found='2026-11-20')], {})
        g = groups[0]
        self.assertEqual(g['findings'][0], 'b')
        self.assertEqual((g['first'], g['last'], g['day']), ('2026-11-20', '2026-11-27', '2026-11-27'))

    def test_counts_tell_findings_and_sources_apart(self):
        es = [e('a', 'A', src='S'), e('b', 'B', src='S'), e('c', 'C', src='T'), e('d', 'D')]
        groups, by, _ = F.group_findings(es, {})
        self.assertEqual(F.counts(es, by), (4, 2, 3))

    def test_a_withheld_name_never_becomes_a_source_title(self):
        srcs = {'s': {'id': 's', 'title': 'Letter from Susan Hartley'}}
        groups, by, _ = F.group_findings([e('a', 'A', src='A private letter', sid='s')], srcs, withheld_names=['susan hartley'])
        self.assertEqual(groups[0]['title'], 'A private letter')


# ------------------------------------------------------------------ a whole build
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='fse-findings-')
        FX.make(os.path.join(cls.tmp, 'v1'), 1)
        FX.make(os.path.join(cls.tmp, 'v2'), 2)
        cls.o1, cls.o2 = os.path.join(cls.tmp, 'o1'), os.path.join(cls.tmp, 'o2')
        build(os.path.join(cls.tmp, 'v1'), cls.o1, 'none', FX.NOW1)
        build(os.path.join(cls.tmp, 'v2'), cls.o2, cls.o1, FX.NOW2)
        cls.hist = jload(os.path.join(cls.o2, 'discoveries', 'history.json'))
        cls.page = read(os.path.join(cls.o2, 'discoveries.html'))
        cls.groups = {g['count']: g for g in cls.hist['groups']}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def group_card(self, title):
        return next(c for c in cards_of(self.page) if 'tl-group' in c.split('>', 1)[0] and title in c)

    def test_every_finding_is_still_its_own_entry(self):
        ids = {x['id'] for x in self.hist['entries']}
        self.assertEqual(len(ids), 47)       # 46 notes less Susan's, and 2 more in the second publication
        for x in self.hist['entries']:
            for f in ('id', 'headline', 'type', 'found', 'published', 'personIds', 'confidence', 'foundBy'):
                self.assertIn(f, x, x['id'])
        state = jload(os.path.join(self.o2, 'discoveries', 'state.json'))
        self.assertEqual(len(state['entries']), 47)

    def test_one_group_for_each_source_with_1_3_10_and_25_findings(self):
        counts = sorted(g['count'] for g in self.hist['groups'])
        self.assertEqual(counts, [1, 1, 1, 1, 5, 10, 25])          # the census grew from 3 to 5 in the second publication
        v1 = jload(os.path.join(self.o1, 'discoveries', 'history.json'))
        self.assertEqual(sorted(g['count'] for g in v1['groups']), [1, 1, 1, 1, 3, 10, 25])
        for g in self.hist['groups']:
            for f in g['findings']:
                self.assertEqual(next(x for x in self.hist['entries'] if x['id'] == f)['group'], g['id'])

    def test_a_later_finding_joins_its_source_and_the_order_of_discovery_is_kept(self):
        g = self.groups[5]
        self.assertEqual(g['sourceId'], 'census-1881-leeds')
        self.assertEqual((g['first'], g['day']), (FX.DAY1, FX.DAY2))
        found = [next(x for x in self.hist['entries'] if x['id'] == f)['found'] for f in g['findings']]
        self.assertEqual(found, sorted(found, reverse=True))
        card = self.group_card('5 findings from this source')
        day = re.search(r'<li class="tl-day" data-date="(\d{4}-\d\d-\d\d)"(?:(?!<li class="tl-day").)*5 findings from this source', self.page, re.S).group(1)
        self.assertEqual(day, FX.DAY2)
        self.assertIn('Found 20 November 2026 to 27 November 2026', card)
        self.assertEqual(card.split('<ol class="tl-findings">', 1)[1].count('<span class="tl-when">Found 2'), 5)       # each finding says when it was found
        self.assertEqual(len(re.findall(r'id="src-', self.page)), 1 + 2)        # the census, the obituaries, the register: one card each

    def test_the_parent_card(self):
        card = self.group_card('25 findings from this source')
        self.assertIn('<h3 class="tl-headline tl-src-title"><a class="tl-src-link" href="https://example.org/st-peters-leeds/register?utm_source=x" target="_blank" rel="noopener">', card)
        self.assertIn('Found by %s' % FX.BY, card)
        self.assertEqual(card.count('Found by'), 1)           # one attribution, not twenty-five
        self.assertEqual(card.count('tl-src-link'), 1)        # one citation, not twenty-five
        self.assertEqual(len(re.findall(r'<li class="tl-finding', card)), 25)
        types = re.findall(r'<li class="tl-finding[^"]*"[^>]*data-type="(\w+)"', card)
        self.assertEqual(set(types), {'record', 'connection'})          # each finding keeps its own kind

    def test_a_big_group_is_folded_and_a_small_one_is_not(self):
        big = self.group_card('25 findings from this source')
        self.assertIn('<details class="tl-findings-more">', big)
        self.assertIn('Show all 25 findings', big)
        shown = big.split('<details', 1)[0]
        self.assertEqual(len(re.findall(r'<li class="tl-finding', shown)), F.SHOWN_FOLDED)
        small = self.group_card('5 findings from this source')
        self.assertNotIn('<details', small)

    def test_one_picture_on_the_card_and_each_finding_its_own_passage(self):
        card = self.group_card('5 findings from this source')
        self.assertEqual(card.count('<img'), 1)
        self.assertIn('data-highlight="h-thomas"', card)
        self.assertIn('data-highlight="h-mary"', card)
        thomas = re.search(r'<li class="tl-finding[^"]*"[^>]*id="find-m-[^"]+"[^>]*>(?:(?!</li>).)*Thomas Hartley as head(?:(?!</li>).)*</li>', card, re.S).group(0)
        self.assertIn('data-highlight="h-thomas"', thomas)
        self.assertNotIn('h-mary', thomas)
        self.assertIn('Show the passage', thomas)
        house = re.search(r'<li class="tl-finding[^"]*"[^>]*>(?:(?!</li>).)*census night(?:(?!</li>).)*</li>', card, re.S).group(0)
        self.assertNotIn('tl-passage', house)          # no highlight of its own and the card's picture: nothing to repeat

    def test_a_record_with_four_addresses_is_one_source_and_two_records_are_two(self):
        self.assertIn('10 findings from this source', self.page)
        self.assertEqual(len([g for g in self.hist['groups'] if g['title'].startswith('Made-up trade index')]), 2)
        bare = [x for x in self.hist['entries'] if (x.get('source') or {}).get('text') == 'Ancestry']
        self.assertEqual(len(bare), 2)
        self.assertTrue(all(not x.get('group') for x in bare))

    def test_a_duplicate_is_shown_once_and_a_link_to_it_still_lands(self):
        dup = [x for x in self.hist['entries'] if x.get('duplicateOf')]
        self.assertEqual(len(dup), 1)
        self.assertEqual(self.page.count('member of the made-up Leeds Choral Society'), 1)
        self.assertIn('id="find-%s"' % dup[0]['id'], self.page)          # #find-<id> of the copy still lands on the finding

    def test_the_day_says_findings_and_sources_apart(self):
        day1 = re.search(r'<li class="tl-day" data-date="%s".*?<p class="tl-summary">([^<]+)' % FX.DAY1, self.page, re.S).group(1)
        # the census page's three findings of that day now sit with its later two, on the later day
        self.assertEqual(day1, '41 new findings, 39 of them from 6 sources.')
        day2 = re.search(r'<li class="tl-day" data-date="%s".*?<p class="tl-summary">([^<]+)' % FX.DAY2, self.page, re.S).group(1)
        self.assertEqual(day2, '2 new findings across 1 source.')

    def test_a_living_person_is_nowhere(self):
        for f in ('history.json', 'state.json', 'people.json'):
            text = read(os.path.join(self.o2, 'discoveries', f)).lower()
            self.assertNotIn('susan', text, f)
        self.assertNotIn('Susan', self.page)
        self.assertNotIn('h-living', self.page)

    def test_a_profile_shows_that_person_s_findings_by_source(self):
        people = jload(os.path.join(self.o2, 'discoveries', 'people.json'))['people']['en']
        self.assertNotIn('susan-hartley', people)
        th = people['thomas-hartley']
        self.assertIn('findings from', th)
        census = next(c for c in cards_of(th) if 'census' in c.lower())
        self.assertEqual(len(re.findall(r'<li class="tl-finding', census)), 4)         # his four of the census page's five
        self.assertNotIn('Mary Ann Hartley as his wife', census)
        self.assertNotIn('family-tree.html#/person/', th)                         # the profile is in the tree already
        self.assertIn('discoveries.html#src-', th)
        tree = read(os.path.join(self.o2, 'family-tree.html'))
        self.assertIn('timeline.css', tree)
        self.assertIn('findings.js', tree)

    def test_a_site_page_can_show_findings_the_same_way(self):
        page = read(os.path.join(self.o2, 'research-notes.html'))
        self.assertIn('<div data-findings="person:thomas-hartley"><div class="tl-embed" data-scope="embed">', page)
        self.assertNotIn('The findings about Thomas appear here.', page)
        self.assertIn('<div data-findings="source:census-1881-leeds"><div class="tl-embed" data-scope="embed"><ol class="tl-list"><li class="tl-card tl-group', page)
        recent = re.search(r'<section data-findings="recent" data-limit="3">(.*?)</section>', page, re.S).group(1)
        self.assertEqual(len(cards_of(recent)), 3)
        self.assertIn('<div data-findings="person:nobody-at-all"><p>Nothing yet.</p></div>', page)       # nothing to show: as the page wrote it
        self.assertRegex(page, r'<link rel="stylesheet" href="engine/[^"]+/timeline\.css">')
        self.assertRegex(page, r'<script src="engine/[^"]+/findings\.js"></script>')
        self.assertNotIn('Susan', page)


class Off(unittest.TestCase):
    def test_a_site_without_the_timeline_gets_none_of_it(self):
        tmp = tempfile.mkdtemp(prefix='fse-findings-off-')
        try:
            src = os.path.join(tmp, 'src')
            FX.make(src, 1)
            cp = os.path.join(src, 'site.config.json')
            cfg = jload(cp)
            cfg.pop('timeline')
            with open(cp, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1)
            out = os.path.join(tmp, 'out')
            r = subprocess.run([sys.executable, BUILD, '--site', src, '--out', out], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            ver = jload(os.path.join(out, 'engine-build.json'))['engine']
            self.assertFalse(os.path.exists(os.path.join(out, 'engine', ver, 'findings.js')))
            self.assertFalse(os.path.exists(os.path.join(out, 'discoveries')))
            self.assertNotIn('findings.js', read(os.path.join(out, 'family-tree.html')))
            page = read(os.path.join(out, 'research-notes.html'))
            self.assertIn('<p>The findings about Thomas appear here.</p>', page)          # the block keeps what the page put there
            self.assertNotIn('timeline.css', page)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
