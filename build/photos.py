"""The Photos page (pages.photos): every picture on the site as one wall, with a search index. Off unless turned on.

Where the pictures come from, in this order:

    the asset table    build/media.py, public(): only the people the tree shows, a living person by name only
    the site's pages   a picture shown on a published page (stories and the Discovery Timeline included) that the table
                       does not have, with the words the page gives it (alt text, caption, data-mv-item)
    the family map     a record shown with an event (places.json), when the site has a map

One tile per picture. A thumbnail, an original scan and another cut of the same file (X-crop, X-highlighted, X-full-page
beside X) are the same picture, and so are two files with the same bytes. A document of several pages (X-p1, X-p2, or the
files named in pages.photos.documents) is one tile with a page count. Files that only sit on disk are never shown.

The page is arranged by person: every person the data ties to a picture, by family name, with their pictures under their
name, so a picture of two people is under both. The pictures of nobody come last. The other arrangement, by decade, is made
in the browser from the same tiles (engine/photos.js).

Nothing is guessed: a picture is a person's when the data says so, never because a title has the same name in it, and it is
dated from its data, or from one year clearly written in its title or file name, or it is undated.

What is left out, and why, is in the report collect() returns; the build prints it. tools/make-thumbs.py uses the same
collect(), so it makes a thumbnail for exactly the pictures the page shows. See docs/photos.md. No dependencies.
"""
import fnmatch, hashlib, html, json, os, posixpath, re, struct, unicodedata
from html.parser import HTMLParser
from urllib.parse import urlsplit

import archive, i18n, media

INDEX_NAME = 'photos-index.json'
KINDS = ('photo', 'document', 'newspaper')
# a thumbnail for the grid: the shape of the picture, and not heavy
THUMB_EDGE, THUMB_HEAVY, THUMB_MAX_EDGE, SHAPE_SLACK = 480, 150 * 1024, 900, 0.04
SHOWABLE = re.compile(r'\.(jpe?g|png|gif|webp|avif|svg)$', re.I)       # what every browser draws; a TIFF or a PDF is not a tile
NOT_SHOWN = re.compile(r'(^|/)(tests?|docs?|review|reviews|check|checks|check-sheets?|contact-sheets?|screenshots?)/', re.I)
COLLECTED = 2020               # from here on a date on papers is the day they were gathered for the site, not the day they were made
YEAR = r'(1[4-9]\d\d|20[0-2]\d)'


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def options(cfg):
    page = (cfg.get('pages') or {}).get('photos') or {}
    return {'exclude': list(page.get('exclude') or []), 'documents': [d for d in page.get('documents') or [] if isinstance(d, dict)],
            'same': [[media.norm(f) for f in g] for g in page.get('same') or [] if isinstance(g, list)]}


# ------------------------------------------------------------------ the size of a picture, read from its first bytes
def image_size(path):
    """(width, height) as the picture is shown (a phone's sideways JPEG is turned), or None when it cannot be read."""
    try:
        with open(path, 'rb') as f:
            head = f.read(32)
            if head[:8] == b'\x89PNG\r\n\x1a\n': return struct.unpack('>II', head[16:24])
            if head[:6] in (b'GIF87a', b'GIF89a'): return struct.unpack('<HH', head[6:10])
            if head[:4] == b'RIFF' and head[8:12] == b'WEBP': return _webp(f, head)
            if head[:2] == b'\xff\xd8': return _jpeg(f)
            if path.lower().endswith('.svg'):
                f.seek(0)
                return _svg(f.read(4096).decode('utf-8', 'replace'))
    except (OSError, struct.error, IndexError, ValueError):
        pass
    return None


def _webp(f, head):
    f.seek(0)
    b = f.read(40)
    if b[12:16] == b'VP8X': return 1 + int.from_bytes(b[24:27], 'little'), 1 + int.from_bytes(b[27:30], 'little')
    if b[12:16] == b'VP8L':
        n = int.from_bytes(b[21:25], 'little')
        return (n & 0x3fff) + 1, ((n >> 14) & 0x3fff) + 1
    if b[12:16] == b'VP8 ':
        w, h = struct.unpack('<HH', b[26:30])
        return w & 0x3fff, h & 0x3fff
    return None


def _jpeg(f):
    f.seek(2)
    turned = False
    while True:
        b = f.read(1)
        while b and b != b'\xff': b = f.read(1)
        while b == b'\xff': b = f.read(1)
        if not b: return None
        m = b[0]
        if m == 1 or 0xd0 <= m <= 0xd9: continue
        size = struct.unpack('>H', f.read(2))[0]
        if 0xc0 <= m <= 0xcf and m not in (0xc4, 0xc8, 0xcc):
            _, h, w = struct.unpack('>BHH', f.read(5))
            return (h, w) if turned else (w, h)
        data = f.read(size - 2)
        if m == 0xe1 and data[:6] == b'Exif\x00\x00': turned = _exif_turned(data[6:])


def _exif_turned(t):
    try:
        e = '<' if t[:2] == b'II' else '>'
        at = struct.unpack(e + 'I', t[4:8])[0]
        for i in range(struct.unpack(e + 'H', t[at:at + 2])[0]):
            tag, _, _, v = struct.unpack(e + 'HHIH', t[at + 2 + i * 12:at + 12 + i * 12])
            if tag == 0x0112: return v in (5, 6, 7, 8)
    except struct.error:
        pass
    return False


def _svg(text):
    m = re.search(r'<svg\b[^>]*>', text, re.S | re.I)
    if not m: return None
    tag = m.group(0)
    box = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', tag, re.I)
    if box: return round(float(box.group(1))) or 1, round(float(box.group(2))) or 1
    w, h = re.search(r'\swidth\s*=\s*["\']([\d.]+)', tag), re.search(r'\sheight\s*=\s*["\']([\d.]+)', tag)
    return (round(float(w.group(1))) or 1, round(float(h.group(1))) or 1) if w and h else None


# ------------------------------------------------------------------ the pictures on a page
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
UNSEEN = {'template', 'noscript', 'script', 'style', 'svg', 'nav'}


class Node:
    __slots__ = ('tag', 'attrs', 'parent', 'kids')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids = tag, attrs, parent, []

    def up(self):
        n = self
        while n is not None:
            yield n
            n = n.parent

    def walk(self):
        yield self
        for k in self.kids:
            if isinstance(k, Node): yield from k.walk()

    def text(self):
        return ''.join((k.text() if k.tag not in ('br', 'p', 'div', 'li') else ' ' + k.text() + ' ') if isinstance(k, Node) else k for k in self.kids)


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node('', {}, None)

    def handle_starttag(self, tag, attrs):
        n = Node(tag, {k: v if v is not None else '' for k, v in attrs}, self.at)
        self.at.kids.append(n)
        if tag not in VOID: self.at = n

    def handle_startendtag(self, tag, attrs):
        self.at.kids.append(Node(tag, {k: v if v is not None else '' for k, v in attrs}, self.at))

    def handle_endtag(self, tag):
        for n in self.at.up():
            if n.tag == tag:
                self.at = n.parent
                return

    def handle_data(self, data):
        self.at.kids.append(data)


SIMPLE = re.compile(r'^([a-z0-9]*)((?:[.#][\w-]+)*)((?:\[[^\]]+\])*)$', re.I)


def _matches(node, selector):
    """The few forms media-selectors.json uses: tag, .class, #id and [attribute="value"], joined, with nothing between them."""
    m = SIMPLE.match(selector)
    if not m or not node.tag: return False
    if m.group(1) and m.group(1).lower() != node.tag: return False
    classes = (node.attrs.get('class') or '').split()
    for part in re.findall(r'[.#][\w-]+', m.group(2)):
        if part[0] == '.' and part[1:] not in classes: return False
        if part[0] == '#' and node.attrs.get('id') != part[1:]: return False
    for name, val in re.findall(r'\[([\w-]+)(?:="([^"]*)")?\]', m.group(3)):
        if name not in node.attrs or (val and node.attrs[name] != val): return False
    return True


def _nearest(node, selectors):
    return next((n for n in node.up() if any(_matches(n, s) for s in selectors)), None)


def _path(url, page):
    """A picture's path from the top of the site, or None for one that is not a file of the site."""
    url = (url or '').strip()
    if not url or re.match(r'^(?:[a-z][a-z0-9+.-]*:|//)', url, re.I): return None
    p = media.norm(url)
    p = p[1:] if p.startswith('/') else posixpath.join(posixpath.dirname(page), p)
    p = posixpath.normpath(p)
    return None if p.startswith('..') or p == '.' else p


def _clean(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def page_pictures(src, page, sel):
    """The pictures a page shows, as the archival viewer reads it: [{file, thumb, alt, caption, said}], in page order.
    Left out: the bar, buttons, anything opted out, icons, and a picture that is a link to another page of the site."""
    t = _Tree()
    t.feed(src)
    out = []
    for n in t.root.walk():
        if n.tag != 'img' or any(a.tag in UNSEEN for a in n.up()) or _nearest(n, sel['never']): continue
        src_path = _path(n.attrs.get('src'), page)
        if not src_path: continue
        box = _nearest(n, sel['containers'])
        small = [n.attrs.get(k) for k in ('width', 'height')]
        if any(v and v.isdigit() and int(v) < sel['minSize'] for v in small): continue
        if re.search(r'\.(svg|ico)$', src_path, re.I) and not box: continue
        link = next((a for a in n.up() if a.tag == 'a' and 'href' in a.attrs), None)
        full = None
        if link is not None:
            href = link.attrs['href'].strip()
            full = _path(href, page)
            if full and not re.search(r'\.(jpe?g|png|gif|webp|avif|svg|tiff?|pdf)$', full, re.I):
                if 'data-archival' not in n.attrs: continue             # a link to a page, or to a part of this one
                full = None
        pdf = full if full and full.lower().endswith('.pdf') else None
        if pdf or (full and not SHOWABLE.search(full)): full = None
        full = full or _path(n.attrs.get('data-full'), page)
        fig = next((a for a in n.up() if a.tag == 'figure'), None)
        cap = next((k for k in fig.walk() if k.tag == 'figcaption'), None) if fig is not None else None
        if cap is None and box is not None and _matches(box, '.document-image'):
            cap = next((k for k in box.walk() if _matches(k, '.image-caption') or _matches(k, '.caption')), None) or next((k for k in box.walk() if k.tag == 'p'), None)
        parts = cap is not None and any(k.tag in ('br', 'p') for k in cap.walk() if k is not cap)     # more than a line: it explains, it is not a title
        item = {'long': parts, 'file': full or src_path, 'thumb': src_path, 'alt': _clean(n.attrs.get('alt')), 'caption': _clean(cap.text()) if cap is not None else '', 'page': page}
        if pdf: item['pdf'] = pdf
        try: said = json.loads(n.attrs.get('data-mv-item') or '{}')
        except ValueError: said = {}
        item['said'] = {k: v for k, v in said.items() if isinstance(v, str) and v.strip()} if isinstance(said, dict) else {}
        out.append(item)
    return out


# ------------------------------------------------------------------ the year of a picture: from the data, or clearly written; never a guess
LIFE = re.compile(r'(?:\bborn|\bdied|\bbirth of|\bdeath of|\bb\.|\bd\.|\bn[eé]e|\*|†|\bgeb\.|\bgest\.|\baged?)\s*(?:in\s+|about\s+|c\.?\s*|um\s+)?$', re.I)
STREET = re.compile(r'^\s+(?:[A-Z][\w\'.-]*\s+){1,3}(?:street|st|road|rd|avenue|ave|lane|drive|place|court|boulevard|blvd|way|terrace)\b', re.I)
COUNTED = {'no', 'nr', 'num', 'number', 'act', 'atto', 'entry', 'folio', 'p', 'pg', 'page', 'sheet', 'line', 'box', 'roll', 'item', 'record', 'id', 'ref', 'piece',
           'image', 'img', 'house', 'plot', 'grave', 'lot', 'born', 'died', 'b', 'd', 'birthday', 'geb', 'gest', 'reel', 'film', 'vol', 'volume'}
CAMERA = re.compile(r'screenshot|screen-shot|whatsapp|(?:^|[-_ ])(?:img|dsc|pxl|scan|signal)(?:[-_ ]|\d)', re.I)


def _one(years):
    years = set(years)
    return int(years.pop()) if len(years) == 1 else None


# a number after one of these is not a year (image 696 of 1607, collection 1904), or is the year somebody passed the picture on
NUMBERED = re.compile(r'(?:\d\s+of|\b(?:no|nr|number|act|entry|image|page|p|pp|folio|sheet|film|collection|database|item|record|plot|box|roll|ancestry|familysearch|find a grave|memorial|house)[.:]?)\s*$', re.I)
PASSED_ON = re.compile(r'\b(?:shared|provided|sent|given|received|read|accessed|retrieved|downloaded|uploaded|scanned|photographed|added|seen)\b[^.;:()]*$', re.I)


def year_in_text(s):
    """The one year a short text clearly gives, or None: no year, more than one, or a year that is somebody's birth or death."""
    s = str(s or '')
    found = []
    for m in re.finditer(r'(?<![\d/.,-])' + YEAR + r'(?![\d/]|[-,.]\d)(s?)', s):
        before = s[:m.start()]
        if NUMBERED.search(before) or PASSED_ON.search(before): continue
        if m.group(2) or LIFE.search(before) or STREET.match(s[m.end():]): return None
        found.append(m.group(1))
    return _one(found)


def year_in_name(path):
    stem = os.path.splitext(posixpath.basename(path))[0]
    if CAMERA.search(stem): return None              # the day a phone or a scanner made the file is not the year of the picture
    words = [w for w in re.split(r'[^A-Za-z0-9]+', stem) if w]
    found = [(i, w) for i, w in enumerate(words) if re.fullmatch(YEAR, w) and int(w) < COLLECTED]
    if found and found[0][0] == 0: return int(found[0][1])          # 1911-census-...: the file is named by its year
    if any(words[i - 1].lower() in COUNTED for i, _ in found): return None
    return _one(w for _, w in found)


def _data_year(v):
    return _one(re.findall(r'(?<!\d)' + YEAR + r'(?!\d)', str(v or '')))


def year_of(t):
    """The year of a picture, or None. From its own date; else a file name that begins with a year, one clear year in the title or
    the file name; else the date of its source, unless that is only when the source was collected."""
    src = t.get('source') or {}
    date = t.get('date')
    # the table takes a source's date for the picture's own. For family papers or a web page that is the day somebody shared or read it
    if date and not t.get('ownDate') and date == src.get('date') and (_data_year(date) or 0) >= COLLECTED and 'photo' not in str(src.get('type') or '').lower(): date = None
    for v in (date, t.get('dateDisplay')):
        y = _data_year(v)
        if y: return y
    if date or t.get('dateDisplay'): return None      # the data has a date and it is not one year
    title = t.get('title') or ''
    named, said = year_in_name(t['file']), year_in_text(title) if len(title) <= 220 else None
    if named and posixpath.basename(t['file']).startswith(str(named)): return named
    if said or named: return said or named
    y = _data_year(t.get('eventDate'))                # the event the map shows the record with
    if y: return y
    y = _data_year(src.get('date'))
    return y if y and y < COLLECTED and (not src.get('file') or media.norm(src['file']) == t['file']) else None


# ------------------------------------------------------------------ one picture, one tile
CUT = r'(?:full-?page|full|crop(?:ped)?-?\d*|zoom(?:ed)?-?\d*|highlight(?:s|ed)?|boxed|large|small|thumb(?:nail)?|original|detail-?\d*|line|page|clean|web)'
CUTS = re.compile(r'(?:[-_ ]+' + CUT + r')+$', re.I)
PART = re.compile(r'[-_ ]+(?:crop(?:ped)?-?\d*|zoom(?:ed)?-?\d*|highlight(?:s|ed)?|boxed|detail-?\d*)$', re.I)
PAGE_NO = re.compile(r'[-_ ]+(?:p|pg|page|seite)[-_ ]?(\d{1,3})([a-d])?$', re.I)


def _stem(path):
    return os.path.splitext(path)[0].lower()


def _base(path):
    s = _stem(path)
    return CUTS.sub('', s) or s


def _full_of(f, out):
    """The picture a file in a thumbs folder is the small copy of: the same name in the folder above. None when there is none."""
    d, name = posixpath.split(f)
    up, folder = posixpath.split(d)
    if folder.lower() not in ('thumb', 'thumbs', 'thumbnails'): return None
    stem = os.path.splitext(name)[0]
    for ext in ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.avif'):
        full = posixpath.join(up, stem + ext)
        if os.path.isfile(os.path.join(out, full)): return full
    return None


def _natural(s):
    return [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', str(s).lower())]


def _rank(t):
    """Which file of a group stands for the picture: one the data ties to a person or a source, then the plain file, then the whole page."""
    s = _stem(t['file'])
    m = CUTS.search(s)
    cut = m.group(0) if m else ''
    return (0 if not cut else 1 if 'full' in cut or 'clean' in cut or 'page' in cut else 2 if 'original' in cut or 'large' in cut else 3 if 'highlight' in cut or 'boxed' in cut else 4,
            0 if t['tied'] else 1, t['n'])


def _absorb(keep, other):
    """Another file of the same picture: its people and its words count, its file does not get a tile."""
    keep['also'] += [other['id']] + other['also']
    keep['copies'] += [other['file']] + other['copies']
    keep['words'] += [other.get(f) for f in WORDS if other.get(f)] + other['words']
    have = {p['id'] for p in keep['people']}
    keep['people'] += [p for p in other['people'] if p['id'] not in have]
    keep['tied'] = keep['tied'] or other['tied']
    for f in FILL:
        if not keep.get(f) and other.get(f): keep[f] = other[f]
    if not keep.get('original') and re.search(r'[-_ ](?:full|page|original|large)', _stem(other['file'])[len(_base(other['file'])):]): keep['original'] = other['file']


WORDS = ('title', 'alt', 'caption', 'description', 'transcription', 'translation', 'establishes', 'significance', 'summary', 'place', 'dateDisplay')
FILL = ('title', 'alt', 'caption', 'date', 'dateDisplay', 'place', 'source', 'type')


def _digest(path, seen={}):
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in seen:
        with open(path, 'rb') as f: seen[key] = hashlib.sha1(f.read()).hexdigest()
    return seen[key]


def _slug(path):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', os.path.splitext(path)[0].lower())).strip('-')[:80].strip('-') or 'picture'


def _map_records(site, cfg, people):
    """(file, event, held) for each record the family map shows with an event. held: the event is about someone living or not shown."""
    if not (cfg.get('pages') or {}).get('map'): return
    for pl in (media._load(site, cfg, 'places.json') or {}).get('places') or []:
        for e in (pl or {}).get('events') or []:
            who = [people.get(i) for i in e.get('personIds') or []]
            held = any(p is None or p.get('isLiving') or not media._shown(p, cfg) for p in who)
            for c in e.get('recordCrops') or []:
                name = c if isinstance(c, str) else (c or {}).get('file')
                f = _path(name if name and '/' in name and not name.startswith('.') else 'images/records/%s' % name, 'index.html') if name else None
                if f: yield f, dict(e, _place=pl.get('name') or ''), held


def published_pages(out, cfg, made):
    """The pages whose pictures count: the site's own pages and the engine's pages with pictures. A page that is switched off is not one of them."""
    skip = {cfg['_pages'].get(k) for k in ('tree', 'map', 'ask', 'settings', 'photos')} | set(cfg.get('_off_files') or {})
    own = [n for n in sorted(os.listdir(out)) if n.endswith('.html')]
    # the site's own pages first: their words about a picture are fuller than a list's
    return [p for p in [n for n in own if n not in made] + list(made) if p not in skip and os.path.isfile(os.path.join(out, p))]


def collect(site, out, cfg, made=()):
    """(tiles, report). A tile is one picture or one document. The files are looked for in out, the built site."""
    opts, sel = options(cfg), media.selectors()
    people = {p['id']: p for p in (media._load(site, cfg, 'people.json') or {}).get('people') or [] if isinstance(p, dict) and p.get('id')}
    places = {p.get('id'): p.get('name') for p in (media._load(site, cfg, 'places.json') or {}).get('places') or [] if isinstance(p, dict)}
    table = media.derive(site, cfg)
    assets, _ = media.public(site, cfg, table)
    report = {'table': 0, 'pages': 0, 'left': {}, 'folded': [], 'documents': [], 'noThumb': [], 'unknown': []}
    adoc = media._load(site, cfg, 'assets.json') or {}
    thumbs = {media.norm(k): media.norm(v) for k, v in (adoc.get('thumbs') or {}).items()}        # made by tools/make-thumbs.py, for this page only
    own_dates = {}
    for e in adoc.get('assets') or []:
        if isinstance(e, dict) and e.get('file'): own_dates[media.norm(e['file'])] = (e.get('date'),)
    held = {}                       # pictures only of people the site does not show: back in only when a page shows them
    items, owner, taken = {}, {}, set()

    def leave(why, f):
        report['left'].setdefault(why, [])
        if f not in report['left'][why]: report['left'][why].append(f)

    def wrong(f):
        if not SHOWABLE.search(f): return 'not a picture a browser can show'
        if NOT_SHOWN.search(f): return 'in a review, test or notes folder'
        if any(fnmatch.fnmatch(f, g) for g in opts['exclude']): return 'named in pages.photos.exclude'
        if not os.path.isfile(os.path.join(out, f)): return 'the file is not in the built site'
        return None

    def new(f, **kw):
        ident = base = kw.pop('id', None) or _slug(f)
        n = 2
        while ident in taken:
            ident = '%s-%d' % (base, n); n += 1
        taken.add(ident)
        t = dict({'id': ident, 'file': f, 'people': [], 'also': [], 'copies': [], 'words': [], 'pages': [], 'tied': False, 'n': len(items)}, **kw)
        items[f] = t
        return t

    # 1. the asset table
    second = {media.norm(a.get(k)) for f, a in assets.items() for k in ('thumb', 'original') if a.get(k) and media.norm(a[k]) != f}
    for f, a in assets.items():
        if SHOWABLE.search(f): report['table'] += 1
        why = wrong(f)
        if why: leave(why, f); continue
        if f in second: continue                    # another asset says this is its thumbnail or its original
        t = {k: v for k, v in a.items() if k not in ('people', 'file')}
        t['people'] = [dict(p) for p in a.get('people') or []]
        t['tied'] = bool(table[f].get('personIds') or table[f].get('sourceIds'))
        t['asset'] = True
        t['ownDate'] = a.get('date') in own_dates.get(f, ())
        if t.get('placeId') and not t.get('place'): t['place'] = places.get(t['placeId']) or ''
        t['words'] = [s for h in a.get('highlights') or [] for k, s in h.items() if isinstance(s, str) and k.split('_')[0] in ('label', 'transcription', 'translation')]
        if table[f].get('personIds') and not t['people']: held[f] = t; continue
        new(f, **t)
    for f, a in assets.items():
        for k in ('thumb', 'original'):
            p = media.norm(a.get(k))
            if p and p not in assets: owner.setdefault(p, f)

    # 2. the pages, and 3. the map
    def shown(f, thumb, words, order):
        if f not in items and f not in owner:           # a page (the Discovery Timeline, say) that shows the small copy and nothing else
            full = _full_of(f, out)
            if full: f, thumb = full, f
        key = next((k for k in (f, thumb) if k in items or k in held), None) or next((owner[k] for k in (f, thumb) if k in owner), None)
        if key in held: new(key, **held.pop(key))
        if key is None or key not in items:
            if key: return                                          # an asset already left out, with its reason
            why = wrong(f)
            if why == 'the file is not in the built site' and thumb != f and not wrong(thumb): f, why = thumb, None
            if why: leave(why, f); return
            t = new(f)
            report['pages'] += 1
            if thumb and thumb != f:
                t['thumb'] = thumb
                owner.setdefault(thumb, f)
            key = f
        t = items[key]
        t.setdefault('order', order)
        for k, v in words.items():
            if not v: continue
            if not t.get(k): t[k] = v
            elif k in WORDS and t[k] != v: t['words'].append(v)
    order = 0
    for page in published_pages(out, cfg, made):
        with open(os.path.join(out, page), encoding='utf-8', errors='replace') as fh: src = fh.read()
        for p in page_pictures(src, page, sel):
            order += 1
            said = p['said']
            cap = p['caption']
            words = {'title': said.get('title') or (cap if cap and len(cap) <= 140 and not p['long'] else '') or p['alt'] or cap, 'alt': p['alt'], 'caption': cap or said.get('caption'), 'pdf': p.get('pdf')}
            words.update({k: v for k, v in said.items() if k not in ('title', 'caption', 'file', 'thumb') and k.split('_')[0] in WORDS + ('date',)})
            shown(p['file'], p['thumb'], words, order)
    for f, e, hold in _map_records(site, cfg, people):
        order += 1
        key = f if f in items else owner.get(f)
        if key in items or f in held: continue
        if hold: leave('on the map only with a living person or someone the site does not show', f); continue
        summary = _clean(e.get('summary'))
        shown(f, f, {'title': summary, 'title_de': _clean(e.get('summary_de')), 'eventDate': e.get('date') if media.DATE.match(str(e.get('date') or '')) else '', 'place': e['_place']}, order)
        if f in items and not items[f]['people']:
            items[f]['people'] = [_person(people[i], cfg) for i in e.get('personIds') or [] if i in people]
    for f in held: leave('only of people the site does not show', f)

    # 4. other cuts of the same picture, and the same bytes twice
    tiles = list(items.values())
    groups = {}
    for t in tiles: groups.setdefault(_base(t['file']), []).append(t)
    whole = [b for b in groups if b.count('-') + b.count('_') + b.count(' ') >= 2]
    for b in list(groups):              # X-occupations-zoom beside X: a cut that says so belongs to the longest name it continues
        if not all(PART.search(_stem(t['file'])) for t in groups[b]): continue
        up = [w for w in whole if w != b and b.startswith(w) and b[len(w)] in '-_ ' and w in groups]
        if up: groups[max(up, key=len)] += groups.pop(b)
    tiles = [_fold(g, report) for g in groups.values()]
    # the same picture under names nothing connects: the site says so (pages.photos.same), and the first one named keeps the tile
    home = {f: t for t in tiles for f in [t['file']] + t['copies']}
    for names in opts['same']:
        report['unknown'] += [f for f in names if f not in home and f not in {x for v in report['left'].values() for x in v}]
        first, *rest = list({id(home[f]): home[f] for f in names if f in home}.values()) or [None]
        for o in rest:
            _absorb(first, o)
            report['folded'].append((o['file'], first['file']))
            tiles = [t for t in tiles if t is not o]
            for f in [o['file']] + o['copies']: home[f] = first
    same = {}
    for t in tiles: same.setdefault(_digest(os.path.join(out, t['file'])), []).append(t)
    tiles = [_fold(g, report, True) for g in same.values()]

    # 5. documents of several pages
    tiles = _documents(tiles, opts, report)

    # 6. what the grid needs
    for t in tiles:
        for x in [t] + t['pages']: _picture(x, out, report, thumbs)
        t['year'] = year_of(t)
        t['kind'] = kind_of(t)
        if not t.get('title'): t['title'] = _clean(t.get('caption') or t.get('alt')) or _name(t['file'])
        for k in [k for k in t if k.split('_')[0] == 'title' and isinstance(t[k], str)]: t[k] = WHOLE.sub('', t[k])
        t['alt'] = t.get('alt') or t['title']
    tiles.sort(key=lambda t: t['n'])
    return tiles, report


# "Full page, with the entry marked: the marriage of ...": the wall shows every picture whole, so the title starts with what it is
WHOLE = re.compile(r'^(?:(?:the )?(?:full|whole)|ganze[rs]?|vollst\u00e4ndige[rs]?) [^:.]{3,45}:\s+(?=.{12})', re.I)


def _person(p, cfg):
    e = {'id': p['id'], 'name': p.get('displayName') or p['id']}
    if p.get('isLiving'): e['living'] = True
    else: e.update(media._years(p))
    if (cfg.get('pages') or {}).get('tree'): e['tree'] = True
    return e


def _name(path):
    """Words from a file name, for a picture nothing says anything about."""
    s = re.sub(r'[-_ ]+', ' ', _base(posixpath.basename(path))).strip()
    return s[:1].upper() + s[1:]


def _fold(group, report, same=False):
    if len(group) == 1: return group[0]
    group = sorted(group, key=_rank)
    keep = group[0]
    titles = {t.get('title') for t in group}
    source = {(t.get('source') or {}).get('title') for t in group}
    for o in group[1:]:
        _absorb(keep, o)
        report['folded'].append((o['file'], keep['file']))
    # one file under several names, each title about one part of it: the source names the whole
    if same and len(titles) > 1 and len(source) == 1 and None not in source:
        keep['words'] += [keep[k] for k in list(keep) if k.split('_')[0] == 'title']
        for k in [k for k in keep if k.split('_')[0] == 'title']: keep.pop(k)
        keep['title'] = source.pop()
        keep['whole'] = True
    return keep


def _documents(tiles, opts, report):
    out, docs = [], {}
    for t in tiles:
        key = None
        for i, d in enumerate(opts['documents']):
            if any(fnmatch.fnmatch(t['file'], g) for g in d.get('match') or []):
                key = ('named', i)
                break
        # a picture the data ties to a person or a source keeps its own tile: that is how its person finds it
        if key and t['tied']: key = None
        elif not key and PAGE_NO.search(_stem(t['file'])):
            key = ('pages', PAGE_NO.sub('', _stem(t['file'])))
        if key: docs.setdefault(key, []).append(t)
        else: out.append(t)
    for key, pages in docs.items():
        # pages that are about different people are different records that happen to be numbered
        if key[0] == 'pages' and (len(pages) == 1 or len({tuple(sorted(p['id'] for p in t['people'])) for t in pages if t['people']}) > 1):
            out += pages
            continue
        pages.sort(key=(lambda t: _natural(_stem(t['file']))) if key[0] == 'pages' else (lambda t: (t.get('order', 1e9), _natural(t['file']))))
        first = next((t for t in pages if t['people']), pages[0])
        first = dict(first, **{k: pages[0].get(k) for k in ('file', 'thumb', 'alt', 'original', 'pdf')})
        doc = dict(first, also=[], copies=[], words=[], pages=pages, people=[dict(p) for p in first['people']], n=min(p['n'] for p in pages))
        if key[0] == 'named':
            d = opts['documents'][key[1]]
            doc['id'] = _slug(d.get('title') or key[1])
            for k in list(doc):
                if k.split('_')[0] in WORDS or k in ('date', 'source'): doc.pop(k)
            doc.update({k: v for k, v in d.items() if k == 'title' or k.startswith('title_') or k == 'date'})
            doc['doc'] = True
        else:
            for k in [k for k in doc if k.split('_')[0] == 'title']:
                m = re.search(r'[\s,;:(]*\b(?:page|p\.|pg\.?|Seite)\s*\d+(?:\s*(?:of|von)\s*\d+)?\)?(?=\s*$|\s*[:;,.])', doc[k], re.I)
                if m and m.start() >= 8: doc[k] = doc[k][:m.start()]
        out.append(doc)
        report['documents'].append((doc['id'], len(pages)))
    ids = {t['id'] for t in out if not t.get('doc')}
    for t in out:
        while t.get('doc') and t['id'] in ids: t['id'] += '-pages'
    return out


def usable_thumb(thumb, size, full_size):
    """Why a thumbnail cannot stand for its picture in the grid, or None. size and full_size are (w, h, bytes)."""
    if not size: return 'missing'
    w, h, n = size
    if full_size and abs((w / h) / (full_size[0] / full_size[1]) - 1) > SHAPE_SLACK and abs(w - h * full_size[0] / full_size[1]) > 2: return 'another shape'
    if n > THUMB_HEAVY or (max(w, h) > THUMB_MAX_EDGE and n > THUMB_HEAVY / 2): return 'heavy'
    return None


def _measure(path):
    s = image_size(path)
    return (s[0], s[1], os.path.getsize(path)) if s and s[0] > 0 and s[1] > 0 else None


def _picture(t, out, report, thumbs):
    """The file the grid shows, and its size: a thumbnail when it is the whole picture and light, else the picture itself."""
    full = _measure(os.path.join(out, t['file']))
    why = 'missing'
    for th in (thumbs.get(t['file']), media.norm(t.get('thumb'))):
        if not th or th == t['file']: continue
        small = _measure(os.path.join(out, th)) if os.path.isfile(os.path.join(out, th)) else None
        why = usable_thumb(th, small, full)
        if not why: break
    if not why: t['grid'], size = th, small
    else:
        t['grid'], size = t['file'], full
        if full and full[2] <= THUMB_HEAVY and max(full[:2]) <= 2 * THUMB_MAX_EDGE: why = None        # small enough to be its own
        elif t['file'].lower().endswith('.svg'): why = None
    if why and (t['file'], why) not in report['noThumb']: report['noThumb'].append((t['file'], why))
    t['w'], t['h'] = (size or (4, 3))[:2]


def kind_of(t):
    if t.get('doc') or t.get('pages'): return 'document'
    rt = media.record_type(t, {(t.get('source') or {}).get('id'): t['source']} if t.get('source') else {})
    if rt == 'photo': return 'photo'
    if rt == 'newspaper': return 'newspaper'
    if t.get('type') in ('document', 'map') or t['file'].lower().endswith('.svg') or rt != 'other': return 'document'
    if re.search(r'(^|/)(photos?|portraits?)/', t['file'], re.I): return 'photo'
    if re.search(r'(^|/)(clippings?|newspapers?)/', t['file'], re.I): return 'newspaper'
    return 'document' if t.get('tied') and not t.get('people') or re.search(r'(^|/)(records?|documents?|census|certificates?)/', t['file'], re.I) else 'photo'


# ------------------------------------------------------------------ the search index
LETTERS = str.maketrans({'ß': 'ss', 'æ': 'ae', 'Æ': 'ae', 'œ': 'oe', 'Œ': 'oe', 'ø': 'o', 'Ø': 'o', 'ł': 'l', 'Ł': 'l', 'đ': 'd', 'Đ': 'd', 'þ': 'th', 'Þ': 'th', 'ı': 'i'})
UMLAUT = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'Ä': 'ae', 'Ö': 'oe', 'Ü': 'ue'})


def fold(s):
    """The words of a text as the search reads them. The same rule as words() in engine/photos.js: no case, no accents."""
    s = unicodedata.normalize('NFD', str(s or '').translate(LETTERS))
    s = re.sub('[\u0300-\u036f]', '', s).lower()
    s = re.sub("['‘’]s\\b", '', s)
    s = re.sub("['‘’]", '', s)
    return re.sub(r'[^a-z0-9]+', ' ', s).split()


def tokens(texts):
    out = {}
    for s in texts:
        if not s: continue
        for w in fold(s): out[w] = 1
        n = unicodedata.normalize('NFC', str(s))
        if re.search('[äöüÄÖÜ]', n):                       # Mueller finds Müller
            for w in fold(n.translate(UMLAUT)): out[w] = 1
    return sorted(out)


def _said(t):
    """Every text of a tile a visitor can search."""
    out = [v for k, v in t.items() if isinstance(v, str) and re.sub(r'_[a-z]{2}$', '', k) in WORDS]
    s = t.get('source') or {}
    out += [s.get('title'), s.get('repository')] + t['words']
    out += [t.get('date'), str(t['year']) if t.get('year') else '', '%d0s' % (t['year'] // 10) if t.get('year') else '']
    return out


def index_data(tiles, site, cfg):
    by = {p['id']: p for p in (media._load(site, cfg, 'people.json') or {}).get('people') or [] if isinstance(p, dict) and p.get('id')}
    order, people, items = {}, [], []
    for t in tiles:
        who = []
        for p in people_of(t):
            if p['id'] not in order:
                order[p['id']] = len(people)
                row = {'i': p['id'], 'n': p['name']}
                if p.get('living'): names = [p['name']]          # a name and nothing else
                else:
                    names = [a['text'] for a in archive.aliases_for(by.get(p['id']) or {'displayName': p['name']})]
                    life = [p.get('born') or '', p.get('died') or '']
                    if any(life): row['l'] = life
                row['w'] = ' '.join(tokens(names))
                people.append(row)
            if order[p['id']] not in who: who.append(order[p['id']])
        e = {'i': t['id'], 'f': t['file'], 'k': KINDS.index(t['kind']), 'w': ' '.join(tokens(_said(t)))}
        if t['grid'] != t['file']: e['g'] = t['grid']
        for k, v in t.items():
            if re.fullmatch(r'title(_[a-z]{2})?', k) and v: e['t' + k[5:]] = v
        if t['alt'] != t['title']: e['a'] = t['alt']
        if not t.get('asset') and t.get('caption') and t['caption'] != t['title']: e['c'] = t['caption']
        if t['people'] and (t['also'] or not t.get('asset')): e['pp'] = 1
        if t.get('original') and t['original'] in t['copies']: e['r'] = t['original']
        if t.get('pdf') and not t.get('asset'): e['d'] = t['pdf']
        if t.get('date') and not t.get('asset'): e['y'] = t['date']
        if who: e['p'] = who
        if t['also']: e['o'] = t['also']
        if t['pages']:
            e['s'] = []
            for x in t['pages']:
                q = {'i': x['id'], 'f': x['file'], 'w': ' '.join(tokens(_said(dict(x, year=None))))}
                if x['grid'] != x['file']: q['g'] = x['grid']
                q['t'] = x.get('title') or _clean(x.get('caption') or x.get('alt'))
                if x.get('alt') and x['alt'] != q['t']: q['a'] = x['alt']
                if not x.get('asset') and x.get('caption') and x['caption'] != q['t']: q['c'] = x['caption']
                e['s'].append(q)
        items.append(e)
    return {'version': 1, 'people': people, 'items': items}


# ------------------------------------------------------------------ the page
def people_of(t):
    """The people of a tile, those on the pages of a document too, each once."""
    out = {}
    for x in [t] + t['pages']:
        for p in x['people']: out.setdefault(p['id'], p)
    return list(out.values())


def by_person(tiles, site, cfg):
    """[(person id, name, years, jump, tiles)]: everyone who is on a picture, by family name and then by age, and last the pictures
    of nobody. jump is (key, words) of the family name they are found under. Empty when no picture has a person."""
    rows = {p['id']: p for p in (media._load(site, cfg, 'people.json') or {}).get('people') or [] if isinstance(p, dict) and p.get('id')}
    seen, mine = {}, {}
    for t in tiles:
        for p in people_of(t):
            seen.setdefault(p['id'], p)
            mine.setdefault(p['id'], []).append(t)
    if not seen: return []

    def family(p):
        s = _clean((rows.get(p['id']) or {}).get('surname'))
        return s if s and (not p.get('living') or s.lower() in p['name'].lower()) else ''          # a living person is only the name shown
    old = lambda p: (re.search(r'\d{4}', str(p.get('born') or p.get('died') or '')) or [str(9999)])[0]
    out = []
    for p in sorted(seen.values(), key=lambda p: (not family(p), ' '.join(fold(family(p))), old(p), ' '.join(fold(p['name'])))):
        life = '' if p.get('living') else '-'.join([str(p.get('born') or ''), str(p.get('died') or '')]).strip('-')
        word = family(p) or p['name']
        out.append((p['id'], p['name'], life, ('f-' + _slug(word), word), sorted(mine[p['id']], key=_in_time)))
    rest = [t for t in tiles if not people_of(t)]
    if rest: out.append((None, None, '', ('other', None), sorted(rest, key=_in_time)))
    return out


def _in_time(t):
    return (t['year'] or 9999, str(t.get('date') or t['year'] or ''), _natural(t['title']))


def by_decade(tiles):
    """[(key, the decade or None, tiles)], oldest first, and last the pictures with no year."""
    dec = {}
    for t in tiles: dec.setdefault(t['year'] // 10 * 10 if t['year'] else 9999, []).append(t)
    return [('undated' if d == 9999 else str(d), None if d == 9999 else d, sorted(dec[d], key=_in_time)) for d in sorted(dec)]


def ordered(tiles):
    """The order of the index: oldest first. A tile carries its number in it (data-n)."""
    return [t for _, _, ts in by_decade(tiles) for t in ts]


def _word(cfg, key, **vars):
    """(text in the site's language, attributes that give the other languages): words with a number in them, which the page's own markers cannot fill."""
    st = i18n.settings(cfg)
    attrs = ''
    if st['switcher']:
        for l in st['available']:
            if l != st['default']: attrs += ' data-label-%s="%s"' % (l, esc(i18n.t(l, key, **vars)))
    return esc(i18n.t(st['default'], key, **vars)), attrs


def tile_html(t, cfg, n, first=True):
    st = i18n.settings(cfg)
    own = lambda o, f, l: (o.get(f + '_' + l) or o.get(f)) if l != 'en' else o.get(f)
    title = own(t, 'title', st['default'])
    attrs = ''
    if st['switcher']:
        for l in st['available']:
            v = own(t, 'title', l)
            if l != st['default'] and v != title: attrs += ' data-label-%s="%s"' % (l, esc(v))
    names = [p['name'] for p in t['people']]
    # the names give way to the year when the tile is narrow
    meta = '<span class="ph-who">%s</span>' % (esc(', '.join(names[:3])) + (' +%d' % (len(names) - 3) if len(names) > 3 else '')) if names else ''
    if t['year']: meta += '<span class="ph-year">%s%d</span>' % ('&nbsp;· ' if names else '', t['year'])
    w, h = t['w'], t['h']
    pages = ''
    if t['pages']:
        text, more = _word(cfg, 'photos.pages', n=len(t['pages']))
        pages = '<span class="ph-pages"%s>%s</span>' % (more, text)
    return ('<li class="ph-tile"%s data-n="%d" style="--r:%.3f"><a href="#photo=%s"><span class="ph-pic"><img data-src="%s" alt="%s" width="%d" height="%d" decoding="async">'
            '<noscript><img src="%s" alt="%s" loading="lazy"></noscript>%s</span>'
            '<span class="ph-title"%s>%s</span><span class="ph-meta">%s</span></a></li>') % (
        ' id="photo=%s"' % esc(t['id']) if first else '', n, w / h, esc(t['id']), esc(_url(t['grid'])), esc(t['alt']), w, h, esc(_url(t['grid'])), esc(t['alt']), pages, attrs, esc(title), meta)


def _url(path):
    from urllib.parse import quote
    return quote(path, safe="/!$&'()*+,;=:@~")


def body(tiles, site, cfg, index_url):
    """The page's body. tiles are in the order of the index."""
    page = cfg['pages']['photos']
    st = i18n.settings(cfg)
    import pages
    number = {id(t): n for n, t in enumerate(tiles)}
    people, decades = by_person(tiles, site, cfg), by_decade(tiles)
    head = 'heading' if page.get('heading') else 'title'
    htext, hattrs = pages.words(cfg, page, head)
    out = ['<header class="cp-head ph-head"><h1%s>%s</h1></header>' % (hattrs, esc(htext))]
    if not tiles:
        return out[0] + '\n<p class="cp-empty">%s</p>' % i18n.span(cfg, 'photos.nothing')
    S = lambda key: i18n.span(cfg, key)

    def attr(name, key):
        v = '%s="%s"' % (name, esc(i18n.t(st['default'], key)))
        return v + (' data-i18n-%s="%s"' % (name, key) if st['switcher'] else '')
    counts = {k: sum(1 for t in tiles if t['kind'] == k) for k in KINDS}
    chips = ['<button type="button" class="ph-chip" data-kind="" aria-pressed="true">%s <span class="ph-n">%d</span></button>' % (S('photos.all'), len(tiles))]
    chips += ['<button type="button" class="ph-chip" data-kind="%s" aria-pressed="false"%s>%s <span class="ph-n">%d</span></button>' % (k, '' if counts[k] else ' hidden', S('photos.kind.' + k), counts[k]) for k in KINDS]
    done = set()

    def tile(t):
        first = t['id'] not in done
        done.add(t['id'])
        return tile_html(t, cfg, number[id(t)], first)          # one id for each picture, on the first of its tiles

    def section(key, jump, text, more, extra, ts, full, who=None):
        wide = sum(max(.45, min(3.2, t['w'] / t['h'])) for t in ts)
        at = ' data-person="%s"' % esc(who) if who else '' if full else ' data-from="%d"' % number[id(ts[0])]
        return ('<section class="ph-group%s" id="ph-%s" data-group="%s"%s aria-labelledby="ph-h-%s" style="--sum:%.2f;--n:%d">\n'
                '<h2 class="ph-h" id="ph-h-%s" tabindex="-1"><span%s>%s</span>%s <span class="ph-n">%d</span></h2>\n<ul class="ph-grid">%s</ul>\n</section>' % (
                    ' is-one' if len(ts) == 1 else '', esc(key), esc(jump), at, esc(key), wide, len(ts), esc(key), more, text, extra, len(ts),
                    '\n%s\n' % '\n'.join(tile(t) for t in ts) if full else ''))

    def strip(view, key, jumps, hidden=''):
        out, had = [], set()
        for k, text, more in jumps:
            if k in had: continue
            had.add(k)
            out.append('<button type="button" class="ph-jump" data-group="%s"%s>%s</button>' % (esc(k), more, text))
        return '<div class="ph-strip" data-view="%s" role="group" %s%s>%s</div>' % (view, attr('aria-label', key), hidden, ''.join(out))
    views, strips = [], []
    if people:
        html_, jumps = [], []
        for who, name, life, (jump, word), ts in people:
            text, more = (esc(name), '') if name else _word(cfg, 'photos.other')
            html_.append(section('p-' + _slug(who) if who else 'other', jump, text, more, ' <span class="ph-life">%s</span>' % esc(life) if life else '', ts, True, who))
            jumps.append((jump, esc(word), '') if word else (jump, text, more))
        views.append('<div class="ph-view" data-view="people">\n%s\n</div>' % '\n'.join(html_))
        strips.append('<div class="ph-go">%s\n<button type="button" class="ph-all" aria-expanded="false" aria-controls="ph-people">%s</button></div>\n<div class="ph-people" id="ph-people" role="group" %s hidden></div>' % (
            strip('people', 'photos.jumpFamily', jumps), S('photos.allPeople'), attr('aria-label', 'photos.allPeople')))
    html_, jumps = [], []
    for key, year, ts in decades:           # filled in the browser when there is a view by person
        text, more = _word(cfg, 'photos.decade', year=year) if year else _word(cfg, 'photos.undated')
        html_.append(section(key, key, text, more, '', ts, not people))
        jumps.append((key, text, more))
    off = ' hidden' if people else ''
    views.append('<div class="ph-view" data-view="time"%s>\n%s\n</div>' % (off, '\n'.join(html_)))
    strips.append(strip('time', 'photos.jumpDecade', jumps, off))
    turn = '' if not people else '<div class="ph-by" role="group" %s><button type="button" data-view="people" aria-pressed="true">%s</button><button type="button" data-view="time" aria-pressed="false">%s</button></div>' % (
        attr('aria-label', 'photos.arrange'), S('photos.byPeople'), S('photos.byTime'))
    # "188 people · 280 pictures", in each language
    plural = lambda key, n: 'photos.%s_%s' % (key, 'one' if n == 1 else 'other')
    said, everyone = [('count', len(tiles))], {p['id'] for t in tiles for p in people_of(t)}
    if everyone: said.insert(0, ('people', len(everyone)))
    line = lambda l: esc(' · '.join(i18n.t(l, plural(key, n), n=n) for key, n in said))
    n = (line(st['default']), ''.join(' data-label-%s="%s"' % (l, line(l)) for l in st['available'] if l != st['default']) if st['switcher'] else '')
    out.append('''<div class="ph" id="ph" data-archival="false" data-index="%s">
<div class="ph-bar" role="search">
<div class="ph-search">
<label class="ph-sr" for="ph-q">%s</label>
<svg class="ph-glass" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false"><path d="M8.5 3a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM12.6 12.6 17 17"/></svg>
<input id="ph-q" type="text" inputmode="search" enterkeyhint="search" autocomplete="off" autocapitalize="off" spellcheck="false" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="ph-names" aria-keyshortcuts="/" %s>
<button type="button" class="ph-clear" hidden>%s</button>
<ul class="ph-names" id="ph-names" role="listbox" %s hidden></ul>
</div>
<div class="ph-row">
%s
<div class="ph-chips" role="group" %s>%s</div>
<p class="ph-count" role="status"%s>%s</p>
</div>
%s
</div>
<div class="ph-none" hidden><p></p><button type="button" class="ph-again">%s</button></div>
<p class="ph-keys">%s</p>
<noscript><p class="cp-empty">%s</p></noscript>
%s
</div>''' % (esc(index_url), S('photos.search'), attr('placeholder', 'photos.placeholder'), S('photos.clear'), attr('aria-label', 'photos.names'), turn, attr('aria-label', 'photos.kinds'),
             ''.join(chips), n[1], n[0], '\n'.join(strips), S('photos.clearAll'), S('photos.keys'), S('photos.noscript'), '\n'.join(views)))
    return '\n'.join(out)


def build(site, out, cfg, made, short_hash):
    """The page's body, with photos-index.json written beside it. Returns (body, report)."""
    tiles, report = collect(site, out, cfg, made)
    tiles = ordered(tiles)
    path = os.path.join(out, INDEX_NAME)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(index_data(tiles, site, cfg), f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    text = body(tiles, site, cfg, '%s?v=%s' % (INDEX_NAME, short_hash(path)))
    report['tiles'] = len(tiles)
    report['people'] = len({p['id'] for t in tiles for p in people_of(t)})
    report['nobody'] = sum(1 for t in tiles if not people_of(t))
    report['kinds'] = {k: sum(1 for t in tiles if t['kind'] == k) for k in KINDS}
    report['undated'] = sum(1 for t in tiles if not t['year'])
    return text, report


def report_lines(report):
    """(notes, warnings) for the build log: file names only, never a caption."""
    k = report['kinds']
    notes = ['photos: %d tiles (%d photographs, %d documents, %d newspapers), %d with no year; %d people, %d pictures tied to nobody; %d pictures in the asset table, %d more found on the pages and the map' % (
        report['tiles'], k['photo'], k['document'], k['newspaper'], report['undated'], report['people'], report['nobody'], report['table'], report['pages'])]
    for ident, n in report['documents']: notes.append('photos: one tile for a document of %d pages: %s' % (n, ident))
    if report['folded']: notes.append('photos: %d other cuts or copies of a picture that already has a tile: %s' % (len(report['folded']), ', '.join('%s (%s)' % x for x in report['folded'])))
    for why, files in sorted(report['left'].items()): notes.append('photos: left out, %s (%d): %s' % (why, len(files), ', '.join(files)))
    warnings = []
    if report['unknown']: warnings.append('photos: pages.photos.same names a file that is not on the Photos page: ' + ', '.join(report['unknown']))
    if report['noThumb']:
        names = [f for f, _ in report['noThumb']]
        warnings.append('photos: %d picture%s no thumbnail for the Photos page (missing, heavy, or another shape), so the grid loads the full file: %s%s. Run tools/make-thumbs.py' % (
            len(names), ' has' if len(names) == 1 else 's have', ', '.join(names[:8]), '' if len(names) <= 8 else ' and %d more' % (len(names) - 8)))
    return notes, warnings
