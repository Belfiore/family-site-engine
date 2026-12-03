"""Findings grouped by source. One source, one parent discovery; many facts from it, many findings under it.

This is the one place that decides which findings come from the same document, record, photograph or artifact, and how
they are grouped, ordered, deduplicated and counted. The Discovery Timeline page, discoveries/history.json, the
"Discoveries" section of a profile in the tree, and the data-findings blocks in a site's own pages all read what this
module makes. Do not group findings anywhere else.

Grouping is a way of showing findings, not a way of storing them: every finding stays its own entry in state.json and
history.json, with its own headline, type, evidence, confidence, dates and people. A group only lists their ids.

How a finding's source is known, most certain first:
  1. sourceId: the id of a source in sources.json (the engine writes it on what it detects; a researcher's note can
     give it). Two sources.json entries that point at the same record (the same Ancestry record, FamilySearch ark or
     Find a Grave memorial) are one source.
  2. the source's web address, reduced to the record it names (url_identity). Different addresses for one record
     agree: ancestry.com/search/collections/60454/records/7050 and ancestry.com/discoveryui-content/view/7050:60454 are
     the same record. An address that matches exactly one source in sources.json is that source.
  3. the citation's words, compared without case, accents or punctuation. Words that match exactly one source's title
     are that source. A bare repository or website name ("Ancestry", "FamilySearch"), or the address of a whole
     website or one section of it, says nothing about which document, so it groups nothing.
  4. a finding with no source at all is grouped with other findings without a source that show the same picture.
Findings that share any of 2 or 3 are one group. A page number, a record number or a volume makes a different
document, because it makes different words or a different address: two records of one collection are never merged.

No network, no model: the same history always gives the same groups, with the same ids.
"""
import collections, re, urllib.parse

from discoveries import norm, sha, TYPES

EXPAND_UP_TO = 5      # a group of up to this many findings is shown whole; a bigger one shows the first few
SHOWN_FOLDED = 3      # ... this many, with the rest behind "Show all N findings"
RANK = {'person': 0, 'connection': 1, 'record': 2, 'correction': 3, 'place': 4, 'photo': 5}

# names of repositories, websites and archives: a citation that is only one of these does not say which document
GENERAL = {norm(s) for s in (
    'ancestry', 'ancestry.com', 'ancestry.co.uk', 'familysearch', 'familysearch.org', 'find a grave', 'findagrave', 'findagrave.com',
    'findmypast', 'findmypast.co.uk', 'myheritage', 'fold3', 'newspapers.com', 'genealogybank', 'the national archives', 'national archives',
    'general register office', 'gro', 'freebmd', 'freecen', 'ellis island', 'the statue of liberty ellis island foundation', 'billiongraves',
    'wikitree', 'geni', 'archive.org', 'internet archive', 'google books', 'antenati', 'portale antenati', 'ancestry library', 'web', 'internet',
    'online', 'website', 'family records', 'records', 'research', 'unknown', 'n/a', 'none', 'source', 'sources')}
TRACKING = re.compile(r'^(utm_.*|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|_ga|_gl|ref|ref_|referrer|source|campaign|cmp|icid|sp|si|s_kwcid)$', re.I)
URL_IN = re.compile(r'https?://[^\s<>"\')\]]+', re.I)


# ------------------------------------------------------------------ what document a web address names
def url_identity(url):
    """The record an address points at, as a short key, and whether it is a record id (strong) or just a cleaned-up
    address (weak). (None, False) for something that is not a web address."""
    u = (url or '').strip().rstrip('.,;:')
    if not re.match(r'^https?://', u, re.I): return None, False
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return None, False
    host = (p.hostname or '').lower()
    host = host[4:] if host.startswith('www.') else host
    path = urllib.parse.unquote(p.path or '')
    q = {k.lower(): v for k, v in urllib.parse.parse_qs(p.query or '', keep_blank_values=False).items()}
    if re.search(r'(^|\.)ancestry(library)?\.', host) or host.startswith('ancestry'):
        m = re.search(r'/collections/(\d+)/records/(\d+)', path)
        if m: return 'ancestry:%s:%s' % (m.group(1), m.group(2)), True
        m = re.search(r'/discoveryui-content/view/(\d+):(\d+)', path)
        if m: return 'ancestry:%s:%s' % (m.group(2), m.group(1)), True
        m = re.search(r'/collections/(\d+)', path)
        if m and q.get('pid'): return 'ancestry:%s:%s' % (m.group(1), q['pid'][0]), True        # the image viewer, opened on a record
        if q.get('dbid') and q.get('h'): return 'ancestry:%s:%s' % (q['dbid'][0], q['h'][0]), True
        if q.get('db') and q.get('h'): return 'ancestry-db:%s:%s' % (q['db'][0].lower(), q['h'][0]), True
        m = re.search(r'/imageviewer/collections/(\d+)/images/([\w-]+)', path)
        if m: return 'ancestry-image:%s:%s' % (m.group(1), m.group(2).lower()), True
    if host.endswith('familysearch.org'):
        m = re.search(r'/ark:/61903/(\d:\d:[A-Za-z0-9-]+)', path)
        if m: return 'familysearch:%s' % m.group(1).upper(), True
    if host.endswith('findagrave.com'):
        m = re.search(r'/memorial/(\d+)', path)
        if m: return 'findagrave:%s' % m.group(1), True
    if host.endswith('newspapers.com'):
        m = re.search(r'/(?:article|clip)/(?:[^/]+/)?(\d+)', path)
        if m: return 'newspapers-clip:%s' % m.group(1), True
        m = re.search(r'/image/(\d+)', path)
        if m: return 'newspapers-image:%s' % m.group(1), True
    if host.endswith('archive.org'):
        m = re.search(r'/details/([^/]+)(?:/page/([^/]+))?', path)
        if m: return 'archive:%s%s' % (m.group(1), (':p' + m.group(2)) if m.group(2) else ''), True
    if host.endswith('billiongraves.com'):
        m = re.search(r'/grave/(?:[^/]+/)?(\d+)', path)
        if m: return 'billiongraves:%s' % m.group(1), True
    # any other address: the same page, whatever tracking or ordering the address carries. A page number in the
    # fragment (a PDF's #page=5) is kept, because page 5 and page 6 are different evidence
    kept = sorted((k, v) for k, vs in q.items() if not TRACKING.match(k) for v in vs)
    frag = p.fragment if re.search(r'page|p=\d|pg', p.fragment or '', re.I) else ''
    return 'url:' + host + (path.rstrip('/') or '/') + ('?' + urllib.parse.urlencode(kept) if kept else '') + ('#' + frag if frag else ''), False


def general_url(key):
    """An address that is a whole website or one section of it (https://1950census.archives.gov/, .../newspaper, a search
    page with nothing searched for) names no document, so it ties nothing together, like a bare repository name."""
    if not key or not key.startswith('url:'): return False
    rest = key[4:]
    path, _, query = rest.partition('?')
    path = path.split('#')[0]
    segs = [x for x in path.split('/')[1:] if x]
    return not query and len(segs) <= 1


def text_identity(text):
    """The citation's words as a key, or None when they are only the name of a repository or a website."""
    t = norm(text)
    if not t or t in GENERAL: return None
    return 'cite:' + t


class SourceIndex:
    """sources.json, looked up by id, by record and by title. Sources that name the same record are one (canon)."""
    def __init__(self, sources):
        self.src = {k: v for k, v in (sources or {}).items() if isinstance(v, dict)}
        self.by_url, self.by_text = collections.defaultdict(set), collections.defaultdict(set)
        parent = {s: s for s in self.src}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        strong = collections.defaultdict(list)
        for sid in sorted(self.src):
            s = self.src[sid]
            key, is_strong = url_identity(s.get('url'))
            if key and not general_url(key):
                self.by_url[key].add(sid)
                if is_strong: strong[key].append(sid)
            for u in URL_IN.findall(s.get('title') or ''):
                k2, _ = url_identity(u)
                if k2 and not general_url(k2): self.by_url[k2].add(sid)
            t = text_identity(s.get('title'))
            if t: self.by_text[t].add(sid)
        for key, ids in strong.items():       # two entries for one record are one source
            for other in ids[1:]: parent[find(other)] = find(ids[0])
        self.canon = {sid: find(sid) for sid in self.src}

    def one(self, ids):
        """The source a set of matches names, when it names exactly one."""
        c = {self.canon[i] for i in ids if i in self.canon}
        return next(iter(c)) if len(c) == 1 else None

    def ambiguous(self, key, table):
        return len({self.canon[i] for i in table.get(key, ()) if i in self.canon}) > 1


def source_of(e, index):
    """(the sources.json id this finding comes from, or None; the keys that tie it to other findings)."""
    src = e.get('source') or {}
    sid = e.get('sourceId')
    if sid in index.canon: return index.canon[sid], []
    urls = [src.get('url')] + URL_IN.findall(src.get('text') or '')
    ukeys = [k for k in (url_identity(u)[0] for u in urls if u) if k and not general_url(k)]
    tkey = text_identity(src.get('text'))
    for k in ukeys:
        hit = index.one(index.by_url.get(k, ()))
        if hit: return hit, []
    if tkey:
        hit = index.one(index.by_text.get(tkey, ()))
        if hit: return hit, []
    keys = [k for k in ukeys if not index.ambiguous(k, index.by_url)]
    if tkey and not index.ambiguous(tkey, index.by_text): keys.append(tkey)
    if not keys and not (src.get('text') or src.get('url')) and e.get('image'):
        keys.append('img:' + norm(e['image']))      # nothing cited: the same picture is the same artifact
    return None, keys


# ------------------------------------------------------------------ grouping
def chronology(e, pos):
    """Newest day first, as the page reads; within a day, the page's own order."""
    return (_neg(e.get('found') or ''), _neg(e.get('published') or ''), pos)


def _neg(s):
    return tuple(-ord(ch) for ch in s)


def group_findings(entries, sources, withheld_names=()):
    """entries: the public findings, in the history's order. Returns (groups, by_entry, duplicate_of):
         groups        [{id, key, sourceId, title, url, meta, image, imageAlt, foundBy, first, last, day, published,
                         findings: [entry ids, newest first], duplicates: {kept id: [ids]}, count, personIds, lines,
                         types, focus}]
         by_entry      entry id -> group id, for every finding that has a source (or a picture standing for one)
         duplicate_of  entry id -> the id of the identical finding that is shown instead
    A finding with no source and no picture is in no group."""
    index = SourceIndex(sources)
    pos = {e['id']: i for i, e in enumerate(entries)}
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: parent[max(ra, rb)] = min(ra, rb)
    node = {}
    for e in entries:
        sid, keys = source_of(e, index)
        if sid:
            node[e['id']] = find('src:' + sid)
        elif keys:
            for k in keys[1:]: union(keys[0], k)
            node[e['id']] = keys[0]
    members = collections.OrderedDict()
    for e in entries:
        if e['id'] in node: members.setdefault(find(node[e['id']]), []).append(e)
    # two photographs are two artifacts, even when a site files them under one source ("The family photographs"): a
    # photograph finding with a picture of its own goes with that picture, not with the rest of the collection
    for key in list(members):
        photos = {e.get('image') for e in members[key] if e.get('type') == 'photo' and e.get('image')}
        if len(photos) < 2: continue
        rest = []
        for e in members[key]:
            if e.get('type') == 'photo' and e.get('image'): members.setdefault(key + '|' + norm(e['image']), []).append(e)
            else: rest.append(e)
        if rest: members[key] = rest
        else: del members[key]
    groups, by_entry, duplicate_of = [], {}, {}
    names = [' %s ' % n for n in withheld_names]
    def clean(t):
        return t if t and not any(n in ' %s ' % norm(t) for n in names) else ''
    for key, es in members.items():
        es = sorted(es, key=lambda e: chronology(e, pos[e['id']]))
        gid = 'g-' + sha(key)
        kept, dups, seen = [], {}, {}
        for e in sorted(es, key=lambda e: (e.get('found') or '', e.get('published') or '', pos[e['id']])):      # the first of two identical findings stays
            sig = (norm(e.get('headline')), e.get('type'), tuple(sorted(e.get('personIds') or [])))
            if sig in seen and norm(e.get('headline')):
                dups.setdefault(seen[sig], []).append(e['id'])
                duplicate_of[e['id']] = seen[sig]
            else:
                seen[sig] = e['id']
        kept = [e for e in es if e['id'] not in duplicate_of]
        for e in es: by_entry[e['id']] = gid
        sid = key[4:].split('|')[0] if key.startswith('src:') else None
        s = index.src.get(sid) or {}
        texts = collections.Counter((e.get('source') or {}).get('text') for e in kept if (e.get('source') or {}).get('text'))
        first_text = next(((e.get('source') or {}).get('text') for e in reversed(kept) if (e.get('source') or {}).get('text')), '')
        common = max(texts, key=lambda t: (texts[t], t == first_text)) if texts else ''
        title = clean(s.get('title')) or common
        url = s.get('url') or next(((e.get('source') or {}).get('url') for e in reversed(kept) if (e.get('source') or {}).get('url')), None)
        if url and not clean(url): url = None
        # the kind of source only: a source's date is sometimes the document's and sometimes the day it was read, so it is
        # not shown as if it said when the document was made
        meta = [clean(s.get(k)) for k in ('type',) if isinstance(s.get(k), str) and 0 < len(s.get(k)) <= 40]
        meta = [m[:1].upper() + m[1:] for m in meta if m]
        imgs = collections.Counter(e.get('image') for e in kept if e.get('image'))
        image = max(imgs, key=lambda i: (imgs[i], -min(pos[e['id']] for e in kept if e.get('image') == i))) if imgs else None
        alt = next((e.get('imageAlt') for e in kept if e.get('image') == image and e.get('imageAlt')), '') if image else ''
        by = collections.Counter(e.get('foundBy') for e in kept if e.get('foundBy'))
        foci = collections.Counter(e.get('focus') for e in kept if e.get('focus'))
        found = sorted(e.get('found') for e in kept if e.get('found'))
        groups.append({
            'id': gid, 'key': key, 'sourceId': sid, 'title': title, 'url': url, 'meta': [m for m in meta if m],
            'image': image, 'imageAlt': alt, 'foundBy': sorted(by, key=lambda b: (-by[b], b)),
            'first': found[0] if found else None, 'last': found[-1] if found else None, 'day': found[-1] if found else None,
            'published': max((e.get('published') or '' for e in kept), default=''),
            'findings': [e['id'] for e in kept], 'duplicates': dups, 'count': len(kept),
            'personIds': sorted({p for e in kept for p in e.get('personIds') or []}),
            'lines': sorted({l for e in kept for l in e.get('lines') or []}),
            'types': [t for t in TYPES if any(e.get('type') == t for e in kept)],
            'focus': max(foci, key=lambda p: (foci[p], -min(pos[e['id']] for e in kept if e.get('focus') == p))) if foci else None,
        })
    return groups, by_entry, duplicate_of


def counts(findings, group_of):
    """(findings, sources, findings that have a source) for a list of findings: '15 new findings across 6 sources'."""
    n = len(findings)
    srcs = {group_of.get(e['id']) for e in findings if group_of.get(e['id'])}
    with_src = sum(1 for e in findings if group_of.get(e['id']))
    return n, len(srcs), with_src


def attach(hist, snap):
    """Add the groups to the public history (history.json): 'groups', and on each finding its 'group' and, for one
    that repeats another word for word, 'duplicateOf'. Nothing is taken out: every finding is still there."""
    groups, by_entry, dup = group_findings(hist['entries'], snap.sources, snap.withheld_names)
    for e in hist['entries']:
        if e['id'] in by_entry: e['group'] = by_entry[e['id']]
        if e['id'] in dup: e['duplicateOf'] = dup[e['id']]
        copies = [d for d, k in dup.items() if k == e['id']]
        if copies: e['copies'] = sorted(copies)          # the same words again, shown once: a link to a copy lands here
        if e.get('focus') in (e.get('personIds') or []) and snap.names.get(e['focus']):
            e['focusName'] = snap.names[e['focus']]        # "See Herbert Bennion in the tree", not "See it", under a source about several people
    keep = ('id', 'sourceId', 'title', 'url', 'meta', 'image', 'imageAlt', 'foundBy', 'first', 'last', 'day', 'published', 'findings',
            'duplicates', 'count', 'personIds', 'lines', 'types', 'focus')
    out = []
    for g in groups:
        item = {k: g[k] for k in keep if g.get(k) not in (None, '', [], {})} | {'id': g['id'], 'count': g['count'], 'findings': g['findings']}
        if g.get('focus') and snap.names.get(g['focus']): item['focusName'] = snap.names[g['focus']]
        out.append(item)
    hist['groups'] = out
    return hist


def placed(hist):
    """What the timeline lists, day by day: [(day, [('group', group) or ('find', entry)])], newest day first. A source with
    two or more findings is one card, on the day of its newest finding; a finding alone, or with no source, is a card of
    its own. Within a day, cards keep the history's order (people first, then by wording)."""
    by_id = {e['id']: e for e in hist['entries']}
    pos = {e['id']: i for i, e in enumerate(hist['entries'])}
    groups = {g['id']: g for g in hist.get('groups') or []}
    days = collections.defaultdict(list)
    for g in groups.values():
        if g['count'] < 2: continue
        here = [pos[f] for f in g['findings'] if (by_id[f].get('found') or '') == g.get('day')] or [pos[f] for f in g['findings']]
        days[g.get('day') or ''].append((min(here), ('group', g)))
    for e in hist['entries']:
        if e.get('duplicateOf'): continue
        g = groups.get(e.get('group'))
        if g and g['count'] >= 2: continue
        days[e.get('found') or ''].append((pos[e['id']], ('find', e)))
    return [(d, [x for _, x in sorted(days[d], key=lambda t: t[0])]) for d in sorted(days, reverse=True)]


def findings_on(items, by_id, day=None, person=None):
    """The findings a list of cards holds, optionally only those found on one day or about one person."""
    out = []
    for kind, x in items:
        es = [by_id[f] for f in x['findings']] if kind == 'group' else [x]
        out += [e for e in es if (day is None or e.get('found') == day) and (person is None or person in (e.get('personIds') or []))]
    return out
