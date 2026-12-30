"""Loading a site's settings (site.config.json) and filling in what the site leaves out.

The settings are documented in docs/site-config.md and checked against schema/site-config.schema.json.
"""
import copy, json, os

import access, heritage, occupations

DEFAULTS = {
    'schemaVersion': 1,
    'engine': {'channel': 'stable'},
    'site': {'name': '', 'familyName': 'this family', 'lang': 'en-GB', 'description': ''},
    'pages': {'home': 'index.html', 'tree': None, 'map': None, 'ask': None},
    'nav': [],
    'head': {'fonts': None, 'stylesheets': []},
    'theme': {},
    'data': {'dir': 'data'},
    'tree': {},
    'map': {},
    'stuart': {},
    'widget': {'enabled': True, 'exclude': []},
    'publish': {'exclude': []},
    'process': {'exclude': []},
}

# what each engine page needs if the site says nothing about it
PAGE_DEFAULTS = {
    'tree': {'file': 'family-tree.html', 'title': 'Family Tree Canvas', 'description': 'An interactive family tree.'},
    'map': {'file': 'map.html', 'title': 'Family Map', 'description': 'Where the family lived, married, worked and travelled, on a map and a timeline.'},
    'ask': {'file': 'ask.html', 'title': 'Ask Stuart', 'description': 'Stuart, the family archivist, answers questions from the records on this site.'},
}
# the Discovery Timeline is made only for a site that turns it on (pages.discoveries, or timeline.enabled), so it is not in PAGE_DEFAULTS above
TIMELINE_PAGE = {'file': 'discoveries.html', 'title': 'Discovery Timeline',
                 'description': 'What the family has newly learned about its history, newest finds first.', 'label': 'Discoveries'}
# Stories and the Research Archive: pages of the site's own words and sources, made from files in the site's repository
STORIES_PAGE = {'file': 'stories.html', 'title': 'Family Stories', 'label': 'Family Stories',
                'description': 'Stories from the family\'s history, in the order the events happened.'}
RECORDS_PAGE = {'file': 'records.html', 'title': 'Research Archive', 'label': 'Research Archive',
                'description': 'The records this site relies on, and where each one is kept.'}
# Photos: every picture on the site as one wall (build/photos.py). Off unless the site turns it on, and it needs media.viewer.
PHOTOS_PAGE = {'file': 'photos.html', 'title': 'Photos', 'title_de': 'Fotos', 'label': 'Photos', 'label_de': 'Fotos',
               'description': 'Every photograph, document and newspaper cutting on this site, with a search.'}
STORIES_DIR = os.path.join('content', 'stories')
# the visitor's own settings (text size, motion, language, who they are): on every site, behind the gear in the bar
SETTINGS_PAGE = {'file': 'settings.html', 'title': 'Settings', 'description': 'Your settings for this site, kept on this device.'}

# the standard pages, in the order the admin page shows them. Home cannot be turned off.
STANDARD_PAGES = ('home', 'stories', 'tree', 'map', 'photos', 'records', 'discoveries', 'ask')
PAGE_LABELS = {'home': 'Home', 'stories': 'Family Stories', 'tree': 'Family Tree Canvas', 'map': 'Family Map', 'photos': 'Photos',
               'records': 'Research Archive', 'discoveries': 'Discoveries', 'ask': 'Ask Stuart'}


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def page_state(v):
    """What the value of one key in "pages" says about that page:
    'on' (true, a file name, or an object that is not switched off), 'off' (false, or an object with enabled false),
    or 'none' (null, or the key is not there)."""
    if v is None or v == '' or v == {}: return 'none'      # an empty value has always meant "no such page"
    if v is False: return 'off'
    if isinstance(v, dict): return 'off' if v.get('enabled') is False else 'on'
    return 'on'


def page_object(v):
    """The settings object inside a pages value (empty for true or a file name), without the on/off switch."""
    if isinstance(v, str): return {'file': v}
    if isinstance(v, dict): return {k: x for k, x in v.items() if k != 'enabled'}
    return {}


def stories_present(site_dir):
    d = os.path.join(site_dir, STORIES_DIR)
    try:
        return any(n.lower().endswith('.md') and not n.startswith(('.', '_')) for n in os.listdir(d))
    except OSError:
        return False


SIDE_PAGES = ('tree', 'map', 'timeline')


def sides_settings(raw, pages):
    """What "Show side" sends to the browser, or None for a site that has not turned it on (so nothing is sent at all)."""
    s = raw.get('sides')
    if not isinstance(s, dict) or s.get('enabled') is not True: return None
    want = s.get('pages') if isinstance(s.get('pages'), list) else list(SIDE_PAGES)
    on = [p for p in SIDE_PAGES if p in want and pages.get(p)]
    if not on: return None
    out = {'enabled': True, 'pages': on, 'marriedIn': s.get('marriedIn') is not False}
    rows = [dict(r) for r in s.get('list') or [] if isinstance(r, dict) and r.get('id')]
    if rows: out['list'] = rows
    return out


def load(site_dir):
    path = os.path.join(site_dir, 'site.config.json')
    if not os.path.exists(path):
        raise SystemExit('No site.config.json in %s. See docs/adding-a-site.md in the engine.' % site_dir)
    with open(path, encoding='utf-8') as f:
        raw = json.load(f)
    cfg = merge(DEFAULTS, {k: v for k, v in raw.items() if not k.startswith('$')})
    rp = raw.get('pages') if isinstance(raw.get('pages'), dict) else {}
    # pages: true, a file name, an object with a file, false, or null when the site does not have that page
    home = cfg['pages'].get('home')
    pages = {'home': home if isinstance(home, str) and home else 'index.html'}
    toggles = {'home': {'on': True, 'state': 'locked', 'made': True, 'file': pages['home']}}
    off_files = {}          # pages switched off with false: the navigation bar drops the link to each
    for k in ('tree', 'map', 'ask'):
        v = rp.get(k)
        st = page_state(v)
        page = merge(PAGE_DEFAULTS[k], page_object(v))
        if st == 'off': off_files[page['file']] = k
        pages[k] = page if st == 'on' else None
        toggles[k] = {'on': st == 'on', 'state': st, 'made': st == 'on', 'file': page['file']}
    cfg['pages'] = pages
    # the page names the engine scripts and Stuart's index use
    cfg['_pages'] = {'home': pages['home'], 'tree': pages['tree'] and pages['tree']['file'],
                     'map': pages['map'] and pages['map']['file'], 'ask': pages['ask'] and pages['ask']['file']}
    added = []              # pages the build adds to the navigation bar itself (unless the site has put a link there already)
    if pages.get('ask'):
        added.append((pages['ask']['file'], {'label': PAGE_LABELS['ask']}))

    # Family Stories and the Research Archive: not mentioned means "not switched off". Family Stories then appears as
    # soon as the site has a story: a Markdown file in content/stories/, or one of its own pages marked "section":
    # "stories" in nav. It is not an entry of the bar but a dropdown, made by pages.nav_entries(). The Research Archive
    # appears only when the site turns it on, because every site has sources and some already have a page of their own.
    # Photos likewise appears only when the site turns it on.
    marked = any(isinstance(i, dict) and i.get('section') == 'stories' for i in cfg.get('nav') or [])
    for k, default, kind in (('stories', STORIES_PAGE, 'stories'), ('records', RECORDS_PAGE, 'records'), ('photos', PHOTOS_PAGE, 'photos')):
        v = rp.get(k)
        st = page_state(v)
        if st == 'none': st = 'unset'
        page = merge({x: y for x, y in default.items() if not x.startswith('label')}, page_object(v))
        if k == 'photos' and 'title' in page_object(v) and 'title_de' not in page_object(v): page.pop('title_de')
        if st == 'off': off_files[page['file']] = k
        made = st == 'on' or (st == 'unset' and k == 'stories' and (stories_present(site_dir) or marked))
        toggles[k] = {'on': st == 'on' or (st == 'unset' and k == 'stories'), 'state': st, 'made': made, 'file': page['file']}
        if made:
            pages[kind] = page
            cfg['_pages'][kind] = page['file']
            if k != 'stories': added.append((page['file'], {x: y for x, y in default.items() if x.startswith('label')}))

    # Settings: on unless the site says false. A file name or an object can rename the page.
    sv = rp.get('settings')
    sstate = page_state(sv)
    spage = merge(SETTINGS_PAGE, page_object(sv))
    toggles['settings'] = {'on': sstate != 'off', 'state': sstate if sstate != 'none' else 'unset', 'made': sstate != 'off', 'file': spage['file']}
    if sstate == 'off':
        off_files[spage['file']] = 'settings'
    else:
        pages['settings'] = spage
        cfg['_pages']['settings'] = spage['file']

    # the Discovery Timeline: pages.discoveries decides; if the site does not say, timeline.enabled does (as before).
    tl = cfg.get('timeline') or {}
    dv = rp.get('discoveries')
    dstate = 'on' if dv is True else 'off' if dv is False else 'unset'
    legacy = tl.get('enabled') is True
    on = dv if isinstance(dv, bool) else legacy
    dfile = tl.get('file') or TIMELINE_PAGE['file']
    toggles['discoveries'] = {'on': bool(on), 'state': dstate if dstate != 'unset' else ('legacy' if legacy else 'unset'),
                              'made': bool(on), 'file': dfile}
    if dv is False: off_files[dfile] = 'discoveries'
    if on:
        pages['timeline'] = merge({k: v for k, v in TIMELINE_PAGE.items() if k != 'label'}, {'file': tl['file']} if tl.get('file') else {})
        cfg['_pages']['timeline'] = pages['timeline']['file']
        added.append((pages['timeline']['file'], {'label': TIMELINE_PAGE['label']}))
        cfg['timeline'] = dict(tl, enabled=True)
    elif 'timeline' in cfg:
        cfg['timeline'] = dict(tl, enabled=False)

    # The older illustrated family tree is hidden for now. The file stays in the
    # site repository. The build does not publish it, drops it from the navigation
    # bar, and turns links to it into plain text. Set tree.showClassic to true to
    # publish and link it again.
    classic = []
    canvas = pages.get('tree') and pages['tree']['file']
    if (cfg.get('tree') or {}).get('showClassic') is not True:
        for name in ('family-tree-classic.html',):
            if os.path.isfile(os.path.join(site_dir, name)):
                classic.append(name)
        if canvas and canvas != 'family-tree.html' and os.path.isfile(os.path.join(site_dir, 'family-tree.html')):
            classic.append('family-tree.html')
        for name in classic:
            off_files[name] = 'classicTree'
    cfg['_classic_tree_files'] = classic

    # the navigation bar: no link to a page that is switched off, and an entry for each page the build adds
    nav = []
    for i in cfg.get('nav') or []:
        if not isinstance(i, dict):
            nav.append(i)
            continue
        if i.get('href') in off_files:
            continue
        item = dict(i)
        if item.get('match'):
            item['match'] = [m for m in item['match'] if m not in off_files]
            if not item['match']:
                item.pop('match')
        nav.append(item)
    for href, words in added:
        if not any(isinstance(i, dict) and i.get('href') == href for i in nav):
            nav.append(dict(words, href=href))
    cfg['nav'] = nav
    cfg['_toggles'] = toggles
    # private access and visitor identity: both are off unless the site says enabled: true, and then nothing else changes
    cfg['_access'] = access.access_settings(raw)
    cfg['_style'] = heritage.style_settings(raw)         # a heritage style (docs/themes.md); None unless the site has applied one
    cfg['_visitor'] = access.visitor_settings(raw)
    cfg['_sides'] = sides_settings(raw, cfg['_pages'])      # "Show side" (docs/sides.md); None unless the site says enabled: true
    cfg['_occupations'] = occupations.wanted(site_dir, cfg)     # occupations on the tree and the map (docs/occupations.md); false for a site with none
    cfg['_occupation_boxes'] = occupations.boxes(site_dir, cfg)     # ... and whether the evidence of one has a box on its picture
    # the settings page: only a site that turns it on gets /admin/
    ad = cfg.get('admin') or {}
    if ad.get('enabled') is True:
        cfg['_admin'] = {'repo': ad.get('repo') or os.environ.get('GITHUB_REPOSITORY') or None, 'branch': ad.get('branch') or None,
                         'configPath': ad.get('configPath') or 'site.config.json'}
    cfg['_off_files'] = off_files
    cfg['_raw'] = raw
    cfg['_site_dir'] = site_dir
    return cfg
