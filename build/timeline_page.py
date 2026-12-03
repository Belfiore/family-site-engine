"""The Discovery Timeline page: the HTML for what discoveries.py found.

The page is made whole at build time, so it reads without JavaScript. engine/timeline.js adds what needs a
browser: the "since your last visit" banner, the filters, and the "show all" buttons.
"""
import datetime, html, json, re

import findings as F
import i18n

COLLAPSE_OVER = 6      # a day with more finds than this shows only the first few
COLLAPSE_SHOWN = 5
TYPES = ('person', 'record', 'photo', 'correction', 'place', 'connection')
CONFS = ('confirmed', 'probable', 'family tradition', 'unverified')
STATUSES = ('corrected', 'revised', 'withdrawn')

ICONS = {
    'person': '<circle cx="8" cy="5.2" r="2.7"/><path d="M2.6 14c.5-2.9 2.6-4.4 5.4-4.4s4.9 1.5 5.4 4.4"/>',
    'record': '<path d="M4 1.8h5.3L12.2 4.7V14.2H4z"/><path d="M9.2 1.8v3h3M6 8h4M6 10.5h4"/>',
    'photo': '<rect x="1.8" y="4" width="12.4" height="9" rx="1.4"/><circle cx="8" cy="8.5" r="2.3"/><path d="M5.6 4l.8-1.7h3.2l.8 1.7"/>',
    'correction': '<path d="M2.5 13.5l.6-3L10.8 2.8a1.4 1.4 0 012 2L5.1 12.5z"/><path d="M9.6 4l2.4 2.4"/>',
    'place': '<path d="M8 14.3s4.6-4.3 4.6-8A4.6 4.6 0 003.4 6.3c0 3.7 4.6 8 4.6 8z"/><circle cx="8" cy="6.3" r="1.7"/>',
    'connection': '<path d="M6.8 9.2a2.7 2.7 0 003.8 0l2.2-2.2a2.7 2.7 0 00-3.8-3.8L8 4.2"/><path d="M9.2 6.8a2.7 2.7 0 00-3.8 0L3.2 9a2.7 2.7 0 003.8 3.8L8 11.8"/>',
}


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def long_date(iso, lang='en'):
    d = datetime.date.fromisoformat(iso)
    return i18n.date_text(lang, d.year, d.month, d.day, weekday=(d.weekday() + 1) % 7)


def long_date_plain(iso, lang='en'):
    d = datetime.date.fromisoformat(iso)
    return i18n.date_text(lang, d.year, d.month, d.day)


def say(e, lang, field):
    """A find's words in this language: the researcher's translation if there is one, else the words as written."""
    tr = ((e.get('tr') or {}).get(lang) or {}) if lang != 'en' else {}
    return tr.get(field) or e.get(field)


def safe_url(u, allow_relative=True):
    u = (u or '').strip()
    if re.match(r'^https?://', u, re.I): return u
    if allow_relative and u and not re.match(r'^[a-z][a-z0-9+.-]*:', u, re.I) and not u.startswith('//'): return u
    return ''


URL_IN_TEXT = re.compile(r'https?://[^\s<>"\']+', re.I)
NEW_TAB = ' target="_blank" rel="noopener"'


def trim_url(u):
    """A web address found inside a sentence, without the full stop or bracket that closes the sentence."""
    while u and (u[-1] in '.,;:!?' or (u[-1] in ')]' and u.count({')': '(', ']': '['}[u[-1]]) < u.count(u[-1]))):
        u = u[:-1]
    return u


def source_html(src, lang='en'):
    """The source of a find. A web address, whether the find names one (source.url) or the source's own words contain one, is
    a link that opens in a new tab. Anything else is plain text."""
    text = src.get('text') or ''
    url = safe_url(src.get('url'), allow_relative=False)
    if url:
        return '<a class="tl-source" href="%s"%s>%s</a>' % (esc(url), NEW_TAB, esc(text))
    out, pos = [], 0
    for m in URL_IN_TEXT.finditer(text):
        u = trim_url(m.group(0))
        if not safe_url(u, allow_relative=False): continue
        out.append(esc(text[pos:m.start()]))
        out.append('<a href="%s"%s>%s</a>' % (esc(u), NEW_TAB, esc(u)))
        pos = m.start() + len(u)
    out.append(esc(text[pos:]))
    return '<span class="tl-source">%s</span>' % ''.join(out)


def count_phrase(n, lang='en'):
    return i18n.plural(lang, 'timeline.newFindings', n)


def line_label(l, lang='en'):
    """A family line's name in this language: the site's `label_de` beside the `label` of the map branch."""
    return ((l.get('tr') or {}).get(lang) or l['label']) if lang != 'en' else l['label']


def day_summary(entries, line_labels, many_lines, lang='en'):
    """'15 new findings across 6 sources, in The Hartleys and The Moreaus.' entries: the findings to count (each with its
    'group', the source it is from, when it has one). Findings and sources are counted apart: fifteen facts from one
    document are fifteen findings from one source. The same rule is in engine/timeline.js, which rewrites the sentence
    when a filter is on."""
    n, m, k = F.counts(entries, {e['id']: e.get('group') for e in entries})
    count = count_phrase(n, lang)
    if not m: what = count
    elif k == n: what = i18n.t(lang, 'timeline.sumAcross', count=count, sources=i18n.plural(lang, 'timeline.sources', m))
    else: what = i18n.t(lang, 'timeline.sumPart', count=count, k=k, sources=i18n.plural(lang, 'timeline.sources', m))
    used = [line_label(l, lang) for l in line_labels if any(l['id'] in (e.get('lines') or []) for e in entries)]
    if many_lines and used: return i18n.t(lang, 'timeline.sumLines', what=what, lines=i18n.list_text(lang, used))
    return i18n.t(lang, 'timeline.sumPlain', what=what)


def action_for(e, pages, lang='en'):
    """One quiet link to the exact person or place, or none. Never a generic page."""
    if e.get('offTree'): return None        # about someone (or a place) the tree and the map leave out: nothing there to open
    tree, mp = pages.get('tree'), pages.get('map')
    pids, pls = e.get('personIds') or [], e.get('placeIds') or []
    focus = e.get('focus') if e.get('focus') in pids else (pids[0] if pids else None)
    if e.get('type') == 'place' and pls and mp:
        return {'label': i18n.t(lang, 'timeline.showOnMap'), 'href': '%s?place=%s' % (mp, pls[0])}
    if focus and tree:
        return {'label': i18n.t(lang, 'timeline.seeInTree'), 'href': '%s#/person/%s' % (tree, focus)}
    if focus and mp:
        return {'label': i18n.t(lang, 'timeline.showOnMap'), 'href': '%s?person=%s' % (mp, focus)}
    if pls and mp:
        return {'label': i18n.t(lang, 'timeline.showOnMap'), 'href': '%s?place=%s' % (mp, pls[0])}
    return None


def icon_type(t, label):
    return ('<p class="tl-type"><svg class="tl-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" '
            'stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">%s</svg><span>%s</span></p>' % (ICONS[t], esc(label)))


def evidence(e, lang, headline):
    """What a finding says beyond its headline: why it matters, what it replaced, and whether it still stands."""
    out = []
    if say(e, lang, 'changeNote'):
        out.append('<p class="tl-context">%s</p>' % esc(say(e, lang, 'changeNote')))
    head = (e.get('headline') or '') + ' ' + (headline or '')
    was = [c for c in (e.get('change') or []) if c.get('from') and c['from'] not in head][:2]
    if was:
        out.append('<p class="tl-was">%s</p>' % esc(i18n.t(lang, 'timeline.previously', changes='; '.join('%s: %s' % (c['field'], c['from']) for c in was))))
    if e.get('status') in STATUSES:
        out.append('<p class="tl-status">%s</p>' % esc(i18n.t(lang, 'timeline.status.' + e['status'])))
    return out


def thumb_html(image, alt, full_of, lang):
    img = safe_url(image)
    if not img: return ''
    full = safe_url((full_of or {}).get(image)) or img
    # the engine's own lightbox (records.js), or the archival viewer, opens it on a click; with no script, or a middle click, it opens in a new tab
    return ('<a class="record-link tl-thumb-link" href="%s"%s aria-label="%s"><img class="tl-thumb" src="%s" alt="%s" loading="lazy" decoding="async"></a>' % (
        esc(full), NEW_TAB, esc(i18n.t(lang, 'timeline.viewFull', alt=alt) if alt else i18n.t(lang, 'timeline.viewFullNoAlt')), esc(img), esc(alt)))


def card(e, pages, show_conf=False, full_of=None, lang='en', scope='page'):
    """One finding as a card of its own: a finding with no source, or the only finding from its source.
    show_conf: timeline.showConfidence. full_of: a thumbnail's path -> the full-size file, so the picture can open large.
    scope: 'page' (the timeline), 'person' (a profile in the tree: no link back into the tree) or 'embed' (a site's page)."""
    t = e.get('type') if e.get('type') in TYPES else 'record'
    action = action_for(e, pages, lang) if scope != 'person' else None
    src = dict(e.get('source') or {})
    if src.get('text') and lang != 'en':
        src['text'] = say(e, lang, 'sourceText') or src['text']
    meta = []
    if src.get('text'):
        meta.append(source_html(src))
    if show_conf and e.get('confidence') in CONFS:
        meta.append('<span class="tl-conf" data-conf="%s">%s</span>' % (esc(e['confidence']), esc(i18n.t(lang, 'timeline.conf.' + e['confidence']))))
    if say(e, lang, 'foundBy'):
        meta.append('<span class="tl-by">%s</span>' % esc(i18n.t(lang, 'timeline.foundBy', name=say(e, lang, 'foundBy'))))
    if scope != 'page' and e.get('found'):
        meta.append('<span class="tl-when">%s</span>' % esc(i18n.t(lang, 'timeline.found', date=long_date_plain(e['found'], lang))))
    headline = say(e, lang, 'headline')
    body = [icon_type(t, i18n.t(lang, 'timeline.type.' + t)), '<h3 class="tl-headline">%s</h3>' % esc(headline)] + evidence(e, lang, headline)
    if meta:
        body.append('<p class="tl-meta">%s</p>' % '<span class="tl-dot" aria-hidden="true"> &middot; </span>'.join(meta))
    if action:
        body.append('<p class="tl-act"><a class="tl-action" href="%s">%s</a></p>' % (esc(action['href']), esc(action['label'])))
    elif scope == 'person' and pages.get('timeline'):
        body.append('<p class="tl-act"><a class="tl-action" href="%s#find-%s">%s</a></p>' % (esc(pages['timeline']), esc(e['id']), esc(i18n.t(lang, 'timeline.onTimeline'))))
    thumb = thumb_html(e.get('image'), say(e, lang, 'imageAlt') or '', full_of, lang)
    if scope == 'page':
        body[0] = ''.join('<span class="tl-alias" id="find-%s"></span>' % esc(a) for a in e.get('copies') or []) + body[0]
    return ('<li class="tl-card%s"%s data-type="%s" data-lines="%s" data-published="%s" data-status="%s" data-day="%s" data-source="%s">'
            '<div class="tl-card-text">%s</div>%s</li>') % (
        ' tl-has-thumb' if thumb else '', (' id="find-%s"' % esc(e['id'])) if scope == 'page' else '', t, esc(' '.join(e.get('lines') or [])),
        esc(e.get('published') or ''), esc(e.get('status') or 'current'), esc(e.get('found') or ''), esc(e.get('group') or ''),
        '\n'.join(body), thumb)


def finding_html(e, g, pages, show_conf, full_of, lang, scope, many_days, aliases):
    """One finding inside its source's card: its own type, words, evidence and status, and a way to its own passage.
    What the card already says (the source, the picture, who found it, the person in the tree) is not said again."""
    t = e.get('type') if e.get('type') in TYPES else 'record'
    headline = say(e, lang, 'headline')
    body = [icon_type(t, i18n.t(lang, 'timeline.type.' + t)), '<p class="tl-finding-text">%s</p>' % esc(headline)] + evidence(e, lang, headline)
    meta = []
    if show_conf and e.get('confidence') in CONFS:
        meta.append('<span class="tl-conf" data-conf="%s">%s</span>' % (esc(e['confidence']), esc(i18n.t(lang, 'timeline.conf.' + e['confidence']))))
    if say(e, lang, 'foundBy') and len(g.get('foundBy') or []) > 1:
        meta.append('<span class="tl-by">%s</span>' % esc(i18n.t(lang, 'timeline.foundBy', name=say(e, lang, 'foundBy'))))
    if many_days and e.get('found'):
        meta.append('<span class="tl-when">%s</span>' % esc(i18n.t(lang, 'timeline.found', date=long_date_plain(e['found'], lang))))
    if meta:
        body.append('<p class="tl-meta">%s</p>' % '<span class="tl-dot" aria-hidden="true"> &middot; </span>'.join(meta))
    acts = []
    # the passage that supports this finding: its own highlight on the document, or a picture of its own
    own = e.get('image') if e.get('image') and e.get('image') != g.get('image') else None
    pic = own or g.get('image')
    if pic and safe_url(pic):
        full = safe_url((full_of or {}).get(pic)) or safe_url(pic)
        if e.get('highlight'):
            acts.append('<a class="tl-passage record-link" href="%s" data-image="%s" data-highlight="%s"%s>%s</a>' % (
                esc(full), esc(pic), esc(e['highlight']), NEW_TAB, esc(i18n.t(lang, 'timeline.showPassage'))))
        elif own:
            acts.append('<a class="tl-passage record-link" href="%s" data-image="%s"%s>%s</a>' % (esc(full), esc(pic), NEW_TAB, esc(i18n.t(lang, 'timeline.viewRecord'))))
    action = action_for(e, pages, lang) if scope != 'person' else None
    focus = e.get('focus') if e.get('focus') in (e.get('personIds') or []) else None
    if action and not (focus and focus == g.get('focus') and t != 'place'):        # the card already links to that person
        label = action['label']
        if '#/person/' in action['href'] and e.get('focusName'): label = i18n.t(lang, 'timeline.seePerson', name=e['focusName'])
        acts.append('<a class="tl-action" href="%s">%s</a>' % (esc(action['href']), esc(label)))
    if acts:
        body.append('<p class="tl-act">%s</p>' % ''.join(acts))
    anchors = ''.join('<span class="tl-alias" id="find-%s"></span>' % esc(a) for a in aliases) if scope == 'page' else ''
    return ('<li class="tl-finding%s"%s data-type="%s" data-lines="%s" data-published="%s" data-status="%s" data-day="%s" data-source="%s">%s%s</li>') % (
        ' tl-has-passage' if any('tl-passage' in a for a in acts) else '', (' id="find-%s"' % esc(e['id'])) if scope == 'page' else '', t,
        esc(' '.join(e.get('lines') or [])), esc(e.get('published') or ''), esc(e.get('status') or 'current'), esc(e.get('found') or ''),
        esc(g['id']), anchors, '\n'.join(body))


def group_card(g, by_id, pages, show_conf=False, full_of=None, lang='en', scope='page', only=None):
    """A source and the findings it gave: the parent card (the source's title, linked to the original record, its kind and
    date, one picture, how many findings, who found them and when) with each finding stacked under it, newest first.
    A big group shows its first few findings and keeps the rest behind "Show all N findings" (a <details>, so it works
    without a script). only: the ids to show (a profile shows the findings about that person)."""
    fs = [by_id[f] for f in g['findings'] if f in by_id and (only is None or f in only)]
    if not fs: return ''
    n = len(fs)
    days = sorted({e.get('found') for e in fs if e.get('found')})
    many_days = len(days) > 1
    url = safe_url(g.get('url'), allow_relative=False)
    title = esc(g.get('title') or '')
    title_html = '<a class="tl-src-link" href="%s"%s>%s</a>' % (esc(url), NEW_TAB, title) if url else title
    parts = [icon_type('record', i18n.plural(lang, 'timeline.fromSource', n)).replace('class="tl-type"', 'class="tl-type tl-src-kind"', 1),
             '<h3 class="tl-headline tl-src-title">%s</h3>' % title_html]
    if g.get('meta'):
        parts.append('<p class="tl-src-meta">%s</p>' % esc(' · '.join(g['meta'])))
    meta = []
    by = [b for b in (g.get('foundBy') or [])]
    if by:
        meta.append('<span class="tl-by">%s</span>' % esc(i18n.t(lang, 'timeline.foundBy', name=i18n.list_text(lang, by))))
    if days:
        when = (i18n.t(lang, 'timeline.foundRange', start=long_date_plain(days[0], lang), end=long_date_plain(days[-1], lang)) if many_days
                else i18n.t(lang, 'timeline.found', date=long_date_plain(days[0], lang)))
        meta.append('<span class="tl-when">%s</span>' % esc(when))
    if meta:
        parts.append('<p class="tl-meta">%s</p>' % '<span class="tl-dot" aria-hidden="true"> &middot; </span>'.join(meta))
    acts = []
    focus = g.get('focus')
    off = all(e.get('offTree') for e in fs if e.get('focus') == focus) if focus else True
    if scope != 'person' and focus and not off and g.get('focusName'):
        if pages.get('tree'):
            acts.append('<a class="tl-action" href="%s#/person/%s">%s</a>' % (esc(pages['tree']), esc(focus), esc(i18n.t(lang, 'timeline.seePerson', name=g['focusName']))))
        elif pages.get('map'):
            acts.append('<a class="tl-action" href="%s?person=%s">%s</a>' % (esc(pages['map']), esc(focus), esc(i18n.t(lang, 'timeline.showOnMap'))))
    if scope != 'page' and pages.get('timeline'):
        acts.append('<a class="tl-action" href="%s#src-%s">%s</a>' % (esc(pages['timeline']), esc(g['id']), esc(i18n.t(lang, 'timeline.onTimeline'))))
    if acts:
        parts.append('<p class="tl-act">%s</p>' % ''.join(acts))
    pictured = next((e for e in fs if e.get('image') == g.get('image')), None)
    alt = (say(pictured, lang, 'imageAlt') if pictured else '') or g.get('imageAlt') or ''
    thumb = thumb_html(g.get('image'), alt, full_of, lang)
    rows = [finding_html(e, g, pages, show_conf, full_of, lang, scope, many_days, e.get('copies') or (g.get('duplicates') or {}).get(e['id']) or []) for e in fs]
    if n > F.EXPAND_UP_TO:
        rest = n - F.SHOWN_FOLDED
        listing = ('<ol class="tl-findings">%s</ol><details class="tl-findings-more"><summary>'
                   '<span class="tl-closed">%s</span><span class="tl-opened">%s</span></summary><ol class="tl-findings">%s</ol></details>') % (
            '\n'.join(rows[:F.SHOWN_FOLDED]), esc(i18n.plural(lang, 'timeline.showAllFindings', n)), esc(i18n.t(lang, 'timeline.showFewer')), '\n'.join(rows[F.SHOWN_FOLDED:]))
    else:
        listing = '<ol class="tl-findings">%s</ol>' % '\n'.join(rows)
    types = [t for t in TYPES if any(e.get('type') == t for e in fs)]
    lines = sorted({l for e in fs for l in e.get('lines') or []})
    return ('<li class="tl-card tl-group%s"%s data-group="%s" data-count="%d" data-types="%s" data-lines="%s" data-published="%s" data-day="%s">'
            '<div class="tl-group-head"><div class="tl-card-text">%s</div>%s</div>%s</li>') % (
        ' tl-has-thumb' if thumb else '', (' id="src-%s"' % esc(g['id'])) if scope == 'page' else '', esc(g['id']), n, ' '.join(types), esc(' '.join(lines)),
        esc(max((e.get('published') or '' for e in fs), default='')), esc(days[-1] if days else ''), '\n'.join(parts), thumb, listing)


def item_html(kind, x, by_id, pages, show_conf, full_of, lang, scope='page', only=None):
    return group_card(x, by_id, pages, show_conf, full_of, lang, scope, only) if kind == 'group' else card(x, pages, show_conf, full_of, lang, scope)


def person_items(hist, pid):
    """A profile's findings, by source: [(kind, x, ids)] newest first, with only the findings about that person."""
    by_id = {e['id']: e for e in hist['entries']}
    mine = [e for e in hist['entries'] if pid in (e.get('personIds') or []) and not e.get('duplicateOf')]
    groups = {g['id']: g for g in hist.get('groups') or []}
    seen, out = set(), []
    for e in mine:      # the history is newest first
        g = groups.get(e.get('group'))
        if g and g['id'] in seen: continue
        if g:
            ids = [f for f in g['findings'] if pid in (by_id[f].get('personIds') or [])]
            seen.add(g['id'])
            out.append(('group', g, ids) if len(ids) > 1 else ('find', by_id[ids[0]], None))
        else:
            out.append(('find', e, None))
    return out


def render_body(entries, line_labels, cfg, pages, since=None, full_of=None, lang='en', groups=None):
    """The page's content: heading, banner, filters, and a section for each day with findings, in one language.
    groups: the history's source groups (findings.attach). Without them every finding is a card of its own."""
    T = lambda key, **kw: esc(i18n.t(lang, key, **kw))
    show_conf = bool((cfg.get('timeline') or {}).get('showConfidence'))
    many_lines = len([l for l in line_labels if any(l['id'] in (e.get('lines') or []) for e in entries)]) >= 2
    hist = {'entries': entries, 'groups': groups or []}
    by_id = {e['id']: e for e in entries}
    names = {l['id']: line_label(l, lang) for l in line_labels}
    parts = ['<div class="tl-root" data-collapse-over="%d" data-collapse-shown="%d" data-lines="%s">' % (
        COLLAPSE_OVER, COLLAPSE_SHOWN, esc(json.dumps(names, ensure_ascii=False))),
        '<header class="tl-head"><h1>%s</h1>'
        '<p class="tl-lede">%s</p>%s</header>' % (
            T('timeline.heading'), T('timeline.lede'),
            ('<p class="tl-since">%s</p>' % T('timeline.since', date=long_date_plain(since, lang))) if since else ''),
        '<div class="tl-banner" id="tlBanner" role="status" hidden><p class="tl-banner-text" id="tlBannerText"></p>'
        '<button type="button" class="tl-banner-go" id="tlJump">%s</button></div>' % T('timeline.jump')]
    # filters (shown by the script; they do nothing without it)
    types = [t for t in TYPES if any(e.get('type') == t for e in entries)]
    fl = []
    if many_lines:
        fl.append('<fieldset class="tl-fset"><legend>%s</legend><div class="tl-chips" data-filter="line">'
                  '<button type="button" class="tl-chip" data-value="" aria-pressed="true">%s</button>%s</div></fieldset>' % (T('timeline.familyLine'), T('timeline.allLines'), ''.join(
                      '<button type="button" class="tl-chip" data-value="%s" aria-pressed="false">%s</button>' % (esc(l['id']), esc(names[l['id']]))
                      for l in line_labels if any(l['id'] in (e.get('lines') or []) for e in entries))))
    if len(types) > 1:
        fl.append('<fieldset class="tl-fset"><legend>%s</legend><div class="tl-chips" data-filter="type">'
                  '<button type="button" class="tl-chip" data-value="" aria-pressed="true">%s</button>%s</div></fieldset>' % (T('timeline.typeOfFind'), T('timeline.allTypes'), ''.join(
                      '<button type="button" class="tl-chip" data-value="%s" aria-pressed="false">%s</button>' % (t, T('timeline.type.' + t)) for t in types)))
    if fl:
        parts.append('<details class="tl-filters" id="tlFilters" hidden><summary>%s</summary>%s</details>' % (T('timeline.filter'), ''.join(fl)))
    parts.append('<p class="tl-empty" id="tlEmpty" hidden>%s</p>' % T('timeline.noMatch'))
    if not entries:
        parts.append('<p class="tl-none">%s</p>' % T('timeline.none'))
    parts.append('<ol class="tl-days" id="tlDays">')
    for day, items in F.placed(hist):
        if not day: continue
        extra = len(items) > COLLAPSE_OVER
        cards = []
        for i, (kind, x) in enumerate(items):
            c = item_html(kind, x, by_id, pages, show_conf, full_of, lang)
            if extra and i >= COLLAPSE_SHOWN: c = c.replace('<li class="tl-card', '<li class="tl-card tl-extra', 1)
            cards.append(c)
        here = F.findings_on(items, by_id, day=day)
        shown = len(F.findings_on(items, by_id))
        parts.append('<li class="tl-day" data-date="%s" data-count="%d"><section aria-labelledby="day-%s">'
                     '<header class="tl-day-head"><h2 class="tl-date" id="day-%s"><time datetime="%s">%s</time></h2>'
                     '<p class="tl-summary">%s</p></header><ol class="tl-list">%s</ol>%s</section></li>' % (
                         day, len(here), day, day, day, esc(long_date(day, lang)), esc(day_summary(here, line_labels, many_lines, lang)), '\n'.join(cards),
                         ('<button type="button" class="tl-more" hidden>%s</button>' % esc(i18n.plural(lang, 'timeline.showAll', shown))) if extra else ''))
    parts.append('</ol>')
    parts.append('<noscript><p class="tl-noscript">%s</p></noscript>' % T('timeline.noscript'))
    parts.append('</div>')
    return '\n'.join(parts)


def person_html(hist, pid, pages, cfg, full_of=None, lang='en', scope='person'):
    """A profile's Discoveries: the person's findings grouped by source, newest first. Empty when there are none.
    scope 'person' is the profile in the tree (no link back into the tree); 'embed' is the same list in a site's page."""
    by_id = {e['id']: e for e in hist['entries']}
    show_conf = bool((cfg.get('timeline') or {}).get('showConfidence'))
    items = person_items(hist, pid)
    if not items: return ''
    n = sum(len(ids) if kind == 'group' else 1 for kind, x, ids in items)
    m = len({x['id'] if kind == 'group' else x.get('group') for kind, x, ids in items} - {None})
    return '<div class="tl-embed" data-scope="%s"><p class="tl-embed-count">%s</p><ol class="tl-list">%s</ol></div>' % (scope,
        esc(i18n.t(lang, 'timeline.personCount', findings=i18n.plural(lang, 'timeline.findings', n), sources=i18n.plural(lang, 'timeline.sources', m)) if m
            else i18n.plural(lang, 'timeline.findings', n)),
        '\n'.join(item_html(kind, x, by_id, pages, show_conf, full_of, lang, scope, ids) for kind, x, ids in items))


def embed_html(hist, what, pages, cfg, full_of=None, lang='en', limit=None):
    """A data-findings block in a site's own page, in one language: 'person:<id>' (that person's findings, by source),
    'source:<sources.json id>' (one source and its findings) or 'recent' (the newest cards, data-limit of them, 5 by
    default). Empty when there is nothing to show."""
    by_id = {e['id']: e for e in hist['entries']}
    show_conf = bool((cfg.get('timeline') or {}).get('showConfidence'))
    kind, _, arg = what.partition(':')
    kind, arg = kind.strip().lower(), arg.strip()
    if kind == 'person' and arg:
        return person_html(hist, arg, pages, cfg, full_of, lang, 'embed')
    if kind == 'source' and arg:
        g = next((g for g in hist.get('groups') or [] if arg in (g.get('sourceId'), g['id'])), None)
        if not g: return ''
        body = group_card(g, by_id, pages, show_conf, full_of, lang, 'embed') if g['count'] > 1 else card(by_id[g['findings'][0]], pages, show_conf, full_of, lang, 'embed')
        return '<div class="tl-embed" data-scope="embed"><ol class="tl-list">%s</ol></div>' % body
    if kind == 'recent':
        items = [it for _, its in F.placed(hist) for it in its][:limit or 5]
        if not items: return ''
        return '<div class="tl-embed" data-scope="embed"><ol class="tl-list">%s</ol></div>' % '\n'.join(
            item_html(k, x, by_id, pages, show_conf, full_of, lang, 'embed') for k, x in items)
    return ''
