"""The site chat's index: passages from a site's own pages and data.

Called by build_site.py when chat.enabled is true. The browser searches this
index when someone asks a question and sends only the passages it found to the
site's endpoint. Nothing here calls a model, and nothing is embedded.

People in a hidden region are left out, as on the tree, except a suspected
relative the tree already shows. A living person is kept as a name and the
names of their parents, spouse and children: no dates, places, work or story.
A sentence on a page that names someone withheld, or that adds a year or a
home to someone living, is left out of the index.

When privacy.hideLiving is on, build_site.py has already switched the site for
an anonymous copy, and this index is made from that copy. A living person is
only the relationship the rest of the site shows. A sentence that adds a year
or a home to that relationship is still left out. "His mother was born in
1842" stays, because that is not the person the site now calls Mother.
"""
import html, json, os, re
from fnmatch import fnmatch
from html.parser import HTMLParser
from urllib.parse import urlparse

import i18n, privacy

SKIP_TAGS = {'nav', 'script', 'style', 'button', 'footer', 'noscript', 'svg', 'form', 'select', 'template', 'head', 'iframe'}
SKIP_CLASSES = {'nav-links', 'nav-inner', 'nav-toggle', 'lightbox-overlay', 'lightbox-main'}
VOID = {'img', 'br', 'hr', 'meta', 'link', 'input', 'source', 'area', 'col', 'embed', 'wbr', 'base'}
BLOCKS = {'p', 'li', 'figcaption', 'blockquote', 'dd', 'dt', 'caption'}
HEADINGS = {'h1', 'h2', 'h3', 'h4'}
YEAR = re.compile(r'\b(?:1[5-9]\d{2}|20\d{2})\b')
DETAIL = re.compile(r'\b(?:born|died|buried|baptis\w*|lived|lives|occupation|address)\b', re.I)
LIMITS = {'name': 40, 'greeting': 500, 'placeholder': 80}


def clean(t):
    return re.sub(r'\s+', ' ', html.unescape(t or '')).strip()


def strip_notes(t):
    return re.sub(r'\[\^[^\]]+\]', '', t or '')


def sentence(text):
    text = clean(strip_notes(text))
    if not text:
        return ''
    return text if text[-1] in '.?!' else text + '.'


def clip(text, n=1400):
    text = clean(text)
    if len(text) <= n:
        return text
    cut = text.rfind('. ', 0, n)
    if cut < n // 2:
        cut = n - 1
    return text[:cut + 1].strip()


def endpoint_ok(url):
    """An address we can publish. The key is not part of it."""
    if not isinstance(url, str) or not url.strip():
        return False
    u = urlparse(url.strip())
    if u.username or u.password or u.query or u.fragment:
        return False
    host = (u.hostname or '').lower()
    if u.scheme == 'https' and u.netloc:
        return True
    return u.scheme == 'http' and host in ('127.0.0.1', 'localhost') and bool(u.netloc)


def problem(site, cfg):
    """A reason to stop the build, or None. Checked before the output is touched."""
    chat = cfg.get('chat') or {}
    if not chat.get('enabled'):
        return None
    if not endpoint_ok(chat.get('endpoint')):
        return ('The chat needs an https address with no user, password, query or fragment '
                '(http://127.0.0.1 or http://localhost is allowed for a local check). The key stays on that service.')
    for name in chat.get('pages') or []:
        if not isinstance(name, str) or '/' in name or not os.path.isfile(os.path.join(site, name)):
            return 'The chat lists a page that is not in the site: %s' % name
    return None


def mentions(text, name):
    if not name or len(name) < 3:
        return False
    return re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text, re.I) is not None


# a kinship word after one of these is the ordinary word, not the name the build substituted
KIN_INTRO = re.compile(
    r'(?:his|her|their|the|a|an|my|our|your|its|'
    r'sein|seine|seiner|seinem|seinen|ihr|ihre|ihrer|ihrem|ihren|'
    r'der|die|das|dem|den|des|ein|eine|einer|einem|einen)\s+$',
    re.I)


def names_label(text, name):
    """The relationship the site shows, used as a name: "Mother was born", not "his mother was born"."""
    if not name or len(name) < 3:
        return False
    for found in re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text):
        if KIN_INTRO.search(text[:found.start()]):
            continue
        return True
    return False


def person_names(p):
    names = []
    for key in ('displayName', 'knownAs'):
        n = clean(p.get(key) if isinstance(p.get(key), str) else '')
        if n and n not in names:
            names.append(n)
    given = clean(p.get('givenNames') if isinstance(p.get('givenNames'), str) else '')
    sur = clean(p.get('surname') if isinstance(p.get('surname'), str) else '')
    both = clean((given + ' ' + sur).strip())
    if both and len(both) >= 4 and both not in names:
        names.append(both)
    return [n for n in names if len(n) >= 3]


def scrub(text, hidden_names, living_names, living_are_labels=False):
    """Drop a sentence that names someone withheld, or that adds a year or a home to someone living.

    When privacy.hideLiving is on, the living "names" are relationship labels. Those match as names
    ("Mother was born in 1920"), not as the ordinary word ("his mother was born in 1842").
    """
    kept = []
    named = names_label if living_are_labels else mentions
    for part in re.split(r'(?<=[.!?])\s+', text or ''):
        if any(mentions(part, n) for n in hidden_names):
            continue
        if any(named(part, n) for n in living_names) and (YEAR.search(part) or DETAIL.search(part)):
            continue
        if part.strip():
            kept.append(part.strip())
    return clean(' '.join(kept))


class Reader(HTMLParser):
    """Headings and the paragraphs under them. Navigation, scripts and forms are left out."""

    def __init__(self, skip_classes):
        super().__init__(convert_charrefs=True)
        self.skip_classes = skip_classes
        self.stack = []
        self.parts = []
        self.heading = ''
        self.anchor = ''
        self.held = ''
        self.cur = []
        self.buf = []
        self.capture = None
        self.in_title = False
        self.title = ''

    def skipping(self):
        return bool(self.stack and self.stack[-1])

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, push=tag not in VOID)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, push=False)

    def _start(self, tag, attrs, push):
        d = {k: (v or '') for k, v in attrs}
        classes = set(d.get('class', '').split())
        skip = tag in SKIP_TAGS or bool(classes & self.skip_classes)
        if d.get('id') and not skip and not self.skipping():
            self.held = d['id']
        if tag in HEADINGS and not self.skipping() and not skip:
            self._flush()
            self.anchor = self.held
            self.capture = 'heading'
            self.buf = []
        elif tag in BLOCKS and not self.skipping() and not skip:
            self.capture = 'text'
            self.buf = []
        elif tag == 'br' and self.capture and not self.skipping():
            self.buf.append(' ')
        if tag == 'title':
            self.in_title = True
        if push:
            self.stack.append(skip or self.skipping())

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
        if tag in HEADINGS and self.capture == 'heading':
            self.heading = clean(''.join(self.buf))
            self.capture = None
            self.buf = []
        elif tag in BLOCKS and self.capture == 'text':
            line = clean(''.join(self.buf))
            if line:
                self.cur.append(line)
            self.capture = None
            self.buf = []
        if tag not in VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.capture and not self.skipping():
            self.buf.append(data)

    def _flush(self):
        text = clean(' '.join(self.cur))
        if len(text) >= 40:
            self.parts.append({'heading': self.heading, 'anchor': self.anchor, 'text': text})
        self.cur = []
        self.heading = ''

    def finish(self):
        self._flush()
        self.title = clean(self.title)
        return self.parts


def chunks(text, size=900):
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    out = []
    while text:
        if len(text) <= size:
            out.append(text)
            break
        cut = text.rfind('. ', 0, size)
        if cut < size // 2:
            cut = size - 1
        else:
            cut += 1
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    return [c for c in out if c]


def published(name, cfg):
    for pattern in (cfg.get('publish') or {}).get('exclude') or []:
        if fnmatch(name, pattern):
            return False
    return True


def html_pages(site, cfg):
    listed = (cfg.get('chat') or {}).get('pages')
    if listed is not None:
        return [n for n in listed if isinstance(n, str) and published(n, cfg)]
    names = []
    try:
        found = sorted(os.listdir(site))
    except OSError:
        return names
    for name in found:
        if name.endswith('.html') and published(name, cfg):
            names.append(name)
    return names


def read_html(path, skip_classes):
    if not os.path.isfile(path):
        return '', []
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    reader = Reader(skip_classes)
    reader.feed(raw)
    reader.close()
    return reader.title, reader.finish()


def page_passages(site, name, skip_classes, hidden_names, living_names, living_are_labels=False):
    title, parts = read_html(os.path.join(site, name), skip_classes)
    out = []
    for part in parts:
        text = scrub(part['text'], hidden_names, living_names, living_are_labels)
        if len(text) < 40:
            continue
        head = part['heading'] or title or name
        url = name + (('#' + part['anchor']) if part['anchor'] else '')
        base = 'page:%s' % url
        for i, chunk in enumerate(chunks(text)):
            out.append({'id': base if i == 0 else '%s:%d' % (base, i + 1), 'title': head, 'url': url, 'text': chunk})
    return out


def story_passages(site, cfg, skip_classes, hidden_names, living_names, living_are_labels=False):
    """Published Markdown stories, the same files the Family Stories page is made from. Drafts are already left out."""
    if not (cfg.get('pages') or {}).get('stories'):
        return []
    import markdown
    import stories
    found, _errors, _warnings = stories.load(site, cfg)
    out = []
    for story in found:
        body = ''
        try:
            body = markdown.render(story.get('body') or '')
        except Exception:
            continue
        raw = '<h1>%s</h1>\n%s' % (html.escape(story.get('title') or ''), body)
        reader = Reader(skip_classes)
        reader.feed(raw)
        reader.close()
        url = story.get('file') or ''
        for part in reader.finish():
            text = scrub(part['text'], hidden_names, living_names, living_are_labels)
            if len(text) < 40:
                continue
            head = part['heading'] or story.get('title') or url
            base = 'story:%s' % url
            for i, chunk in enumerate(chunks(text)):
                out.append({'id': base if i == 0 else '%s:%d' % (base, i + 1), 'title': head, 'url': url, 'text': chunk})
    return out


def load_json(site, cfg, name):
    path = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', name)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def is_living(p):
    return bool(p.get('isLiving') or p.get('living'))


def keep_person(p, hidden, suspected):
    region = p.get('region')
    if region and region in hidden and p.get('id') not in suspected:
        return False
    return True


def shown_name(p):
    return clean(p.get('displayName') if isinstance(p.get('displayName'), str) else '') or clean(p.get('id') or '')


def related_names(ids, by_id, keep):
    names = []
    for pid in ids or []:
        other = by_id.get(pid)
        if other and keep(other):
            name = shown_name(other)
            if name and name not in names:
                names.append(name)
    return names


def life_line(lang, kind, obj):
    if not isinstance(obj, dict):
        return ''
    when, place = clean(obj.get('display')), clean(obj.get('place'))
    if kind == 'born':
        if when and place: return i18n.t(lang, 'chat.bornWhenIn', when=when, place=place)
        if when: return i18n.t(lang, 'chat.bornWhen', when=when)
        if place: return i18n.t(lang, 'chat.bornIn', place=place)
    else:
        if when and place: return i18n.t(lang, 'chat.diedWhenIn', when=when, place=place)
        if when: return i18n.t(lang, 'chat.diedWhen', when=when)
        if place: return i18n.t(lang, 'chat.diedIn', place=place)
    return ''


def person_text(p, by_id, keep, lang, hidden_names=None, living_names=None, living_are_labels=False):
    name = shown_name(p)
    if not name:
        return ''
    living = is_living(p)
    bits = []
    known = clean(p.get('knownAs') if isinstance(p.get('knownAs'), str) else '')
    if living:
        bits.append(sentence(name))
        bits.append(i18n.t(lang, 'chat.living'))
    else:
        dis = clean(p.get('disambiguator') if isinstance(p.get('disambiguator'), str) else '')
        bits.append(sentence(name + ((' (' + dis + ')') if dis else '')))
    if known and known.lower() not in name.lower():
        bits.append(i18n.t(lang, 'chat.knownAs', name=known))
    if not living:
        born = life_line(lang, 'born', p.get('birth') or {})
        if born:
            bits.append(born)
        died = life_line(lang, 'died', p.get('death') or {})
        if died:
            bits.append(died)
    parents = related_names(p.get('parents'), by_id, keep)
    if parents:
        bits.append(i18n.t(lang, 'chat.parents', names=i18n.list_text(lang, parents)))
    for sp in p.get('spouses') or []:
        if not isinstance(sp, dict):
            continue
        other = by_id.get(sp.get('id'))
        if not other or not keep(other):
            continue
        who = shown_name(other)
        if not who:
            continue
        if living:
            bits.append(i18n.t(lang, 'chat.married', name=who))
        else:
            extra = [clean(sp.get('marriageDisplay') if isinstance(sp.get('marriageDisplay'), str) else ''),
                     clean(sp.get('place') if isinstance(sp.get('place'), str) else '')]
            extra = [x for x in extra if x]
            bits.append(i18n.t(lang, 'chat.marriedExtra', name=who, extra=', '.join(extra)) if extra else i18n.t(lang, 'chat.married', name=who))
    children = related_names(p.get('children'), by_id, keep)
    if children:
        bits.append(i18n.t(lang, 'chat.children', names=i18n.list_text(lang, children)))
    if not living:
        bits.append(sentence(p.get('summary') if isinstance(p.get('summary'), str) else ''))
        bits.append(sentence(p.get('story') if isinstance(p.get('story'), str) else ''))
        for r in p.get('residences') or []:
            if not isinstance(r, dict):
                continue
            where = clean(r.get('address') if isinstance(r.get('address'), str) else '') or clean(r.get('place') if isinstance(r.get('place'), str) else '')
            if not where:
                continue
            years = clean(r.get('years') if isinstance(r.get('years'), str) else '')
            bits.append(i18n.t(lang, 'chat.livedYears', where=where, years=years) if years else i18n.t(lang, 'chat.lived', where=where))
        for o in p.get('occupations') or []:
            if not isinstance(o, dict) or not o.get('title'):
                continue
            title = clean(o.get('title') if isinstance(o.get('title'), str) else '')
            if not title:
                continue
            extra = [clean(o.get('place') if isinstance(o.get('place'), str) else ''),
                     clean(o.get('years') if isinstance(o.get('years'), str) else '')]
            extra = [x for x in extra if x]
            if extra:
                title = title + ', ' + ', '.join(extra)
            bits.append(i18n.t(lang, 'chat.occupation', title=title))
    text = clip(' '.join(b for b in bits if b))
    # a deceased person's story can still carry a year that belonged to someone now shown only as a relationship
    if living_are_labels:
        text = scrub(text, hidden_names or [], living_names or [], True)
    return text


def person_passages(site, cfg, lang, hidden_names=None, living_names=None, living_are_labels=False):
    hidden = set((cfg.get('tree') or {}).get('hiddenRegions') or [])
    suspected = (cfg.get('tree') or {}).get('suspectedRelatives') or {}
    people = load_json(site, cfg, 'people.json').get('people') or []
    by_id = {p.get('id'): p for p in people if isinstance(p, dict)}

    def keep(p):
        return keep_person(p, hidden, suspected)

    tree = (cfg.get('_pages') or {}).get('tree') or ''
    out = []
    for p in people:
        if not isinstance(p, dict) or not keep(p):
            continue
        text = person_text(p, by_id, keep, lang, hidden_names, living_names, living_are_labels)
        if len(text) < 8:
            continue
        out.append({'id': 'person:%s' % p.get('id'), 'title': shown_name(p) or p.get('id'), 'url': tree, 'text': text})
    return out


def privacy_names(site, cfg):
    """Names to withhold from pages: a hidden region entirely, and a living person's dates and homes."""
    hidden = set((cfg.get('tree') or {}).get('hiddenRegions') or [])
    suspected = (cfg.get('tree') or {}).get('suspectedRelatives') or {}
    people = load_json(site, cfg, 'people.json').get('people') or []
    hidden_names, living_names = [], []
    for p in people:
        if not isinstance(p, dict):
            continue
        names = person_names(p)
        if p.get('region') and p.get('region') in hidden and p.get('id') not in suspected:
            hidden_names.extend(names)
        elif is_living(p):
            living_names.extend(names)
    return hidden_names, living_names


def place_passages(site, cfg, hidden_names, living_names, living_are_labels=False):
    places = load_json(site, cfg, 'places.json').get('places') or []
    url = (cfg.get('_pages') or {}).get('map') or ''
    out = []
    for pl in places:
        if not isinstance(pl, dict):
            continue
        if pl.get('status') not in (None, '', 'published'):
            continue
        bits = [sentence(pl.get('name') if isinstance(pl.get('name'), str) else '')]
        historic = clean(pl.get('historicName') if isinstance(pl.get('historicName'), str) else '')
        if historic and historic != clean(pl.get('name') if isinstance(pl.get('name'), str) else ''):
            bits.append(sentence(historic))
        address = clean(pl.get('address') if isinstance(pl.get('address'), str) else '')
        if address and address not in (clean(pl.get('name') if isinstance(pl.get('name'), str) else ''), historic):
            bits.append(sentence(address))
        if isinstance(pl.get('blurb'), str):
            bits.append(sentence(pl.get('blurb')))
        text = scrub(clip(' '.join(b for b in bits if b)), hidden_names, living_names, living_are_labels)
        if len(text) < 8:
            continue
        title = clean(pl.get('name') if isinstance(pl.get('name'), str) else '') or pl.get('id')
        out.append({'id': 'place:%s' % pl.get('id'), 'title': title, 'url': url, 'text': text})
    return out


def source_passages(site, cfg, hidden_names, living_names, living_are_labels=False):
    out = []
    for s in load_json(site, cfg, 'sources.json').get('sources') or []:
        if not isinstance(s, dict) or not isinstance(s.get('title'), str) or not s.get('title'):
            continue
        kind = clean(s.get('type') if isinstance(s.get('type'), str) else '')
        if kind:
            kind = kind[:1].upper() + kind[1:]
        tail = ', '.join(x for x in (kind, clean(s.get('repository') if isinstance(s.get('repository'), str) else ''),
                                      clean(s.get('date') if isinstance(s.get('date'), str) else '')) if x)
        text = sentence(s['title'])
        if tail:
            text = text + ' ' + sentence(tail)
        text = scrub(text, hidden_names, living_names, living_are_labels)
        if len(text) < 8:
            continue
        out.append({'id': 'source:%s' % s.get('id'), 'title': s['title'], 'url': '', 'text': text})
    return out


def passages_for(site, cfg):
    chat = cfg.get('chat') or {}
    lang = i18n.settings(cfg)['default']
    skip = set(SKIP_CLASSES)
    skip.update(chat.get('skipClasses') or [])
    hidden_names, living_names = privacy_names(site, cfg)
    labels = privacy.enabled(cfg)
    out = []
    for name in html_pages(site, cfg):
        out.extend(page_passages(site, name, skip, hidden_names, living_names, labels))
    if chat.get('pages') is None:
        out.extend(story_passages(site, cfg, skip, hidden_names, living_names, labels))
    out.extend(person_passages(site, cfg, lang, hidden_names, living_names, labels))
    out.extend(place_passages(site, cfg, hidden_names, living_names, labels))
    out.extend(source_passages(site, cfg, hidden_names, living_names, labels))
    return out


def clipped(chat, field):
    raw = chat.get(field)
    if not isinstance(raw, str):
        return ''
    return clean(raw)[:LIMITS[field]]


def build(site, cfg, out):
    chat = cfg.get('chat') or {}
    doc = {
        'name': clipped(chat, 'name') or 'Guide',
        'endpoint': chat.get('endpoint').strip(),
        'passages': passages_for(site, cfg),
    }
    for field in ('greeting', 'placeholder'):
        text = clipped(chat, field)
        if text:
            doc[field] = text
    for lang in i18n.languages():
        if lang == 'en':
            continue
        for field in ('name', 'greeting', 'placeholder'):
            raw = chat.get(field + '_' + lang)
            if isinstance(raw, str) and clean(raw):
                doc[field + '_' + lang] = clean(raw)[:LIMITS[field]]
    dest = os.path.join(out, 'chat')
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, 'index.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write('\n')
    return {'passages': len(doc['passages'])}
