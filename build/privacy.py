"""Hiding living relatives (privacy.hideLiving): every living person is shown only as a relationship.

Off by default. A site that leaves it off builds exactly as before. When a site turns it on, the build works on a copy of
the site in which every living person (isLiving, or the older "living" flag) has been made anonymous before anything else
reads the data, so the tree, the map, Stuart, the timeline, the media viewer, the stories and the site's own pages all get
the same anonymous person and nothing has to remember to hide them:

  - the name becomes a relationship to the tree's own person (tree.rootPersonId): "Son", "Sister", "Grandmother",
    "Cousin". Anyone further off, and the tree's own person, is "Living relative";
  - the id becomes "living-1", "living-2"... (ids are usually made from names), in every file of the copy;
  - everything else about them is emptied: dates, places, photographs, media, stories, notes, facts, occupations;
  - their full name and other recorded names are replaced by the relationship in every text file of the copy, so another
    person's story that names them names the relationship instead.

A first name on its own cannot be replaced safely (it may be a dead ancestor's too), so the build warns, by file and by the
new id only, where one may still be. After the build, check() reads every text file written and stops the build if any
living person's full name or old id is still there.

Nothing here prints a living person's name or old id: warnings and errors use the new ids and file names only.
"""
import json, os, re, shutil, tempfile

# first names that are also ordinary words or months: never replaced on their own, only warned about
COMMON_WORDS = {'may', 'june', 'april', 'august', 'rose', 'grace', 'faith', 'hope', 'joy', 'will', 'mark', 'bill', 'art', 'ray',
                'dawn', 'iris', 'ivy', 'lily', 'pearl', 'ruby', 'violet', 'heather', 'holly', 'hazel', 'olive', 'amber', 'jade',
                'crystal', 'summer', 'autumn', 'robin', 'jack', 'frank', 'earnest', 'ernest', 'sunny', 'rich', 'guy', 'pat',
                'sue', 'nick', 'rob', 'don', 'sky', 'star', 'eve', 'bella', 'vera', 'clement', 'constance', 'prudence',
                'patience', 'charity', 'mercy', 'victoria', 'august', 'florence', 'georgia', 'chelsea', 'paris', 'sydney'}

TEXT_EXT = ('.json', '.html', '.htm', '.md', '.markdown', '.txt', '.js', '.css', '.xml', '.csv', '.svg', '.yml', '.yaml')

LABELS = {
    'en': {
        'child': ('Son', 'Daughter', 'Child'), 'parent': ('Father', 'Mother', 'Parent'),
        'sibling': ('Brother', 'Sister', 'Sibling'), 'spouse': ('Husband', 'Wife', 'Spouse'),
        'grandchild': ('Grandson', 'Granddaughter', 'Grandchild'), 'grandparent': ('Grandfather', 'Grandmother', 'Grandparent'),
        'niece': ('Nephew', 'Niece', 'Nephew or niece'), 'aunt': ('Uncle', 'Aunt', 'Aunt or uncle'),
        'cousin': ('Cousin', 'Cousin', 'Cousin'),
        'childInLaw': ('Son-in-law', 'Daughter-in-law', 'Child-in-law'), 'siblingInLaw': ('Brother-in-law', 'Sister-in-law', 'Sibling-in-law'),
        'parentInLaw': ('Father-in-law', 'Mother-in-law', 'Parent-in-law'),
        'great': 'Great-', 'other': 'Living relative',
    },
    'de': {
        'child': ('Sohn', 'Tochter', 'Kind'), 'parent': ('Vater', 'Mutter', 'Elternteil'),
        'sibling': ('Bruder', 'Schwester', 'Geschwister'), 'spouse': ('Ehemann', 'Ehefrau', 'Ehepartner'),
        'grandchild': ('Enkel', 'Enkelin', 'Enkelkind'), 'grandparent': ('Großvater', 'Großmutter', 'Großelternteil'),
        'niece': ('Neffe', 'Nichte', 'Neffe oder Nichte'), 'aunt': ('Onkel', 'Tante', 'Tante oder Onkel'),
        'cousin': ('Cousin', 'Cousine', 'Cousin oder Cousine'),
        'childInLaw': ('Schwiegersohn', 'Schwiegertochter', 'Schwiegerkind'), 'siblingInLaw': ('Schwager', 'Schwägerin', 'Schwager oder Schwägerin'),
        'parentInLaw': ('Schwiegervater', 'Schwiegermutter', 'Schwiegerelternteil'),
        'great': 'Ur', 'other': 'Lebende Verwandte',
    },
}

# what is kept of a living person: who they are joined to and how they are drawn, nothing about their life
KEEP = ('isLiving', 'living', 'sex', 'generation', 'isDirectLine', 'confidence', 'parents', 'children', 'spouses', 'order',
        'region', 'uncertainBeside', 'uncertainLink', 'parentLinkConfidence', 'layoutJoin', 'layout', 'kin', 'placeholder')


def enabled(cfg):
    """privacy.hideLiving: off unless the site says true."""
    block = (cfg.get('_raw') or cfg).get('privacy')
    return isinstance(block, dict) and block.get('hideLiving') is True


def is_living(p):
    return bool(p.get('isLiving') or p.get('living'))


def _id(r):
    return r if isinstance(r, str) else (r or {}).get('id')


def _sex(p):
    s = str(p.get('sex') or '').upper()[:1]
    return 0 if s == 'M' else 1 if s == 'F' else 2


def relation(people, root, pid):
    """The kind of relationship pid has to root, as a key of LABELS and how many "great"s, or (None, 0)."""
    by = {p['id']: p for p in people}
    if root not in by or pid not in by or root == pid:
        return None, 0
    parents = {i: set() for i in by}            # a link may be written on either side: the parent's children or the child's parents
    spouses = {i: set() for i in by}
    for p in people:
        for r in p.get('parents') or []:
            if _id(r) in by: parents[p['id']].add(_id(r))
        for r in p.get('children') or []:
            if _id(r) in by: parents[_id(r)].add(p['id'])
        for r in p.get('spouses') or []:
            if _id(r) in by: spouses[p['id']].add(_id(r)); spouses[_id(r)].add(p['id'])

    def ups(i):                                 # every ancestor of i (and i), with how many generations up
        seen, q = {i: 0}, [i]
        while q:
            c = q.pop(0)
            for x in parents[c]:
                if x not in seen: seen[x] = seen[c] + 1; q.append(x)
        return seen

    def blood(a, b):                            # (generations up from a, from b) to the nearest shared ancestor
        A, B = ups(a), ups(b)
        best = None
        for x in A:
            if x in B and (best is None or A[x] + B[x] < sum(best)): best = (A[x], B[x])
        return best

    k = blood(root, pid)
    if k:
        up, down = k
        if up == 0: return ('child', 0) if down == 1 else ('grandchild', down - 2)
        if down == 0: return ('parent', 0) if up == 1 else ('grandparent', up - 2)
        if (up, down) == (1, 1): return 'sibling', 0
        if (up, down) == (1, 2): return 'niece', 0
        if (up, down) == (2, 1): return 'aunt', 0
        if (up, down) == (2, 2): return 'cousin', 0
        return None, 0
    if pid in spouses[root]: return 'spouse', 0
    for s in spouses[pid]:                      # married into the family: the spouse of a child or of a sibling
        k = blood(root, s)
        if k == (0, 1): return 'childInLaw', 0
        if k == (1, 1): return 'siblingInLaw', 0
    for s in spouses[root]:                     # the family of the tree's own person's husband or wife
        k = blood(s, pid)
        if k == (1, 0): return 'parentInLaw', 0
        if k == (1, 1): return 'siblingInLaw', 0
    return None, 0


def label(people, root, p, lang='en'):
    L = LABELS.get(lang) or LABELS['en']
    kind, greats = relation(people, root, p['id'])
    if not kind: return L['other']
    word = L[kind][_sex(p)]
    if lang == 'de':                 # Urenkelin, Ururgroßvater
        return L['great'] + (L['great'].lower() * (greats - 1)) + word.lower() if greats else word
    return (L['great'] * greats) + (word.lower() if greats else word)


def _names(p):
    """The full names a person is recorded under, longest first (so "Susan Jane Hartley" is replaced before "Susan Hartley")."""
    out = set()
    for n in (p.get('displayName'), ' '.join(x for x in (p.get('givenNames'), p.get('surname')) if x)):
        if isinstance(n, str) and len(n.split()) >= 2: out.add(n.strip())
    for v in p.get('nameVariants') or []:
        n = v.get('name') if isinstance(v, dict) else v
        if isinstance(n, str) and len(n.split()) >= 2: out.add(n.strip())
    return sorted(out, key=len, reverse=True)


def _id_re(old):
    return re.compile(r'(?<![A-Za-z0-9_-])' + re.escape(old) + r'(?![A-Za-z0-9_-])')


def _text_files(root):
    for d, dirs, files in os.walk(root):
        dirs.sort(); files.sort()
        dirs[:] = [x for x in dirs if not x.startswith('.git') and x != 'node_modules']
        for f in files:
            if f.lower().endswith(TEXT_EXT): yield os.path.join(d, f)


def prepare(site, cfg):
    """Make the anonymous copy of the site. Returns (path of the copy, info, warnings). The caller builds from the copy
    and removes it afterwards (info['tmp'])."""
    data_dir = (cfg.get('data') or {}).get('dir') or 'data'
    ppath = os.path.join(site, data_dir, 'people.json')
    with open(ppath, encoding='utf-8') as f: doc = json.load(f)
    people = doc['people'] if isinstance(doc, dict) else doc
    raw = cfg.get('_raw') or cfg
    root = (raw.get('tree') or {}).get('rootPersonId') or ''
    lang = ((raw.get('language') or {}).get('default') or 'en')[:2]
    living = [p for p in people if is_living(p)]

    tmp = tempfile.mkdtemp(prefix='hide-living-')
    copy = os.path.join(tmp, 'site')
    shutil.copytree(site, copy, ignore=shutil.ignore_patterns('.git', 'node_modules', '_site'))
    info = {'tmp': tmp, 'people': [], 'count': len(living)}
    if not living:
        return copy, info, []

    new_ids = {p['id']: 'living-%d' % (i + 1) for i, p in enumerate(living)}
    names = {p['id']: _names(p) for p in living}         # before anything about them is changed
    first = {p['id']: str(p.get('givenNames') or '').split()[:1] for p in living}
    labels = {p['id']: label(people, root, p, lang) for p in living}
    files_of = set()                 # the photographs and media files of living people, taken out of the copy
    for p in living:
        if isinstance(p.get('photo'), str): files_of.add(p['photo'])
        for m in p.get('media') or []:
            if isinstance(m, dict):
                for k in ('file', 'thumb'):
                    if isinstance(m.get(k), str): files_of.add(m[k])
    for p in people:                 # a file a dead person shows too is kept
        if is_living(p): continue
        if isinstance(p.get('photo'), str): files_of.discard(p['photo'])
        for m in p.get('media') or []:
            if isinstance(m, dict):
                for k in ('file', 'thumb'): files_of.discard(m.get(k))

    # 1. the people file: a living person keeps only how they are joined to the tree and drawn on it
    for p in people:
        if not is_living(p): continue
        lab = labels[p['id']]
        for k in list(p.keys()):
            if k not in KEEP and k not in ('id', 'displayName'): del p[k]
        p['displayName'] = lab
        p['spouses'] = [{'id': _id(r)} if isinstance(r, dict) else r for r in p.get('spouses') or []]
    # a marriage with a living person keeps only the link: no date, no place
    for p in people:
        sp = []
        for r in p.get('spouses') or []:
            if isinstance(r, dict) and (is_living(p) or _id(r) in new_ids):
                r = {k: v for k, v in r.items() if k in ('id', 'relation', 'order')}
            sp.append(r)
        if 'spouses' in p: p['spouses'] = sp
    with open(os.path.join(copy, data_dir, 'people.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    # an event at a place that names a living person: they are taken off it, and an event left with no one goes
    lpath = os.path.join(copy, data_dir, 'places.json')
    if os.path.isfile(lpath):
        with open(lpath, encoding='utf-8') as f: ldoc = json.load(f)
        for pl in (ldoc.get('places') if isinstance(ldoc, dict) else ldoc) or []:
            if not isinstance(pl, dict) or not pl.get('events'): continue
            evs = []
            for e in pl['events']:
                ids = e.get('personIds') if isinstance(e, dict) else None
                if ids and any(i in new_ids for i in ids):
                    rest = [i for i in ids if i not in new_ids]
                    if not rest: continue
                    e = dict(e, personIds=rest)
                evs.append(e)
            pl['events'] = evs
        with open(lpath, 'w', encoding='utf-8') as f: json.dump(ldoc, f, ensure_ascii=False, indent=1)

    # 2. every text file: full names become the relationship, old ids the new ones
    subs = []
    for p in living:
        for n in names[p['id']]: subs.append((re.compile(r'(?<![\w])' + re.escape(n) + r'(?![\w])'), labels[p['id']]))
    # a first name on its own is replaced too when it can only mean this person: no one else on the tree has it, and it
    # is not also an ordinary word or a month ("May", "Rose", "Will"). Any other is left, and warned about below.
    count = {}                       # (living people's names were taken off above, so theirs come from first)
    for g in [str(p.get('givenNames') or '').split()[:1] for p in people if not is_living(p)] + list(first.values()):
        if g: count[g[0]] = count.get(g[0], 0) + 1
    unsafe_first = {}
    for p in living:
        f1 = first[p['id']]
        if not f1 or len(f1[0]) < 3: continue
        if count.get(f1[0], 0) == 1 and f1[0].lower() not in COMMON_WORDS:
            subs.append((re.compile(r'(?<![\w-])' + re.escape(f1[0]) + r'(?![\w-])'), labels[p['id']]))
        else:
            unsafe_first[p['id']] = f1[0]
    for old, new in new_ids.items(): subs.append((_id_re(old), new))
    for path in _text_files(copy):
        try:
            with open(path, encoding='utf-8') as f: s = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        t = s
        for rx, rep in (subs if not path.endswith(('.css', '.js')) else subs[:len(subs) - len(new_ids)]): t = rx.sub(rep, t)
        if t != s:
            with open(path, 'w', encoding='utf-8') as f: f.write(t)

    # 3. their own photographs and media files
    for rel in files_of:
        fp = os.path.normpath(os.path.join(copy, rel))
        if fp.startswith(copy + os.sep) and os.path.isfile(fp): os.remove(fp)

    # 4. first names that may still be there: reported by file and new id only
    warnings = []
    for p in living:
        info['people'].append({'id': new_ids[p['id']], 'label': labels[p['id']], 'names': names[p['id']], 'old': p['id']})
    for old, f1 in unsafe_first.items():
        rx = re.compile(r'(?<![\w])' + re.escape(f1) + r'(?![\w])')
        for path in _text_files(copy):
            try:
                with open(path, encoding='utf-8') as f:
                    if rx.search(f.read()): warnings.append('privacy: %s may still name %s by first name (it is shared, or is also a word); check it by hand' % (os.path.relpath(path, copy), new_ids[old]))
            except (UnicodeDecodeError, OSError):
                continue
    return copy, info, warnings


def check(out, info):
    """Read every text file the build wrote. Returns errors: a living person's full name or old id anywhere stops the build."""
    errors = []
    for p in info.get('people') or []:
        rxs = [re.compile(r'(?<![\w])' + re.escape(n) + r'(?![\w])') for n in p['names']] + [_id_re(p['old'])]
        for path in _text_files(out):
            if os.path.relpath(path, out).split(os.sep)[0] == 'engine': continue      # the engine's own code, the same for every site
            try:
                with open(path, encoding='utf-8') as f: s = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            if any(rx.search(s) for rx in rxs):
                errors.append('privacy: %s still names %s, a living person, so the build stopped' % (os.path.relpath(path, out), p['id']))
    return errors


def cleanup(info):
    if info and info.get('tmp'): shutil.rmtree(info['tmp'], ignore_errors=True)
