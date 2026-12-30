"""Archival media: one table of the site's archival pictures, and the rules for highlights.

Every archival picture (a census page, a certificate, a passenger list, a clipping, a letter, a map, a portrait) is one
asset, keyed by its file path. The table is built here, at build time, from what the site's data already holds:

    people.json   person.media[]                       (the same file on several people is one asset)
                  person.voyages[].recordCrops         (images/records/<name>)
                  person.occupations[].evidence[].image (its file only; its highlight stays with the occupation)
    sources.json  a source's file
    assets.json   optional: one entry per asset, every field but id and file optional, highlights

A field in assets.json wins over what is derived. A picture with no entry in assets.json still has an asset, made from
what exists, so nothing has to be migrated. Nothing is made up: a field with no value is left out.

Highlights: a region on the clean file (asset.file), in fractions of its width and height. Only highlights marked
"verified" are drawn for visitors; unchecked and disputed ones are listed in the build's review report, never drawn.
A highlight that supports a living person, or a person the tree does not show, is held back too. The original scan is
never changed: highlights are data, drawn over the picture.

The same rules, for the browser, are in engine/media-viewer.js (it only draws what the build passes on). The list of
page patterns that make a picture archival is engine/media-selectors.json, read here and by the browser script.
See docs/archival-media.md. No dependencies.
"""
import json, os, re, subprocess, unicodedata
from urllib.parse import unquote

ID = re.compile(r'^[a-z0-9][a-z0-9-]*$')
DATE = re.compile(r'^\d{4}(-\d{2}(-\d{2})?)?$')
TYPES = ('photo', 'document', 'clipping', 'map', 'other')
VERIFICATION = ('unchecked', 'verified', 'disputed')
BAKED_NAME = re.compile(r'highlight|boxed', re.I)      # the two names the research bots gave a picture with boxes painted in
# A region marks the evidence, never the page. One whose bounding box covers this share of the picture or more is not
# drawn anywhere (the viewer, a picture in a page, an occupation's evidence), and the build says so. A site may set its
# own share in media.highlightMaxArea. The browser's copy of the rule is FamilyHighlights.tooBig in engine/media-viewer.js.
HIGHLIGHT_MAX_AREA = 0.85
MAX_REGIONS = 8                 # more boxes than this on one picture is a wall of boxes: the build warns
HIGHLIGHT_STYLES = ('marker', 'gold')     # media.highlightStyle; the first is the default. The colours are in engine/media-viewer.css
IMAGE = re.compile(r'\.(jpe?g|png|gif|webp|avif|tiff?|bmp)$', re.I)       # a PDF or a page is not a picture a region can sit on
RESEARCH_ONLY = ('highlightsNeeded', 'highlightNote', 'recordType')        # for the researcher and the build's report, never sent to the browser
RECORD_TYPES = ('census', 'manifest', 'register', 'certificate', 'service', 'directory', 'newspaper', 'memorial', 'papers', 'photo', 'other')
HERE = os.path.dirname(os.path.abspath(__file__))
SELECTORS_FILE = os.path.join(os.path.dirname(HERE), 'engine', 'media-selectors.json')
# the fields an assets.json entry, a media entry and the browser share; _de and the like ride along with each
TEXT = ('title', 'description', 'dateDisplay', 'place', 'transcription', 'translation', 'establishes', 'significance', 'alt', 'caption')


def norm(path):
    """The key of an asset: the path as the site writes it, without ./, a query or a fragment, and decoded."""
    p = unquote(str(path or '').split('#')[0].split('?')[0]).strip().replace('\\', '/')
    while p.startswith('./'): p = p[2:]
    return p


def selectors():
    """The page patterns that make a picture archival (engine/media-selectors.json): the one list."""
    with open(SELECTORS_FILE, encoding='utf-8') as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith('$')}


def settings(cfg):
    """True when the site has turned the viewer on (media.viewer). Off unless set."""
    return bool(((cfg or {}).get('media') or {}).get('viewer') is True)


def _load(site, cfg, name):
    p = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', name)
    if not os.path.exists(p): return None
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def _shown(person, cfg):
    """Whether the tree shows this person (the same rule the tree, stories and the visitor picker use)."""
    tree = cfg.get('tree') or {}
    hidden, keep = set(tree.get('hiddenRegions') or []), tree.get('suspectedRelatives') or {}
    if not person or person.get('placeholder'): return False
    return person.get('region') not in hidden or person.get('id') in keep


def _lang_fields(src, dst, field):
    """Copy field and its language variants (field_de) from src to dst where dst has none."""
    for k, v in src.items():
        if (k == field or k.startswith(field + '_')) and v not in (None, '', []) and k not in dst:
            dst[k] = v


def derive(site, cfg, people=None, sources=None, assets_doc=None):
    """The asset table: {key: asset}, in the order the assets were first met. Reads the data files when not given."""
    people = people if people is not None else ((_load(site, cfg, 'people.json') or {}).get('people') or [])
    sources = sources if sources is not None else ((_load(site, cfg, 'sources.json') or {}).get('sources') or [])
    if assets_doc is None:
        try: assets_doc = _load(site, cfg, 'assets.json')
        except ValueError: assets_doc = None
    table = {}

    def asset(f):
        k = norm(f)
        if not k: return None
        if k not in table:
            table[k] = {'file': k, 'personIds': [], 'sourceIds': []}
        return table[k]

    def add_unique(a, key, v):
        if v and v not in a[key]: a[key].append(v)

    for p in people:
        if not isinstance(p, dict) or not p.get('id'): continue
        for m in p.get('media') or []:
            if not isinstance(m, dict) or not m.get('file'): continue
            a = asset(m['file'])
            add_unique(a, 'personIds', p['id'])
            add_unique(a, 'sourceIds', m.get('sourceId'))
            for k in ('thumb', 'original', 'pdf'):
                if m.get(k) and k not in a: a[k] = norm(m[k])
            mt = {'portrait': 'photo'}.get(m.get('type'), m.get('type'))      # a portrait is a photograph: no highlights on it
            if mt in TYPES and 'type' not in a: a['type'] = mt
            # a media entry's caption is the title a visitor reads, its summary is what it shows
            for src, dst in (('caption', 'title'), ('summary', 'description'), ('alt', 'alt'), ('transcription', 'transcription'), ('translation', 'translation')):
                for k, v in m.items():
                    if (k == src or k.startswith(src + '_')) and isinstance(v, str) and v.strip():
                        dk = dst + k[len(src):]
                        if dk not in a: a[dk] = v
        for v in p.get('voyages') or []:
            for c in (v or {}).get('recordCrops') or []:
                name = c if isinstance(c, str) else (c or {}).get('file')
                if not name: continue
                a = asset(name if '/' in name else 'images/records/' + name)
                add_unique(a, 'personIds', p['id'])
                add_unique(a, 'sourceIds', (v or {}).get('sourceId'))
                a.setdefault('type', 'document')
        for o in p.get('occupations') or []:
            for e in (o or {}).get('evidence') or []:
                im = (e or {}).get('image') or {}
                if not im.get('file'): continue
                a = asset(im['file'])
                add_unique(a, 'personIds', p['id'])
                add_unique(a, 'sourceIds', e.get('sourceId'))
                if im.get('alt') and 'alt' not in a: a['alt'] = im['alt']
    for s in sources:
        if not isinstance(s, dict) or not s.get('file') or not s.get('id'): continue
        if re.match(r'^[a-z]+:', s['file'], re.I): continue
        a = asset(s['file'])
        add_unique(a, 'sourceIds', s['id'])
        if s.get('title') and 'title' not in a: a['title'] = s['title']
        if s.get('date') and 'date' not in a and DATE.match(str(s['date'])): a['date'] = s['date']
    # what the site wrote about an asset wins
    for e in (assets_doc or {}).get('assets') or []:
        if not isinstance(e, dict) or not e.get('file'): continue
        a = asset(e['file'])
        for k, v in e.items():
            if k in ('personIds', 'sourceIds'):
                for x in v or []: add_unique(a, k, x)
            elif k == 'file':
                continue
            elif v not in (None, ''):
                a[k] = v
    for k, a in table.items():
        if 'bakedHighlight' not in a and BAKED_NAME.search(os.path.basename(k)):
            a['bakedHighlight'] = True          # the name says the boxes are in the pixels; assets.json can say false
        if not a.get('id'):
            a['id'] = re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', os.path.splitext(k)[0].lower())).strip('-')[:80] or 'asset'
    return table


def check(site, cfg, by_person=None, source_ids=None, places=None, on_base=None):
    """(errors, warnings). data/assets.json is checked when the site has one; the rules for regions (region_warnings)
    are checked on every site, with or without that file. on_base is an optional set of site-relative paths already
    on the merge base (for tests); when omitted, git is asked."""
    try:
        doc = _load(site, cfg, 'assets.json')
    except ValueError as e:
        return ['data/assets.json is not valid JSON: %s' % e], []
    errors, warnings = check_assets_file(site, doc, by_person, source_ids, places) if doc is not None else ([], [])
    if by_person is None:
        by_person = {p['id']: p for p in (_load(site, cfg, 'people.json') or {}).get('people') or [] if isinstance(p, dict) and p.get('id')}
    warnings += region_warnings(site, cfg, by_person, doc)
    report = review(site, cfg)
    if highlights_on(cfg):                  # a site with highlights switched off is not asked for regions
        missing = missing_warning(report)
        if missing: warnings.append(missing)
    warnings += baked_warnings(site, report, on_base=on_base)
    return errors, warnings


def _git(cwd, *args):
    """stdout of git in cwd, stripped, or None when git cannot say."""
    try:
        p = subprocess.run(['git', '-C', cwd] + list(args), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return (p.stdout or '').strip()


def git_toplevel(site):
    """The git repository that holds this site folder, or None if the site is not in a tracked repo.

    A temporary test folder, even one created inside a checkout, is ignored: the site's
    site.config.json has to be a tracked file.
    """
    top = _git(site, 'rev-parse', '--show-toplevel')
    if not top:
        return None
    top = os.path.abspath(top)
    rel = os.path.relpath(os.path.join(os.path.abspath(site), 'site.config.json'), top).replace('\\', '/')
    if rel.startswith('..'):
        return None
    if _git(top, 'ls-files', '--error-unmatch', rel) is None:
        return None
    return top


def merge_base(site, env=None):
    """The merge-base commit of this site with main (or GITHUB_BASE_REF), or None if git cannot say.

    FSE_MEDIA_BASE, when set, is used as the commit itself (for a CI job that already knows the base).
    A build on main has HEAD as the merge base, so no file is new.
    """
    env = os.environ if env is None else env
    pinned = (env.get('FSE_MEDIA_BASE') or '').strip()
    if pinned:
        return pinned
    top = git_toplevel(site)
    if not top:
        return None
    refs, seen = [], set()
    base_ref = (env.get('GITHUB_BASE_REF') or '').strip()
    if base_ref:
        refs.extend([base_ref, 'origin/' + base_ref])
    refs.extend(['main', 'origin/main', 'master', 'origin/master'])
    for ref in refs:
        if not ref or ref in seen:
            continue
        seen.add(ref)
        sha = _git(top, 'merge-base', 'HEAD', ref)
        if sha:
            return sha
    return None


def path_on_commit(top, commit, relpath):
    """True when relpath (from the repository root) exists in the tree at commit."""
    if not top or not commit or not relpath or relpath.startswith('/'):
        return False
    try:
        p = subprocess.run(['git', '-C', top, 'cat-file', '-e', '%s:%s' % (commit, relpath)],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0


def paths_on_base(site, paths, on_base=None, env=None):
    """Which of the site-relative paths already existed at the merge base.

    on_base, when a set, is that answer (for tests). When it is None, git is asked.
    When git cannot say, returns None (unknown, not 'none of them').
    """
    if on_base is not None:
        return set(on_base)
    top = git_toplevel(site)
    base = merge_base(site, env=env)
    if not top or not base:
        return None
    present, site_abs = set(), os.path.abspath(site)
    for path in paths:
        abs_file = os.path.normpath(os.path.join(site_abs, path))
        try:
            rel = os.path.relpath(abs_file, top).replace('\\', '/')
        except ValueError:
            continue
        if rel.startswith('..'):
            continue
        if path_on_commit(top, base, rel):
            present.add(path)
    return present


def baked_warnings(site, report, on_base=None, env=None):
    """A warning for each baked image that is not already on the merge base. Never an error.

    Existing baked images keep working and are listed in the report as needing a clean original.
    When the merge base cannot be found, nothing is warned, so a live site on main, or a folder
    that is not a git repository, is not treated as if every baked file were new.
    """
    items = (report or {}).get('bakedFiles') or []
    if not items:
        return []
    paths = [i.get('file') for i in items if i.get('file')]
    present = paths_on_base(site, paths, on_base=on_base, env=env)
    if present is None:
        return []
    warnings = []
    for i in items:
        f = i.get('file') or ''
        if not f or f in present:
            continue
        aid = i.get('asset') or f
        warnings.append('media: %s  %s  is a new painted image, clean original required' % (aid, f))
    return warnings


def fold(s):
    """Words for comparing: lower case, accents folded (Müller and Muller, Moreau and Moréau are the same word),
    everything that is not a letter or a digit turned into a space."""
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower().replace('ß', 'ss')
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def edit_distance(a, b, most=3):
    """How many single letters must change, be added or be taken out to turn a into b; stops counting above `most`."""
    if abs(len(a) - len(b)) > most: return most + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        new = [i]
        for j, cb in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (ca != cb)))
        if min(new) > most: return most + 1
        row = new
    return row[-1]


def loosely(a, b):
    """True when two words are the same name read a little differently: case and accents do not count, and a word of
    five letters or more may be one letter out, one of nine or more two (Hartley and Hartly, Pemberton and Pembertan).
    Shorter words must match exactly, or every short word would match every other. For the research tools, which
    compare what a page says with what OCR or a clerk made of it; nothing a visitor sees is decided by this."""
    a, b = fold(a).replace(' ', ''), fold(b).replace(' ', '')
    if not a or not b: return False
    if a == b: return True
    n = min(len(a), len(b))
    allowed = 2 if n >= 9 else 1 if n >= 5 else 0
    return allowed > 0 and edit_distance(a, b, allowed) <= allowed


# The kind of record a picture is, for the missing highlights report (it groups by this) and for the researcher, who
# works through one kind at a time. An asset may say its own (recordType). Otherwise it is a guess from the type of the
# asset and of its source, then from its title and file name: good enough to group a list, never used to decide what a
# visitor sees. The first match wins, so the order matters (a "burial register" is a register, not a memorial).
RECORD_WORDS = (
    ('photo', ('photo', 'photograph', 'portrait', 'snapshot', 'postcard')),
    ('census', ('census', 'enumeration', '1939 register', 'population schedule')),
    ('manifest', ('manifest', 'passenger', 'ship list', 'ships list', 'arrival', 'emigration', 'immigration', 'crew list')),
    ('newspaper', ('newspaper', 'clipping', 'obituary', 'gazette', 'article', 'press')),
    ('directory', ('directory', 'electoral', 'voter', 'almanac', 'phone book', 'telephone book', 'address book')),
    ('service', ('military', 'draft', 'service record', 'army', 'navy', 'regiment', 'enlistment', 'muster', 'war', 'pension', 'medal')),
    ('register', ('register', 'parish', 'baptism', 'christening', 'burial', 'civil record', 'civil registration', 'stato civile', 'index', 'calendar', 'roll', 'ledger')),
    ('certificate', ('certificate', 'vital record', 'licence', 'license')),
    ('memorial', ('memorial', 'grave', 'headstone', 'gravestone', 'tombstone', 'cemetery', 'monument', 'plaque')),
    ('papers', ('letter', 'will', 'probate', 'deed', 'passport', 'naturalisation', 'naturalization', 'diary', 'family document', 'papers', 'correspondence', 'contract', 'petition', 'bible')),
)


def _record_words(text):
    t = ' %s ' % fold(text)
    for kind, words in RECORD_WORDS:
        if any(' %s ' % w in t or ' %ss ' % w in t for w in words): return kind
    return None


def record_type(asset, sources=None):
    """One of RECORD_TYPES for an asset: what it says (recordType), else the guess described above, else 'other'."""
    own = asset.get('recordType')
    if own in RECORD_TYPES: return own
    t = asset.get('type')
    if t == 'photo': return 'photo'
    if t == 'clipping': return 'newspaper'
    for sid in asset.get('sourceIds') or []:
        kind = _record_words(((sources or {}).get(sid) or {}).get('type'))
        if kind: return kind
    if t == 'map': return 'other'
    for text in (asset.get('title'), os.path.splitext(os.path.basename(asset.get('file') or ''))[0]):
        kind = _record_words(text)
        if kind and (kind != 'photo' or not t): return kind       # a document called "photograph of the register" is still a document
    return 'other'


def is_photo(asset, sources=None):
    """A photograph never has regions (rule: never on an ordinary photograph), so it is never missing any."""
    return record_type(asset, sources) == 'photo'


def marks_a_person(h, asset, by_person):
    """True when a region is evidence about a person: it says which field or claim of a person it supports, or its
    words (label, transcription) hold the surname of someone the picture is attached to. Such a region names the
    person in supports.personId, so the site can hold it back when that person is living or hidden."""
    sup = h.get('supports') if isinstance(h.get('supports'), dict) else {}
    if sup.get('field') or sup.get('claim'): return True
    words = ' %s ' % fold(' '.join(str(v) for k, v in h.items() if isinstance(v, str) and (k.split('_')[0] in ('label', 'transcription'))))
    for pid in asset.get('personIds') or []:
        p = (by_person or {}).get(pid) or {}
        names = [p.get('surname')] + [str(p.get('displayName') or '').split(' ')[-1]]
        if any(n and len(fold(n)) > 2 and ' %s ' % fold(n) in words for n in names): return True
    return False


def pct(a):
    """A share of the picture as a whole percentage, for a message."""
    return '%d%%' % round(a * 100)


def region_warnings(site, cfg, by_person, assets_doc=None):
    """What the build says about regions, on every site: the asset table as derived (so a site with no assets.json is
    looked at too) and the box on an occupation's evidence. Warnings only; none of these stops a build."""
    out, limit = [], max_area(cfg)
    own = ((cfg or {}).get('media') or {}).get('highlightMaxArea')
    if own is not None and max_area({'media': {'highlightMaxArea': own}}) != own:
        out.append('media.highlightMaxArea: %r is not a number above 0 and up to 1, so the engine\'s own limit (%s) is used' % (own, HIGHLIGHT_MAX_AREA))
    look = ((cfg or {}).get('media') or {}).get('highlightStyle')
    if look is not None and look not in HIGHLIGHT_STYLES:
        out.append('media.highlightStyle: %r is not a look the engine has (%s), so %s is used' % (look, ', '.join(HIGHLIGHT_STYLES), HIGHLIGHT_STYLES[0]))
    try: table = derive(site, cfg, list(by_person.values()), None, assets_doc if assets_doc is not None else {})
    except (OSError, ValueError): return out          # a data file that cannot be read: the build's own checks say so
    for k, a in table.items():
        hs = [h for h in a.get('highlights') or [] if isinstance(h, dict)]
        where = 'assets.json %s' % a.get('id')
        for h in hs:
            area = region_area(h.get('region'))
            if area is not None and too_large(h['region'], limit):
                out.append('%s.highlights.%s: the region covers %s of the picture (the limit is %s), so it is not drawn. '
                           'A region marks the evidence, never the page' % (where, h.get('id'), pct(area), pct(limit)))
            sup = h.get('supports') if isinstance(h.get('supports'), dict) else {}
            if not sup.get('personId') and marks_a_person(h, a, by_person):
                out.append('%s.highlights.%s: marks a person but does not say who. A region that marks a person names them in supports.personId' % (where, h.get('id')))
        if len(hs) > MAX_REGIONS:
            out.append('%s: %d regions on one picture (more than %d is hard to read). Keep the lines the site cites' % (where, len(hs), MAX_REGIONS))
        if hs and a.get('type') == 'photo':
            out.append('%s: a photograph has no regions (its type is photo), so its %d %s not drawn' % (where, len(hs), 'is' if len(hs) == 1 else 'are'))
        if hs and a.get('highlightsNeeded') is False:
            out.append('%s: says it needs no regions (highlightsNeeded is false) but has %d. Take out one or the other' % (where, len(hs)))
        living = [pid for pid in a.get('personIds') or [] if (by_person.get(pid) or {}).get('isLiving')]
        if hs and living:
            out.append('%s: has regions, and the record is attached to a living person (%s). No region is added on a record about a living person' % (where, ', '.join(living)))
    for pid, p in by_person.items():
        for i, o in enumerate(p.get('occupations') or []):
            for j, e in enumerate((o or {}).get('evidence') or []):
                im = e.get('image') if isinstance(e, dict) else None
                hl = im.get('highlight') if isinstance(im, dict) else None
                if not isinstance(hl, dict) or not im.get('file'): continue
                rg = dict(hl, type='rect')
                area = region_area(rg)
                if area is not None and too_large(rg, limit):
                    aid = (table.get(norm(im['file'])) or {}).get('id') or norm(im['file'])
                    out.append('%s.occupations[%d].evidence[%d].image.highlight (asset %s): the box covers %s of the picture (the limit is %s), so it is not drawn. '
                               'A box marks the evidence, never the page' % (pid, i, j, aid, pct(area), pct(limit)))
    return out


def check_assets_file(site, doc, by_person=None, source_ids=None, places=None):
    """(errors, warnings) for data/assets.json itself: its shape, its ids and files, and what its entries point at."""
    errors, warnings = [], []
    import validate
    root = validate.schema('family-data.schema.json')
    c = validate.Checker(root)
    c.check(doc, root['$defs']['assetsFile'], 'assets.json')
    errors += c.errors
    warnings += c.warnings
    seen_ids, seen_files = {}, {}
    for i, a in enumerate(doc.get('assets') or []):
        if not isinstance(a, dict): continue
        where = 'assets.json %s' % (a.get('id') or '[%d]' % i)
        if a.get('id'):
            if a['id'] in seen_ids: errors.append('%s: the id is used twice' % where)
            seen_ids[a['id']] = True
        f = norm(a.get('file'))
        hs = a.get('highlights') or []
        if not f:
            if hs: errors.append('%s: has highlights but no file to measure them on' % where)
            continue
        if f in seen_files: errors.append('%s: %s is already the file of %s' % (where, f, seen_files[f]))
        seen_files[f] = a.get('id')
        on_disk = re.match(r'^https?://', f) or os.path.exists(os.path.join(site, f))
        if not on_disk:
            (errors if hs else warnings).append('%s: %s is not in the site%s' % (where, f, ' (its highlights have nothing to sit on)' if hs else ''))
        for k in ('thumb', 'original', 'pdf'):
            if a.get(k) and not re.match(r'^https?://', a[k]) and not os.path.exists(os.path.join(site, norm(a[k]))):
                warnings.append('%s.%s: %s is not in the site' % (where, k, a[k]))
        rp = str(a.get('replaces') or '').strip()
        if rp:
            if norm(rp) == f: errors.append('%s.replaces: a file cannot replace itself' % where)
            elif not re.match(r'^[0-9a-f]{10}$', rp) and not os.path.exists(os.path.join(site, norm(rp))):
                warnings.append('%s.replaces: %s is not in the site and is not a 10 character content hash, so the timeline cannot keep its identity' % (where, rp))
        for pid in a.get('personIds') or []:
            if by_person is not None and pid not in by_person: errors.append('%s.personIds: no one with the id %s' % (where, pid))
        for sid in a.get('sourceIds') or []:
            if source_ids is not None and sid not in source_ids: errors.append('%s.sourceIds: %s is not in sources.json' % (where, sid))
        if a.get('placeId') and places is not None and a['placeId'] not in places:
            warnings.append('%s.placeId: %s is not in places.json' % (where, a['placeId']))
        if a.get('highlightsNeeded') is False and not str(a.get('highlightNote') or '').strip():
            errors.append('%s: highlightsNeeded is false, so highlightNote must say why (for example "single entry certificate")' % where)
        if a.get('bakedHighlight') and hs:
            warnings.append('%s: the boxes are already in the pixels (bakedHighlight), so its overlay highlights would be drawn twice; they are not drawn' % where)
        hids = set()
        for j, h in enumerate(hs):
            if not isinstance(h, dict): continue
            hw = '%s.highlights.%s' % (where, h.get('id') or j)
            if h.get('id') in hids: errors.append('%s: the highlight id is used twice' % hw)
            hids.add(h.get('id'))
            msg = region_problem(h.get('region'))
            if msg: errors.append('%s.region: %s' % (hw, msg))
            sup = h.get('supports') or {}
            if sup.get('personId') and by_person is not None and sup['personId'] not in by_person:
                errors.append('%s.supports.personId: no one with the id %s' % (hw, sup['personId']))
            if sup.get('sourceId') and source_ids is not None and sup['sourceId'] not in source_ids:
                errors.append('%s.supports.sourceId: %s is not in sources.json' % (hw, sup['sourceId']))
            if h.get('verification') == 'verified' and not (str(h.get('verifiedBy') or '').strip() and str(h.get('method') or '').strip()):
                errors.append('%s: verified needs verifiedBy and method (who checked it, and how)' % hw)
    for f, t in (doc.get('thumbs') or {}).items():          # for the Photos page (tools/make-thumbs.py)
        for x in (f, t):
            if isinstance(x, str) and not os.path.exists(os.path.join(site, norm(x))): warnings.append('assets.json thumbs: %s is not in the site' % x)
    return errors, warnings


def region_area(r):
    """The share of the picture a region's bounding box covers (0 to 1), or None for a region that is not usable."""
    if region_problem(r): return None
    if r['type'] == 'rect': return r['w'] * r['h']
    xs, ys = [p[0] for p in r['points']], [p[1] for p in r['points']]
    return (max(xs) - min(xs)) * (max(ys) - min(ys))


def max_area(cfg):
    """The size cap for this site: media.highlightMaxArea when it is a number above 0 and up to 1, else the engine's."""
    v = ((cfg or {}).get('media') or {}).get('highlightMaxArea')
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 1 else HIGHLIGHT_MAX_AREA


def browser_highlights(cfg):
    """What the browser needs to know about highlights that is not the engine's default (FamilySite.highlights): empty
    for a site that sets none of the highlight settings, so its settings file is as it was."""
    out = {}
    if max_area(cfg) != HIGHLIGHT_MAX_AREA: out['maxArea'] = max_area(cfg)
    if highlight_style(cfg) != HIGHLIGHT_STYLES[0]: out['style'] = highlight_style(cfg)
    if not highlights_on(cfg): out['off'] = True
    return out


def highlight_style(cfg):
    """How a highlight looks on this site: media.highlightStyle when it is one the engine has, else the first (marker)."""
    v = ((cfg or {}).get('media') or {}).get('highlightStyle')
    return v if v in HIGHLIGHT_STYLES else HIGHLIGHT_STYLES[0]


def too_large(r, limit=HIGHLIGHT_MAX_AREA):
    """True for a region that covers so much of the picture that it marks the page, not the evidence. Never drawn."""
    a = region_area(r)
    return a is not None and a >= limit - 1e-9


def highlights_on(cfg):
    """False only when the owner has switched every highlight off (media.highlights: false). Then no region is drawn
    anywhere (the viewer, a picture in a page, an occupation's evidence), the Highlights button and the row on the
    Settings page are not shown, and the build does not ask for regions. The browser's side is FamilyHighlights.enabled."""
    return ((cfg or {}).get('media') or {}).get('highlights') is not False


def region_problem(r):
    """Why a region is not usable, or None."""
    if not isinstance(r, dict): return 'missing'
    if r.get('type') == 'rect':
        vals = [r.get(k) for k in ('x', 'y', 'w', 'h')]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals): return 'a rect needs x, y, w and h'
        x, y, w, h = vals
        if min(x, y) < 0 or w <= 0 or h <= 0: return 'x and y must be 0 or more, w and h more than 0'
        if x + w > 1.0001 or y + h > 1.0001: return 'runs off the picture (x + w and y + h must be 1 or less)'
        return None
    if r.get('type') == 'polygon':
        pts = r.get('points')
        if not isinstance(pts, list) or len(pts) < 3: return 'a polygon needs at least three points'
        for pt in pts:
            if not (isinstance(pt, list) and len(pt) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in pt)):
                return 'every point must be [x, y], each between 0 and 1'
        return None
    return 'type must be rect or polygon'


def index(site, cfg, table=None):
    """{path: asset id} for every file, thumbnail and original in the table: how a page's picture is matched to its asset."""
    table = table if table is not None else derive(site, cfg)
    out = {k: a['id'] for k, a in table.items()}           # a file that is an asset of its own is that asset
    for k, a in table.items():
        for p in (a.get('thumb'), a.get('original')):
            if p and norm(p) not in out: out[norm(p)] = a['id']
    return out


# ------------------------------------------------------------------ what the browser is given
def _years(p):
    """{born, died}: the four-digit years only, for a person who is not living."""
    def year(ev):
        m = re.search(r'\d{4}', str((ev or {}).get('date') or (ev or {}).get('display') or ''))
        return m.group(0) if m else ''
    return {k: v for k, v in (('born', year(p.get('birth'))), ('died', year(p.get('death')))) if v}


def public(site, cfg, table=None):
    """The table as the browser receives it (media-assets.json): only the people the tree shows (a living person by
    name only), only verified highlights that support no living and no hidden person, and nothing for a baked image.
    Returns (assets for the browser, report). The report lists what is held back, for the researcher."""
    pdoc = _load(site, cfg, 'people.json') or {}
    people = {p['id']: p for p in pdoc.get('people') or [] if isinstance(p, dict) and p.get('id')}
    sdoc = _load(site, cfg, 'sources.json') or {}
    sources = {s['id']: s for s in sdoc.get('sources') or [] if isinstance(s, dict) and s.get('id')}
    table = table if table is not None else derive(site, cfg, list(people.values()), list(sources.values()))
    tree = (cfg.get('pages') or {}).get('tree')
    limit = max_area(cfg)
    # awaiting, withheld, baked: regions that are in the data and not drawn. The rest is the missing highlights report:
    # every document picture is in exactly one of done, notNeeded, bakedFiles, living and missing.
    report = {'awaiting': [], 'withheld': [], 'baked': [], 'drawn': 0,
              'documents': 0, 'photos': 0, 'done': 0, 'notNeeded': 0, 'bakedFiles': [], 'living': [], 'missing': []}
    out = {}
    for k, a in table.items():
        b = {x: v for x, v in a.items() if x not in ('personIds', 'highlights', 'collections') + RESEARCH_ONLY and v not in (None, '', [])}
        folks = []
        for pid in a.get('personIds') or []:
            p = people.get(pid)
            if not _shown(p, cfg): continue
            entry = {'id': pid, 'name': p.get('displayName') or pid}
            if p.get('isLiving'): entry['living'] = True          # a name and nothing else
            else:
                entry.update(_years(p))
            if tree: entry['tree'] = True
            folks.append(entry)
        if folks: b['people'] = folks
        if a.get('collections'): b['collections'] = list(a['collections'])
        src = [sources[s] for s in a.get('sourceIds') or [] if s in sources]
        if src:
            s = src[0]
            b['source'] = {x: s[x] for x in ('id', 'title', 'repository', 'date', 'url', 'file', 'note', 'type') if s.get(x)}
        hs, verified = [], 0
        for h in a.get('highlights') or []:
            if not isinstance(h, dict): continue
            state = h.get('verification') or 'unchecked'
            sp = (h.get('supports') or {}).get('personId') if isinstance(h.get('supports'), dict) else None
            # ids only: a label is the site's own words and may hold a name, and this list goes to the build log
            item = {'asset': a.get('id'), 'file': k, 'highlight': h.get('id'), 'person': sp or '', 'verification': state}
            if a.get('bakedHighlight'):
                report['baked'].append(item); continue
            if state != 'verified':
                report['awaiting'].append(item); continue
            if not region_problem(h.get('region')) and not too_large(h['region'], limit): verified += 1
            if sp and (not _shown(people.get(sp), cfg) or (people.get(sp) or {}).get('isLiving')):
                report['withheld'].append(dict(item, reason='supports a person the site does not show in full')); continue
            if region_problem(h.get('region')) or too_large(h['region'], limit): continue       # the page, not the evidence: never drawn (check() says so)
            hs.append({x: h[x] for x in h if x in ('id', 'label', 'region', 'transcription', 'translation', 'supports') or x.startswith('translation_') if h.get(x) not in (None, '', {})})
        if hs and a.get('type') != 'photo':
            b['highlights'] = hs
            report['drawn'] += len(hs)
        out[k] = b
        # the missing highlights report: where this picture stands
        kind = record_type(a, sources)
        if kind == 'photo':
            report['photos'] += 1
        elif IMAGE.search(k):
            report['documents'] += 1
            entry = {'asset': a.get('id'), 'file': k, 'kind': kind}
            waiting = sum(1 for h in a.get('highlights') or [] if isinstance(h, dict) and (h.get('verification') or 'unchecked') != 'verified')
            living = [pid for pid in a.get('personIds') or [] if (people.get(pid) or {}).get('isLiving')]
            if a.get('bakedHighlight'): report['bakedFiles'].append(entry)                 # needs a clean file first, whatever else is true of it
            elif a.get('highlightsNeeded') is False and str(a.get('highlightNote') or '').strip(): report['notNeeded'] += 1
            elif verified: report['done'] += 1
            elif living: report['living'].append(dict(entry, people=living))              # no region is added on a record about a living person
            else: report['missing'].append(dict(entry, waiting=waiting))
    return out, report


def review(site, cfg):
    """The report alone (what public() returns second), or None when the site's data cannot be read."""
    try: return public(site, cfg)[1]
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return None


def missing_warning(report):
    """The one warning the build gives for documents with neither regions nor a reason, or None. Never an error."""
    n = len((report or {}).get('missing') or [])
    if not n: return None
    return ('media: %d document picture%s neither verified regions nor "highlightsNeeded": false with a highlightNote. '
            'The build log lists %s by kind of record (docs/archival-media.md)' % (n, ' has' if n == 1 else 's have', 'it' if n == 1 else 'them'))


def report_lines(report):
    """The build's notes about highlights, for the researcher: counts first, then the items. Asset ids, highlight ids,
    person ids and file names only: never a label or a name, because a build log is read by more people than the site's
    owner and a record may be about someone living. None for a site with no document pictures and no regions."""
    def n(count, one, many): return '%d %s' % (count, one if count == 1 else many)
    lines = []
    docs = report.get('documents') or 0
    missing, baked_files, living = report.get('missing') or [], report.get('bakedFiles') or [], report.get('living') or []
    if docs:
        lines.append('media: highlights on %s (%s not counted): %d with verified regions, %d flagged as needing none, %d with boxes in the pixels, '
                     '%d about a living person, %d with neither regions nor a reason' % (
                         n(docs, 'document picture', 'document pictures'), n(report.get('photos') or 0, 'photograph', 'photographs'),
                         report.get('done') or 0, report.get('notNeeded') or 0, len(baked_files), len(living), len(missing)))
    if missing:
        kinds = [k for k in RECORD_TYPES if any(i['kind'] == k for i in missing)]
        lines.append('media: %s with neither verified regions nor "highlightsNeeded": false, by kind of record (%s):' % (
            n(len(missing), 'document picture', 'document pictures'), ', '.join('%s %d' % (k, sum(1 for i in missing if i['kind'] == k)) for k in kinds)))
        for k in kinds:
            lines.append('  %s:' % k)
            for i in missing:
                if i['kind'] == k:
                    lines.append('    %s  %s%s' % (i['asset'], i['file'], '  (%s waiting for approval)' % n(i['waiting'], 'region', 'regions') if i.get('waiting') else ''))
    if baked_files:
        lines.append('media: %s with boxes in the pixels, clean original needed. No overlay is drawn on them until a clean file replaces each:' % n(len(baked_files), 'document picture', 'document pictures'))
        for i in baked_files:
            lines.append('    %s  %s  (%s)  clean original needed' % (i['asset'], i['file'], i['kind']))
    if living:
        lines.append('media: %s about a living person. No region is added on these:' % n(len(living), 'document picture', 'document pictures'))
        for i in living:
            lines.append('    %s  %s  (%s)' % (i['asset'], i['file'], ', '.join(i['people'])))
    if report['awaiting']:
        lines.append('media: %s awaiting review (not drawn until the owner marks them verified):' % n(len(report['awaiting']), 'region', 'regions'))
        for i in report['awaiting']:
            lines.append('    %s %s  (%s%s)' % (i['asset'], i['highlight'], i['verification'], ', supports %s' % i['person'] if i.get('person') else ''))
    if report['withheld']:
        lines.append('media: %s held back, because %s a living person or one the tree does not show:' % (
            n(len(report['withheld']), 'verified region', 'verified regions'), 'it supports' if len(report['withheld']) == 1 else 'they support'))
        for i in report['withheld']:
            lines.append('    %s %s  (supports %s)' % (i['asset'], i['highlight'], i.get('person') or 'no one named'))
    if report['baked']:
        lines.append('media: %s in the data for pictures whose boxes are already in the pixels; not drawn until a clean image is the file' % n(len(report['baked']), 'region', 'regions'))
    return lines


def main(argv=None):
    """python3 build/media.py --site <folder>: print the highlights report for a site, as the build log has it."""
    import argparse, sitecfg
    ap = argparse.ArgumentParser(description='Print the highlights report for a site: which document pictures have regions, which need none, which are still to do.')
    ap.add_argument('--site', default='.', help='the site folder (the one with site.config.json)')
    args = ap.parse_args(argv)
    report = review(args.site, sitecfg.load(args.site))
    if report is None:
        print('The site\'s data could not be read. Run build/validate.py to see why.')
        return 1
    lines = report_lines(report)
    print('\n'.join(lines) if lines else 'No document pictures and no regions: nothing to report.')
    return 0


def write(site, out, cfg):
    """media-assets.json for the browser, only for a site with the viewer on. Returns (file name, report)."""
    assets, report = public(site, cfg)
    name = 'media-assets.json'
    with open(os.path.join(out, name), 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'assets': assets}, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    return name, report


if __name__ == '__main__':
    import sys
    sys.exit(main())
