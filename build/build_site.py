#!/usr/bin/env python3
"""Build a family site with the engine.

    python3 build/build_site.py --site path/to/site --out path/to/_site

The site folder holds site.config.json, data/ (people.json, sources.json, and places.json if the site has a
map), images and the site's own pages. The result in --out is a complete static site, ready for GitHub Pages
or any static host, with this engine's files inside it under engine/<version>/. Nothing in the result loads
code from anywhere else, so a copy of it keeps working on its own.

Steps, in order (any failure stops the build and leaves the live site as it was):
  1. read site.config.json and check it;
  2. check the data against the schema and against itself (validate.py);
  3. copy the site's files;
  4. copy the engine's files to engine/<version>/;
  5. build Stuart's index, if the site has Stuart;
  6. write the site settings for the browser (site-config.js) and the theme;
  7. build the chat index, if the site turns the chat on (chat/index.json);
  8. make the engine's pages (tree, map, Stuart) from the templates;
  9. bring the site's own pages in line: the navigation bar, the engine's files, Stuart's button,
     and the chat button when the site turns the chat on;
  10. write engine-build.json, saying what was built from what.

A site that turns on the Discovery Timeline (timeline.enabled) also gets, after step 4, the history of what has
been found since it was published last (--previous says where that history is; see docs/discovery-timeline.md),
and its page, made in step 8. A site that does not is built exactly as before.

When privacy.hideLiving is on, step 1 works on an anonymous copy of the site (build/privacy.py). The chat index is made from that same copy, and the check before engine-build.json reads the index with everything else.
"""
import argparse, datetime, fnmatch, hashlib, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import access, admin_page, archive, chat_index, heritage, i18n, media, pages, photos, privacy, records_page, settings_page, sitecfg, stories, timeline, validate  # noqa: E402

ALWAYS_SKIP = {'.git', '.github', 'node_modules', '.DS_Store', '_site', 'site.config.json', '__pycache__'}


def engine_version():
    with open(os.path.join(ENGINE_ROOT, 'VERSION'), encoding='utf-8') as f:
        return f.read().strip()


def short_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()[:10]


def skipped(rel, patterns):
    parts = rel.split(os.sep)
    if any(p in ALWAYS_SKIP for p in parts): return True
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel + '/', p) or rel.startswith(p.rstrip('/') + '/') for p in patterns)


def copy_site(site, out, patterns):
    n = 0
    for root, dirs, files in os.walk(site):
        rel_root = os.path.relpath(root, site)
        rel_root = '' if rel_root == '.' else rel_root
        dirs[:] = [d for d in dirs if not skipped(os.path.join(rel_root, d), patterns)]
        for f in files:
            rel = os.path.join(rel_root, f)
            if skipped(rel, patterns): continue
            dst = os.path.join(out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(site, rel), dst)
            n += 1
    return n


def browser_settings(cfg, version, base, data_urls, kb_url):
    """What the engine's scripts read in the browser, as window.FamilySite."""
    site = cfg.get('site') or {}
    st = cfg.get('stuart') or {}
    out = {
        'engine': {'version': version, 'base': base},
        'site': {'name': site.get('name'), 'familyName': site.get('familyName'), 'lang': site.get('lang')},
        'pages': cfg['_pages'],
        'data': data_urls,
        'archive': kb_url,
        'tree': cfg.get('tree') or {},
        'map': cfg.get('map') or {},
        'stuart': {'anchors': st.get('anchors') or []},
    }
    # only a site that turns these on has the keys, so every other site's settings file is as it was
    if cfg.get('_visitor'):
        out['visitor'] = access.browser_visitor(cfg['_visitor'])
    if cfg.get('_access'):
        out['access'] = {'logout': '/__gate/logout'}
    if cfg.get('_sides'):           # only a site with "Show side" on (sides.enabled) has this key
        out['sides'] = cfg['_sides']
    if cfg.get('_media'):           # only a site with the archival viewer on (media.viewer) has this key
        out['media'] = cfg['_media']
    hl = media.browser_highlights(cfg)      # only a site that sets one of the highlight settings has this key
    if hl: out['highlights'] = hl
    lang = i18n.settings(cfg)
    if lang['active']:      # likewise only a site that sets a language other than English, or more than one
        out['language'] = {'default': lang['default'], 'available': lang['available']}
        for k, v in site.items():   # name_de, familyName_de: the site's own words in other languages
            if isinstance(v, str) and k.rpartition('_')[0] in ('name', 'familyName') and k.rpartition('_')[2] in i18n.languages():
                out['site'][k] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Build a family site with the engine.')
    ap.add_argument('--site', default='.', help='the site folder (with site.config.json)')
    ap.add_argument('--out', default='_site', help='where to write the built site')
    ap.add_argument('--keep', action='store_true', help='do not empty --out first')
    ap.add_argument('--previous', help='the site as last published (a folder holding discoveries/state.json, or the file), or "none" for the '
                                       'first build with the Discovery Timeline on. Used only when timeline.enabled is true.')
    ap.add_argument('--now', help='the time of this publication, like 2026-11-26T10:00:00Z (default: now). For tests.')
    args = ap.parse_args(argv)
    site, out = os.path.abspath(args.site), os.path.abspath(args.out)
    version = engine_version()
    base = 'engine/%s/' % version

    # 1. settings
    cfg = sitecfg.load(site)
    # 1b. living relatives shown only as a relationship (privacy.hideLiving): the whole build works on an anonymous copy
    hide = None
    if privacy.enabled(cfg):
        site, hide, pwarn = privacy.prepare(site, cfg)
        for w in pwarn: print('warning:', w)
        print('privacy: %d living %s shown by relationship only' % (hide['count'], 'person' if hide['count'] == 1 else 'people'))
        cfg = sitecfg.load(site)
    try:
        return _build(args, site, out, version, base, cfg, hide)
    finally:
        privacy.cleanup(hide)


def _build(args, site, out, version, base, cfg, hide):
    problems = validate.check_config(cfg)
    # 2. data
    report = validate.validate_site(site, cfg)
    for w in report['warnings'] + problems['warnings']:
        print('warning:', w)
    feats = validate.check_features(site, cfg)
    lerr, lwarn = i18n.check(cfg)
    feats['errors'] += lerr
    feats['warnings'] += lwarn
    for w in feats['warnings']:
        print('warning:', w)
    errors = report['errors'] + problems['errors'] + feats['errors']
    chat_problem = chat_index.problem(site, cfg)
    if chat_problem:
        errors.append(chat_problem)
    if errors:
        for e in errors: print('error:', e)
        print('The build stopped: %d problem%s to fix (see docs/data-format.md).' % (len(errors), '' if len(errors) == 1 else 's'))
        return 1

    # 3. the site's own files
    if os.path.exists(out) and not args.keep:
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)
    exclude = list((cfg.get('publish') or {}).get('exclude') or [])
    exclude += list(cfg.get('_classic_tree_files') or [])  # older illustrated tree, hidden unless tree.showClassic
    tl_on = bool(cfg['_pages'].get('timeline'))
    # the Markdown of the stories (and any draft) is read here and published as pages, never as the files themselves
    exclude.append(sitecfg.STORIES_DIR.replace(os.sep, '/'))
    exclude.append('occupations.suggestions.json')     # a researcher's list written by tools/backfill-occupations.py; never published
    exclude.append('highlights.suggestions.json')      # likewise tools/suggest-highlights.py
    exclude.append('story-candidates')                 # and the folder tools/story-candidates.py writes its suggestions in
    exclude += ['highlights.check.html', '*.regions.json']      # and the contact sheet (tools/check-highlights.py) and recovered regions (tools/regions-from-baked.py)
    if tl_on:      # the researcher's notes and the backfill script's suggestions are read here, never published as they are
        exclude += [os.path.relpath(timeline.curated_path(site, cfg), site), 'discoveries.suggestions.json']
    n = copy_site(site, out, exclude)

    # 4. the engine
    # the timeline's files go only to a site that has the timeline, so any other site's build is as it was
    # (likewise the visitor files go only to a site that turns visitor.enabled on)
    # (the translation files and the language runtime are not sent as they are: step 4 writes the words each script needs into it)
    not_sent = ([] if tl_on else ['timeline.css', 'timeline.js', 'findings.js']) + ([] if cfg.get('_visitor') else ['visitor.js', 'visitor.css', 'visitor-match.js']) + ['i18n', 'i18n.js']
    # (the files of the Stories and Records pages and of the settings page go only to a site that has that page)
    if not (cfg['pages'].get('stories') or cfg['pages'].get('records') or cfg['pages'].get('photos')): not_sent.append('content-pages.css')
    if not cfg['pages'].get('photos'): not_sent += ['photos.js', 'photos.css']
    if not cfg.get('_admin'): not_sent += ['admin.js', 'admin.css']
    if not cfg['_pages'].get('settings'): not_sent += ['settings.js', 'settings.css', 'prefs.js']
    # (the occupation files go only to a site that has an occupation to show, and has not turned them off)
    if not cfg.get('_occupations'): not_sent += ['occupations.js', 'occupations.css']
    # (the "Show side" files go only to a site that turns sides.enabled on)
    if not cfg.get('_sides'): not_sent += ['sides.js', 'sides.css']
    # (the follow bar's files go only to a site that turns map.followBar on)
    if not (cfg.get('map') or {}).get('followBar'): not_sent += ['map-follow.js', 'map-follow.css']
    # (the vintage-map choice goes only to a site that turns historic maps on)
    if (cfg.get('map') or {}).get('historicMaps') not in ('uk-os', 'vintage'): not_sent.append('historic-maps.js')
    # (the chat's files go only to a site that turns chat.enabled on)
    chat_on = bool((cfg.get('chat') or {}).get('enabled'))
    if not chat_on: not_sent += ['chat.js', 'chat.css']
    not_sent.append('media-selectors.json')      # read by the build; the browser gets the list in site-config.js
    # (the heritage styles, their fonts and heritage.js go only to a site that applied a style or has the settings page)
    if not heritage.wanted(cfg): not_sent.append('heritage.js')
    if not cfg.get('_admin'): not_sent.append('themes')       # a site with only a style gets just that style's files, below
    shutil.copytree(os.path.join(ENGINE_ROOT, 'engine'), os.path.join(out, base), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*not_sent))
    if cfg.get('_style') and not cfg.get('_admin'): heritage.copy_assets(os.path.join(ENGINE_ROOT, 'engine'), os.path.join(out, base), cfg)
    i18n.bundle(os.path.join(out, base), cfg)

    # 4b. the Discovery Timeline: what is new since the last publication
    tl_body, tl_info = None, None
    if tl_on:
        try:
            tl_body, tl_info = timeline.run(site, cfg, out, args.previous, args.now, version)
        except timeline.TimelineError as e:
            print('error: Discovery Timeline: %s' % e)
            print('The build stopped. The live site is as it was.')
            return 1
        for w in tl_info['warnings']: print('warning: Discovery Timeline:', w)

    # 5. Stuart's index
    kb_url, counts = None, None
    if cfg['_pages'].get('ask'):
        kb_url, counts, size = archive.build_archive(site, cfg, out)

    # 5b. archival media: the asset table for the browser, only for a site with the viewer on; the review report always
    media_report = None
    if media.settings(cfg):
        name, media_report = media.write(site, out, cfg)
        cfg['_media'] = {'assets': '%s?v=%s' % (name, short_hash(os.path.join(out, name))), 'selectors': media.selectors()}
        cfg['_media_index'] = media.index(site, cfg)
    else:
        media_report = media.review(site, cfg)      # every site, with or without data/assets.json
    if not media.highlights_on(cfg):
        print('note: media: highlights are switched off for this site (media.highlights: false): no region is drawn, and none is asked for')
    else:
        for line in media.report_lines(media_report) if media_report else []:
            print('note: ' + line)
    # the row on the Settings page is there only when a visitor has a box to turn off: a region the viewer draws, or
    # the box on an occupation's evidence
    cfg['_highlights_shown'] = bool(media.highlights_on(cfg) and ((media.settings(cfg) and (media_report or {}).get('drawn')) or cfg.get('_occupation_boxes')))

    # 6. settings for the browser, and the theme
    ddir = (cfg.get('data') or {}).get('dir') or 'data'
    data_urls = {}
    for k in ('people', 'sources', 'places'):
        p = os.path.join(site, ddir, k + '.json')
        if os.path.exists(p): data_urls[k] = '%s/%s.json?v=%s' % (ddir, k, short_hash(p))
    settings = browser_settings(cfg, version, base, data_urls, kb_url)
    body = ('/* Written by the family site engine (%s) from site.config.json. Do not edit: change site.config.json. */\n'
            'window.FamilySite = %s;\n') % (version, json.dumps(settings, ensure_ascii=False, indent=1))
    with open(os.path.join(out, 'site-config.js'), 'w', encoding='utf-8') as f: f.write(body)
    ctx = {'base': base, 'config': 'site-config.js?v=%s' % short_hash(os.path.join(out, 'site-config.js'))}
    if tl_info:       # the findings grouped by source, for the data-findings blocks in the site's own pages (step 8)
        ctx['findings'] = {'hist': tl_info['history'], 'full_of': tl_info['full_of'], 'langs': tl_info['langs']}
    theme = cfg.get('theme') or {}
    if theme:
        css = '/* Written by the family site engine from "theme" in site.config.json. */\n:root {\n%s}\n' % ''.join(
            '    %s: %s;\n' % (k if k.startswith('--') else '--' + k, v) for k, v in theme.items())
        with open(os.path.join(out, 'site-theme.css'), 'w', encoding='utf-8') as f: f.write(css)
        ctx['theme'] = 'site-theme.css?v=%s' % short_hash(os.path.join(out, 'site-theme.css'))

    # 7. the chat index, only when the site turns the chat on. The address is already checked, above.
    # When privacy.hideLiving is on, site is the anonymous copy, so the index sees the same people as every other page.
    chat_info = None
    if chat_on:
        chat_info = chat_index.build(site, cfg, out)
        ctx['chat'] = 'chat/index.json?v=%s' % short_hash(os.path.join(out, 'chat', 'index.json'))

    # 8. the engine's pages
    made = []
    for kind in ('tree', 'map', 'ask', 'timeline', 'stories', 'records', 'settings', 'photos'):      # photos last: it reads the pages before it
        page = cfg['pages'].get(kind)
        if not page: continue
        with open(os.path.join(ENGINE_ROOT, 'templates', kind + '.html'), encoding='utf-8') as f:
            tpl = f.read()
        if kind == 'stories':          # the list and one page for each story
            made += stories.build(site, out, cfg, ctx, tpl, pages.render_engine_page)
            continue
        if kind == 'photos':
            text, photo_report = photos.build(site, out, cfg, made, short_hash)
            for group, lines in zip(('note', 'warning'), photos.report_lines(photo_report)):
                for line in lines: print('%s: %s' % (group, line))
        extra = ({'pageBody': text} if kind == 'photos' else {'timelineBody': tl_body} if kind == 'timeline' else {'pageBody': records_page.body(site, cfg)} if kind == 'records'
                 else {'pageBody': settings_page.body(cfg)} if kind == 'settings' else None)
        with open(os.path.join(out, page['file']), 'w', encoding='utf-8') as f:
            f.write(pages.render_engine_page(kind, tpl, cfg, ctx, extra))
        made.append(page['file'])

    # 7b. the settings page, only for a site that turns it on: /admin/, outside the navigation bar and the search index
    if cfg.get('_admin'):
        with open(os.path.join(ENGINE_ROOT, 'templates', 'admin.html'), encoding='utf-8') as f:
            tpl = f.read()
        os.makedirs(os.path.join(out, 'admin'), exist_ok=True)
        with open(os.path.join(out, 'admin', 'index.html'), 'w', encoding='utf-8') as f:
            f.write(admin_page.render(tpl, cfg, ctx, version, site))

    # 9. the site's own pages
    widget = cfg.get('widget') or {}
    excluded = set((cfg.get('process') or {}).get('exclude') or [])
    processed = []
    for name in sorted(os.listdir(out)):
        if not name.endswith('.html') or name in made or name in excluded: continue
        path = os.path.join(out, name)
        with open(path, encoding='utf-8') as f:
            src = f.read()
        opts = None
        if cfg['_pages'].get('ask') and widget.get('enabled', True) and name not in (widget.get('exclude') or []):
            opts = dict((widget.get('pages') or {}).get(name) or {})
        with open(path, 'w', encoding='utf-8') as f:
            f.write(pages.process_site_page(src, name, cfg, ctx, opts))
        processed.append(name)

    # 8b. private access: the worker that keeps everything behind the family password (only when access.enabled)
    gate = None
    if cfg.get('_access'):
        for clash in ('_worker.js', '_routes.json'):
            if os.path.exists(os.path.join(out, clash)):
                print('error: the site has a file called %s, which the access gate needs for itself. Rename it.' % clash)
                return 1
        gate = access.build(out, cfg)
    # 8b. a sitemap the site keeps itself: no entry for a page that is off, and none for /admin/
    removed = pages.clean_sitemap(out, cfg.get('_off_files') or {}, bool(cfg.get('_admin')), cfg['pages'].get('stories') is None)
    for r in removed: print('note: sitemap.xml: removed the entry for %s' % r)

    # 8c. living relatives: nothing written may still name one, including the chat index (only when privacy.hideLiving)
    if hide:
        leaks = privacy.check(out, hide)
        if leaks:
            for e in leaks: print('error:', e)
            print('The build stopped: a living person is still named. Change the file so it uses the relationship, or leave them out.')
            return 1

    # 10. what was built
    info = {'engine': version, 'built': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'site': (cfg.get('site') or {}).get('name'), 'channel': (cfg.get('engine') or {}).get('channel'),
            'enginePages': made, 'sitePages': processed, 'files': n, 'stuart': counts,
            'warnings': len(report['warnings'] + problems['warnings'])}
    if gate:          # likewise only a protected site
        info['access'] = gate
    if cfg.get('_visitor'):
        info['visitor'] = True
    if chat_info:     # only a site with the chat on has this key, so other sites' files are unchanged
        info['chat'] = {'passages': chat_info['passages']}
    if hide:          # only a site that hides living relatives has this key
        info['privacy'] = {'hideLiving': True, 'people': hide['count']}
    if tl_info:       # only a site with the timeline on has this key, so other sites' files are unchanged
        info['timeline'] = {k: tl_info[k] for k in ('file', 'mode', 'new', 'entries', 'since')}
    with open(os.path.join(out, 'engine-build.json'), 'w', encoding='utf-8') as f: json.dump(info, f, indent=1)
    print('built %s with engine %s: %d files, engine pages %s, %d site pages%s%s' % (
        info['site'] or site, version, n, ', '.join(made) or 'none', len(processed),
        ', Stuart: %d people, %d sections' % (counts['people'], counts['sections']) if counts else '',
        ', chat: %d passages' % chat_info['passages'] if chat_info else ''))
    if tl_info:
        print('discovery timeline: %s; %d new find%s, %d in the history (%s)' % (
            tl_info['mode'], tl_info['new'], '' if tl_info['new'] == 1 else 's', tl_info['entries'], tl_info['previous']))
        for n_ in tl_info['notes']: print('note:', n_)
    if gate:
        print('private access: _worker.js written for Cloudflare Pages project %s (set the SITE_PASSWORD secret; see docs/access.md)' % gate['project'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
