#!/usr/bin/env python3
"""Checking a site's data and settings before anything is built.

    python3 build/validate.py --site path/to/site        print problems; exit 1 if any are errors

Two kinds of check:
  * the shape of each file, against schema/family-data.schema.json and schema/site-config.schema.json
    (a small checker for the parts of JSON Schema those files use, so the build needs nothing installed);
  * the data against itself: every link points at someone who exists, parents and children agree, sources
    and places that are cited exist, files on disk exist.

Errors stop the build: a broken link between people, an id used twice, a missing required field, a wrong
type. Warnings do not: a field the schema does not know, a cited source that is missing, a missing image.
Unknown fields are warnings so that tools adding new kinds of information do not break a site.
"""
import argparse, datetime, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import occupations

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
SCHEMAS = {}


def schema(name):
    if name not in SCHEMAS:
        with open(os.path.join(ENGINE_ROOT, 'schema', name), encoding='utf-8') as f:
            SCHEMAS[name] = json.load(f)
    return SCHEMAS[name]


def language_codes():
    sys.path.insert(0, HERE)
    import i18n
    return set(i18n.languages())


TYPES = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'object': dict, 'array': list, 'null': type(None)}


def type_ok(v, t):
    if t == 'integer': return isinstance(v, int) and not isinstance(v, bool)
    if t == 'number': return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def is_map_pin(pl):
    """A place the map draws: it has coordinates. tools/streetview-viewpoints.mjs (isMapPin) uses the same test.
    A place with no lat or lng is not a pin, so it may leave streetView null."""
    if not isinstance(pl, dict): return False
    return type_ok(pl.get('lat'), 'number') and type_ok(pl.get('lng'), 'number')


class Checker:
    """The parts of JSON Schema the engine's schemas use: type, enum, const, pattern, required, properties,
    additionalProperties, items, anyOf, maxItems and $ref to #/$defs."""
    def __init__(self, root):
        self.root = root
        self.errors, self.warnings = [], []

    def check(self, v, s, path):
        if '$ref' in s:
            ref = s['$ref']
            node = self.root
            for part in ref.lstrip('#/').split('/'):
                node = node[part]
            return self.check(v, node, path)
        if 'anyOf' in s:
            tried = []
            for alt in s['anyOf']:
                sub = Checker(self.root)
                sub.check(v, alt, path)
                if not sub.errors:
                    self.warnings += sub.warnings
                    return
                tried.append(sub)
            # say what is wrong inside the form the value is closest to (the one whose type it has)
            near = [t for t in tried if not any(e.startswith(path + ': should be ') for e in t.errors)]
            if len(near) == 1:
                self.errors += near[0].errors
            else:
                self.errors.append('%s: does not match any allowed form' % path)
            return
        t = s.get('type')
        if t:
            ts = t if isinstance(t, list) else [t]
            if not any(type_ok(v, x) for x in ts):
                self.errors.append('%s: should be %s, not %s' % (path, ' or '.join(ts), type(v).__name__))
                return
        if 'const' in s and v != s['const']:
            self.errors.append('%s: should be %r' % (path, s['const']))
        if 'enum' in s and v not in s['enum']:
            self.errors.append('%s: %r is not one of %s' % (path, v, ', '.join(repr(x) for x in s['enum'] if x is not None)))
        if isinstance(v, str) and 'pattern' in s and not re.search(s['pattern'], v):
            self.errors.append('%s: %r is not in the expected form' % (path, v))
        if isinstance(v, dict):
            for r in s.get('required', []):
                if r not in v: self.errors.append('%s: missing %s' % (path, r))
            props = s.get('properties', {})
            for k, x in v.items():
                if k in props:
                    self.check(x, props[k], '%s.%s' % (path, k))
                elif isinstance(s.get('additionalProperties'), dict):
                    self.check(x, s['additionalProperties'], '%s.%s' % (path, k))
                elif s.get('additionalProperties') is False and props:
                    # story_de beside story: the site's words in another language (docs/languages.md)
                    m = re.match(r'^(.+)_([a-z]{2})$', k)
                    if m and m.group(1) in props and m.group(2) in language_codes():
                        if props[m.group(1)].get('type') != 'string' and 'string' not in (props[m.group(1)].get('type') or []):
                            self.warnings.append('%s: "%s" is not a field that can be translated' % (path, k))
                        elif not isinstance(x, str):
                            self.errors.append('%s.%s: should be string, not %s' % (path, k, type(x).__name__))
                        continue
                    self.warnings.append('%s: unknown field "%s"' % (path, k))
        if isinstance(v, list):
            if 'maxItems' in s and len(v) > s['maxItems']:
                self.errors.append('%s: at most %d items' % (path, s['maxItems']))
            if 'items' in s:
                for i, x in enumerate(v):
                    self.check(x, s['items'], '%s[%d]' % (path, i))


def check_file(doc, defname, label):
    root = schema('family-data.schema.json')
    c = Checker(root)
    c.check(doc, root['$defs'][defname], label)
    return c


def idof(r):
    return r if isinstance(r, str) else (r or {}).get('id')


def validate_site(site, cfg):
    """Errors and warnings for a site's data files."""
    errors, warnings = [], []
    ddir = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data')

    def load(name, required=True):
        p = os.path.join(ddir, name)
        if not os.path.exists(p):
            if required: errors.append('data/%s is missing' % name)
            return None
        try:
            with open(p, encoding='utf-8') as f:
                return json.load(f)
        except ValueError as e:
            errors.append('data/%s is not valid JSON: %s' % (name, e))
            return None

    pdoc = load('people.json')
    sdoc = load('sources.json')
    has_map = bool(cfg['_pages'].get('map'))
    ldoc = load('places.json', required=has_map)
    if pdoc is None or sdoc is None:
        return {'errors': errors, 'warnings': warnings}

    # shape
    meta = pdoc.get('meta') or {}
    if meta.get('schemaVersion') is None:
        warnings.append('people.json meta has no schemaVersion; read as version 0. Run build/migrate.py to bring it to version 1.')
        pdoc = dict(pdoc, meta=dict(meta, schemaVersion=1))
    for doc, d, label in ((pdoc, 'peopleFile', 'people.json'), (sdoc, 'sourcesFile', 'sources.json')) + (((ldoc, 'placesFile', 'places.json'),) if ldoc else ()):
        c = check_file(doc, d, label)
        errors += c.errors
        warnings += c.warnings

    people = pdoc.get('people') or []
    by = {}
    for p in people:
        if not isinstance(p, dict) or 'id' not in p: continue
        if p['id'] in by: errors.append('people.json: the id %s is used twice' % p['id'])
        by[p['id']] = p
    sources = {s.get('id') for s in sdoc.get('sources') or [] if isinstance(s, dict)}
    if len(sources) != len(sdoc.get('sources') or []): errors.append('sources.json: an id is used twice, or a source has no id')
    places = {p.get('id') for p in (ldoc or {}).get('places') or [] if isinstance(p, dict)}

    # links between people
    for pid, p in by.items():
        for k in ('parents', 'children'):
            for r in p.get(k) or []:
                o = idof(r)
                if o not in by: errors.append('%s.%s: no one with the id %s' % (pid, k, o))
                elif k == 'parents' and pid not in [idof(x) for x in by[o].get('children') or []]:
                    warnings.append('%s lists %s as a parent, but %s does not list %s as a child' % (pid, o, o, pid))
                elif k == 'children' and pid not in [idof(x) for x in by[o].get('parents') or []]:
                    warnings.append('%s lists %s as a child, but %s does not list %s as a parent' % (pid, o, o, pid))
        for s in p.get('spouses') or []:
            o = idof(s)
            if o not in by: errors.append('%s.spouses: no one with the id %s' % (pid, o))
            elif pid not in [idof(x) for x in by[o].get('spouses') or []]:
                warnings.append('%s lists %s as a partner, but not the other way round' % (pid, o))
        for k in ('layoutJoin', 'uncertainBeside'):
            if p.get(k) and p[k] not in by: errors.append('%s.%s: no one with the id %s' % (pid, k, p[k]))
        if isinstance(p.get('generation'), int):
            for r in p.get('parents') or []:
                q = by.get(idof(r))
                if q and isinstance(q.get('generation'), int) and q['generation'] >= p['generation']:
                    warnings.append('%s is in generation %d but their parent %s is in generation %d' % (pid, p['generation'], q['id'], q['generation']))

    # sources and places cited, and files on disk
    def walk(o, path, pid):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'sourceIds':
                    for s in v or []:
                        if s not in sources: warnings.append('%s: cites %s, which is not in sources.json' % (path, s))
                elif k in ('sourceId',) and v and v not in sources:
                    warnings.append('%s: cites %s, which is not in sources.json' % (path, v))
                elif k in ('placeId', 'fromPlaceId', 'toPlaceId') and v and ldoc is not None and v not in places:
                    if places: warnings.append('%s: place %s is not in places.json' % (path, v))
                    else: unplaced_places.setdefault(v, []).append(path)   # a map with no places yet: one warning below
                else:
                    walk(v, path + '.' + k, pid)
        elif isinstance(o, list):
            for i, v in enumerate(o): walk(v, '%s[%d]' % (path, i), pid)
    unplaced_places = {}
    for pid, p in by.items():
        walk(p, pid, pid)
        oe, ow = occupations.check(pid, p, sources, places, site)
        errors += oe
        warnings += ow
        for fn in re.findall(r'\[\^([a-z0-9-]+)\]', p.get('story') or ''):
            if fn not in sources: warnings.append('%s.story: footnote [^%s] is not in sources.json' % (pid, fn))
        for k in ('photo', 'portrait'):
            if p.get(k) and not re.match(r'^(https?:)?//', p[k]) and not os.path.exists(os.path.join(site, p[k])):
                warnings.append('%s.%s: %s is not in the site' % (pid, k, p[k]))
        for i, m in enumerate(p.get('media') or []):
            for k in ('file', 'thumb'):
                f = m.get(k)
                if f and not re.match(r'^(https?:)?//', f) and not os.path.exists(os.path.join(site, f)):
                    warnings.append('%s.media[%d].%s: %s is not in the site' % (pid, i, k, f))
    if unplaced_places:
        n = sum(len(v) for v in unplaced_places.values())
        one = n == 1
        warnings.append('places.json has no places yet, but %d fact%s name%s a place (%s); the map cannot show %s until places.json has %s'
                        % (n, '' if one else 's', 's' if one else '', ', '.join(sorted(unplaced_places)),
                           'it' if one else 'them', 'it' if len(unplaced_places) == 1 else 'them'))
    if ldoc:
        for pl in ldoc.get('places') or []:
            if not isinstance(pl, dict): continue
            for e in pl.get('events') or []:
                for o in e.get('personIds') or []:
                    if o not in by: errors.append('places.json %s: event %s names %s, who is not in people.json' % (pl.get('id'), e.get('id'), o))
            # every place the map draws needs a streetView object (docs/map.md). The page still says nothing
            # when there is no imagery: this only requires the data, and it does not invent a panorama.
            if has_map and is_map_pin(pl) and not isinstance(pl.get('streetView'), dict):
                errors.append('places.json %s: a map pin with coordinates needs a streetView object' % pl.get('id'))
    import media                  # data/assets.json, only for a site that has one
    me, mw = media.check(site, cfg, by, sources, places if ldoc is not None else None)
    errors += me
    warnings += mw
    e2, w2 = check_settings_refs(site, cfg, by)
    e3, w3 = check_timeline(site, cfg, ddir, pdoc, ldoc)
    e4, w4 = check_content_pages(site, cfg, by)
    return {'errors': errors + e2 + e3 + e4, 'warnings': warnings + w2 + w3 + w4}


def check_content_pages(site, cfg, by):
    """The Stories and the Research Archive pages, only for a site that has them (any other site is checked exactly
    as before): the files the build would overwrite, and the stories themselves."""
    errors, warnings = [], []
    import stories
    for kind in ('stories', 'records', 'photos'):
        page = cfg['pages'].get(kind)
        if not page: continue
        if os.path.exists(os.path.join(site, page['file'])):
            errors.append('pages.%s: the site already has %s, which the build would overwrite. Rename it, or set pages.%s.file' % (kind, page['file'], kind))
        clash = [k for k, v in cfg['_pages'].items() if k not in ('home', kind) and v == page['file']]
        if clash: errors.append('pages.%s.file is %s, which is also the %s page' % (kind, page['file'], clash[0]))
    if cfg['pages'].get('photos'):
        import media, photos
        if not media.settings(cfg):
            errors.append('pages.photos: the Photos page opens its pictures in the archival viewer, so it needs "media": { "viewer": true }')
        if os.path.exists(os.path.join(site, photos.INDEX_NAME)):
            errors.append('pages.photos: the site already has %s, which the build would overwrite. Rename it' % photos.INDEX_NAME)
    if cfg.get('_admin'):
        if os.path.exists(os.path.join(site, 'admin', 'index.html')):
            errors.append('admin: the site already has admin/index.html, which the build would overwrite. Rename it, or leave admin.enabled off')
        repo = cfg['_admin'].get('repo')
        if not repo: warnings.append('admin: no repository is set (admin.repo), so the page will ask for it, or read it from a github.io address')
    if cfg['pages'].get('stories'):
        items, e, w = stories.load(site, cfg, by)
        errors += e
        warnings += w
        for s in items:
            if os.path.exists(os.path.join(site, s['file'])):
                errors.append('%s: would make %s, which the site already has. Rename the story file' % (s['source'], s['file']))
    return errors, warnings


DASHES = ('\u2014', '\u2013')


def check_timeline(site, cfg, ddir, pdoc, ldoc):
    """The Discovery Timeline's settings and the researcher's notes, only for a site that has it on (a site that does not
    is checked exactly as before). Errors: what the build would overwrite, and notes that cannot be read. Warnings:
    notes the page would not show as intended."""
    errors, warnings = [], []
    shown = (cfg.get('timeline') or {}).get('showRegions') or []
    if shown and not cfg['_pages'].get('timeline'):
        warnings.append('timeline.showRegions has no effect while the timeline is off (timeline.enabled)')
    if shown and cfg['_pages'].get('timeline'):
        hidden = set((cfg.get('tree') or {}).get('hiddenRegions') or [])
        used = {p.get('region') for p in (pdoc or {}).get('people') or [] if isinstance(p, dict)}
        for r in shown:
            if r not in hidden:
                warnings.append('timeline.showRegions: %r is not in tree.hiddenRegions, so its people are not withheld and there is nothing to show' % r)
            elif r not in used:
                warnings.append('timeline.showRegions: no one in the data has the region %r' % r)
    if not cfg['_pages'].get('timeline'): return errors, warnings
    page = cfg['_pages']['timeline']
    if os.path.exists(os.path.join(site, page)):
        errors.append('timeline: the site already has %s, which the build would overwrite. Rename it, or set timeline.file' % page)
    if os.path.exists(os.path.join(site, 'discoveries')):
        errors.append('timeline: the site has a discoveries/ folder, where the build writes the history. Rename or remove it')
    clash = [k for k, v in cfg['_pages'].items() if k not in ('home', 'timeline') and v == page]
    if clash: errors.append('timeline.file is %s, which is also the %s page' % (page, clash[0]))
    # researchers' notes
    texts = []     # (where, text) to check for dashes and for living people
    try:
        with open(os.path.join(ddir, 'sources.json'), encoding='utf-8') as f:
            source_ids = {s.get('id') for s in (json.load(f) or {}).get('sources') or [] if isinstance(s, dict)}
    except (OSError, ValueError, AttributeError):
        source_ids = set()

    def note(d, where, living=False, shape=True):
        if not isinstance(d, dict): return
        if shape:       # notes in data/discoveries.json are checked as part of the whole file below
            c = check_file(d, 'discovery', where)
            errors.extend(c.errors); warnings.extend(c.warnings)
        if living:
            warnings.append('%s: a discovery note on someone who is living is ignored; the timeline never lists living people' % where)
        for k in ('headline', 'changeNote', 'foundBy', 'imageAlt'):
            if isinstance(d.get(k), str): texts.append(('%s.%s' % (where, k), d[k]))
        src = d.get('source')
        if isinstance(src, str): texts.append((where + '.source', src))
        elif isinstance(src, dict) and isinstance(src.get('text'), str): texts.append((where + '.source.text', src['text']))
        if re.match(r'^\d{4}-\d{2}-\d{2}$', d.get('found') or '') and d['found'] > datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d'):
            warnings.append('%s.found is %s, which is in the future' % (where, d['found']))
        img = d.get('image')
        if img and not re.match(r'^(https?:)?//', img) and not os.path.exists(os.path.join(site, img)):
            warnings.append('%s.image: %s is not in the site' % (where, img))
        # findings are grouped by the source they come from (build/findings.py)
        if isinstance(d.get('sourceId'), str) and d['sourceId'] not in source_ids:
            warnings.append('%s.sourceId: %s is not in sources.json, so the finding is grouped by its citation instead' % (where, d['sourceId']))
        if isinstance(d.get('highlight'), str) and not img and not d.get('sourceId'):
            warnings.append('%s.highlight: there is no picture to show the passage on (give the note an image)' % where)

    def walk(o, where, living):
        if isinstance(o, dict):
            if 'discovery' in o: note(o['discovery'], where + '.discovery', living)
            for k, v in o.items():
                if k != 'discovery': walk(v, '%s.%s' % (where, k), living)
        elif isinstance(o, list):
            for i, v in enumerate(o): walk(v, '%s[%d]' % (where, i), living)

    for p in (pdoc or {}).get('people') or []:
        if isinstance(p, dict):
            walk(p, p.get('id') or '?', bool(p.get('isLiving') or p.get('living')))
    for pl in (ldoc or {}).get('places') or []:
        if isinstance(pl, dict): walk(pl, 'places.json %s' % pl.get('id'), False)
    cpath = os.path.join(ddir, 'discoveries.json')
    if os.path.exists(cpath):
        try:
            with open(cpath, encoding='utf-8') as f: doc = json.load(f)
        except ValueError as e:
            errors.append('data/discoveries.json is not valid JSON: %s' % e)
            doc = None
        if doc is not None:
            c = check_file(doc, 'discoveriesFile', 'data/discoveries.json')
            errors.extend(c.errors); warnings.extend(c.warnings)
            for i, d in enumerate(doc.get('discoveries') or [] if isinstance(doc, dict) else []):
                note(d, 'data/discoveries.json discoveries[%d]' % i, shape=False)
    for where, t in texts:
        if any(ch in t for ch in DASHES):
            warnings.append('%s has a long dash; the site\'s house style does not use them (use a comma, a colon or a full stop)' % where)
    return errors, warnings


def local_page(href):
    """The file a link points at on this site, or None for a link elsewhere or to a place on the same page."""
    if not href or re.match(r'^([a-z][a-z0-9+.-]*:|//|#)', href, re.I): return None
    return href.split('#')[0].split('?')[0] or None


def check_settings_refs(site, cfg, by):
    """The settings against the data and the site's files: every person the settings name exists, and every page
    the navigation bar links to will be there. A wrong id here does not fail loudly in the browser (the tree just
    has no sides, Stuart no anchors), so it stops the build instead."""
    errors, warnings = [], []
    made = {v for k, v in cfg['_pages'].items() if k != 'home' and v}
    off = {PAGE: k for k, PAGE in (('tree', 'family-tree.html'), ('map', 'map.html'), ('ask', 'ask.html')) if not cfg['_pages'].get(k)}

    def exists(f):
        return f in made or os.path.exists(os.path.join(site, f))

    for i, it in enumerate(cfg.get('nav') or []):
        f = local_page((it or {}).get('href'))
        if f and not exists(f):
            if f in off: errors.append('nav[%d] links to %s, but pages.%s is off' % (i, f, off[f]))
            else: errors.append('nav[%d] links to %s, which the site does not have' % (i, f))
    if not os.path.exists(os.path.join(site, cfg['_pages']['home'])):
        errors.append('pages.home is %s, which the site does not have' % cfg['_pages']['home'])

    def person(pid, where):
        if pid and pid not in by: errors.append('%s: no one with the id %s in people.json' % (where, pid))

    tree, mp, st = cfg.get('tree') or {}, cfg.get('map') or {}, cfg.get('stuart') or {}
    sides = tree.get('sides') or {}
    person(sides.get('left'), 'tree.sides.left')
    person(sides.get('right'), 'tree.sides.right')
    person(tree.get('rootPersonId'), 'tree.rootPersonId')
    person(tree.get('kinAnchor'), 'tree.kinAnchor')
    for k, v in (tree.get('suspectedRelatives') or {}).items():
        person(k, 'tree.suspectedRelatives')
        person(v, 'tree.suspectedRelatives.%s' % k)
    hidden = set(tree.get('hiddenRegions') or [])
    for k, v in ((mp.get('associates') or {}).get('people') or {}).items():
        person(k, 'map.associates.people')
        person(v, 'map.associates.people.%s' % k)
        if k in by and by[k].get('region') not in hidden:
            errors.append('map.associates.people: %s must be in a hidden region (tree.hiddenRegions), so the tree does not draw a business associate as family' % k)
        if k in (tree.get('suspectedRelatives') or {}):
            errors.append('map.associates.people: %s is also a suspected relative; a person is one or the other' % k)
    for i, a in enumerate(st.get('anchors') or []):
        person(a.get('id'), 'stuart.anchors[%d]' % i)
    for i, a in enumerate(mp.get('kinAnchors') or []):
        person(a.get('id'), 'map.kinAnchors[%d]' % i)
    for i, fam in enumerate(mp.get('families') or []):
        for r in fam.get('roots') or []: person(r, 'map.families[%d].roots' % i)
    for i, b in enumerate(mp.get('branches') or []):
        for r in b.get('people') or []: person(r, 'map.branches[%d].people' % i)
    # "Show side" (docs/sides.md): a wrong id would only make a side smaller in the browser, so it stops the build
    sd = cfg.get('sides') if isinstance(cfg.get('sides'), dict) else {}
    seen = set()
    for i, row in enumerate(sd.get('list') if isinstance(sd.get('list'), list) else []):
        if not isinstance(row, dict): continue
        sid = row.get('id')
        if sid in seen: errors.append('sides.list[%d]: the id %s is used by more than one side' % (i, sid))
        seen.add(sid)
        if isinstance(sid, str) and (sid == 'all' or sid.startswith('my-')):
            errors.append('sides.list[%d]: the id %s is kept for the engine (all, and my-father, my-mother for a visitor)' % (i, sid))
        if not (row.get('roots') or row.get('include')):
            errors.append('sides.list[%d]: a side needs at least one person in roots' % i)
        for k in ('roots', 'include', 'exclude'):
            for r in row.get(k) if isinstance(row.get(k), list) else []: person(r, 'sides.list[%d].%s' % (i, k))
    for pg in sd.get('pages') if isinstance(sd.get('pages'), list) else []:
        if pg not in ('tree', 'map', 'timeline'):
            errors.append('sides.pages: %s is not a page "Show side" works on (tree, map, timeline)' % pg)
    if sd.get('enabled') is True and not seen and not [f for f in mp.get('families') or [] if f.get('id') != 'both' and len(f.get('roots') or []) == 1]:
        warnings.append('sides.enabled is on, but there is no sides.list and no family with one root in map.families: '
                        'only the father\'s and mother\'s side of the person the tree is about can be offered')

    # pages the settings mention: a missing one only makes Stuart or the map a little less useful
    named = [('stuart.pages', p) for p in st.get('pages') or []] + [('stuart.generalPages', p) for p in st.get('generalPages') or []]
    if (st.get('stories') or {}).get('page'): named.append(('stuart.stories.page', st['stories']['page']))
    for i, b in enumerate(mp.get('branches') or []):
        named += [('map.branches[%d].pages' % i, p) for p in b.get('pages') or []]
    named += [('widget.exclude', p) for p in (cfg.get('widget') or {}).get('exclude') or []]
    named += [('widget.pages', p) for p in ((cfg.get('widget') or {}).get('pages') or {})]
    named += [('process.exclude', p) for p in (cfg.get('process') or {}).get('exclude') or []]
    for where, f in named:
        f2 = local_page(f)
        if f2 and not exists(f2): warnings.append('%s: %s is not in the site' % (where, f))
    warnings += check_links_to_off_pages(site, cfg)
    return errors, warnings


def check_config(cfg):
    errors, warnings = [], []
    root = schema('site-config.schema.json')
    c = Checker(root)
    c.check(cfg['_raw'], root, 'site.config.json')
    pages = cfg['_raw'].get('pages')
    if isinstance(pages, dict) and pages.get('home') is False:
        errors.append('site.config.json.pages.home: the home page cannot be turned off')
    return {'errors': c.errors + errors, 'warnings': c.warnings + warnings}


def check_links_to_off_pages(site, cfg):
    """Warnings for the site's own pages that link to a page that is switched off. The navigation bar is rebuilt without
    the link, and a link in the page's own words is shown as plain text, so nothing leads to a page that is not there."""
    off = cfg.get('_off_files') or {}
    if not off: return []
    out = []
    names = sorted(n for n in os.listdir(site) if n.endswith('.html'))
    for name in names:
        try:
            with open(os.path.join(site, name), encoding='utf-8') as f: text = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        text = re.sub(r'<nav\b[^>]*\bmain-nav\b.*?</nav>', '', text, flags=re.S)       # the bar is rebuilt from "nav"
        for href in sorted(set(re.findall(r'href="([^"#?]+)', text))):
            if href in off:
                if off[href] == 'classicTree':
                    out.append('%s links to %s, the older family tree, which is hidden for now. The build shows that link as plain text. Set tree.showClassic to true to publish it again' % (name, href))
                else:
                    out.append('%s links to %s, but pages.%s is turned off. The build shows that link as plain text' % (name, href, off[href]))
    return out


def check_features(site, cfg):
    """The settings of the optional features that need more than the schema (private access, visitor identity)."""
    import access, heritage, stories
    errors, warnings = access.check(cfg, site)
    e2, w2 = heritage.check(cfg)
    errors, warnings = errors + e2, warnings + w2
    e3, w3 = stories.validate_pages(site, cfg)          # pages marked as stories or branches in nav
    errors, warnings = errors + e3, warnings + w3
    ps = (cfg.get('pages') or {}).get('settings')
    av = ps.get('avatar') if isinstance(ps, dict) else None
    if isinstance(av, str) and av.strip().lower() not in ('', 'edward', 'gear', 'none') and not stories.site_picture(site, av.strip()):
        warnings.append('pages.settings.avatar: %s is not a picture in the site or an https address; the bar shows the plain gear' % av)
    return {'errors': errors, 'warnings': warnings}


def main(argv=None):
    sys.path.insert(0, HERE)
    import sitecfg
    ap = argparse.ArgumentParser(description="Check a site's data and settings.")
    ap.add_argument('--site', default='.')
    ap.add_argument('--quiet', action='store_true', help='print errors only')
    args = ap.parse_args(argv)
    cfg = sitecfg.load(os.path.abspath(args.site))
    a = check_config(cfg)
    b = validate_site(os.path.abspath(args.site), cfg)
    f = check_features(os.path.abspath(args.site), cfg)
    errs, warns = a['errors'] + b['errors'] + f['errors'], a['warnings'] + b['warnings'] + f['warnings']
    if not args.quiet:
        for w in warns: print('warning:', w)
    for e in errs: print('error:', e)
    print('%d error%s, %d warning%s' % (len(errs), '' if len(errs) == 1 else 's', len(warns), '' if len(warns) == 1 else 's'))
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
