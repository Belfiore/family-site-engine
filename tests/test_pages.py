#!/usr/bin/env python3
"""Page toggles, the Stories and Research Archive pages, the bar's Research & Discoveries group, the settings page at /admin/ and the pages schema.

    python3 tests/test_pages.py          (needs only Python 3.9 or later)

Each check builds a throwaway copy of the sample site, so the sample itself is never changed.
"""
import copy, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, 'sample')
sys.path.insert(0, os.path.join(ROOT, 'build'))
import markdown, sitecfg, stories, validate  # noqa: E402

BASE = 'engine/%s/' % open(os.path.join(ROOT, 'VERSION')).read().strip()


def build(site, out, env=None):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out, '--previous', 'none'],
                       capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    return p.returncode, p.stdout + p.stderr


def read(*p):
    with open(os.path.join(*p), encoding='utf-8') as f: return f.read()


class Site:
    """A throwaway copy of the sample site."""
    def __init__(self, tmp):
        self.dir = os.path.join(tmp, 'site')
        self.out = os.path.join(tmp, 'out')
        shutil.copytree(SAMPLE, self.dir)

    def config(self, fn):
        p = os.path.join(self.dir, 'site.config.json')
        with open(p, encoding='utf-8') as f: cfg = json.load(f)
        fn(cfg)
        with open(p, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1)

    def pages(self, **kw):
        def fn(cfg):
            for k, v in kw.items():
                if v == 'unset': cfg['pages'].pop(k, None)
                else: cfg['pages'][k] = v
        self.config(fn)

    def write(self, rel, text):
        p = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f: f.write(text)

    def story(self, name, title='A story', body='Some words.', **meta):
        lines = ['title: %s' % title] + ['%s: %s' % (k, v) for k, v in meta.items()]
        self.write('content/stories/%s.md' % name, '---\n%s\n---\n%s\n' % ('\n'.join(lines), body))

    def build(self, env=None):
        return build(self.dir, self.out, env)

    def has(self, *p): return os.path.exists(os.path.join(self.out, *p))
    def text(self, *p): return read(self.out, *p)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='pages-test-')
        self.site = Site(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ok(self, env=None):
        code, log = self.site.build(env)
        self.assertEqual(code, 0, log)
        return log

    def nav_links(self, page='index.html'):
        nav = re.search(r'<div class="nav-links".*?</nav>', self.site.text(page), re.S).group(0)
        out = []          # every page the bar links to, once, in order (the dropdowns' pages too), but not the gear
        for h in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', nav):
            if h not in out and h != 'settings.html': out.append(h)
        return out


# ---------------------------------------------------------------------------------------------- the switches
class TestToggles(Case):
    def test_the_same_cases_as_the_settings_page_read_the_same_way(self):
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'pages-cases.json'), encoding='utf-8') as f: cases = json.load(f)
        for c in cases:
            d = os.path.join(self.tmp, 'case')
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            with open(os.path.join(d, 'site.config.json'), 'w', encoding='utf-8') as f:
                json.dump(dict({'schemaVersion': 1, 'site': {'name': 'T'}, 'nav': []}, **c['config']), f)
            t = sitecfg.load(d)['_toggles']
            for k, want in c['on'].items():
                self.assertEqual(t[k]['on'], want, '%s: %s' % (c['name'], k))
            self.assertTrue(t['home']['on'])

    def test_on_the_pages_are_built_and_in_the_nav(self):
        self.site.pages(records=True, stories=True)
        self.site.story('first')
        self.ok()
        for f in ('family-tree.html', 'map.html', 'ask.html', 'stories.html', 'records.html', 'story-first.html'):
            self.assertTrue(self.site.has(f), f)
        links = self.nav_links()
        for f in ('family-tree.html', 'map.html', 'stories.html', 'records.html'):
            self.assertIn(f, links)

    def test_off_a_page_is_not_built_not_in_the_nav_and_nothing_engine_made_links_to_it(self):
        self.site.pages(tree=False)
        log = self.ok()
        self.assertFalse(self.site.has('family-tree.html'))
        for page in ('index.html', 'map.html', 'ask.html', 'moreau.html'):
            self.assertNotIn('family-tree.html', self.nav_links(page), page)
        cfgjs = self.site.text('site-config.js')
        self.assertNotIn('family-tree.html', cfgjs)
        self.assertIsNone(json.loads(cfgjs.split('window.FamilySite = ')[1].rstrip(';\n'))['pages']['tree'])
        self.assertIn('family-tree.html', log, 'the site is told that its own pages still link to the page that is off')
        self.assertIn('turned off', log)
        for name in ('index.html', 'moreau.html'):
            self.assertNotRegex(self.site.text(name), r'href="family-tree\.html', name)
        self.assertIn('Family Tree Canvas', self.site.text('index.html'), 'the words stay, the link goes')
        for name in os.listdir(os.path.join(self.site.out, 'archive')):
            if name.startswith('kb-'):
                kb = json.loads(self.site.text('archive', name))
                self.assertIsNone(kb['site']['pages']['tree'])
                self.assertNotIn('family-tree.html', json.dumps(kb['places']))

    def test_unlinking_touches_only_links_to_pages_that_are_off(self):
        import pages
        off = {'map.html': 'map'}
        src = '<p><a class="x" href="map.html#top">the <b>map</b></a> and <a href="map.html?person=a">again</a> and <a href=\'map.html\'>single</a> and <a href="family-tree.html">tree</a> and <a href="old-map.html">old</a></p>'
        out = pages.unlink_off_pages(src, off)
        self.assertEqual(out, '<p>the <b>map</b> and again and single and <a href="family-tree.html">tree</a> and <a href="old-map.html">old</a></p>')
        self.assertEqual(pages.unlink_off_pages(src, {}), src)

    def test_off_with_an_object_keeps_the_settings_and_drops_the_page(self):
        self.site.config(lambda c: c['pages']['map'].update({'enabled': False}))
        self.ok()
        self.assertFalse(self.site.has('map.html'))
        self.assertNotIn('map.html', self.nav_links())

    def test_every_page_off_leaves_the_home_page(self):
        self.site.pages(tree=False, map=False, ask=False, stories=False, records=False, discoveries=False)
        self.ok()
        self.assertTrue(self.site.has('index.html'))
        self.assertEqual(self.nav_links(), ['index.html', 'moreau.html'] if self.site.has('moreau.html') else ['index.html'])

    def test_home_cannot_be_turned_off(self):
        self.site.config(lambda c: c['pages'].update({'home': False}))
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('home page cannot be turned off', log)

    def test_a_missing_key_does_not_change_a_site(self):
        # the sample says nothing about stories, records or discoveries: it gets none of them
        self.ok()
        for f in ('stories.html', 'records.html', 'discoveries.html', 'admin'):
            self.assertFalse(self.site.has(f), f)
        for f in ('admin.js', 'admin.css', 'content-pages.css', 'timeline.js'):
            self.assertFalse(self.site.has(*(BASE + f).split('/')), f)
        self.assertEqual(self.nav_links(), ['index.html', 'family-tree.html', 'map.html', 'moreau.html', 'ask.html'])

    def test_stories_default_to_on_and_appear_when_the_site_has_one(self):
        self.site.story('first', title='First')
        self.ok()
        self.assertTrue(self.site.has('stories.html'))
        self.assertIn('stories.html', self.nav_links())

    def test_stories_off_hides_them_even_when_there_are_some(self):
        self.site.story('first')
        self.site.pages(stories=False)
        self.ok()
        self.assertFalse(self.site.has('stories.html'))
        self.assertFalse(self.site.has('story-first.html'))
        self.assertNotIn('stories.html', self.nav_links())
        self.assertFalse(self.site.has('content'), 'the Markdown is never published as it is')

    def test_records_need_to_be_asked_for(self):
        self.ok()
        self.assertFalse(self.site.has('records.html'))
        self.site.pages(records=True)
        self.ok()
        self.assertTrue(self.site.has('records.html'))

    def test_the_older_timeline_setting_still_works(self):
        self.site.config(lambda c: c.update({'timeline': {'enabled': True}}))
        self.ok()
        self.assertTrue(self.site.has('discoveries.html'))
        self.assertIn('discoveries.html', self.nav_links())

    def test_pages_discoveries_wins_over_the_older_setting(self):
        self.site.config(lambda c: c.update({'timeline': {'enabled': True}}))
        self.site.pages(discoveries=False)
        self.ok()
        self.assertFalse(self.site.has('discoveries.html'))
        self.assertNotIn('discoveries.html', self.nav_links())
        self.assertFalse(self.site.has('discoveries'), 'no history is kept for a page that is off')
        self.assertFalse(self.site.has(*(BASE + 'timeline.js').split('/')))
        self.site.config(lambda c: c.update({'timeline': {'enabled': False}}))
        self.site.pages(discoveries=True)
        self.ok()
        self.assertTrue(self.site.has('discoveries.html'))

    def test_a_nav_link_to_a_page_that_was_never_there_is_still_an_error(self):
        self.site.pages(tree=None)
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('nav[1] links to family-tree.html, but pages.tree is off', log)

    def test_false_removes_the_nav_link_but_the_site_can_keep_the_comment_items(self):
        self.site.config(lambda c: c['nav'].append({'comment': 'kept'}))
        self.site.pages(map=False)
        self.ok()
        self.assertIn('<!-- kept -->', self.site.text('index.html'))

    def test_a_sitemap_the_site_keeps_loses_the_pages_that_are_off(self):
        self.site.write('sitemap.xml', '<?xml version="1.0"?>\n<urlset>\n<url><loc>https://x.org/s/</loc></url>\n<url><loc>https://x.org/s/family-tree.html</loc></url>\n'
                        '<url><loc>https://x.org/s/map.html</loc></url>\n<url><loc>https://x.org/s/admin/</loc></url>\n</urlset>\n')
        self.site.pages(tree=False)
        self.site.config(lambda c: c.update({'admin': {'enabled': True, 'repo': 'o/r'}}))
        log = self.ok()
        xml = self.site.text('sitemap.xml')
        self.assertNotIn('family-tree.html', xml)
        self.assertNotIn('/admin', xml)
        self.assertIn('map.html', xml)
        self.assertIn('https://x.org/s/</loc>', xml)
        self.assertIn('removed the entry', log)

    def test_a_sitemap_is_untouched_when_nothing_is_off(self):
        text = '<urlset>\n<url><loc>https://x.org/s/map.html</loc></url>\n</urlset>\n'
        self.site.write('sitemap.xml', text)
        self.ok()
        self.assertEqual(self.site.text('sitemap.xml'), text)


# ---------------------------------------------------------------------------------------------- stories
class TestMarkdown(unittest.TestCase):
    def test_what_stories_need(self):
        h = markdown.render('# Title\n\nSome **bold**, *italic* and `code`.\n\n- one\n- two\n\n1. a\n2. b\n\n> quoted\n\n---\n\n![alt](images/a.png)')
        for part in ('<h2>Title</h2>', '<strong>bold</strong>', '<em>italic</em>', '<code>code</code>', '<ul>', '<ol>', '<blockquote>', '<hr>', '<img src="images/a.png" alt="alt" loading="lazy">'):
            self.assertIn(part, h)

    def test_nothing_the_author_types_can_run(self):
        h = markdown.render('<script>alert(1)</script> <img src=x onerror=alert(1)>\n\n[bad](javascript:alert(1)) [data](data:text/html,x) [ok](https://example.org/a?b=1&c=2) [rel](page.html) [up](../secret.html)\n\n![x](javascript:alert(1))')
        self.assertNotIn('<script', h)
        self.assertNotIn('<img src=x', h)
        self.assertNotIn('href="javascript', h)
        self.assertNotIn('href="data:', h)
        self.assertNotIn('../secret', h)
        self.assertIn('&lt;script&gt;', h)
        self.assertIn('<a href="https://example.org/a?b=1&amp;c=2" rel="noopener">ok</a>', h)
        self.assertIn('<a href="page.html">rel</a>', h)
        self.assertNotIn('<img src="javascript', h)

    def test_words_with_underscores_are_not_italic(self):
        self.assertNotIn('<em>', markdown.render('a snake_case_name here'))


class TestStories(Case):
    def test_front_matter(self):
        meta, body = stories.front_matter('---\ntitle: "A: b"\npeople: [a, b]\ncover: x.jpg\ndraft: false\n# a comment\ntags:\n  - x\n---\nBody\n')
        self.assertEqual(meta, {'title': 'A: b', 'people': ['a', 'b'], 'cover': 'x.jpg', 'draft': False, 'tags': ['x']})
        self.assertEqual(body, 'Body\n')
        self.assertEqual(stories.front_matter('No settings')[0], None)

    def test_dates(self):
        self.assertEqual(stories.date_info('1923')[1:], ('1923', '1923'))
        self.assertEqual(stories.date_info('1923-04')[1], 'April 1923')
        self.assertEqual(stories.date_info('1923-04-02')[1], '2 April 1923')
        self.assertIsNone(stories.date_info('1923-13'))
        self.assertIsNone(stories.date_info('1923-02-30'))
        self.assertIsNone(stories.date_info('last spring'))

    def test_the_list_is_in_the_order_of_the_events_and_the_undated_go_last(self):
        for name, date in (('a-old', '1901'), ('b-new', '1990-05-01'), ('c-mid', '1950-01')):
            self.site.story(name, title=name, date=date)
        self.site.story('d-none', title='d-none')
        self.ok()
        want = ['story-a-old.html', 'story-c-mid.html', 'story-b-new.html', 'story-d-none.html']
        self.assertEqual(re.findall(r'<a class="fs-card-link" href="(story-[^"]+)"', self.site.text('stories.html')), want)
        # the dropdown in the bar has the same order
        self.assertEqual([h for h in self.nav_links() if h.startswith('story-')], want)

    def test_order_comes_before_the_dates(self):
        self.site.story('a', title='A', date='1901')
        self.site.story('b', title='B', date='1990', order='1')
        self.ok()
        self.assertEqual(re.findall(r'<a class="fs-card-link" href="(story-[^"]+)"', self.site.text('stories.html')), ['story-b.html', 'story-a.html'])

    def test_a_story_page(self):
        self.site.story('crossing', title='The Crossing', date='1923-04-02', cover='images/people/arthur-hartley.png', coverAlt='Arthur',
                        people='[arthur-hartley, marguerite-moreau]', body='# Leaving\n\nHe **sailed**.')
        self.ok()
        page = self.site.text('story-crossing.html')
        self.assertIn('<h1>The Crossing</h1>', page)
        self.assertIn('<time datetime="1923-04-02">2 April 1923</time>', page)
        self.assertIn('<img src="images/people/arthur-hartley.png" alt="Arthur" loading="lazy">', page)
        self.assertIn('<a href="family-tree.html#/person/arthur-hartley">Arthur Hartley</a>', page)
        self.assertIn('<h2>Leaving</h2>', page)
        self.assertIn('<title>The Crossing | Hartley &amp; Moreau</title>', page)
        self.assertRegex(page, r'<a href="stories.html" class="active" aria-current="page"[^>]*>Family Stories</a>', 'one story: a plain Family Stories link, lit on the story')
        self.assertIn(BASE + 'content-pages.css', page)
        self.assertIn('site-config.js', page)

    def test_people_tags_do_not_link_to_a_tree_that_is_off(self):
        self.site.story('crossing', people='[arthur-hartley]')
        self.site.pages(tree=False)
        self.ok()
        page = self.site.text('story-crossing.html')
        self.assertIn('<span>Arthur Hartley</span>', page)
        self.assertNotIn('family-tree.html', page)

    def test_living_people_and_hidden_groups_get_no_tag(self):
        by = stories.people_by_id(self.site.dir, sitecfg.load(self.site.dir))
        living = next(i for i, p in by.items() if p.get('isLiving'))
        hidden = next(i for i, p in by.items() if p.get('region') == 'legend' or p.get('region') == 'associates')
        self.site.story('both', people='[%s, %s, arthur-hartley]' % (living, hidden))
        log = self.ok()
        page = self.site.text('story-both.html')
        self.assertIn('Arthur Hartley', page)
        self.assertNotIn('/person/%s"' % living, page)
        self.assertNotIn('/person/%s"' % hidden, page)
        self.assertNotIn(by[living]['displayName'], page)
        self.assertIn('is not tagged', log)

    def test_mistakes_stop_the_build_with_the_file_named(self):
        for name, body, want in (
                ('no-title', '---\nsummary: x\n---\nText', 'a story needs a title'),
                ('bad-date', '---\ntitle: T\ndate: last spring\n---\nText', 'must be like 1923'),
                ('no-settings', 'Just text', 'must start with a block of settings'),
                ('ghost', '---\ntitle: T\npeople: [nobody-here]\n---\nText', 'who is not in people.json')):
            shutil.rmtree(os.path.join(self.site.dir, 'content'), ignore_errors=True)
            self.site.write('content/stories/%s.md' % name, body)
            code, log = self.site.build()
            self.assertNotEqual(code, 0, name)
            self.assertIn(want, log, name)
            self.assertIn('content/stories/%s.md' % name, log)

    def test_two_files_that_make_the_same_page_are_refused(self):
        self.site.story('Same Name', title='A')
        self.site.story('same-name', title='B')
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('story-same-name.html', log)

    def test_a_draft_is_not_published(self):
        self.site.story('secret', title='Secret plan', draft='true')
        self.site.story('shown', title='Shown')
        self.ok()
        self.assertFalse(self.site.has('story-secret.html'))
        self.assertNotIn('Secret plan', self.site.text('stories.html'))
        self.assertTrue(self.site.has('story-shown.html'))

    def test_a_site_page_with_the_same_name_is_not_overwritten(self):
        self.site.write('stories.html', '<html></html>')
        self.site.pages(stories=True)
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('already has stories.html', log)

    def test_the_text_is_escaped_in_titles_and_summaries(self):
        self.site.story('x', title='A <b>bold</b> & "title"', summary='<i>hi</i>')
        self.ok()
        self.assertNotIn('<b>bold', self.site.text('stories.html'))
        self.assertIn('A &lt;b&gt;bold&lt;/b&gt; &amp; &quot;title&quot;', self.site.text('stories.html'))

    def test_a_long_dash_in_a_story_is_a_warning_not_a_change(self):
        self.site.write('content/stories/dash.md', '---\ntitle: Dash\n---\nOne %s two.\n' % chr(0x2014))
        log = self.ok()
        self.assertIn('em or en dash', log)
        self.assertIn(chr(0x2014), self.site.text('story-dash.html'), 'the author\'s words are not rewritten')

    def test_explicit_on_with_no_stories_says_so(self):
        self.site.pages(stories=True)
        self.ok()
        self.assertIn('no stories here yet', self.site.text('stories.html').replace('There are no', 'there are no').lower().replace('there are', 'there are'))

    def test_prev_and_next(self):
        self.site.story('one', title='One', date='1900')
        self.site.story('two', title='Two', date='1950')
        self.ok()
        self.assertIn('<a class="cp-earlier" href="story-one.html">', self.site.text('story-two.html'))
        self.assertIn('<a class="cp-later" href="story-two.html">', self.site.text('story-one.html'))


# ---------------------------------------------------------------------------------------------- the site's own story pages, Branches
class TestStoryPages(Case):
    """Pages of the site's own marked "section": "stories" or "branches" in nav (build/stories.py, build/pages.py)."""
    PAGE = ('<!DOCTYPE html><html><head><title>t</title></head><body><nav class="main-nav"><a href="index.html">Home</a>'
            '<img src="images/people/thomas-hartley.png" alt="in the bar"></nav><main><h1>{t}</h1>'
            '<div class="photo-figure"><img src="images/records/marriage-1874.png" alt="The register"><p class="caption">A caption that is long enough to be taken for the story if it were read.</p></div>'
            '<p>Short.</p><p>Thomas married in Leeds in 1874. The register names both fathers \u2014 weavers. It was a Sunday. A fourth sentence is left off.</p>'
            '<p>{more}</p></main><footer><p>Footer words that are not part of the story at all, however many there are.</p></footer></body></html>')

    def page(self, name, title, words=300):
        self.site.write(name, self.PAGE.format(t=title, more=' '.join(['word'] * words)))

    def mark(self, items):
        def fn(cfg):
            ask = [i for i in cfg['nav'] if i.get('href') == 'ask.html']
            cfg['nav'] = [i for i in cfg['nav'] if i.get('href') != 'ask.html'] + items + ask
        self.site.config(fn)

    def test_a_marked_page_is_a_story_with_what_its_page_says(self):
        self.page('wedding.html', 'The Wedding')
        self.mark([{'href': 'wedding.html', 'label': 'The Wedding', 'section': 'stories'}])
        self.ok()
        page = self.site.text('stories.html')
        self.assertIn('href="wedding.html"', page)
        self.assertIn('<img src="images/records/marriage-1874.png" alt="The register"', page, 'the first picture of the story, not of the bar')
        self.assertIn('Thomas married in Leeds in 1874. The register names both fathers, weavers. It was a Sunday.</p>', page,
                      'the first paragraph of the story (not a caption, not a short line), three sentences, no long dash')
        self.assertNotIn('Footer words', page)
        self.assertIn('2 min read', page)
        self.assertNotIn('fs-period', page, 'no date was given, so none is shown')
        self.assertNotIn('fs-place', page)
        # the bar: one story is a plain Family Stories link (no dropdown of one); the page is not a link of its own any more, keeps
        # its file name, and lights Family Stories
        bar = re.search(r'<div class="nav-links".*?</nav>', self.site.text('index.html'), re.S).group(0)
        self.assertIn('<a href="stories.html">Family Stories</a>', bar)
        self.assertNotIn('<a href="wedding.html">', bar)
        self.assertTrue(self.site.has('wedding.html'))
        self.assertIn('href="stories.html" class="active" aria-current="page"', self.site.text('wedding.html'))

    def test_what_the_site_writes_wins_and_nothing_is_made_up(self):
        self.page('a.html', 'A')
        self.page('b.html', 'B')
        self.mark([{'href': 'b.html', 'label': 'B', 'section': 'stories',
                    'story': {'from': '1890', 'to': '1930', 'places': ['Leeds', 'Soho'], 'summary': 'Our own words.', 'cover': 'images/people/arthur-hartley.png', 'coverAlt': 'Arthur'}},
                   {'href': 'a.html', 'label': 'A', 'section': 'stories', 'story': {'from': '1874-06'}}])
        self.ok()
        page = self.site.text('stories.html')
        self.assertEqual(re.findall(r'<a class="fs-card-link" href="([^"]+)"', page), ['a.html', 'b.html'], 'the order of the events, not of nav')
        self.assertIn('<time datetime="1890">1890 to 1930</time>', page)
        self.assertIn('<time datetime="1874-06">June 1874</time>', page)
        self.assertIn('Leeds \u00b7 Soho', page)
        self.assertIn('<p class="fs-card-summary">Our own words.</p>', page)
        self.assertIn('src="images/people/arthur-hartley.png" alt="Arthur"', page)

    def test_a_bad_date_stops_the_build(self):
        self.page('a.html', 'A')
        self.mark([{'href': 'a.html', 'label': 'A', 'section': 'stories', 'story': {'from': 'spring 1890'}}])
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('story.from', log)

    def test_branches(self):
        for n in ('branches.html', 'b1.html', 'b2.html'): self.page(n, n)
        self.mark([{'href': 'branches.html', 'label': 'Branches', 'section': 'branches', 'overview': True},
                   {'href': 'b1.html', 'label': 'One', 'section': 'branches'}, {'href': 'b2.html', 'label': 'Two', 'section': 'branches'}])
        self.ok()
        bar = re.search(r'<div class="nav-links".*?</nav>', self.site.text('b2.html'), re.S).group(0)
        self.assertIn('<a class="nav-group-link active" href="branches.html"><span>Branches</span></a>', bar)
        self.assertEqual(re.findall(r'<li><a class="nav-panel-link[^"]*" href="([^"]+)"', bar), ['b1.html', 'b2.html'])
        self.assertIn('href="b2.html" aria-current="page"', bar)
        self.assertFalse(self.site.has('stories.html'), 'branches alone make no Family Stories page')

    def test_stories_off_leaves_the_marked_pages_as_plain_links(self):
        self.page('a.html', 'A')
        self.mark([{'href': 'a.html', 'label': 'A', 'section': 'stories'}])
        self.site.pages(stories=False)
        self.ok()
        self.assertFalse(self.site.has('stories.html'))
        self.assertIn('<a href="a.html">A</a>', self.site.text('index.html'))


# ---------------------------------------------------------------------------------------------- dropdowns the site names itself
class TestNamedGroups(Case):
    # these are about the bar that follows the site's own list (navigation.standard false); TestStandardNav covers the standard one
    def setUp(self):
        super().setUp()
        self.site.config(lambda c: c.update({'navigation': {'standard': False}}))

    """"group" on two or more nav entries makes one dropdown with that name (build/pages.py, nav_entries and custom_group_html)."""
    def bar(self, page='index.html'):
        return re.search(r'<nav class="main-nav".*?</nav>', self.site.text(page), re.S).group(0)

    def group_nav(self, tree='Explore', map_='Explore', extra=None):
        def fn(cfg):
            for i in cfg['nav']:
                if i.get('href') == 'family-tree.html' and tree: i['group'] = tree
                if i.get('href') == 'map.html' and map_: i['group'] = map_
            if extra: extra(cfg)
        self.site.config(fn)

    def test_two_entries_with_one_group_are_one_dropdown_where_the_first_was(self):
        self.group_nav()
        self.ok()
        bar = self.bar()
        self.assertEqual(len(re.findall(r'<div class="nav-group[ "]', bar)), 1)
        self.assertIn('<span class="nav-group-label">Explore</span>', bar)
        self.assertEqual(re.findall(r'<a class="nav-panel-link[^"]*" href="([^"]+)"', bar), ['family-tree.html', 'map.html'])
        order = [bar.index(x) for x in ('href="index.html"', 'id="navGroup-explore"', 'href="moreau.html"', 'href="ask.html"')]
        self.assertEqual(order, sorted(order), 'the dropdown stands where its first page was')

    def test_a_group_used_once_stays_a_plain_link(self):
        self.group_nav(map_=None)
        self.ok()
        bar = self.bar()
        self.assertNotIn('nav-group', bar)
        self.assertIn('<a href="family-tree.html">Family Tree Canvas</a>', bar)

    def test_the_page_being_read_lights_its_entry_and_the_group(self):
        self.group_nav()
        self.ok()
        bar = self.bar('map.html')
        self.assertIn('<div class="nav-group nav-group--list nav-group--custom has-active"', bar)
        self.assertIn('href="map.html" aria-current="page"', bar)
        self.assertNotIn('href="family-tree.html" aria-current', bar)

    def test_the_group_has_its_words_in_each_language(self):
        self.group_nav(extra=lambda cfg: cfg.update(language={'default': 'en', 'available': ['en', 'de']}))
        def de(cfg):
            for i in cfg['nav']:
                if i.get('group') == 'Explore': i['group_de'] = 'Entdecken'
        self.site.config(de)
        self.ok()
        self.assertIn('data-label-de="Entdecken"', self.bar())

    def test_a_page_with_a_section_stays_in_its_section(self):
        self.site.write('a.html', '<html><body><nav class="main-nav"></nav><h1>A</h1></body></html>')
        self.site.write('b.html', '<html><body><nav class="main-nav"></nav><h1>B</h1></body></html>')
        def fn(cfg):
            ask = [i for i in cfg['nav'] if i.get('href') == 'ask.html']
            cfg['nav'] = [i for i in cfg['nav'] if i.get('href') != 'ask.html'] + [
                {'href': 'a.html', 'label': 'A', 'section': 'branches', 'group': 'Explore'},
                {'href': 'b.html', 'label': 'B', 'section': 'branches'}] + ask
        self.site.config(fn)
        log = self.ok()
        self.assertIn('nav-group--branches', self.bar())
        self.assertNotIn('nav-group--custom', self.bar())
        self.assertIn('"group" is ignored on a page with a "section"', log)

    def test_the_bar_of_a_site_without_groups_is_unchanged(self):
        self.ok()
        self.assertNotIn('nav-group--custom', self.bar())


# ---------------------------------------------------------------------------------------------- the visitor's Settings page
class TestSettingsPage(Case):
    def test_every_site_has_it_and_the_gear(self):
        self.ok()
        self.assertTrue(self.site.has('settings.html'))
        page = self.site.text('settings.html')
        self.assertIn('id="appearance"', page)
        self.assertIn('id="privacy"', page)
        self.assertNotIn('id="who"', page, 'no "Who are you?" on a site without visitor identity')
        self.assertNotIn('id="language"', page, 'no language section on a site with one language')
        for name in ('index.html', 'moreau.html', 'family-tree.html', 'map.html', 'ask.html'):
            html = self.site.text(name)
            self.assertIn('<a class="nav-settings', html, name)
            self.assertIn(BASE + 'prefs.js', html, name)
        self.assertTrue(self.site.has(*(BASE + 'prefs.js').split('/')))

    def test_who_are_you_and_the_lock_appear_only_where_there_is_something_to_do(self):
        self.site.config(lambda c: c.update(visitor={'enabled': True}))
        self.ok()
        page = self.site.text('settings.html')
        self.assertIn('id="who"', page)
        self.assertNotIn('data-stg-lock', page)

    def gear(self):
        return re.search(r'<a class="nav-settings.*?</a>', self.site.text('index.html'), re.S).group(0)

    def test_the_gear_is_a_plain_gear_unless_the_site_asks_for_a_portrait(self):
        self.ok()
        g = self.gear()
        self.assertNotIn('nav-avatar', g, 'no portrait of Stuart beside his own button')
        self.assertIn('class="nav-gear"', g)
        self.assertIn('>Settings</span>', g)

    def test_avatar_edward_or_true_is_edwards_portrait_with_a_gear_badge(self):
        for v in ('edward', True):
            self.site.pages(settings={'avatar': v})
            self.ok()
            g = self.gear()
            self.assertIn('nav-avatar-wrap', g)
            self.assertIn('<span class="nav-avatar"></span>', g)
            self.assertIn('nav-gear-badge', g)
            self.assertIn('>Settings</span>', g, 'screen readers still hear Settings')
            self.assertIn('stuart-portrait.webp', read(ROOT, 'engine', 'nav.css'))
            self.assertTrue(self.site.has(*(BASE + 'img/stuart-portrait.webp').split('/')))

    def test_avatar_false_or_gear_is_the_plain_gear(self):
        for v in (False, 'gear'):
            self.site.pages(settings={'avatar': v})
            self.ok()
            g = self.gear()
            self.assertNotIn('nav-avatar', g, repr(v))
            self.assertIn('class="nav-gear"', g, repr(v))

    def test_avatar_can_be_a_picture_of_the_site(self):
        self.site.write('images/me.png', 'png')
        self.site.pages(settings={'avatar': 'images/me.png'})
        self.ok()
        g = self.gear()
        self.assertIn('<img class="nav-avatar" src="images/me.png" alt=""', g)
        self.assertIn('nav-gear-badge', g)

    def test_a_missing_or_odd_avatar_falls_back_to_the_gear_and_says_so(self):
        for v, warn in (('images/gone.png', 'is not a picture in the site'), ('a"b.png', 'is not a picture in the site')):
            self.site.pages(settings={'avatar': v})
            log = self.ok()
            self.assertNotIn('nav-avatar', self.gear(), v)
            self.assertIn(warn, log, v)

    def test_off(self):
        self.site.pages(settings=False)
        self.ok()
        self.assertFalse(self.site.has('settings.html'))
        self.assertNotIn('nav-settings', self.site.text('index.html'))
        self.assertNotIn('prefs.js', self.site.text('index.html'))
        self.assertFalse(self.site.has(*(BASE + 'settings.js').split('/')))


# ---------------------------------------------------------------------------------------------- Research & Discoveries in the bar
class TestResearchNav(Case):
    # these are about the bar that follows the site's own list (navigation.standard false); TestStandardNav covers the standard one
    def setUp(self):
        super().setUp()
        self.site.config(lambda c: c.update({'navigation': {'standard': False}}))

    """The Discovery Timeline and the research page are one dropdown in the bar (build/pages.py, engine/nav.css, engine/nav.js)."""
    def bar(self, page='index.html'):
        return re.search(r'<nav class="main-nav".*?</nav>', self.site.text(page), re.S).group(0)

    def group(self, page='index.html'):
        m = re.search(r'<div class="nav-group.*?</nav>', self.bar(page), re.S)
        return m.group(0) if m else ''

    def children(self, page='index.html'):
        return re.findall(r'<a class="nav-panel-link[^"]*" href="([^"]+)"', self.bar(page))

    def links_outside_the_group(self, page='index.html'):
        bar = self.bar(page)
        return re.findall(r'<a href="([^"]+)"', re.sub(r'<div class="nav-group.*?<button class="nav-toggle"', '', bar, flags=re.S))

    def both(self):
        self.site.pages(records=True, discoveries=True)
        self.ok()

    def test_both_pages_are_one_group_with_the_two_links_in_order(self):
        self.both()
        bar = self.bar()
        self.assertEqual(bar.count('data-nav-group'), 1)
        self.assertIn('>Research &amp; Discoveries</span>', bar)
        self.assertEqual(self.children(), ['discoveries.html', 'records.html'])
        # the two original entries are gone from the bar itself, and the other links are where they were
        self.assertEqual(self.links_outside_the_group(), ['index.html', 'index.html', 'family-tree.html', 'map.html', 'moreau.html', 'ask.html'])
        self.assertNotIn('>Discoveries</a>', bar)
        self.assertNotIn('>Records</a>', bar)
        self.assertNotIn('Records and Research', bar)

    def test_each_destination_has_its_name_icon_and_short_description(self):
        self.both()
        g = self.group()
        for words in ('Discovery Timeline', 'Follow the latest family discoveries.', 'Research Archive', 'Explore historical documents, sources and records.'):
            self.assertIn('>%s</span>' % words, g)
        self.assertEqual(g.count('class="nav-panel-icon"'), 2)
        self.assertIn('class="nav-chevron"', g)

    def test_the_button_is_a_disclosure_that_controls_its_panel(self):
        self.both()
        g = self.group()
        panel = re.search(r'class="nav-panel" id="([^"]+)"', g).group(1)
        self.assertIn('<button type="button" class="nav-group-toggle" aria-expanded="false" aria-controls="%s">' % panel, g)
        self.assertEqual(self.bar().count('id="%s"' % panel), 1)
        self.assertIn('role="group" aria-label="Research &amp; Discoveries"', g)

    def flat_bar(self, page='index.html'):
        return [a or b for a, b in re.findall(r'<a href="([^"]+)"[^>]*>[^<]*</a>|(data-nav-group)', self.bar(page))]

    def test_the_group_sits_where_the_first_of_the_two_pages_was(self):
        # both pages are added by the build, after Ask Stuart: the group takes that place
        self.both()
        flat = self.flat_bar()
        self.assertEqual(flat[-1], 'data-nav-group')
        self.assertEqual(flat.count('data-nav-group'), 1)

    def test_a_research_page_the_site_placed_itself_keeps_its_place(self):
        self.site.pages(discoveries=True)
        self.site.write('sources.html', '<html><head><title>Sources</title></head><body><nav class="main-nav"></nav><h1>Sources</h1></body></html>')
        self.site.config(lambda c: c['nav'].insert(3, {'href': 'sources.html', 'label': 'Sources'}))
        self.ok()
        self.assertEqual(self.flat_bar(), ['index.html', 'index.html', 'family-tree.html', 'map.html', 'data-nav-group', 'moreau.html', 'ask.html'])

    def test_the_page_you_are_on_is_marked_and_so_is_the_group(self):
        self.both()
        for page in ('records.html', 'discoveries.html'):
            bar = self.bar(page)
            self.assertIn('class="nav-group has-active"', bar)
            self.assertIn('class="nav-group-toggle active"', bar)
            lit = re.findall(r'<a class="nav-panel-link active" href="([^"]+)" aria-current="page">', bar)
            self.assertEqual(lit, [page])
            self.assertEqual(bar.count('aria-current="page"'), 1)
        other = self.bar('index.html')
        self.assertIn('class="nav-group"', other)
        self.assertNotIn('nav-panel-link active', other)
        self.assertNotIn('nav-group-toggle active', other)

    def test_a_page_the_site_lists_as_belonging_to_the_research_page_lights_it(self):
        self.site.pages(discoveries=True)
        self.site.write('sources.html', '<html><head><title>Sources</title></head><body><nav class="main-nav"></nav><h1>Sources</h1></body></html>')
        self.site.write('research-notes.html', '<html><head><title>Notes</title></head><body><nav class="main-nav"></nav><h1>Notes</h1></body></html>')
        self.site.config(lambda c: c['nav'].insert(4, {'href': 'sources.html', 'label': 'Sources', 'match': ['research-notes.html']}))
        self.ok()
        self.assertEqual(self.children(), ['discoveries.html', 'sources.html'])
        bar = self.bar('research-notes.html')
        self.assertIn('<a class="nav-panel-link active" href="sources.html" aria-current="page">', bar)
        self.assertIn('class="nav-group-toggle active"', bar)

    def test_a_link_the_site_wrote_for_the_discoveries_page_joins_the_group_too(self):
        self.site.pages(records=True, discoveries=True)
        self.site.config(lambda c: c['nav'].insert(3, {'href': 'discoveries.html', 'label': 'Funde'}))
        self.ok()
        self.assertEqual(self.children(), ['discoveries.html', 'records.html'])
        self.assertNotIn('Funde', self.bar())

    def test_deep_links_and_page_addresses_are_kept(self):
        self.site.write('moreau.html', read(self.site.dir, 'moreau.html').replace('</body>', '<a href="records.html#open-questions">q</a></body>'))
        self.both()
        self.assertTrue(self.site.has('records.html'))
        self.assertTrue(self.site.has('discoveries.html'))
        for page in ('index.html', 'records.html', 'discoveries.html', 'family-tree.html', 'map.html', 'ask.html', 'moreau.html'):
            self.assertEqual(self.children(page), ['discoveries.html', 'records.html'], page)
        # the site's own links to a page, with an anchor, are not touched
        self.assertIn('<a href="records.html#open-questions">q</a>', self.site.text('moreau.html'))

    def test_the_research_page_is_called_the_research_archive(self):
        self.both()
        page = self.site.text('records.html')
        self.assertIn('<title>Research Archive</title>', page)
        self.assertIn('<h1>Research Archive</h1>', page)
        self.assertIn('class="nav-panel-link active" href="records.html"', page)

    def test_the_research_page_alone_is_a_plain_link_called_the_research_archive(self):
        self.site.pages(records=True)
        self.ok()
        self.assertNotIn('nav-group', self.bar('records.html'))
        self.assertIn('<a href="records.html" class="active" aria-current="page">Research Archive</a>', self.bar('records.html'))
        self.assertIn('<a href="records.html">Research Archive</a>', self.bar('index.html'))

    def test_the_timeline_alone_is_a_plain_link_called_the_discovery_timeline(self):
        self.site.pages(discoveries=True)
        self.ok()
        self.assertNotIn('nav-group', self.bar())
        self.assertIn('<a href="discoveries.html">Discovery Timeline</a>', self.bar())
        self.assertIn('<a href="discoveries.html" class="active" aria-current="page">Discovery Timeline</a>', self.bar('discoveries.html'))

    def test_a_site_with_neither_page_gets_the_bar_it_always_had(self):
        self.ok()
        bar = self.bar()
        self.assertNotIn('nav-group', bar)
        self.assertNotIn('nav-panel', bar)
        self.assertEqual(self.nav_links(), ['index.html', 'family-tree.html', 'map.html', 'moreau.html', 'ask.html'])

    def test_a_page_that_is_switched_off_leaves_no_link(self):
        self.site.pages(records=False, discoveries=True)
        self.ok()
        self.assertNotIn('nav-group', self.bar())
        self.assertNotIn('records.html', self.bar())

    def test_the_group_has_the_words_of_every_language_the_site_offers(self):
        self.site.config(lambda c: c.update(language={'default': 'en', 'available': ['en', 'de']}))
        self.both()
        g = self.group()
        self.assertIn('data-label-de="Forschung &amp; Entdeckungen"', g)
        self.assertIn('data-label-de="Forschungsarchiv"', g)
        self.assertIn('data-aria-label-de="Forschung &amp; Entdeckungen"', g)

    def test_the_script_and_the_styles_are_sent_with_the_bar(self):
        self.both()
        page = self.site.text('records.html')
        self.assertIn('nav.css', page)
        self.assertIn('nav.js', page)
        css = read(ROOT, 'engine', 'nav.css')
        for rule in ('.nav-panel', 'prefers-reduced-motion', '.nav-group.is-open'):
            self.assertIn(rule, css)
        js = read(ROOT, 'engine', 'nav.js')
        for word in ("'Escape'", 'aria-expanded', 'pointerenter', 'focusin', '--nav-panel-x'):
            self.assertIn(word, js)


# ---------------------------------------------------------------------------------------------- records and research
class TestRecords(Case):
    def test_sources_are_listed_by_kind_with_where_they_are_kept(self):
        self.site.pages(records=True)
        self.ok()
        page = self.site.text('records.html')
        src = json.loads(read(self.site.dir, 'data', 'sources.json'))['sources']
        self.assertIn('%d record' % len(src), page)
        for s in src[:3]:
            self.assertIn(s['title'], page.replace('&amp;', '&'))
        self.assertIn('Census', page)
        self.assertIn('class="active" aria-current="page">Research Archive', page)

    def test_open_questions_are_listed_for_people_the_site_shows(self):
        self.site.pages(records=True)
        self.ok()
        page = self.site.text('records.html')
        self.assertIn('Was Pierre Moreau his cousin?', page)
        self.assertIn('family-tree.html#/person/jean-baptiste-moreau', page)

    def test_a_living_persons_questions_are_never_listed(self):
        def fn(doc):
            for p in doc['people']:
                if p.get('isLiving'):
                    p['openQuestions'] = [{'question': 'A private question about someone living'}]
                    break
        p = os.path.join(self.site.dir, 'data', 'people.json')
        doc = json.loads(read(p)); fn(doc)
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)
        self.site.pages(records=True)
        self.ok()
        self.assertNotIn('private question', self.site.text('records.html'))

    def test_a_site_with_no_sources_gets_an_honest_page(self):
        p = os.path.join(self.site.dir, 'data', 'sources.json')
        doc = json.loads(read(p)); doc['sources'] = []
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)
        os.remove(os.path.join(self.site.dir, 'data', 'assets.json'))      # the sample's archival example cites the sources this test takes away
        self.site.pages(records=True)
        self.ok()
        self.assertIn('No records have been added', self.site.text('records.html'))

    def test_text_is_escaped(self):
        p = os.path.join(self.site.dir, 'data', 'sources.json')
        doc = json.loads(read(p)); doc['sources'][0]['title'] = '<script>x</script>'; doc['sources'][0]['url'] = 'javascript:alert(1)'
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc, f)
        self.site.pages(records=True)
        self.ok()
        page = self.site.text('records.html')
        self.assertNotIn('<script>x', page)
        self.assertNotIn('href="javascript', page)


# ---------------------------------------------------------------------------------------------- the settings page
class TestAdminPage(Case):
    def turn_on(self, **kw):
        self.site.config(lambda c: c.update({'admin': dict({'enabled': True, 'repo': 'Belfiore/sample-site'}, **kw)}))

    def test_a_site_that_does_not_turn_it_on_has_none(self):
        self.ok()
        self.assertFalse(self.site.has('admin'))
        self.assertFalse(self.site.has(*(BASE + 'admin.js').split('/')))

    def test_the_page_is_made_hidden_and_out_of_the_nav_and_the_search_index(self):
        self.turn_on()
        self.ok()
        page = self.site.text('admin', 'index.html')
        self.assertIn('<meta name="robots" content="noindex, nofollow, noarchive">', page)
        self.assertIn("connect-src 'self' https://api.github.com;", page)          # its own files (the styles) and GitHub, no other host
        self.assertIn("font-src 'self'", page)
        self.assertIn("script-src 'self'", page)
        self.assertNotIn('main-nav', page)
        self.assertNotIn('stuart.js', page.lower())
        self.assertNotIn('stuart-widget', page.lower())
        for f in os.listdir(self.site.out):
            if f.endswith('.html'): self.assertNotIn('admin', ' '.join(self.nav_links(f)), f)
        self.assertNotIn('admin', self.site.text('site-config.js'))
        for name in os.listdir(os.path.join(self.site.out, 'archive')):
            self.assertNotIn('admin/', self.site.text('archive', name))
        self.assertTrue(self.site.has(*(BASE + 'admin.js').split('/')))
        self.assertIn('../' + BASE + 'admin.js', page)

    def test_the_page_carries_the_pages_and_the_repository(self):
        self.turn_on()
        self.site.pages(map=False)
        self.ok()
        page = self.site.text('admin', 'index.html')
        data = json.loads(re.search(r'<script type="application/json" id="ad-data">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data['repo'], 'Belfiore/sample-site')
        self.assertEqual([p['key'] for p in data['pages']], ['home', 'stories', 'tree', 'map', 'photos', 'records', 'discoveries', 'ask'])
        on = {p['key']: p['on'] for p in data['pages']}
        self.assertEqual(on, {'home': True, 'stories': True, 'tree': True, 'map': False, 'photos': False, 'records': False, 'discoveries': False, 'ask': True})
        self.assertTrue(next(p for p in data['pages'] if p['key'] == 'home')['locked'])

    def test_the_repository_can_come_from_the_build(self):
        self.site.config(lambda c: c.update({'admin': {'enabled': True}}))
        self.ok(env={'GITHUB_REPOSITORY': 'Belfiore/from-env'})
        self.assertIn('Belfiore/from-env', self.site.text('admin', 'index.html'))

    def test_the_words_of_the_site_cannot_break_out_of_the_page(self):
        self.turn_on()
        self.site.config(lambda c: c['site'].update({'name': '</script><script>alert(1)</script>', 'description': 'a & b <!-- c'}))
        self.ok()
        page = self.site.text('admin', 'index.html')
        self.assertNotIn('<script>alert', page)
        self.assertEqual(page.count('<script'), 3)          # the styles' script, the data, the page's script

    def test_no_token_or_secret_is_in_the_page_or_the_script(self):
        self.turn_on()
        self.ok()
        for text in (self.site.text('admin', 'index.html'), read(ROOT, 'engine', 'admin.js')):
            self.assertNotRegex(text, r'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}')
        js = read(ROOT, 'engine', 'admin.js')
        self.assertNotRegex(js, r'console\.\w+\(', 'nothing is logged')
        self.assertNotIn('localStorage', js, 'the token is kept in this tab only')
        self.assertNotIn('location.search', js)
        self.assertNotIn('location.hash', js)
        self.assertEqual(js.count("'https://api.github.com'"), 1, 'the token is sent to one address only')
        self.assertNotIn('innerHTML', js, 'what comes from GitHub or the site is never put in as HTML')

    def test_a_site_that_already_has_an_admin_folder_is_not_overwritten(self):
        self.turn_on()
        self.site.write('admin/index.html', '<p>x</p>')
        code, log = self.site.build()
        self.assertNotEqual(code, 0)
        self.assertIn('admin/', log)


# ---------------------------------------------------------------------------------------------- the older illustrated tree
class TestClassicTree(Case):
    """The older illustrated family tree stays in the repository but is not published, unless tree.showClassic is true."""

    def _add_classic(self, name='family-tree-classic.html', body='<html><body><h1>Older tree</h1></body></html>'):
        self.site.write(name, body)

    def test_family_tree_classic_is_hidden(self):
        self._add_classic()
        def edit(cfg):
            cfg['nav'][1]['match'] = ['family-tree-classic.html']
        self.site.config(edit)
        path = os.path.join(self.site.dir, 'index.html')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        src = src.replace('</body>', '<p><a href="family-tree-classic.html">the earlier tree</a></p>\n</body>', 1)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(src)
        log = self.ok()
        self.assertFalse(self.site.has('family-tree-classic.html'), 'the older tree is not published')
        self.assertTrue(self.site.has('family-tree.html'), 'the canvas stays')
        self.assertNotIn('family-tree-classic.html', self.nav_links())
        self.assertNotRegex(self.site.text('index.html'), r'href="family-tree-classic\.html')
        self.assertIn('the earlier tree', self.site.text('index.html'), 'the words stay, the link goes')
        self.assertIn('hidden for now', log)
        self.assertIn('Family Tree Canvas', self.site.text('family-tree.html'))

    def test_show_classic_publishes_the_older_tree_again(self):
        self._add_classic()
        def edit(cfg):
            cfg.setdefault('tree', {})['showClassic'] = True
        self.site.config(edit)
        self.ok()
        self.assertTrue(self.site.has('family-tree-classic.html'))
        self.assertIn('Older tree', self.site.text('family-tree-classic.html'))

    def test_family_tree_html_is_hidden_when_the_canvas_has_another_file(self):
        self._add_classic('family-tree.html', '<html><body><h1>Illustrated tree</h1></body></html>')
        def edit(cfg):
            cfg['pages']['tree']['file'] = 'tree-canvas.html'
            cfg['pages']['tree']['title'] = 'Family Tree Canvas | Hartley & Moreau'
            cfg['nav'][1] = {'href': 'tree-canvas.html', 'label': 'Family Tree Canvas'}
            cfg['nav'].insert(2, {'href': 'family-tree.html', 'label': 'Family Tree'})
        self.site.config(edit)
        self.ok()
        self.assertFalse(self.site.has('family-tree.html'), 'the illustrated tree is not published')
        self.assertTrue(self.site.has('tree-canvas.html'), 'the canvas is at its own file')
        self.assertNotIn('family-tree.html', self.nav_links())
        self.assertIn('tree-canvas.html', self.nav_links())
        self.assertIn('Family Tree Canvas', self.site.text('tree-canvas.html'))


# ---------------------------------------------------------------------------------------------- the schema
class TestSchema(unittest.TestCase):
    def schema(self, name):
        with open(os.path.join(ROOT, 'schema', name), encoding='utf-8') as f: return json.load(f)

    def check(self, pages):
        root = self.schema('pages.schema.json')
        c = validate.Checker(root)
        c.check(pages, root, 'pages')
        return c.errors, c.warnings

    def test_the_standalone_schema_matches_the_one_inside_site_config(self):
        a = self.schema('pages.schema.json')
        b = self.schema('site-config.schema.json')['properties']['pages']
        a = {k: v for k, v in a.items() if not k.startswith('$') and k != 'title'}
        self.assertEqual(a, b)

    def test_good_blocks(self):
        for pages in ({}, {'home': 'index.html'}, {'home': True}, {'stories': True, 'tree': True, 'map': True, 'records': True, 'discoveries': True},
                      {'tree': False, 'map': None, 'ask': 'ask.html'}, {'tree': {'file': 'a/b.html', 'enabled': False, 'title': 't'}},
                      {'stories': {'enabled': True, 'title': 'Our stories', 'heading': 'Stories'}}, {'records': {'file': 'research.html'}},
                      {'home': 'index.html', 'tree': {'file': 'tree-canvas.html', 'title': 'x', 'stylesheets': ['styles.css']}}):
            e, _ = self.check(pages)
            self.assertEqual(e, [], pages)

    def test_bad_blocks(self):
        for pages, why in (({'stories': 'stories.html'}, 'stories'), ({'discoveries': 'yes'}, 'discoveries'), ({'tree': 1}, 'tree'),
                           ({'home': 5}, 'home'), ({'records': {'enabled': 'no'}}, 'records'), ({'map': {'file': 3}}, 'map'),
                           ({'discoveries': {'enabled': True}}, 'discoveries'), ({'stories': None}, 'stories')):
            e, _ = self.check(pages)
            self.assertTrue(any(why in x for x in e), (pages, e))

    def test_a_key_the_schema_does_not_know_is_a_warning(self):
        e, w = self.check({'blog': True})
        self.assertEqual(e, [])
        self.assertTrue(any('blog' in x for x in w))

    def test_every_site_config_in_the_repository_passes(self):
        for rel in ('sample/site.config.json',):
            with open(os.path.join(ROOT, rel), encoding='utf-8') as f: cfg = json.load(f)
            root = self.schema('pages.schema.json')
            c = validate.Checker(root)
            c.check(cfg['pages'], root, 'pages')
            self.assertEqual(c.errors, [], rel)

    def test_the_site_config_schema_knows_admin(self):
        root = self.schema('site-config.schema.json')
        c = validate.Checker(root)
        c.check({'schemaVersion': 1, 'site': {'name': 'x'}, 'nav': [], 'admin': {'enabled': True, 'repo': 'o/r', 'branch': 'main'}}, root, 's')
        self.assertEqual(c.errors, [])
        c = validate.Checker(root)
        c.check({'schemaVersion': 1, 'site': {'name': 'x'}, 'nav': [], 'admin': {'enabled': True, 'repo': 'not a repo'}}, root, 's')
        self.assertTrue(c.errors)


# ---------------------------------------------------------------------------------------------- housekeeping
class TestHousekeeping(unittest.TestCase):
    def test_the_build_workflow_reads_the_effective_timeline_setting(self):
        text = read(ROOT, '.github', 'workflows', 'build-site.yml')
        self.assertIn("get('discoveries')", text)
        self.assertIn("(cfg.get('timeline') or {}).get('enabled') is True", text)

    def test_ci_validates_the_pages_schema_and_runs_these_tests(self):
        text = read(ROOT, '.github', 'workflows', 'ci.yml')
        self.assertIn('tests/test_pages.py', text)
        self.assertIn('tests/check-admin-edit.js', text)

    def test_the_new_engine_files_have_no_long_dashes(self):
        bad = []
        for rel in ('engine/nav.js', 'engine/nav.css', 'engine/admin.js', 'engine/admin.css', 'engine/content-pages.css', 'templates/admin.html', 'templates/stories.html', 'templates/records.html',
                    'build/markdown.py', 'build/stories.py', 'build/records_page.py', 'build/admin_page.py', 'schema/pages.schema.json'):
            if re.search('[' + chr(0x2013) + chr(0x2014) + ']', read(ROOT, rel)): bad.append(rel)
        self.assertEqual(bad, [])



# ------------------------------------------------------------------ the standard bar
# The five real sites' nav lists as they were at engine 2.4 (links and sections only; the words of their stories and branches are
# replaced by placeholders), with where each entry goes in the standard bar.
REAL_NAVS = {
    'FitzMaurice': ({'tree': 'family-tree.html', 'timeline': 'discoveries.html'}, [
        ({'href': 'index.html', 'label': 'Home'}, 'home'),
        ({'href': 'family-tree.html', 'label': 'Family Tree Canvas', 'group': 'Explore', 'group_de': 'Entdecken', 'match': ['family-tree-classic.html']}, 'tree'),
        ({'href': 'map.html', 'label': 'Family Map', 'group': 'Explore'}, 'map'),
        ({'href': 'branches.html', 'label': 'Branches', 'section': 'branches', 'overview': True}, 'branches'),
        ({'href': 'b1.html', 'label': 'Branch one', 'section': 'branches'}, 'branches'),
        ({'href': 'b2.html', 'label': 'Branch two', 'section': 'branches'}, 'branches'),
        ({'href': 's1.html', 'label': 'Story one', 'section': 'stories'}, 'stories'),
        ({'href': 's2.html', 'label': 'Story two', 'section': 'stories'}, 'stories'),
        ({'href': 'sources.html', 'label': 'Sources', 'match': ['research-notes.html']}, 'research'),
        ({'href': 'ask.html', 'label': 'Ask Stuart'}, 'ask')]),
    'Belfiore': ({'tree': 'tree-canvas.html', 'timeline': 'discoveries.html'}, [
        ({'href': 'index.html', 'label': 'Home'}, 'home'),
        ({'href': 'tree-canvas.html', 'label': 'Family Tree Canvas'}, 'tree'),
        ({'href': 'map.html', 'label': 'Family Map'}, 'map'),
        ({'href': 's1.html', 'label': 'Story one', 'section': 'stories'}, 'stories'),
        ({'href': 'research.html', 'label': 'Research & Records'}, 'research'),
        ({'href': 'ask.html', 'label': 'Ask Stuart'}, 'ask')]),
    'Kohlmann': ({'tree': 'tree-canvas.html', 'timeline': 'discoveries.html'}, [
        ({'href': 'index.html', 'label': 'Home'}, 'home'),
        ({'href': 'tree-canvas.html', 'label': 'Family Tree Canvas'}, 'tree'),
        ({'href': 'map.html', 'label': 'Map'}, 'map'),
        ({'href': 's1.html', 'label': 'Story one', 'section': 'stories'}, 'stories'),
        ({'href': 'research.html', 'label': 'Research & Records'}, 'research'),
        ({'href': 'ask.html', 'label': 'Ask Stuart'}, 'ask')]),
    'Vigliotti': ({'tree': 'tree-canvas.html', 'timeline': 'discoveries.html'}, [
        ({'href': 'index.html', 'label': 'Home'}, 'home'),
        ({'href': 'tree-canvas.html', 'label': 'Family Tree Canvas'}, 'tree'),
        ({'href': 'map.html', 'label': 'Family Map'}, 'map'),
        ({'href': 's1.html', 'label': 'Story one', 'section': 'stories'}, 'stories'),
        ({'href': 'research.html', 'label': 'Records and Research'}, 'research'),
        ({'href': 'ask.html', 'label': 'Ask Stuart'}, 'ask')]),
    'Crosby': ({'tree': 'family-tree.html', 'timeline': 'discoveries.html'}, [
        ({'href': 'index.html', 'label': 'Home'}, 'home'),
        ({'href': 'family-tree.html', 'label': 'Family Tree Canvas'}, 'tree'),
        ({'href': 'map.html', 'label': 'Map'}, 'map'),
        ({'href': 'crosby.html', 'section': 'branches', 'label': 'Crosbys'}, 'branches'),
        ({'href': 'magwire.html', 'section': 'branches', 'label': 'Magwires'}, 'branches'),
        ({'href': 'research.html', 'label': 'Research'}, 'research'),
        ({'href': 'discoveries.html', 'label': 'Discoveries'}, 'research'),
        ({'href': 'ask.html', 'label': 'Ask Stuart'}, 'ask')]),
}


class TestStandardNav(Case):
    """navigation.standard (on unless a site turns it off): Home, Family Tree, Family Map, Branches, Family Stories,
    Research & Discoveries, Ask Stuart, in that order and in the engine's words, whatever the site's own list says."""

    def bar(self, page='index.html'):
        return re.search(r'<div class="nav-links".*?</nav>', self.site.text(page), re.S).group(0)

    def top(self, page='index.html'):
        """The bar's top-level entries: a link's words, or a dropdown's name followed by a mark."""
        out = []
        for m in re.finditer(r'\n {12}(?:<a (?!class="nav-settings")[^>]*>([^<]*)</a>|<div class="nav-group[^"]*"[^>]*>\s*(?:<a [^>]*><span[^>]*>([^<]*)</span>|<button[^>]*>\s*<span class="nav-group-label"[^>]*>([^<]*)</span>))', self.bar(page)):
            out.append(m.group(1) if m.group(1) is not None else (m.group(2) or m.group(3)) + ' v')
        return [html_unescape(x) for x in out]

    def test_every_entry_on_the_five_real_sites_goes_to_its_place(self):
        import pages
        for site, (files, entries) in REAL_NAVS.items():
            cfg = {'_pages': dict({'home': 'index.html', 'map': 'map.html', 'ask': 'ask.html', 'stories': 'stories.html'}, **files)}
            for item, want in entries:
                self.assertEqual(pages.nav_slot(cfg, item), want, '%s: %s' % (site, item['href']))

    def test_the_places_by_their_words_when_the_settings_do_not_name_the_page(self):
        import pages
        cfg = {'_pages': {'home': 'index.html'}}
        for label, want in (('Family Tree', 'tree'), ('Stammbaum', 'tree'), ('Atlas', 'map'), ('Ask Stuart', 'ask'), ('Family lines', 'branches'),
                            ('Our stories', 'stories'), ('Records', 'research'), ('Research notes', 'research'), ('The Moreaus', 'other')):
            self.assertEqual(pages.nav_slot(cfg, {'href': 'x.html', 'label': label}), want, label)

    def test_the_sample_is_the_standard_bar(self):
        self.ok()
        self.assertEqual(self.top(), ['Home', 'Family Tree', 'Family Map', 'The Moreaus', 'Ask Stuart'])

    def test_any_order_and_any_words_give_the_same_bar(self):
        def mess(c):
            c['nav'] = [{'href': 'ask.html', 'label': 'Talk to Stuart'}, {'href': 'map.html', 'label': 'Map', 'group': 'Explore'},
                        {'href': 'moreau.html', 'label': 'The Moreaus'}, {'href': 'family-tree.html', 'label': 'Family Tree Canvas', 'group': 'Explore'},
                        {'href': 'index.html', 'label': 'Start'}]
        self.site.config(mess)
        self.ok()
        self.assertEqual(self.top(), ['Home', 'Family Tree', 'Family Map', 'The Moreaus', 'Ask Stuart'], 'a page that fits no place stays a plain link after the map')
        self.assertNotIn('Explore', self.bar(), 'no dropdown around the tree and the map')

    def test_the_tree_link_lights_on_its_other_pages_and_keeps_its_address(self):
        self.site.config(lambda c: c['nav'][1].update({'match': ['moreau.html']}))
        self.ok()
        self.assertIn('<a href="family-tree.html">Family Tree</a>', self.bar())
        self.assertIn('<a href="family-tree.html" class="active" aria-current="page">Family Tree</a>', self.bar('family-tree.html'))

    def test_branches_and_stories_come_after_the_map_and_before_research(self):
        def fn(c):
            c['nav'] = [{'href': 'ask.html', 'label': 'Ask Stuart'}, {'href': 'records.html', 'label': 'Records'},
                        {'href': 'moreau.html', 'label': 'The Moreaus', 'section': 'branches'}, {'href': 'wedding.html', 'label': 'Wedding', 'section': 'stories'},
                        {'href': 'index.html', 'label': 'Home'}, {'href': 'map.html', 'label': 'Map'}, {'href': 'family-tree.html', 'label': 'Tree'},
                        {'href': 'crossing.html', 'label': 'Crossing', 'section': 'stories'}, {'href': 'hartley.html', 'label': 'The Hartleys', 'section': 'branches'}]
        self.site.config(fn)
        self.site.pages(records=True, discoveries=True)
        for f in ('wedding', 'crossing', 'hartley'):
            self.site.write(f + '.html', '<!DOCTYPE html><html><head><title>%s</title></head><body><main><h1>%s</h1><p>Words.</p></main></body></html>' % (f, f))
        self.ok()
        self.assertEqual(self.top(), ['Home', 'Family Tree', 'Family Map', 'Branches v', 'Family Stories v', 'Research & Discoveries v', 'Ask Stuart'])

    def test_one_story_is_a_plain_family_stories_link(self):
        self.site.story('first', title='First')
        self.ok()
        self.assertIn('Family Stories', self.top())
        self.assertNotIn('nav-group--stories', self.bar())

    def test_two_stories_are_a_dropdown(self):
        self.site.story('first', title='First')
        self.site.story('second', title='Second')
        self.ok()
        self.assertIn('Family Stories v', self.top())

    def test_one_research_page_is_a_plain_link(self):
        self.site.config(lambda c: c.update({'timeline': {'enabled': False}}))
        self.site.pages(records=True)
        self.ok()
        self.assertEqual(self.top(), ['Home', 'Family Tree', 'Family Map', 'The Moreaus', 'Research Archive', 'Ask Stuart'])

    def test_german_words(self):
        self.site.config(lambda c: c.update({'language': {'default': 'de', 'available': ['de', 'en']}}))
        self.site.pages(records=True, discoveries=True)
        self.ok()
        bar = self.bar()
        for de in ('>Startseite</a>', '>Stammbaum</a>', '>Familienkarte</a>', '>Stuart fragen</a>', '>Forschung &amp; Entdeckungen<'):
            self.assertIn(de, bar)
        self.assertIn('data-label-en="Family Tree"', bar)

    def test_a_comment_stays_with_the_entry_it_was_before(self):
        self.site.config(lambda c: c['nav'].insert(0, {'comment': 'the ask page is new'}) or c['nav'].insert(0, c['nav'].pop(-1)) or c['nav'].insert(0, c['nav'].pop(1)))
        self.ok()
        bar = self.bar()
        self.assertLess(bar.index('<!-- the ask page is new -->'), bar.index('href="ask.html"'))
        self.assertLess(bar.index('href="family-tree.html"'), bar.index('<!-- the ask page is new -->'))

    def test_standard_false_keeps_the_sites_own_bar_exactly(self):
        def mess(c):
            c['nav'] = [{'href': 'ask.html', 'label': 'Talk to Stuart'}, {'href': 'map.html', 'label': 'Map', 'group': 'Explore'},
                        {'href': 'family-tree.html', 'label': 'Family Tree Canvas', 'group': 'Explore'}, {'href': 'index.html', 'label': 'Start'}]
            c['navigation'] = {'standard': False}
        self.site.config(mess)
        self.ok()
        self.assertEqual(self.top(), ['Talk to Stuart', 'Explore v', 'Start'])
        self.assertIn('>Family Tree Canvas</span>', self.bar())

    def test_standard_false_builds_what_the_last_release_built(self):
        """With the standard bar off, every page is the same as with an engine that has no standard bar: the old order and words."""
        self.site.config(lambda c: c.update({'navigation': {'standard': False}}))
        self.ok()
        self.assertEqual(self.top(), ['Home', 'Family Tree Canvas', 'Family Map', 'The Moreaus', 'Ask Stuart'])

    def test_the_setting_is_in_the_schema(self):
        schema = json.loads(read(ROOT, 'schema', 'site-config.schema.json'))
        st = schema['properties']['navigation']['properties']['standard']
        self.assertEqual(st['type'], 'boolean')
        self.assertIs(st['default'], True)
        self.site.config(lambda c: c.update({'navigation': {'standard': 'yes'}}))
        code, log = self.site.build()
        self.assertNotEqual(code, 0, 'a value that is not true or false is refused')


def html_unescape(s):
    import html as _h
    return _h.unescape(s).strip()

if __name__ == '__main__':
    unittest.main()
