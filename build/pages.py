"""Pages: the navigation bar, the engine's own pages (tree, map, Stuart) and the site's own pages.

The engine owns three things on every page: the navigation bar, the engine's stylesheets and scripts, and
Stuart's button. Everything else in a site's own pages is left exactly as the site wrote it.

On the site's own pages the build:
  * replaces the <nav class="main-nav"> block with the bar from site.config.json "nav", keeping which link
    is lit (from data-active on the nav, else the link the page marked active, else the page's own name);
  * removes references to engine files the page may still carry from before the engine (nav.css, stuart.js,
    tree-canvas.js ...) and points records.css and records.js at the engine's copies;
  * adds Stuart's stylesheet, the theme and nav.css (last, so nothing overrides the bar) to the head, and
    the site settings, the menu script and Stuart's button at the end of the body.
"""
import html, os, re
from urllib.parse import urlparse

import heritage, i18n, stories

ENGINE_CSS_GONE = {'nav.css', 'stuart.css', 'tree-canvas.css', 'map.css', 'tokens.css', 'source-preview.css', 'occupations.css', 'media-viewer.css'}
ENGINE_JS_GONE = {'stuart.js', 'nav.js', 'config.js', 'tree-canvas.js', 'map-data.js', 'map-ui.js', 'map-timeline.js',
                  'map-player.js', 'map-steps.js', 'map-glyphs.js', 'archive-core.js', 'archive-kin.js',
                  'archive-dates.js', 'archive-search.js', 'site-config.js', 'kinship.js', 'map-viewpoint.js', 'source-preview.js', 'occupations.js', 'media-viewer.js'}
ENGINE_SHARED = {'records.css', 'records.js'}

# what each engine page loads, in order
# what the tree and the map add when the site has an occupation to show (cfg['_occupations']); a site with none gets no extra tag
OCCUPATION_ASSETS = {
    'tree': {'css': ['source-preview.css', 'occupations.css'], 'js': ['source-preview.js', 'occupations.js'], 'before': 'tree-canvas.js'},
    'map': {'css': ['occupations.css'], 'js': ['occupations.js'], 'before': 'map-ui.js'},
}

# what a page adds when the site has "Show side" on for it (cfg['_sides']); a site without it gets no extra tag
SIDES_BEFORE = {'tree': 'tree-canvas.js', 'map': 'map-ui.js', 'timeline': 'timeline.js'}

PAGE_ASSETS = {
    'tree': {'css': ['tree-canvas.css', 'media-viewer.css'], 'js': ['kinship.js', 'media-viewer.js', 'tree-canvas.js'],
             'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
             'widget': {'compact': True, 'avoid': '.tc-minimap, .tc-controls, .tc-legend, .dr-foot'}},
    'map': {'css': ['records.css', 'vendor/maplibre-gl-5.24.1/maplibre-gl.css', 'map.css', 'source-preview.css'],
            'js': ['vendor/maplibre-gl-5.24.1/maplibre-gl.js', 'records.js', 'kinship.js', 'map-glyphs.js', 'map-data.js', 'map-player.js',
                   'map-viewpoint.js', 'source-preview.js', 'map-ui.js', 'map-steps.js', 'map-timeline.js'],
            'preconnect': ['https://tiles.openfreemap.org'],
            'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
            'widget': {'compact': True, 'avoid': '.maplibregl-ctrl-bottom-right, .fm-attrib, .fm-tl, .fm-chips, .fm-key, .fm-key-pill, .fm-note, .fm-edition, .fm-peek, .fm-panel, .fm-sheet, .fm-events, .sp-drawer, .sp-card'}},
    'ask': {'css': [], 'js': ['archive-kin.js', 'archive-dates.js', 'archive-search.js', 'archive-core.js', 'stuart.js'],
            'viewport': 'width=device-width, initial-scale=1.0', 'csp': True, 'widget': None},
    'timeline': {'css': ['timeline.css'], 'js': ['timeline.js', 'findings.js'],
                 'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
                 'widget': {'compact': True}},
    # Stories and the Research Archive: pages made from the site's own files, with no script of their own
    'stories': {'css': ['content-pages.css'], 'js': [], 'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
                'widget': {'compact': True}},
    'records': {'css': ['content-pages.css'], 'js': [], 'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
                'widget': {'compact': True}},
    # Photos: every picture on the site (build/photos.py). archive-search.js is there for its name matching
    'photos': {'css': ['content-pages.css', 'photos.css'], 'js': ['archive-search.js', 'media-viewer.js', 'photos.js'],
               'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover', 'widget': {'compact': True}},
    # the visitor's settings: text size, motion, language, who they are
    'settings': {'css': ['settings.css'], 'js': ['settings.js'], 'viewport': 'width=device-width, initial-scale=1.0, viewport-fit=cover',
                 'widget': {'compact': True, 'avoid': '.stg-seg, .stg-who-actions, .stg-action, .stg-confirm'}},
}


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


# ------------------------------------------------------------------ the navigation bar
def nav_items(cfg):
    return [i for i in cfg.get('nav') or [] if isinstance(i, dict)]


# the engine's own page names: a site that keeps one of these English names and gives no word of its own for a language
# gets the dictionary's
DEFAULT_NAMES = {'Home': 'nav.home', 'Family Tree': 'nav.tree', 'Family Tree Canvas': 'nav.tree', 'Family Map': 'nav.map', 'Ask Stuart': 'nav.ask', 'Discoveries': 'nav.discoveries',
                 'Family Stories': 'nav.familyStories', 'Settings': 'nav.settings'}


def other_word(obj, field, lang, base):
    """The site's word for a language, else the dictionary's word for one of the engine's own page names, else None."""
    v = obj.get(field + '_' + lang)
    if v: return v
    if lang == 'en': return base
    key = DEFAULT_NAMES.get(base) if field in ('label', 'title', 'heading') else None
    return i18n.raw(lang, key) if key else None


def words(cfg, obj, field):
    """A site's own words in its default language, and the attributes that give the other languages: ("text", ' data-label-en="..."').

    A site writes `label` and, where it wants, `label_de`. Without a language setting this is just the label."""
    st = i18n.settings(cfg)
    base = (obj or {}).get(field)
    if not st['active']:
        return base, ''
    shown = (other_word(obj, field, st['default'], base) if st['default'] != 'en' else base)
    shown = shown or base
    attrs = ''
    if st['switcher'] or st['default'] != 'en':
        for l in st['available']:
            if l == st['default']: continue
            v = other_word(obj, field, l, base)
            if v and v != shown: attrs += ' data-label-%s="%s"' % (l, esc(v))
    return shown, attrs


def html_words(cfg, obj, field):
    """Like words(), for a site's text that may hold HTML: (shown markup, attributes giving the other languages as markup)."""
    st = i18n.settings(cfg)
    base = (obj or {}).get(field)
    if not st['active']:
        return base, ''
    shown = (obj.get(field + '_' + st['default']) or base) if st['default'] != 'en' else base
    attrs = ''
    if st['switcher'] or st['default'] != 'en':
        for l in st['available']:
            if l == st['default']: continue
            v = obj.get(field + '_' + l) or (base if l == 'en' else None)
            if v and v != shown: attrs += ' data-html-%s="%s"' % (l, esc(v))
    return shown, attrs


# ------------------------------------------------------------------ Research & Discoveries
# The Discovery Timeline and the research page are one dropdown in the bar ("Research & Discoveries"). The site's own "nav" list is not
# changed: the bar is worked out from it here, so a site that has only one of the two pages gets that page as a plain link, and every
# link keeps its file name.
ARCHIVE_STEMS = {'research', 'records', 'sources', 'research-archive', 'research-and-records', 'records-and-research'}
NAV_GROUP = 'nav.researchDiscoveries'
NAV_TIMELINE = {'title': 'nav.discoveryTimeline', 'desc': 'nav.discoveryTimelineDesc', 'icon': 'timeline'}
NAV_ARCHIVE = {'title': 'nav.researchArchive', 'desc': 'nav.researchArchiveDesc', 'icon': 'archive'}
NAV_ICONS = {
    # a vertical line with three dots: the timeline
    'timeline': '<path d="M6 3v18"/><circle cx="6" cy="6" r="1.8"/><circle cx="6" cy="12" r="1.8"/><circle cx="6" cy="18" r="1.8"/><path d="M11 6h8M11 12h6M11 18h8"/>',
    # a box with a lid: the archive
    'archive': '<rect x="3" y="4" width="18" height="4.5" rx="1"/><path d="M5 8.5V19a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8.5"/><path d="M9.5 12.5h5"/>',
}


def archive_item(cfg, items):
    """The bar's link to the research page: the page the build makes (pages.records), else the site's own research page."""
    made = cfg['_pages'].get('records')
    for it in items:
        if made and it.get('href') == made: return it
    for it in items:
        href = (it.get('href') or '').split('#')[0].split('?')[0]
        if href.endswith('.html') and '/' not in href and href[:-5].lower() in ARCHIVE_STEMS: return it
    return None


def own_words(it, spec):
    """A copy of a bar item that says the engine's name for the page, in every language the engine has."""
    out = dict(it)
    for l in i18n.languages():
        out['label_' + l] = i18n.raw(l, spec['title'])
    out['label'] = i18n.raw('en', spec['title'])
    return out


def site_stories(cfg):
    """The site's stories, oldest events first (stories.collect); empty for a site built without its folder."""
    if '_stories' in cfg: return cfg['_stories']
    if not cfg.get('_site_dir') or not cfg['pages'].get('stories'): return []
    return stories.collect(cfg['_site_dir'], cfg)


def custom_group_name(it):
    g = it.get('group')
    return g.strip() if isinstance(g, str) and g.strip() else None


# ------------------------------------------------------------------ the standard bar
# Every site's bar has the same places in the same order, whatever order its own "nav" list gives:
#   Home, Family Tree, Family Map, Branches, Family Stories, Research & Discoveries, Ask Stuart (and the gear)
# Home, the tree, the map and Ask Stuart say the engine's words, and the tree and the map are never inside a dropdown. A page that fits
# none of the places (a page about one family line the site has not marked as a branch, say) stays a plain link, after the map: it is
# not research, so it does not go into that dropdown. navigation.standard: false keeps the site's own list as it is.
SLOTS = ('home', 'tree', 'map', 'other', 'branches', 'stories', 'research', 'ask')
SLOT_WORDS = {'home': 'nav.home', 'tree': 'nav.familyTree', 'map': 'nav.map', 'ask': 'nav.ask'}
RESEARCH_STEMS = ARCHIVE_STEMS | {'discoveries', 'timeline', 'discovery-timeline', 'research-notes', 'notes'}
# what a link's own words say it is, for a page the settings do not name: (slot, pattern on the label)
SLOT_RULES = (
    ('home', r'^home$'),
    ('tree', r'\btree\b|\bcanvas\b|\bstammbaum'),
    ('map', r'\bmap\b|\bkarte\b|\batlas\b'),
    ('ask', r'\bask\b|\bstuart\b'),
    ('branches', r'\bbranch(es)?\b|\bfamily lines?\b'),
    ('stories', r'\bstor(y|ies)\b'),
    ('research', r'\bresearch\b|\brecords?\b|\bsources?\b|\barchive\b|\bdiscover(y|ies)\b|\btimeline\b|\bnotes\b'),
)


def standard_on(cfg):
    nav = cfg.get('navigation')
    return not (isinstance(nav, dict) and nav.get('standard') is False)


def page_file(href):
    return (href or '').split('#')[0].split('?')[0]


def nav_slot(cfg, it):
    """Where an entry of the site's nav goes in the standard bar: one of SLOTS."""
    P = cfg['_pages']
    href = page_file(it.get('href'))
    if it.get('section') == 'branches': return 'branches'
    if it.get('section') == 'stories' or (P.get('stories') and href == P['stories']): return 'stories'
    for kind in ('home', 'tree', 'map', 'ask'):
        if P.get(kind) and href == P[kind]: return kind
    if P.get('timeline') and href == P['timeline']: return 'research'
    if P.get('records') and href == P['records']: return 'research'
    stem = href[:-5].lower() if href.endswith('.html') and '/' not in href else ''
    if stem in RESEARCH_STEMS: return 'research'
    label = str(it.get('label') or '').strip().lower()
    for slot, rx in SLOT_RULES:
        if re.search(rx, label): return slot
    return 'other'


def standard_items(cfg, items):
    """The site's nav entries in the standard order, with the engine's words on Home, the tree, the map and Ask Stuart, and no
    dropdown around the tree and the map. A comment stays just before the entry it came before."""
    buckets = {s: [] for s in SLOTS}
    pending = []
    for it in items:
        if 'comment' in it:
            pending.append(it)
            continue
        slot = nav_slot(cfg, it)
        if slot in SLOT_WORDS:
            spec = {'title': SLOT_WORDS[slot]}
            it = own_words(it, spec)
            it.pop('group', None)
            for k in [k for k in it if k.startswith('group_')]: it.pop(k)
        elif slot == 'research':
            it = dict(it); it.pop('group', None)
        buckets[slot] += pending + [it]
        pending = []
    return [it for s in SLOTS for it in buckets[s]] + pending


def nav_entries(cfg):
    """What the bar shows, in order: ('link', item), ('comment', item), ('group', [(item, spec), ...]) for Research &
    Discoveries, ('stories', {...}) for Family Stories, ('branches', {...}) for Branches and ('custom', {...}) for a dropdown the site
    names itself (`"group": "Explore"` on two or more entries).

    The Discovery Timeline and the research page become one group, where the first of the two was. Either one alone is a plain link.
    Family Stories takes the place of the first story page (or of a link to the Family Stories page), and lists every story in the
    order of the events. Branches takes the place of its first page. A site that marks no page and has no story gets neither."""
    items = nav_items(cfg)
    std = standard_on(cfg)
    if std: items = standard_items(cfg, items)
    links = [i for i in items if 'comment' not in i]
    tl_file = cfg['_pages'].get('timeline')
    tl = next((i for i in links if tl_file and i.get('href') == tl_file), None)
    ar = archive_item(cfg, links)
    if ar is tl: ar = None
    # Family Stories: only when there is a story to show
    sf = cfg['_pages'].get('stories')
    told = site_stories(cfg)
    st_items = [i for i in links if sf and told and (i.get('section') == 'stories' or i.get('href') == sf)]
    br = [i for i in links if i.get('section') == 'branches']
    br_over = next((i for i in br if i.get('overview')), None)
    br_spec = {'overview': br_over, 'items': [i for i in br if i is not br_over]}
    # a dropdown the site names itself: two or more entries with the same "group" (one alone stays a plain link)
    named = {}
    for i in links:
        g = custom_group_name(i)
        if g and i.get('section') not in ('stories', 'branches') and i is not tl and i is not ar: named.setdefault(g, []).append(i)
    named = {g: members for g, members in named.items() if len(members) > 1}
    if std and len(told) == 1 and sf:
        # one story: a plain "Family Stories" link to the stories page, not a dropdown of one; the story's page lights it too
        told_one = own_words({'href': sf, '_lights': [told[0]['file']]}, {'title': 'nav.familyStories'})
    else:
        told_one = None
    member_of = {id(i): g for g, members in named.items() for i in members}
    out, placed, st_placed, br_placed, cg_placed = [], False, False, False, set()
    for it in items:
        if 'comment' in it:
            out.append(('comment', it))
        elif id(it) in member_of:
            g = member_of[id(it)]
            if g not in cg_placed:
                out.append(('custom', {'name': g, 'first': it, 'items': named[g]}))
                cg_placed.add(g)
        elif it in st_items:
            if not st_placed:
                out.append(('link', told_one) if told_one else ('stories', {'file': sf, 'stories': told}))
                st_placed = True
        elif it in br and br_spec['items']:
            if not br_placed:
                out.append(('branches', br_spec))
                br_placed = True
        elif it is tl or it is ar:
            if tl and ar:
                if not placed:
                    out.append(('group', [(tl, NAV_TIMELINE), (ar, NAV_ARCHIVE)]))
                    placed = True
            else:
                out.append(('link', own_words(it, NAV_TIMELINE if it is tl else NAV_ARCHIVE)))
        else:
            out.append(('link', it))
    if told and sf and not st_placed:
        # only Markdown stories, and no link in nav: the dropdown goes before Ask Stuart, else at the end
        ask = cfg['_pages'].get('ask')
        at = next((n for n, e in enumerate(out) if e[0] == 'link' and ask and e[1].get('href') == ask), len(out))
        out.insert(at, ('link', told_one) if told_one else ('stories', {'file': sf, 'stories': told}))
    return out


def dict_words(cfg, key):
    """The engine's own words for a key: (words in the site's default language, the attributes that give the other languages)."""
    st = i18n.settings(cfg)
    shown = i18n.raw(st['default'], key)
    attrs = ''
    if st['switcher'] or st['default'] != 'en':
        for l in st['available']:
            if l == st['default']: continue
            v = i18n.raw(l, key)
            if v != shown: attrs += ' data-label-%s="%s"' % (l, esc(v))
    return shown, attrs


def group_html(cfg, children, active):
    group, group_attrs = dict_words(cfg, NAV_GROUP)
    current = any(c[0].get('href') == active for c in children)
    ident = 'navGroupResearch'
    lines = ['            <div class="nav-group%s" data-nav-group>' % (' has-active' if current else ''),
             '                <button type="button" class="nav-group-toggle%s" aria-expanded="false" aria-controls="%s">' % (' active' if current else '', ident),
             '                    <span class="nav-group-label"%s>%s</span>' % (group_attrs, esc(group)),
             '                    <svg class="nav-chevron" viewBox="0 0 12 12" width="10" height="10" aria-hidden="true" focusable="false"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>',
             '                </button>',
             '                <div class="nav-panel" id="%s" role="group" aria-label="%s"%s>' % (ident, esc(group), group_attrs.replace('data-label-', 'data-aria-label-')),
             '                    <div class="nav-panel-inner">']
    for it, spec in children:
        on = it.get('href') == active
        title, t_attrs = dict_words(cfg, spec['title'])
        desc, d_attrs = dict_words(cfg, spec['desc'])
        lines += ['                        <a class="nav-panel-link%s" href="%s"%s>' % (' active' if on else '', esc(it.get('href') or ''), ' aria-current="page"' if on else ''),
                  '                            <svg class="nav-panel-icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">%s</svg>' % NAV_ICONS[spec['icon']],
                  '                            <span class="nav-panel-text">',
                  '                                <span class="nav-panel-title"%s>%s</span>' % (t_attrs, esc(title)),
                  '                                <span class="nav-panel-desc"%s>%s</span>' % (d_attrs, esc(desc)),
                  '                            </span>',
                  '                        </a>']
    lines += ['                    </div>', '                </div>', '            </div>']
    return lines


# a gear: an eight-toothed cog around a small hole
GEAR = ('<path d="M19.18 10.22 L21.50 10.65 L21.50 13.35 L19.18 13.78 L18.34 15.82 L19.68 17.76 L17.76 19.68 L15.82 18.34 L13.78 19.18 '
        'L13.35 21.50 L10.65 21.50 L10.22 19.18 L8.18 18.34 L6.24 19.68 L4.32 17.76 L5.66 15.82 L4.82 13.78 L2.50 13.35 L2.50 10.65 L4.82 10.22 '
        'L5.66 8.18 L4.32 6.24 L6.24 4.32 L8.18 5.66 L10.22 4.82 L10.65 2.50 L13.35 2.50 L13.78 4.82 L15.82 5.66 L17.76 4.32 L19.68 6.24 L18.34 8.18Z"/>'
        '<circle cx="12" cy="12" r="3.1"/>')
CHEVRON = '<svg class="nav-chevron" viewBox="0 0 12 12" width="10" height="10" aria-hidden="true" focusable="false"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>'


def list_group_html(cfg, ident, kind, label_key, show_key, all_key, overview, entries, active, named=None):
    """Family Stories or Branches: the name links to the overview page (when there is one) and a small button beside it
    opens the list; without an overview the name itself is the button. entries: [(href, title markup, detail markup)].
    named: (the group's name, its language attributes) when the site names the group itself, instead of the engine's word for label_key."""
    label, l_attrs = named if named else dict_words(cfg, label_key)
    current = active is not None and (active == overview or any(e[0] == active for e in entries))
    lines = ['            <div class="nav-group nav-group--list nav-group--%s%s" data-nav-group>' % (kind, ' has-active' if current else '')]
    if overview:
        on = active == overview
        show, s_attrs = dict_words(cfg, show_key)
        lines += ['                <a class="nav-group-link%s" href="%s"%s><span%s>%s</span></a>' % (
                      ' active' if current else '', esc(overview), ' aria-current="page"' if on else '', l_attrs, esc(label)),
                  '                <button type="button" class="nav-group-toggle nav-group-toggle--split" aria-expanded="false" aria-controls="%s" aria-label="%s"%s>%s</button>' % (
                      ident, esc(show), s_attrs.replace('data-label-', 'data-aria-label-'), CHEVRON)]
    else:
        lines += ['                <button type="button" class="nav-group-toggle%s" aria-expanded="false" aria-controls="%s">' % (' active' if current else '', ident),
                  '                    <span class="nav-group-label"%s>%s</span>' % (l_attrs, esc(label)),
                  '                    ' + CHEVRON,
                  '                </button>']
    lines += ['                <div class="nav-panel nav-panel--list" id="%s" role="group" aria-label="%s"%s>' % (ident, esc(label), l_attrs.replace('data-label-', 'data-aria-label-')),
              '                    <div class="nav-panel-inner">']
    if overview:
        on = active == overview
        all_text, a_attrs = dict_words(cfg, all_key)
        lines.append('                        <a class="nav-panel-link nav-panel-all%s" href="%s"%s><span class="nav-panel-title"%s>%s</span></a>' % (
            ' active' if on else '', esc(overview), ' aria-current="page"' if on else '', a_attrs, esc(all_text)))
    lines.append('                        <ul class="nav-panel-list%s">' % (' nav-panel-list--wide' if len(entries) > 8 else ''))
    for href, title, detail in entries:
        on = href == active
        lines.append('                            <li><a class="nav-panel-link%s" href="%s"%s><span class="nav-panel-text"><span class="nav-panel-title">%s</span>%s</span></a></li>' % (
            ' active' if on else '', esc(href), ' aria-current="page"' if on else '', title, ('<span class="nav-panel-desc">%s</span>' % detail) if detail else ''))
    lines += ['                        </ul>', '                    </div>', '                </div>', '            </div>']
    return lines


def stories_group_html(cfg, spec, active):
    entries = []
    for s in spec['stories']:
        if s.get('titleObj'):
            t, a = words(cfg, s['titleObj'], s.get('titleField') or 'label')
            title = '<span%s>%s</span>' % (a, esc(t)) if a else esc(t)
        else:
            title = esc(s['title'])
        fn = stories.period_fn(s)
        entries.append((s['file'], title, stories.span(cfg, fn) if fn else ''))
    return list_group_html(cfg, 'navGroupStories', 'stories', 'nav.familyStories', 'nav.showStories', 'nav.allStories', spec['file'], entries, active)


def branches_group_html(cfg, spec, active):
    entries = []
    for it in spec['items']:
        t, a = words(cfg, it, 'label')
        entries.append((it.get('href') or '', '<span%s>%s</span>' % (a, esc(t)) if a else esc(t), ''))
    over = spec['overview'].get('href') if spec['overview'] else None
    if spec['overview']:
        # a page lit through "match" (one of the branch pages the overview links to) lights the dropdown too
        for m in spec['overview'].get('match') or []:
            if m == active: active = over
    return list_group_html(cfg, 'navGroupBranches', 'branches', 'nav.branches', 'nav.showBranches', 'nav.allBranches', over, entries, active)


GEAR_SVG = '<svg class="nav-gear" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">%s</svg>' % GEAR


def avatar_setting(cfg):
    """What pages.settings.avatar asks for: None (the plain gear, the default), 'edward' (the engine's portrait) or the address of a picture."""
    page = cfg['pages'].get('settings') or {}
    v = page.get('avatar') if isinstance(page, dict) else None
    if v is None or v is False: return None
    if v is True: return 'edward'
    v = str(v).strip()
    if v.lower() in ('', 'gear', 'none'): return None
    if v.lower() == 'edward': return 'edward'
    if re.search(r'[\s"\'<>()\\]', v): return None          # not an address a picture can have; the checks warn about it
    if cfg.get('_site_dir') and not stories.site_picture(cfg['_site_dir'], v): return None      # not in the site: the plain gear
    return v


def settings_mark(cfg):
    """The picture in the Settings link: {'avatar': bool, 'html': markup}. The words "Settings" are in the link either way."""
    a = avatar_setting(cfg)
    if not a: return {'avatar': False, 'html': GEAR_SVG}
    pic = '<span class="nav-avatar"></span>' if a == 'edward' else '<img class="nav-avatar" src="%s" alt="" width="32" height="32" decoding="async">' % esc(a)
    return {'avatar': True, 'html': '<span class="nav-avatar-wrap">%s<span class="nav-gear-badge">%s</span></span>' % (pic, GEAR_SVG)}


def custom_group_html(cfg, spec, active):
    """A dropdown the site named itself ("group" on its entries): the name opens the list, the pages keep their own addresses."""
    entries = []
    for it in spec['items']:
        t, a = words(cfg, it, 'label')
        entries.append((it.get('href') or '', '<span%s>%s</span>' % (a, esc(t)) if a else esc(t), ''))
        # a page lit through "match" lights its own entry
        if active in (it.get('match') or []): active = it.get('href')
    name, attrs = words(cfg, spec['first'], 'group')
    slug = re.sub(r'[^a-z0-9]+', '-', (spec['name'] or '').lower()).strip('-') or 'group'
    ident = 'navGroup-' + slug
    label = name or spec['name']
    return list_group_html(cfg, ident, 'custom', None, None, None, None, entries, active, named=(label, attrs))


def nav_html(cfg, active):
    lang = i18n.settings(cfg)['default']
    site = cfg.get('site') or {}
    name, name_attrs = words(cfg, site, 'name')
    name = name or ''
    home = cfg['_pages']['home']
    lines = ['<nav class="main-nav" aria-label="%s">' % esc(i18n.t(lang, 'nav.site')),
             '    <div class="nav-inner">',
             '        <a href="%s" class="nav-logo"%s>%s</a>' % (esc(home), name_attrs, esc(name)),
             '        <div class="nav-links" id="navLinks">']
    for kind, it in nav_entries(cfg):
        if kind == 'comment':
            lines.append('            <!-- %s -->' % str(it['comment']).replace('--', '-'))
        elif kind == 'group':
            lines += group_html(cfg, it, active)
        elif kind == 'stories':
            lines += stories_group_html(cfg, it, active)
        elif kind == 'branches':
            lines += branches_group_html(cfg, it, active)
        elif kind == 'custom':
            lines += custom_group_html(cfg, it, active)
        else:
            href = it.get('href') or ''
            on = href == active or (active is not None and active in (it.get('_lights') or []))
            label, attrs = words(cfg, it, 'label')
            lines.append('            <a href="%s"%s%s>%s</a>' % (esc(href), ' class="active" aria-current="page"' if on else '', attrs, esc(label)))
    sp = cfg['_pages'].get('settings')
    if sp:
        # the gear, at the far right: Edward's portrait (or the site's own picture) with a small gear badge, or a plain gear
        # (pages.settings.avatar); a tooltip on a wide bar, a labelled entry at the foot of the menu
        on = active == sp
        label, l_attrs = dict_words(cfg, 'nav.settings')
        mark = settings_mark(cfg)
        lines.append('            <a class="nav-settings%s" href="%s"%s>%s'
                     '<span class="nav-settings-label"%s>%s</span></a>' % (' active' if on else '', esc(sp), ' aria-current="page"' if on else '', mark['html'], l_attrs, esc(label)))
    lines += ['        </div>',
              '        <button class="nav-toggle" id="navToggle" aria-label="%s" aria-expanded="false" aria-controls="navLinks">' % esc(i18n.t(lang, 'nav.openMenu')),
              '            <span></span><span></span><span></span>',
              '        </button>',
              '    </div>',
              '</nav>']
    return '\n'.join(lines)


def active_for(cfg, filename, nav_block=None):
    """Which nav link is lit on this page."""
    # a page that has its own entry (a story or a branch in a dropdown, say) lights that entry, whatever its old bar marked
    if filename and any(it.get('href') == filename for it in nav_items(cfg)):
        return filename
    if nav_block:
        m = re.search(r'data-active="([^"]+)"', nav_block)
        if m: return m.group(1)
        m = re.search(r'<a\b[^>]*\bhref="([^"#]+)[^"]*"[^>]*\bclass="[^"]*\bactive\b', nav_block) or \
            re.search(r'<a\b[^>]*\bclass="[^"]*\bactive\b[^"]*"[^>]*\bhref="([^"#]+)', nav_block)
        if m: return m.group(1)
    for it in nav_items(cfg):
        if it.get('href') == filename or filename in (it.get('match') or []):
            return it.get('href')
    return None


# ------------------------------------------------------------------ head and body pieces
def stuart_on(cfg):
    return bool(cfg['_pages'].get('ask'))


def follow_bar_on(cfg):
    """The map's follow bar (map.followBar): off unless a site turns it on."""
    return bool((cfg.get('map') or {}).get('followBar'))


def chat_on(cfg):
    return bool((cfg.get('chat') or {}).get('enabled'))


def chat_tag(ctx):
    return '<script src="%schat.js" data-chat="%s" defer></script>' % (ctx['base'], esc(ctx['chat']))


def widget_tag(ctx, opts):
    if opts is None: return ''
    attrs = ' data-widget'
    if opts.get('compact'): attrs += ' data-compact'
    if opts.get('avoid'): attrs += ' data-avoid="%s"' % esc(opts['avoid'])
    return '<script src="%sstuart.js"%s defer></script>' % (ctx['base'], attrs)


def tail_css(cfg, ctx):
    """Stuart's stylesheet, the chat's (only when the site turns it on), the theme and the bar, in that order."""
    out = []
    if stuart_on(cfg): out.append('<link rel="stylesheet" href="%sstuart.css">' % ctx['base'])
    if chat_on(cfg): out.append('<link rel="stylesheet" href="%schat.css">' % ctx['base'])
    if ctx.get('theme'): out.append('<link rel="stylesheet" href="%s">' % ctx['theme'])
    out.append('<link rel="stylesheet" href="%snav.css">' % ctx['base'])
    out += heritage.head_tags(cfg, ctx)      # a heritage style goes last so it wins; nothing for a site without one
    return out


def media_css(cfg, ctx):
    """The archival viewer's stylesheet, on every page of a site with media.viewer on (the tree page has it anyway)."""
    if not cfg.get('_media'): return []
    return ['<link rel="stylesheet" href="%smedia-viewer.css">' % ctx['base']]


def media_script(cfg, ctx):
    if not cfg.get('_media'): return []
    return ['<script src="%smedia-viewer.js" defer></script>' % ctx['base']]


ARCH_IMG_RE = re.compile(r'<img\b[^>]*>', re.I)


def mark_assets(src, cfg):
    """data-asset="<id>" on each picture whose file is an asset in the table, so the viewer and the wiring check find
    it by its data and not only by its place on the page. Only for a site with media.viewer on."""
    index = cfg.get('_media_index') or {}
    if not index: return src

    def one(m):
        tag = m.group(0)
        if 'data-asset=' in tag: return tag
        sm = re.search(r'\ssrc="([^"]+)"', tag)
        if not sm: return tag
        aid = index.get(norm_path(html.unescape(sm.group(1))))
        if not aid: return tag
        end = -2 if tag.endswith('/>') else -1
        return tag[:end].rstrip() + ' data-asset="%s"' % esc(aid) + tag[end:]
    return ARCH_IMG_RE.sub(one, src)


def norm_path(p):
    from urllib.parse import unquote
    p = unquote(p.split('#')[0].split('?')[0]).strip()
    while p.startswith('./'): p = p[2:]
    return p


def prefs_head(cfg, ctx):
    """The visitor's own settings (text size, motion), read in the head so the page is drawn with them from the start.
    Every page of a site with the settings page has it."""
    if not cfg['_pages'].get('settings'): return []
    return ['<script src="%sprefs.js"></script>' % ctx['base']]


def visitor_head(cfg, ctx):
    """The visitor files, in the head so the page can be held back until "Who are you?" is answered. Nothing for a site without visitor."""
    if not cfg.get('_visitor'): return []
    return ['<link rel="stylesheet" href="%svisitor.css">' % ctx['base'],
            '<script src="%svisitor-match.js"></script>' % ctx['base'],
            '<script src="%svisitor.js"></script>' % ctx['base']]


def settings_scripts(ctx):
    return ['<script src="%s"></script>' % ctx['config'], '<script src="%snav.js" defer></script>' % ctx['base']]


def fonts_links(cfg):
    fonts = (cfg.get('head') or {}).get('fonts')
    if not fonts: return []
    out = []
    if 'fonts.googleapis.com' in fonts:
        out += ['<link rel="preconnect" href="https://fonts.googleapis.com">',
                '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>']
    out.append('<link href="%s" rel="stylesheet">' % esc(fonts))
    return out


def csp_for(cfg):
    fonts = (cfg.get('head') or {}).get('fonts') or ''
    style_hosts, font_hosts = [], []
    if fonts:
        host = '%s://%s' % (urlparse(fonts).scheme or 'https', urlparse(fonts).netloc)
        style_hosts.append(host)
        font_hosts.append('https://fonts.gstatic.com' if 'fonts.googleapis.com' in host else host)
    connect = "'self'"
    # the chat calls the site's own answer service; a site that leaves the chat off keeps connect-src 'self'
    chat = cfg.get('chat') or {}
    if chat.get('enabled') and chat.get('endpoint'):
        u = urlparse(str(chat['endpoint']).strip())
        if u.scheme and u.netloc and not u.username and not u.password:
            connect += ' %s://%s' % (u.scheme, u.netloc)
    return ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'%s; font-src 'self'%s; img-src 'self' data:; "
            "connect-src %s; object-src 'none'; base-uri 'self'; form-action 'self'") % (
        ''.join(' ' + h for h in style_hosts), ''.join(' ' + h for h in font_hosts), connect)


# ------------------------------------------------------------------ the engine's own pages
def render_engine_page(kind, template, cfg, ctx, extra=None):
    page = cfg['pages'][kind]
    assets = PAGE_ASSETS[kind]
    head = []
    head += fonts_links(cfg)
    for u in assets.get('preconnect', []):
        head.append('<link rel="preconnect" href="%s" crossorigin>' % u)
    head.append('<link rel="stylesheet" href="%stokens.css">' % ctx['base'])
    sheets = page.get('stylesheets') if page.get('stylesheets') is not None else (cfg.get('head') or {}).get('stylesheets') or []
    head += ['<link rel="stylesheet" href="%s">' % esc(s) for s in sheets]
    css, js = assets['css'], assets['js']
    if kind == 'timeline' and 'record-link' in ((extra or {}).get('timelineBody') or ''):
        css, js = ['records.css'] + css, ['records.js'] + js       # a finding with a picture: it opens large in the engine's lightbox
    if kind == 'tree' and cfg['_pages'].get('timeline'):
        # each profile shows the person's findings, grouped by source, as the Discovery Timeline does (discoveries/people.json)
        css = css + ['timeline.css']
        at = js.index('tree-canvas.js')
        js = js[:at] + ['findings.js'] + js[at:]
    if cfg.get('_occupations') and kind in OCCUPATION_ASSETS:
        extra_assets = OCCUPATION_ASSETS[kind]
        css = css + [c for c in extra_assets['css'] if c not in css]
        at = js.index(extra_assets['before'])
        js = js[:at] + [j for j in extra_assets['js'] if j not in js] + js[at:]
        # the box on an occupation's evidence asks FamilyHighlights, the one rule for a region, which is in media-viewer.js.
        # The tree always has that script; the map gets it here, and only on a site whose evidence has such a box.
        if kind == 'map' and cfg.get('_occupation_boxes') and 'media-viewer.js' not in js:
            at = js.index('occupations.js')
            js = js[:at] + ['media-viewer.js'] + js[at:]
    if kind == 'map' and follow_bar_on(cfg):
        # the follow bar (map.followBar): its own files, after the map's, so a site without it is sent the page as before
        css = css + ['map-follow.css']
        js = js + ['map-follow.js']
    if kind == 'map' and (cfg.get('map') or {}).get('historicMaps') in ('uk-os', 'vintage'):
        # which vintage sheet covers a place; a site with historic maps off is sent the page as before
        at = js.index('map-ui.js')
        js = js[:at] + ['historic-maps.js'] + js[at:]
    if kind in ((cfg.get('_sides') or {}).get('pages') or []):
        css = css + ['sides.css']
        at = js.index(SIDES_BEFORE[kind])
        js = js[:at] + [j for j in ('kinship.js', 'sides.js') if j not in js] + js[at:]     # the timeline has no kinship.js of its own
    head += ['<link rel="stylesheet" href="%s%s">' % (ctx['base'], c) for c in css]
    if cfg.get('_media') and 'media-viewer.css' not in css:
        head += media_css(cfg, ctx)
    head += tail_css(cfg, ctx)
    head += prefs_head(cfg, ctx)
    head += visitor_head(cfg, ctx)
    scripts = settings_scripts(ctx) + ['<script src="%s%s"></script>' % (ctx['base'], j) for j in js]
    if cfg.get('_media') and 'media-viewer.js' not in js:
        scripts += media_script(cfg, ctx)
    if stuart_on(cfg) and cfg['widget'].get('enabled', True) and assets.get('widget'):
        widget = assets['widget']
        if kind == 'map' and follow_bar_on(cfg):      # Stuart's button keeps clear of the follow bar too
            widget = dict(widget, avoid=widget['avoid'] + ', .fb-card')
        scripts.append(widget_tag(ctx, widget))
    if ctx.get('chat'):
        scripts.append(chat_tag(ctx))
    tree = cfg.get('tree') or {}
    mp = cfg.get('map') or {}
    home_name = (mp.get('home') or {}).get('name')
    fams = ''.join('\n                        <option value="%s">%s</option>' % (esc(f.get('id')), esc(f.get('option') or f.get('label')))
                   for f in mp.get('families') or [])
    st = i18n.settings(cfg)
    title_text, title_attrs = words(cfg, page, 'title')
    if page.get('heading'):
        head_text, head_attrs = words(cfg, page, 'heading')
    elif kind in ('tree', 'map', 'ask'):
        head_text = i18n.t(st['default'], kind + '.heading')
        head_attrs = ' data-i18n="%s.heading"' % kind if st['switcher'] else ''
    else:
        head_text, head_attrs = title_text, title_attrs
    if tree.get('directLineLabel'):
        dl_text, dl_attrs = words(cfg, tree, 'directLineLabel')
        direct_line = '<span%s>%s</span>' % (dl_attrs, esc(dl_text)) if dl_attrs else esc(dl_text)
    else:
        direct_line = i18n.span(cfg, 'tree.directLine')
    legend_note = ''
    if tree.get('legendNote'):
        note_text, note_attrs = html_words(cfg, tree, 'legendNote')
        legend_note = ' <span%s>%s</span>' % (note_attrs, note_text) if note_attrs else ' ' + note_text    # the site's own words; HTML allowed
    home_url = esc(cfg['_pages']['home'])
    values = {
        'lang': esc((cfg.get('site') or {}).get('lang') or 'en-GB') if i18n.settings(cfg)['default'] == 'en' else i18n.settings(cfg)['default'],
        'viewport': assets['viewport'],
        'csp': ('    <meta http-equiv="Content-Security-Policy" content="%s">\n' % csp_for(cfg)) if assets.get('csp') else '',
        'title': esc(title_text),
        'titleAttr': title_attrs,
        'headingAttr': head_attrs,
        'description': esc(page.get('description')),
        'head': ''.join('    %s\n' % h for h in head),
        'nav': nav_html(cfg, (extra or {}).get('_active') or page['file']),
        'scripts': '\n'.join(scripts),
        'directLineLabel': direct_line,
        'homePage': esc(cfg['_pages']['home']),
        'familyOptions': fams,
        'backHome': esc(i18n.t(st['default'], 'map.backTo', place=(((mp.get('home') or {}).get('name_' + st['default']) if st['default'] != 'en' else None) or home_name)) if home_name else i18n.t(st['default'], 'map.backHome')),
        'mapNoscriptExtra': (html_words(cfg, mp, 'noscript')[0] if mp.get('noscript') else ''),   # the site's own words; HTML allowed
        'legendNote': legend_note,
        'heading': esc(head_text),
        'timelineBody': '',
        'pageBody': '',
        'treeNoscript': (html_words(cfg, tree, 'noscript')[0] if tree.get('noscript') else i18n.t(st['default'], 'tree.noscriptHome', home=home_url)),
        # the key's row for framed groups, only on a tree that has them
        'legendRegions': '                <li><span class="lg-card lg-card--frame"></span>%s</li>\n' % i18n.span(cfg, 'tree.legendRegions') if tree.get('regions') else '',
    }
    values.update({k: v for k, v in (extra or {}).items() if not k.startswith('_')})   # what only one page has: the timeline's content, made by timeline.py
    out = i18n.template(template, cfg)
    for k, v in values.items():
        out = out.replace('{{%s}}' % k, v)
    left = re.findall(r'\{\{[a-zA-Z]+\}\}', out)
    if left: raise SystemExit('template %s: no value for %s' % (kind, ', '.join(sorted(set(left)))))
    out = unlink_off_pages(out, cfg.get('_off_files'))
    return heritage.mark_html(out, cfg)


# ------------------------------------------------------------------ the site's own pages
NAV_RE = re.compile(r'<nav\b[^>]*\bclass="[^"]*\bmain-nav\b[^"]*"[^>]*>.*?</nav>', re.S)
LINK_RE = re.compile(r'[ \t]*<link\b[^>]*\bhref="([^"]+)"[^>]*>[ \t]*\n?', re.I)
SCRIPT_RE = re.compile(r'[ \t]*<script\b([^>]*)\bsrc="([^"]+)"([^>]*)>\s*</script>[ \t]*\n?', re.I)


def bare(url):
    u = url.split('?')[0].split('#')[0]
    return u if '/' not in u else None


def unlink_off_pages(src, off_files):
    """A link in the page's own words to a page that is switched off is shown as plain text, so nothing leads to a page
    that is not there. Only links to those pages are touched, and only on a site that has turned a page off."""
    if not off_files: return src
    names = '|'.join(re.escape(f) for f in sorted(off_files))
    anchor = re.compile(r'<a\b[^>]*?\bhref\s*=\s*(?:"(?:%s)(?:[#?][^"]*)?"|\'(?:%s)(?:[#?][^\']*)?\')[^>]*>(.*?)</a>' % (names, names), re.S | re.I)
    return anchor.sub(lambda m: m.group(1), src)


# ------------------------------------------------------------------ findings in a site's own pages
# <div data-findings="person:john-smith"></div>, "source:<a sources.json id>" or "recent" (with data-limit="5"): the build
# fills the block with the same source cards as the Discovery Timeline (build/timeline_page.py, grouped by
# build/findings.py), so a research summary, a story or Stuart's research notes never list one document's facts as
# separate discoveries. Only on a site with the timeline on; anywhere else, and when there is nothing to show, the block
# keeps what the page put in it.
FINDINGS_RE = re.compile(r'(<(div|section|aside)\b[^>]*\bdata-findings="([^"]*)"[^>]*>)(.*?)(</\2>)', re.S | re.I)


def findings_blocks(src, cfg, ctx):
    fx = ctx.get('findings')
    if not fx or 'data-findings=' not in src: return src, [], []
    import timeline_page
    used = {'thumbs': False}

    def fill(m):
        what = html.unescape(m.group(3)).strip()
        lim = re.search(r'\bdata-limit="(\d+)"', m.group(1))
        bodies = [timeline_page.embed_html(fx['hist'], what, cfg['_pages'], cfg, fx['full_of'], lang, int(lim.group(1)) if lim else None) for lang in fx['langs']]
        if not bodies[0]: return m.group(0)
        if 'record-link' in bodies[0]: used['thumbs'] = True
        others = ''.join('<template class="tl-embed-lang" data-lang="%s">%s</template>' % (l, b) for l, b in zip(fx['langs'][1:], bodies[1:]) if b)
        return m.group(1) + bodies[0] + others + m.group(5)
    out = FINDINGS_RE.sub(fill, src)
    if out == src: return src, [], []
    head = ['<link rel="stylesheet" href="%stimeline.css">' % ctx['base']]
    tail = ['<script src="%sfindings.js"></script>' % ctx['base']]
    if used['thumbs'] and not cfg.get('_media') and 'records.js' not in src:        # a picture opens large in the engine's lightbox, as on the timeline
        head.insert(0, '<link rel="stylesheet" href="%srecords.css">' % ctx['base'])
        tail.insert(0, '<script src="%srecords.js"></script>' % ctx['base'])
    return out, head, tail


def process_site_page(src, filename, cfg, ctx, widget_opts):
    changed = []
    m = NAV_RE.search(src)
    if m:
        active = active_for(cfg, filename, m.group(0))
        src = src[:m.start()] + nav_html(cfg, active) + src[m.end():]
        changed.append('nav')
    src = unlink_off_pages(src, cfg.get('_off_files'))
    widget_attrs = None

    def fix_link(mm):
        name = bare(mm.group(1))
        if name in ENGINE_CSS_GONE: return ''
        if name in ENGINE_SHARED: return mm.group(0).replace(mm.group(1), ctx['base'] + name)
        return mm.group(0)

    def fix_script(mm):
        nonlocal widget_attrs
        name = bare(mm.group(2))
        if name == 'stuart.js':
            widget_attrs = mm.group(1) + mm.group(3)
            return ''
        if name in ENGINE_JS_GONE: return ''
        if name in ENGINE_SHARED: return mm.group(0).replace(mm.group(2), ctx['base'] + name)
        return mm.group(0)

    src = LINK_RE.sub(fix_link, src)
    src = SCRIPT_RE.sub(fix_script, src)
    src, finds_head, finds_tail = findings_blocks(src, cfg, ctx)
    # the head ends with Stuart's stylesheet, the theme and nav.css
    i = src.lower().rfind('</head>')
    if i >= 0:
        src = src[:i] + '\n'.join(finds_head + media_css(cfg, ctx) + tail_css(cfg, ctx) + prefs_head(cfg, ctx) + visitor_head(cfg, ctx)) + '\n' + src[i:]
    # the body ends with the settings, the menu script, the archival viewer and Stuart's button
    tail = settings_scripts(ctx) + finds_tail + media_script(cfg, ctx)
    src = mark_assets(src, cfg)
    if widget_opts is not None:
        opts = dict(widget_opts)
        if widget_attrs:
            if 'data-compact' in widget_attrs: opts['compact'] = True
            a = re.search(r'data-avoid="([^"]*)"', widget_attrs)
            if a: opts.setdefault('avoid', html.unescape(a.group(1)))
        tail.append(widget_tag(ctx, opts))
    if ctx.get('chat'):
        tail.append(chat_tag(ctx))
    j = src.lower().rfind('</body>')
    if j >= 0:
        src = src[:j] + '\n'.join(tail) + '\n' + src[j:]
    return heritage.mark_html(src, cfg)


# ------------------------------------------------------------------ the sitemap
def clean_sitemap(out, off_files, admin_on, stories_off):
    """Take every entry for a page that is turned off (and for /admin/) out of a sitemap.xml the site keeps itself.
    A site without a sitemap, or with no page off and no /admin/, is left exactly as it was. Returns what was removed."""
    path = os.path.join(out, 'sitemap.xml')
    if not os.path.exists(path) or not (off_files or admin_on or stories_off): return []
    with open(path, encoding='utf-8') as f:
        text = f.read()
    removed = []

    def gone(loc):
        p = urlparse(loc.strip()).path.rstrip('/') if '://' in loc else loc.strip().split('#')[0].split('?')[0].rstrip('/')
        name = p.rsplit('/', 1)[-1]
        if admin_on and (p.endswith('/admin') or p.endswith('/admin/index.html')): return True
        if name in off_files and not os.path.exists(os.path.join(out, name)): return True
        if stories_off and re.match(r'^story-[a-z0-9-]+\.html$', name) and not os.path.exists(os.path.join(out, name)): return True
        return False

    def keep(m):
        loc = re.search(r'<loc>\s*([^<]+?)\s*</loc>', m.group(0))
        if loc and gone(html.unescape(loc.group(1))):
            removed.append(html.unescape(loc.group(1)))
            return ''
        return m.group(0)

    new = re.sub(r'[ \t]*<url>.*?</url>[ \t]*\n?', keep, text, flags=re.S)
    if new != text:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new)
    return removed
