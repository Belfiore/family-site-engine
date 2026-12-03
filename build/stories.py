"""The Stories page: stories, articles and essays written as Markdown files in the site's own repository.

    content/stories/the-crossing.md

    ---
    title: The Crossing
    date: 1923-04-02
    cover: images/crossing.jpg
    coverAlt: The ship at the dock
    people: [arthur-hartley, margot-moreau]
    summary: One sentence for the list of stories (optional; the first paragraph is used if it is left out).
    draft: true        (optional; a draft is not published)
    ---
    The story, in Markdown.

The build makes stories.html (Family Stories: every story, the oldest events first) and one page per story,
story-<name>.html. The site's own story pages (a nav item with "section": "stories") join the same list and the same
dropdown in the bar; collect() is the one list both use. A person named in
"people" gets a tag that links to them on the family tree. People who are living, and people the tree does not show
(tree.hiddenRegions), get no tag, so a story never puts someone on a public page that the rest of the site leaves off.
See docs/stories.md.
"""
import datetime, html, json, os, re
from html.parser import HTMLParser

import i18n, markdown, sitecfg

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
DATE_RE = re.compile(r'^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$')
KEYS = {'title', 'date', 'dateEnd', 'places', 'order', 'cover', 'coverAlt', 'people', 'summary', 'draft'}
WORDS_PER_MINUTE = 230
DASHES = (chr(0x2014), chr(0x2013))


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


# ------------------------------------------------------------------ reading a story file
def scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'': return v[1:-1]
    low = v.lower()
    if low in ('true', 'yes'): return True
    if low in ('false', 'no'): return False
    if low in ('null', '~', ''): return None
    return v


def front_matter(text):
    """(settings, body) from the start of a story file. The settings are a small subset of YAML: key: value, lists in
    square brackets or as "- item" lines, and # comments. Returns (None, text) if the file has no settings block."""
    t = text.replace('\r\n', '\n').replace('\r', '\n').lstrip(chr(0xFEFF))
    if not t.startswith('---\n'): return None, t
    end = re.search(r'^---[ \t]*$', t[4:], re.M)
    if not end: return None, t
    block, body = t[4:4 + end.start()], t[4 + end.end():].lstrip('\n')
    meta, key = {}, None
    for raw in block.split('\n'):
        if not raw.strip() or raw.lstrip().startswith('#'): continue
        item = re.match(r'^\s+-\s+(.*)$', raw)
        if item and key is not None:
            if not isinstance(meta.get(key), list): meta[key] = []
            meta[key].append(scalar(item.group(1)))
            continue
        m = re.match(r'^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.*)$', raw)
        if not m: raise ValueError('cannot read the line: %s' % raw.strip())
        key, v = m.group(1), m.group(2).strip()
        if v.startswith('['):
            if not v.endswith(']'): raise ValueError('the list for %s must end with ]' % key)
            meta[key] = [scalar(x) for x in v[1:-1].split(',') if x.strip()]
        else:
            meta[key] = scalar(v) if v else []
    return meta, body


def date_info(v):
    """(sort key, text, ISO-like value) for 1923, 1923-04 or 1923-04-02; None if it is not a date."""
    m = DATE_RE.match(str(v or '').strip())
    if not m: return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    if mo and not 1 <= int(mo) <= 12: return None
    if d:
        try: datetime.date(y, int(mo), int(d))
        except ValueError: return None
    key = '%04d-%02d-%02d' % (y, int(mo or 0), int(d or 0))
    text = '%d %s %d' % (int(d), MONTHS[int(mo) - 1], y) if d else ('%s %d' % (MONTHS[int(mo) - 1], y) if mo else str(y))
    return key, text, m.group(0)


def slugify(stem):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', stem.lower())).strip('-')


def people_by_id(site, cfg):
    p = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', 'people.json')
    try:
        with open(p, encoding='utf-8') as f:
            return {x['id']: x for x in json.load(f).get('people') or [] if isinstance(x, dict) and 'id' in x}
    except (OSError, ValueError):
        return {}


def taggable(person, cfg):
    """Whether a story may name this person: not living, and shown on the tree."""
    tree = cfg.get('tree') or {}
    hidden, suspected = set(tree.get('hiddenRegions') or []), tree.get('suspectedRelatives') or {}
    if person.get('isLiving'): return False
    return person.get('region') not in hidden or person['id'] in suspected


def load(site, cfg, by=None):
    """Every story in content/stories/. Returns (stories, errors, warnings); the stories are newest first."""
    errors, warnings, stories, seen = [], [], [], {}
    d = os.path.join(site, sitecfg.STORIES_DIR)
    if not os.path.isdir(d): return stories, errors, warnings
    by = people_by_id(site, cfg) if by is None else by
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith('.md') or name.startswith(('.', '_')): continue
        rel = os.path.join(sitecfg.STORIES_DIR, name).replace(os.sep, '/')
        try:
            with open(os.path.join(d, name), encoding='utf-8') as f: text = f.read()
            meta, body = front_matter(text)
        except (OSError, UnicodeDecodeError, ValueError) as e:
            errors.append('%s: %s' % (rel, e))
            continue
        if meta is None:
            errors.append('%s: the file must start with a block of settings between --- lines (title, date, cover, people)' % rel)
            continue
        for k in meta:
            if k not in KEYS: warnings.append('%s: unknown setting "%s"' % (rel, k))
        if meta.get('draft') is True: continue
        title = meta.get('title')
        if not isinstance(title, str) or not title.strip():
            errors.append('%s: a story needs a title' % rel)
            continue
        slug = slugify(name[:-3])
        if not slug:
            errors.append('%s: the file name has no letters or digits to make a page name from' % rel)
            continue
        if slug in seen:
            errors.append('%s: makes the same page as %s (story-%s.html). Rename one' % (rel, seen[slug], slug))
            continue
        seen[slug] = rel
        di = None
        if meta.get('date') not in (None, [], ''):
            di = date_info(meta['date'])
            if not di:
                errors.append('%s: the date %r must be like 1923, 1923-04 or 1923-04-02' % (rel, meta['date']))
                continue
        de = None
        if meta.get('dateEnd') not in (None, [], ''):
            de = date_info(meta['dateEnd'])
            if not de:
                errors.append('%s: the dateEnd %r must be like 1923, 1923-04 or 1923-04-02' % (rel, meta['dateEnd']))
                continue
            if di and de[0] < di[0]:
                errors.append('%s: dateEnd %s is before date %s' % (rel, de[2], di[2]))
                continue
        places = meta.get('places')
        places = [str(x).strip() for x in places if str(x or '').strip()] if isinstance(places, list) else ([places.strip()] if isinstance(places, str) and places.strip() else [])
        order = meta.get('order')
        if order not in (None, [], ''):
            try: order = float(order)
            except (TypeError, ValueError):
                errors.append('%s: order %r must be a number' % (rel, meta['order']))
                continue
        else:
            order = None
        cover = meta.get('cover') if isinstance(meta.get('cover'), str) else None
        if cover:
            if not markdown.safe_href(cover) or cover.startswith('#') or cover.lower().startswith('mailto:'):
                errors.append('%s: the cover %r must be a picture in this site or an https address' % (rel, cover))
                cover = None
            elif not re.match(r'^https?://', cover, re.I) and not os.path.exists(os.path.join(site, cover)):
                warnings.append('%s: the cover %s is not in the site' % (rel, cover))
        tags, ids = [], meta.get('people') if isinstance(meta.get('people'), list) else []
        for pid in ids:
            p = by.get(pid)
            if p is None:
                errors.append('%s: people names %s, who is not in people.json' % (rel, pid))
            elif not taggable(p, cfg):
                warnings.append('%s: %s is not tagged, because the site does not show that person publicly (living, or in a hidden group)' % (rel, pid))
            elif pid not in tags:
                tags.append(pid)
        if any(c in text for c in DASHES):
            warnings.append('%s: has an em or en dash; the site style is commas, colons, brackets or full stops' % rel)
        for img in re.findall(r'!\[[^\]]*\]\(([^)\s]+)', body):
            if not re.match(r'^https?://', img, re.I) and markdown.safe_href(img) and not os.path.exists(os.path.join(site, img)):
                warnings.append('%s: the picture %s is not in the site' % (rel, img))
        summary = meta.get('summary') if isinstance(meta.get('summary'), str) else None
        first = next((p for p in re.split(r'\n\s*\n', body.strip()) if p.strip() and not p.lstrip().startswith(('#', '>', '-', '*', '!', '```'))), '')
        stories.append({'kind': 'md', 'slug': slug, 'file': 'story-%s.html' % slug, 'source': rel, 'title': title.strip(),
                        'date': di, 'to': de, 'places': places, 'order': order, 'cover': cover,
                        'coverAlt': meta.get('coverAlt') if isinstance(meta.get('coverAlt'), str) else '',
                        'people': tags, 'summary': summary.strip() if summary else sentences(markdown.plain(first)),
                        'minutes': minutes(len(markdown.plain(body).split())), 'body': body})
    return in_order(stories), errors, warnings


def minutes(words):
    """Reading time in whole minutes, at least one."""
    return max(1, -(-words // WORDS_PER_MINUTE))


def sentences(text, most=3, limit=320):
    """The first two or three sentences of a paragraph, for a card. Never cut in the middle of a word. A long dash in the
    page's own words becomes a comma, the site style for anything the engine writes."""
    text = re.sub(r'\s+', ' ', html.unescape(text or '')).strip()
    text = re.sub(r'(\d)\s*[\u2013\u2014]\s*(\d)', r'\1 to \2', text)
    text = re.sub(r'\s*[\u2013\u2014]\s*', ', ', text)
    if not text: return ''
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z"\'(\u2018\u201c])', text)
    out = ''
    for p in parts[:most]:
        if out and len(out) + 1 + len(p) > limit: break
        out = (out + ' ' + p).strip()
    return out if len(out) <= limit else truncate(out, limit)


def in_order(items):
    """Stories in the order of the events they tell: a story with "order" first, by that number; then by its date, the
    earliest first; a story with neither last. Ties keep the order the site gave."""
    def key(pair):
        i, s = pair
        if s.get('order') is not None: return (0, s['order'], '', i)
        if s.get('date'): return (1, 0, s['date'][0], i)
        return (2, 0, '', i)
    return [s for _, s in sorted(enumerate(items), key=key)]


def truncate(text, n=200):
    if len(text) <= n: return text
    cut = text[:n].rsplit(' ', 1)[0].rstrip(',;:')
    return cut + ' ...'


# ------------------------------------------------------------------ the site's own story pages
SKIP_TAGS = {'nav', 'script', 'style', 'noscript', 'footer', 'template', 'svg', 'button', 'select', 'form'}
NO_SUMMARY = {'figure', 'figcaption', 'aside', 'blockquote', 'table', 'li'}
# a paragraph inside one of these is a caption, a credit or a note, not the story
NOT_STORY = re.compile(r'caption|credit|figure|image|photo|document|byline|kicker|meta|footnote|source|citation|breadcrumb', re.I)
BLOCK_GAP = {'span'}          # a span that starts a new line of its own (a credit, say): a space before it
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


class PageReader(HTMLParser):
    """What a card needs from one of the site's own story pages: the first real picture, the first paragraph of the
    story (not a caption), and how many words a reader has in front of them. The bar, scripts and footers are left out."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.skip, self.words, self.cover, self.alt, self.paras = [], 0, 0, None, '', []
        self.para, self.in_body = None, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'body': self.in_body = True
        if tag in VOID:
            if tag == 'img' and not self.skip and self.in_body and self.cover is None: self.picture(a)
            return
        cls = a.get('class') or ''
        skip = tag in SKIP_TAGS or 'main-nav' in cls or a.get('aria-hidden') == 'true' or 'hidden' in a
        aside = tag in NO_SUMMARY or bool(NOT_STORY.search(cls))
        self.stack.append((tag, skip, aside))
        if skip: self.skip += 1
        if tag == 'p' and self.para is None and not self.skip and not any(x[2] for x in self.stack):
            self.para = []
        elif self.para is not None and tag in BLOCK_GAP:
            self.para.append(' ')

    def handle_endtag(self, tag):
        if tag in VOID:
            if tag == 'br' and self.para is not None: self.para.append(' ')
            return
        while self.stack:
            t, skip, _aside = self.stack.pop()
            if skip: self.skip -= 1
            if t == 'p' and self.para is not None:
                text = re.sub(r'\s+', ' ', ''.join(self.para)).strip()
                if text: self.paras.append(text)
                self.para = None
            if t == tag: break

    def handle_data(self, data):
        if self.skip or not self.in_body: return
        self.words += len(data.split())
        if self.para is not None: self.para.append(data)

    def picture(self, a):
        src = (a.get('src') or '').strip()
        if not src or src.startswith('data:') or src.lower().split('?')[0].endswith(('.svg', '.ico', '.gif')): return
        for dim in ('width', 'height'):
            v = re.match(r'^\s*(\d+)', a.get(dim) or '')
            if v and int(v.group(1)) < 160: return          # an icon or a small mark, not a picture to lead with
        if re.search(r'\b(logo|icon|crest|avatar|badge|seal)\b', (a.get('class') or '') + ' ' + src, re.I): return
        self.cover, self.alt = src, (a.get('alt') or '').strip()


def page_facts(path):
    """{cover, coverAlt, summary, minutes} read from one of the site's own pages; empty values where it has none."""
    try:
        with open(path, encoding='utf-8') as f: src = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    r = PageReader()
    try:
        r.feed(src)
        r.close()
    except Exception:          # a page the parser cannot follow: show the card without the derived parts
        return {'cover': None, 'coverAlt': '', 'summary': '', 'minutes': None}
    first = next((p for p in r.paras if len(p) >= 80), '')
    return {'cover': r.cover, 'coverAlt': r.alt, 'summary': sentences(first), 'minutes': minutes(r.words) if r.words >= 50 else None}


def site_picture(site, src):
    """A picture the card can show: in the site, or an https address. None for anything else."""
    if not src: return None
    if re.match(r'^https://', src, re.I): return src
    if re.match(r'^[a-z][a-z0-9+.-]*:', src, re.I) or src.startswith(('/', '#')): return None
    from urllib.parse import unquote
    return src if os.path.exists(os.path.join(site, unquote(src.split('?')[0].split('#')[0]))) else None


def page_story(site, cfg, item, index):
    """A story from a nav item with "section": "stories". What the site wrote in "story" wins; the rest is read from the page."""
    meta = item.get('story') if isinstance(item.get('story'), dict) else {}
    href = item.get('href') or ''
    facts = page_facts(os.path.join(site, href.split('#')[0].split('?')[0])) if href.endswith('.html') or '.html#' in href else None
    facts = facts or {'cover': None, 'coverAlt': '', 'summary': '', 'minutes': None}
    cover = site_picture(site, meta.get('cover')) if meta.get('cover') else site_picture(site, facts['cover'])
    alt = meta.get('coverAlt') if meta.get('cover') else facts['coverAlt']
    return {'kind': 'page', 'file': href, 'title': item.get('label') or href, 'titleObj': item, 'titleField': 'label',
            'date': date_info(meta['from']) if meta.get('from') else None, 'to': date_info(meta['to']) if meta.get('to') else None,
            'places': [p for p in meta.get('places') or [] if isinstance(p, str) and p.strip()],
            'order': meta.get('order') if isinstance(meta.get('order'), (int, float)) and not isinstance(meta.get('order'), bool) else None,
            'cover': cover, 'coverAlt': alt or '', 'coverObj': meta if meta.get('cover') else None,
            'summary': meta.get('summary') or facts['summary'], 'summaryObj': meta if meta.get('summary') else None,
            'minutes': facts['minutes'], 'people': [], 'index': index}


def section_items(cfg, section):
    return [i for i in cfg.get('nav') or [] if isinstance(i, dict) and i.get('section') == section and i.get('href')]


def collect(site, cfg):
    """Every story on the site, in the order of the events they tell: the Markdown stories and the site's own story pages.
    The one list the bar's Family Stories dropdown and the Family Stories page both use. Empty when the stories are off."""
    if '_stories' in cfg: return cfg['_stories']
    out = []
    if cfg['pages'].get('stories'):
        md, _e, _w = load(site, cfg)
        out = list(md) + [page_story(site, cfg, it, n) for n, it in enumerate(section_items(cfg, 'stories'))]
        out = in_order(out)
    cfg['_stories'] = out
    return out


def validate_pages(site, cfg):
    """(errors, warnings) for the nav items marked as stories or branches."""
    errors, warnings = [], []
    for n, it in enumerate(cfg.get('nav') or []):
        if isinstance(it, dict) and it.get('group') and it.get('section'):
            warnings.append('nav[%d] (%s): "group" is ignored on a page with a "section"; it stays in %s' % (n, it.get('href'), 'Family Stories' if it['section'] == 'stories' else 'Branches'))
        if not isinstance(it, dict) or not it.get('section'): continue
        where = 'nav[%d] (%s)' % (n, it.get('href'))
        meta = it.get('story')
        if meta is not None and it.get('section') != 'stories':
            warnings.append('%s: "story" is only read for "section": "stories"' % where)
        if it.get('overview') and it.get('section') != 'branches':
            warnings.append('%s: "overview" is only read for "section": "branches"' % where)
        href = (it.get('href') or '').split('#')[0].split('?')[0]
        if href and not re.match(r'^[a-z][a-z0-9+.-]*:', href, re.I) and not os.path.exists(os.path.join(site, href)):
            warnings.append('%s: the page %s is not in the site' % (where, href))
        if not isinstance(meta, dict): continue
        a = b = None
        for k in ('from', 'to'):
            if meta.get(k) is not None:
                d = date_info(meta[k])
                if not d: errors.append('%s: story.%s %r must be like 1923, 1923-04 or 1923-04-02' % (where, k, meta[k]))
                elif k == 'from': a = d
                else: b = d
        if a and b and b[0] < a[0]: errors.append('%s: story.to is before story.from' % where)
        if meta.get('cover') and not site_picture(site, meta['cover']):
            warnings.append('%s: story.cover %s is not a picture in the site or an https address; the page\'s own first picture is used' % (where, meta['cover']))
        for k in ('summary', 'coverAlt'):
            if any(c in str(meta.get(k) or '') for c in DASHES):
                warnings.append('%s: story.%s has an em or en dash; the site style is commas, colons, brackets or full stops' % (where, k))
    files = cfg['pages'].get('stories')
    if files:
        sf = files['file']
        for it in section_items(cfg, 'branches') + section_items(cfg, 'stories'):
            if it['href'] == sf: errors.append('nav: %s is made by the build for Family Stories; it cannot be one of the stories or branches' % sf)
    return errors, warnings


# ------------------------------------------------------------------ words in every language the site offers
def variants(cfg, fn):
    """(text in the site's default language, attributes that give it in the other languages) for words the build makes,
    where fn(lang) gives the words. A site with one language gets no attributes."""
    st = i18n.settings(cfg)
    shown = fn(st['default'])
    attrs = ''
    if st['switcher'] or st['default'] != 'en':
        for l in st['available']:
            if l == st['default']: continue
            v = fn(l)
            if v != shown: attrs += ' data-label-%s="%s"' % (l, esc(v))
    return shown, attrs


def own(cfg, obj, field, fallback):
    """The site's own words for a field (with field_de and so on), or fallback in every language."""
    st = i18n.settings(cfg)
    def fn(l):
        if not obj: return fallback
        if l != st['default'] and obj.get(field + '_' + l): return obj[field + '_' + l]
        return obj.get(field) or fallback          # the original shows when a translation is missing
    return variants(cfg, fn)


def span(cfg, fn, cls=''):
    text, attrs = variants(cfg, fn)
    c = ' class="%s"' % cls if cls else ''
    return '<span%s%s>%s</span>' % (c, attrs, esc(text)) if (attrs or c) else esc(text)


def period_fn(story):
    """fn(lang) for the dates a story covers: "1890 to 1930", "April 1923", or None."""
    a, b = story.get('date'), story.get('to')
    if not a and not b: return None
    def text(lang, d, full):
        y, m, dd = int(d[0][:4]), int(d[0][5:7]), int(d[0][8:10])
        return i18n.date_text(lang, y, m if full else 0, dd if full else 0)
    def fn(lang):
        if a and b and a[0][:4] != b[0][:4]: return i18n.t(lang, 'stories.period', start=text(lang, a, False), end=text(lang, b, False))
        return text(lang, a or b, not b)
    return fn


def places_text(story):
    return ' · '.join(story.get('places') or [])


# ------------------------------------------------------------------ the pages
def tags_html(story, by, cfg):
    tree = (cfg['pages'].get('tree') or {}).get('file')
    items = []
    for pid in story['people']:
        name = esc(by[pid].get('displayName') or pid)
        link = '<a href="%s#/person/%s">%s</a>' % (esc(tree), esc(pid), name) if tree else '<span>%s</span>' % name
        items.append('<li>%s</li>' % link)
    label, _a = variants(cfg, lambda l: i18n.t(l, 'stories.people'))
    return '<ul class="cp-tags" aria-label="%s">%s</ul>' % (esc(label), ''.join(items)) if items else ''


def meta_html(cfg, story, cls='fs-meta'):
    bits = []
    fn = period_fn(story)
    if fn:
        iso = story['date'][2] if story.get('date') else story['to'][2]
        bits.append('<span class="fs-period"><time datetime="%s">%s</time></span>' % (esc(iso), span(cfg, fn)))
    if story.get('places'):
        bits.append('<span class="fs-place">%s</span>' % esc(places_text(story)))
    return '<p class="%s">%s</p>' % (cls, ''.join(bits)) if bits else ''


ARROW = '<svg class="fs-arrow" viewBox="0 0 20 12" width="20" height="12" aria-hidden="true" focusable="false"><path d="M1 6h17M13 1l5 5-5 5"/></svg>'


def card_html(cfg, s, level, n):
    title, t_attrs = own(cfg, s.get('titleObj'), s.get('titleField') or 'title', s['title']) if s.get('titleObj') else (s['title'], '')
    summary, s_attrs = own(cfg, s.get('summaryObj'), 'summary', s['summary']) if s.get('summaryObj') else (s.get('summary') or '', '')
    alt = s.get('coverAlt') or ''
    out = ['<li class="fs-card%s">' % ('' if s.get('cover') else ' fs-card--plain'), '<article class="fs-card-in">']
    if s.get('cover'):
        out.append('<div class="fs-card-media"><img src="%s" alt="%s" loading="%s" decoding="async"></div>' % (
            esc(s['cover']), esc(alt), 'eager' if n == 0 else 'lazy'))
    out.append('<div class="fs-card-body">')
    out.append(meta_html(cfg, s))
    out.append('<h%d class="fs-card-title"><a class="fs-card-link" href="%s"><span%s>%s</span></a></h%d>' % (level, esc(s['file']), t_attrs, esc(title), level))
    if summary: out.append('<p class="fs-card-summary"%s>%s</p>' % (s_attrs, esc(summary)))
    foot = []
    if s.get('minutes'):
        foot.append('<span class="fs-time">%s</span>' % span(cfg, lambda l: i18n.plural(l, 'stories.minutes', s['minutes'])))
    foot.append('<span class="fs-read" aria-hidden="true">%s%s</span>' % (span(cfg, lambda l: i18n.t(l, 'stories.read')), ARROW))
    out.append('<p class="fs-card-foot">%s</p>' % ''.join(foot))
    out += ['</div>', '</article>', '</li>']
    return '\n'.join(x for x in out if x)


ERA_FROM = 8          # stories before the page groups them by century, when they span more than one


def eras(stories):
    """[(century or None, stories)] for a long list that spans more than one century; None for a shorter one."""
    if len(stories) < ERA_FROM: return None
    groups, order = {}, []
    for s in stories:
        c = None if s.get('order') is not None or not s.get('date') else int(s['date'][0][:4]) // 100 * 100
        if c not in groups: groups[c] = []; order.append(c)
        groups[c].append(s)
    named = [c for c in order if c is not None]
    if len(named) < 2: return None
    return [(c, groups[c]) for c in order]


def list_html(cfg, stories, level, start=0, layout=None):
    layout = layout or ('feature' if len(stories) <= 3 else 'grid')
    out = ['<ol class="fs-list fs-list--%s" data-count="%d">' % (layout, len(stories))]
    out += [card_html(cfg, s, level, start + n) for n, s in enumerate(stories)]
    out.append('</ol>')
    return '\n'.join(out)


def index_body(stories, by, cfg):
    page = cfg['pages']['stories']
    if page.get('heading'):
        heading, h_attrs = own(cfg, page, 'heading', '')
    else:
        heading, h_attrs = variants(cfg, lambda l: i18n.t(l, 'stories.heading'))
    if page.get('lead'):
        lead, l_attrs = own(cfg, page, 'lead', '')
    else:
        lead, l_attrs = variants(cfg, lambda l: i18n.t(l, 'stories.lead'))
    out = ['<header class="fs-head">', '<h1%s>%s</h1>' % (h_attrs, esc(heading))]
    if lead: out.append('<p class="fs-lead"%s>%s</p>' % (l_attrs, esc(lead)))
    out.append('</header>')
    if not stories:
        out.append('<p class="cp-empty">%s</p>' % span(cfg, lambda l: i18n.t(l, 'stories.empty')))
        return '\n'.join(out)
    groups = eras(stories)
    if not groups:
        out.append(list_html(cfg, stories, 2))
        return '\n'.join(out)
    # many stories over more than one century: one section for each century, with the same cards
    n = 0
    for c, items in groups:
        ident = 'era-%s' % (c if c is not None else 'other')
        label = span(cfg, (lambda l, c=c: i18n.t(l, 'stories.century', y=c)) if c is not None else (lambda l: i18n.t(l, 'stories.otherEra')))
        out.append('<section class="fs-era" aria-labelledby="%s">' % ident)
        out.append('<h2 class="fs-era-title" id="%s">%s</h2>' % (ident, label))
        out.append(list_html(cfg, items, 3, n, 'grid'))        # one layout for the whole page, however few a century has
        out.append('</section>')
        n += len(items)
    return '\n'.join(out)


def story_body(story, earlier, later, by, cfg):
    index = cfg['pages']['stories']['file']
    page = cfg['pages']['stories']
    kicker, k_attrs = own(cfg, page, 'heading', '') if page.get('heading') else variants(cfg, lambda l: i18n.t(l, 'stories.heading'))
    out = ['<article class="cp-story">', '<header class="cp-head">',
           '<p class="cp-kicker"><a href="%s"%s>%s</a></p>' % (esc(index), k_attrs, esc(kicker)),
           '<h1>%s</h1>' % esc(story['title'])]
    m = meta_html(cfg, story, 'cp-meta fs-meta')
    if m: out.append(m)
    t = tags_html(story, by, cfg)
    if t: out.append(t)
    out.append('</header>')
    if story['cover']: out.append('<figure class="cp-cover"><img src="%s" alt="%s" loading="lazy"></figure>' % (esc(story['cover']), esc(story['coverAlt'])))
    out.append('<div class="cp-text">\n%s\n</div>' % markdown.render(story['body']))
    out.append('</article>')
    nav = []
    if earlier: nav.append('<a class="cp-earlier" href="%s"><small>%s</small>%s</a>' % (esc(earlier['file']), span(cfg, lambda l: i18n.t(l, 'stories.earlier')), esc(earlier['title'])))
    if later: nav.append('<a class="cp-later" href="%s"><small>%s</small>%s</a>' % (esc(later['file']), span(cfg, lambda l: i18n.t(l, 'stories.later')), esc(later['title'])))
    nav.append('<a class="cp-all" href="%s">%s</a>' % (esc(index), span(cfg, lambda l: i18n.t(l, 'stories.all'))))
    label, _a = variants(cfg, lambda l: i18n.t(l, 'stories.more'))
    out.append('<nav class="cp-more" aria-label="%s">%s</nav>' % (esc(label), ''.join(nav)))
    return '\n'.join(out)


def build(site, out, cfg, ctx, template, render_page):
    """Write stories.html and every Markdown story's page. render_page(kind, template, cfg, ctx, extra) is
    pages.render_engine_page. Returns the names of the files written."""
    stories = collect(site, cfg)
    by = people_by_id(site, cfg)
    page = cfg['pages']['stories']
    made = []

    def write(name, text):
        with open(os.path.join(out, name), 'w', encoding='utf-8') as f: f.write(text)
        made.append(name)

    write(page['file'], render_page('stories', template, cfg, ctx, {'pageBody': index_body(stories, by, cfg)}))
    for i, s in enumerate(stories):
        if s['kind'] != 'md': continue
        view = dict(cfg, pages=dict(cfg['pages'], stories=dict(page, file=s['file'], title='%s | %s' % (s['title'], (cfg.get('site') or {}).get('name') or 'Stories'),
                                                              description=s['summary'] or page.get('description') or '')))
        write(s['file'], render_page('stories', template, view, ctx,
                                     {'pageBody': story_body(s, stories[i - 1] if i else None, stories[i + 1] if i + 1 < len(stories) else None, by, cfg),
                                      '_active': s['file']}))
    return made
