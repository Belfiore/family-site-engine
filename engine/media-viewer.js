/* @i18n media */
/* Family site engine: the archival media viewer. One viewer for every archival picture on the site: the family tree's
 * documents and photographs, the map's records, the timeline's finds, stories and the site's own pages.
 *
 *   FamilyMediaViewer.open(items, index, { opener, label, highlight })   show items[index]; items are plain objects (below).
 *                                      highlight: the id of one of the picture's highlights to select and zoom to, when the
 *                                      data has it verified (a finding's own passage); otherwise the picture opens as usual
 *   FamilyMediaViewer.close()
 *   FamilyMediaViewer.isOpen()
 *   FamilyMediaViewer.asset(path)      a promise of the asset the build made for a file (media-assets.json), or null
 *   FamilyMediaViewer.wire(root)       wire the archival pictures of a page (only on a site with media.viewer on)
 *
 * An item: { file, thumb, original, pdf, title, caption, alt, description, transcription, translation, summary, date,
 * dateDisplay, place, language, people: [{ id, name, living, life, tree }], establishes, significance,
 * source: { title, repository, date, note, url, file }, originalUrl, highlights: [{ id, label, region, transcription }],
 * bakedHighlight, type }. Every field but file is optional; an empty field is not shown. When the site has the asset
 * table (media.viewer), what the build knows about the file fills in what the item leaves out.
 *
 * Highlights are drawn only as the build passes them on (verified, and not about a living or hidden person), as an SVG
 * over the picture inside the same transform, so they stay on their words at every zoom. The picture is never changed.
 * The Highlights button (and the H key) turns them on and off; the choice is the visitor's, kept for the site.
 * Markup: #lightbox, #lbImg and .lb-text are kept from the tree's earlier viewer, which the sites' own tests read.
 * See docs/archival-media.md.
 *
 * FamilyHighlights, below, is the one place the browser keeps the rules for a region: the viewer, a picture in a page
 * and the box on an occupation's evidence (occupations.js) all ask it, so they cannot disagree.
 *
 *   FamilyHighlights.area(region)      the share of the picture the region's bounding box covers, or null when the
 *                                      region is missing or not usable
 *   FamilyHighlights.tooBig(region)    true when that share is the limit or more: the region marks the page, not the
 *                                      evidence, and is never drawn (build/media.py has the same rule, too_large)
 *   FamilyHighlights.drawable(region)  true only for a usable region under the limit. Nothing else is ever drawn:
 *                                      a missing region is no box, never the whole picture
 *   FamilyHighlights.maxArea()         the limit: 0.85, or the site's own media.highlightMaxArea
 *   FamilyHighlights.overlaps(regions) for a list of regions, which of them lie over another one (true or false for
 *                                      each): those are drawn as an outline only, so two tints never pile up
 *   FamilyHighlights.enabled()         false only when the site's owner has switched every highlight off
 *                                      (media.highlights: false): then nothing is drawn and there is no button
 *   FamilyHighlights.on()              true when the visitor has highlights on (the default) and the site has not
 *                                      switched them off
 *   FamilyHighlights.set(on)           the visitor's choice, saved for this site and applied at once on every picture
 *   FamilyHighlights.onChange(fn)      fn(on) after the choice changes, here or in another tab
 *   FamilyHighlights.style()           'marker' (a red line and a soft yellow tint) or 'gold' (media.highlightStyle)
 *
 * The visitor's choice is one of the site's visitor settings (prefs.js: FamilyPrefs 'highlights', in localStorage under
 * fse-prefs.v1:<path of the site>), the same value the Settings page shows. On a site without the Settings page this
 * script reads and writes that same key itself. It is on <html> as the class fse-hl-off, which is all the stylesheets
 * need to hide every box at once; the style is on <html> as fse-hl-gold when the site asks for gold.
 */
(function () {
    'use strict';
    if (window.FamilyHighlights) return;
    var MAX_AREA = 0.85;            // the same number as HIGHLIGHT_MAX_AREA in build/media.py (tests/test_media.py holds them together)
    function num(v) { return typeof v === 'number' && isFinite(v); }
    function settings() { return (window.FamilySite || {}).highlights || {}; }
    function maxArea() { var v = settings().maxArea; return num(v) && v > 0 && v <= 1 ? v : MAX_AREA; }
    function area(r) {
        if (!r || typeof r !== 'object') return null;
        if (r.type === 'rect') {
            if (!(num(r.x) && num(r.y) && num(r.w) && num(r.h))) return null;
            if (r.x < 0 || r.y < 0 || r.w <= 0 || r.h <= 0 || r.x + r.w > 1.0001 || r.y + r.h > 1.0001) return null;
            return r.w * r.h;
        }
        if (r.type === 'polygon' && Array.isArray(r.points) && r.points.length >= 3) {
            var x0 = 1, y0 = 1, x1 = 0, y1 = 0;
            for (var i = 0; i < r.points.length; i++) {
                var p = r.points[i];
                if (!(Array.isArray(p) && p.length === 2 && num(p[0]) && num(p[1]) && p[0] >= 0 && p[0] <= 1 && p[1] >= 0 && p[1] <= 1)) return null;
                x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]);
            }
            return (x1 - x0) * (y1 - y0);
        }
        return null;
    }
    function tooBig(r) { var a = area(r); return a !== null && a >= maxArea() - 1e-9; }
    function box(r) {
        if (!r) return null;
        if (r.type === 'rect') return { x: r.x, y: r.y, w: r.w, h: r.h };
        if (r.type === 'polygon' && Array.isArray(r.points) && r.points.length) {
            var xs = r.points.map(function (p) { return p[0]; }), ys = r.points.map(function (p) { return p[1]; });
            var x = Math.min.apply(null, xs), y = Math.min.apply(null, ys);
            return { x: x, y: y, w: Math.max.apply(null, xs) - x, h: Math.max.apply(null, ys) - y };
        }
        return null;
    }
    // two boxes that only share an edge do not overlap: they must lie over each other by more than a hair
    function overlaps(list) {
        var bs = (list || []).map(box), E = 0.002;
        return bs.map(function (a, i) {
            return !!a && bs.some(function (b, j) {
                return j !== i && b && Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > E && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > E;
            });
        });
    }

    // ---- the visitor's choice: on or off, kept with the site's other visitor settings
    var html = document.documentElement, subs = [];
    var ROOT = '/';
    try { var me = document.currentScript; if (me && me.src) ROOT = new URL('../../', me.src).pathname; } catch (_) {}
    var KEY = 'fse-prefs.v1:' + ROOT;           // the same key as prefs.js, for a site that does not load it
    var mine = null;                            // the choice when there is no FamilyPrefs and no storage to keep it in
    function stored() {
        try { var r = JSON.parse(localStorage.getItem(KEY) || 'null'); if (r && r.v === 1) return r; } catch (_) {}
        return { v: 1 };
    }
    function enabled() { return !settings().off; }
    function chosen() {
        var P = window.FamilyPrefs;
        if (P && P.get) return P.get('highlights') !== 'off';
        if (mine !== null) return mine;
        return stored().highlights !== 'off';
    }
    function on() { return enabled() && chosen(); }
    function style() { return settings().style === 'gold' ? 'gold' : 'marker'; }
    function paint() {
        if (!window.FamilyPrefs) html.classList.toggle('fse-hl-off', !chosen());   // prefs.js does this itself where it is loaded
        html.classList.toggle('fse-hl-gold', style() === 'gold');
    }
    function tell() { var v = on(); subs.slice().forEach(function (f) { try { f(v); } catch (_) {} }); }
    function set(v) {
        v = !!v;
        var P = window.FamilyPrefs;
        if (P && P.set) { P.set('highlights', v ? 'on' : 'off'); return v; }       // FamilyPrefs tells us back, below
        mine = v;
        try {
            var r = stored(), any = false, k;
            if (v) delete r.highlights; else r.highlights = 'off';
            for (k in r) if (k !== 'v') any = true;
            if (any) localStorage.setItem(KEY, JSON.stringify(r)); else localStorage.removeItem(KEY);
        } catch (_) {}
        paint(); tell();
        return v;
    }
    if (window.FamilyPrefs && window.FamilyPrefs.on) window.FamilyPrefs.on(function (name) { if (name === 'highlights' || name === null) tell(); });
    else window.addEventListener('storage', function (e) { if (e.key === KEY) { mine = null; paint(); tell(); } });
    paint();
    // the site's settings arrive after this script on some pages
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', paint);

    window.FamilyHighlights = {
        MAX_AREA: MAX_AREA, maxArea: maxArea, area: area, tooBig: tooBig, overlaps: overlaps,
        drawable: function (r) { return area(r) !== null && !tooBig(r); },
        enabled: enabled, on: on, set: set, style: style,
        onChange: function (f) { if (typeof f === 'function') subs.push(f); }
    };
})();
(function () {
    'use strict';
    if (window.FamilyMediaViewer) return;
    var HL = window.FamilyHighlights;
    var I = window.FamilyI18n, doc = document, html = doc.documentElement;
    var me = doc.currentScript, ROOT = '/';
    try { if (me && me.src) ROOT = new URL('../../', me.src).pathname; } catch (_) {}
    var KEY_PANEL = 'fse-media-panel';
    function reduced() { return window.FamilyPrefs ? window.FamilyPrefs.reduceMotion() : !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); }
    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
    // The words of a finding: the translation first, in the reader's language, then the words as written. With no
    // translation in the data there is nothing to put first, and the words as written stand alone as before.
    function findingWords(h) {
        var as = pick(h, 'transcription'), tr = pick(h, 'translation');
        if (!as && !tr) return '';
        if (!tr || tr === as) return '<p class="mv-finding-text">' + esc(as || tr) + '</p>';
        return '<p class="mv-finding-text mv-finding-tr">' + esc(tr) + '</p>' +
            (as ? '<p class="mv-finding-text mv-finding-orig"><span class="mv-finding-k">' + esc(I.t('media.asWritten')) + '</span> ' + esc(as) + '</p>' : '');
    }
    function pick(o, f) { return o ? (I && I.pick ? I.pick(o, f) : o[f]) : undefined; }
    function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
    function session(k, v) { try { if (v === undefined) return sessionStorage.getItem(k); sessionStorage.setItem(k, v); } catch (_) { return null; } return null; }

    // ------------------------------------------------------------------ the asset table (media-assets.json)
    var tablePromise = null;
    function table() {
        if (tablePromise) return tablePromise;
        var m = (window.FamilySite || {}).media;
        if (!m || !m.assets) return (tablePromise = Promise.resolve({}));
        tablePromise = fetch(new URL(m.assets, location.origin + ROOT).href, { credentials: 'same-origin' })
            .then(function (r) { return r.ok ? r.json() : { assets: {} }; }).then(function (d) { return (d && d.assets) || {}; }, function () { return {}; });
        return tablePromise;
    }
    // a picture's key in the table: its path from the top of the site, decoded, without a query or fragment
    function keyOf(src) {
        if (!src) return '';
        var u;
        try { u = new URL(src, location.href); } catch (_) { return String(src); }
        if (u.origin !== location.origin) return u.href;
        var p = decodeURIComponent(u.pathname);
        return p.indexOf(ROOT) === 0 ? p.slice(ROOT.length) : p.replace(/^\//, '');
    }
    function findAsset(t, it) {
        var keys = [it.file, it.original, it.thumb].map(keyOf);
        for (var i = 0; i < keys.length; i++) if (keys[i] && t[keys[i]]) return t[keys[i]];
        for (var k in t) { var a = t[k]; if (a.thumb && keys.indexOf(keyOf(a.thumb)) >= 0) return a; if (a.original && keys.indexOf(keyOf(a.original)) >= 0) return a; }
        return null;
    }
    // the item as shown: what the caller gave, with what the build knows filling the gaps
    function enrich(it, a) {
        if (!a) return it;
        var out = {}, k;
        for (k in a) out[k] = a[k];
        for (k in it) if (it[k] !== undefined && it[k] !== null && it[k] !== '' && k !== 'file') out[k] = it[k];
        if (a.highlights) out.highlights = a.highlights;           // highlights come from the data only
        if (a.bakedHighlight) out.bakedHighlight = true;
        out.file = it.file;
        return out;
    }

    // ------------------------------------------------------------------ the markup, made once
    var root = null, el = {}, V = { items: [], i: 0, s: 1, tx: 0, ty: 0, fit: 1, iw: 1, ih: 1, opener: null, tab: null, sel: null, scroll: null, label: '' };
    function icon(d) { return '<svg class="i" viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="' + d + '"/></svg>'; }
    function build() {
        if (root) return;
        var old = doc.getElementById('lightbox');
        if (old) old.parentNode.removeChild(old);           // a page that still carries the tree's older markup
        root = doc.createElement('div');
        root.className = 'lb mv-root';
        root.id = 'lightbox';
        root.setAttribute('role', 'dialog');
        root.setAttribute('aria-modal', 'true');
        root.setAttribute('aria-labelledby', 'lbTitle');
        root.hidden = true;
        root.innerHTML =
            '<div class="lb-top mv-top">' +
                '<div class="mv-head"><h2 id="lbTitle" class="lb-title"></h2><p class="mv-count" aria-live="polite"></p></div>' +
                '<div class="lb-tools mv-tools">' +
                    '<button class="lb-btn mv-out" id="lbOut" type="button" aria-label="' + esc(I.t('media.zoomOut')) + '">' + icon('M5 10h10') + '</button>' +
                    '<span class="mv-pct" aria-hidden="true"></span>' +
                    '<button class="lb-btn mv-in" id="lbIn" type="button" aria-label="' + esc(I.t('media.zoomIn')) + '">' + icon('M5 10h10M10 5v10') + '</button>' +
                    '<button class="lb-btn mv-fit" id="lbReset" type="button" aria-label="' + esc(I.t('media.fitLabel')) + '">' + esc(I.t('media.fit')) + '</button>' +
                    '<button class="lb-btn mv-actual" type="button" aria-label="' + esc(I.t('media.actualLabel')) + '">1:1</button>' +
                    '<button class="lb-btn mv-panel-toggle" type="button" aria-expanded="true" aria-controls="lbSide">' + icon('M3 4h14v12H3zM12 4v12') + '<span class="mv-sr">' + esc(I.t('media.panelHide')) + '</span></button>' +
                    '<a class="lb-btn mv-open" id="lbOpen" target="_blank" rel="noopener"></a>' +
                    '<button class="lb-btn lb-close mv-close" id="lbClose" type="button" aria-label="' + esc(I.t('media.close')) + '">' + icon('M5 5l10 10M15 5L5 15') + '</button>' +
                '</div>' +
            '</div>' +
            '<div class="lb-main mv-main">' +
                '<div class="lb-stage mv-stage" id="lbStage">' +
                    '<img class="mv-ph" alt="" aria-hidden="true">' +
                    '<div class="mv-layer"><img id="lbImg" alt="" draggable="false"><svg class="mv-hl" viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true" focusable="false"></svg></div>' +
                    '<p class="mv-note" hidden></p>' +
                    // the Highlights button floats over the bottom right corner of the picture, where the eye already is
                    '<button class="lb-btn mv-hl-toggle" type="button" aria-pressed="true" aria-keyshortcuts="h"><span class="mv-hl-dot" aria-hidden="true"></span><span class="mv-hl-word">' + esc(I.t('media.highlights')) + '</span><span class="mv-hl-state" aria-hidden="true"></span></button>' +
                '</div>' +
                '<aside class="lb-side mv-side" id="lbSide" aria-label="' + esc(I.t('media.about')) + '"><div class="mv-grip" aria-hidden="true"></div><div class="mv-side-in"></div></aside>' +
            '</div>' +
            '<div class="mv-foot">' +
                '<button class="lb-btn mv-prev" type="button" aria-label="' + esc(I.t('media.prev')) + '">' + icon('M12 4l-6 6 6 6') + '</button>' +
                '<div class="lb-strip mv-strip" id="lbStrip" role="group" aria-label="' + esc(I.t('media.strip')) + '"></div>' +
                '<button class="lb-btn mv-next" type="button" aria-label="' + esc(I.t('media.next')) + '">' + icon('M8 4l6 6-6 6') + '</button>' +
            '</div>' +
            '<p class="mv-sr mv-live" role="status" aria-live="polite"></p>';
        doc.body.appendChild(root);
        var q = function (s) { return root.querySelector(s); };
        el = { title: q('.lb-title'), count: q('.mv-count'), stage: q('.mv-stage'), layer: q('.mv-layer'), img: q('#lbImg'), ph: q('.mv-ph'), hl: q('.mv-hl'),
               note: q('.mv-note'), side: q('.mv-side'), body: q('.mv-side-in'), strip: q('.mv-strip'), prev: q('.mv-prev'), next: q('.mv-next'),
               zin: q('.mv-in'), zout: q('.mv-out'), fit: q('.mv-fit'), actual: q('.mv-actual'), pct: q('.mv-pct'), hlToggle: q('.mv-hl-toggle'),
               hlState: q('.mv-hl-state'), live: q('.mv-live'),
               panel: q('.mv-panel-toggle'), open: q('.mv-open'), close: q('.mv-close'), main: q('.mv-main') };
        bind();
        HL.onChange(function () { if (root && !root.hidden) hlState(); });      // the Settings page in another tab, or a reset
        panelState(session(KEY_PANEL) !== 'closed');
    }

    // ------------------------------------------------------------------ zoom and pan: one transform for the picture and its highlights
    function stageSize() { var r = el.stage.getBoundingClientRect(); return { w: r.width, h: r.height, x: r.left, y: r.top }; }
    function apply(animate) {
        var st = stageSize(), sw = V.iw * V.s, sh = V.ih * V.s, pad = 48;
        // never lose the picture: centred when it is smaller than the stage, otherwise no edge more than a margin inside
        V.tx = sw <= st.w ? (st.w - sw) / 2 : clamp(V.tx, st.w - sw - pad, pad);
        V.ty = sh <= st.h ? (st.h - sh) / 2 : clamp(V.ty, st.h - sh - pad, pad);
        el.layer.classList.toggle('is-animating', !!animate && !reduced());
        el.layer.style.transform = 'translate(' + V.tx + 'px,' + V.ty + 'px) scale(' + V.s + ')';
        el.pct.textContent = Math.round(V.s * 100) + '%';
        el.zout.disabled = V.s <= V.fit + 1e-6;
        el.zin.disabled = V.s >= maxScale() - 1e-6;
        el.actual.hidden = !(V.fit < 0.999);
        el.stage.classList.toggle('is-zoomed', V.s > V.fit + 1e-3);
    }
    function maxScale() { return Math.max(V.fit * 8, 4); }
    function fitView(animate) {
        var st = stageSize();
        V.fit = Math.min((st.w - 32) / V.iw, (st.h - 32) / V.ih, 1.5);
        if (!(V.fit > 0)) V.fit = 1;
        V.s = V.fit; V.tx = (st.w - V.iw * V.s) / 2; V.ty = (st.h - V.ih * V.s) / 2;
        apply(animate);
    }
    function zoomAt(x, y, ns, animate) {
        ns = clamp(ns, V.fit, maxScale());
        var wx = (x - V.tx) / V.s, wy = (y - V.ty) / V.s;
        V.s = ns; V.tx = x - wx * ns; V.ty = y - wy * ns; apply(animate);
    }
    function zoomBy(k) { var st = stageSize(); zoomAt(st.w / 2, st.h / 2, V.s * k, true); }
    // double click or double tap: fit, then twice, then four times, then fit again
    function cycleAt(x, y) {
        var r = V.s / V.fit;
        zoomAt(x, y, r < 1.5 ? V.fit * 2 : r < 3 ? V.fit * 4 : V.fit, true);
    }
    // a region of the picture, in fractions, brought to the middle at a size that shows it whole
    function focusRegion(rg) {
        var b = bounds(rg); if (!b) return;
        var st = stageSize(), w = b.w * V.iw, h = b.h * V.ih;
        var ns = clamp(Math.min((st.w * 0.7) / Math.max(w, 1), (st.h * 0.5) / Math.max(h, 1)), V.fit, maxScale());
        V.s = ns; V.tx = st.w / 2 - (b.x + b.w / 2) * V.iw * ns; V.ty = st.h / 2 - (b.y + b.h / 2) * V.ih * ns;
        apply(true);
    }
    function bounds(rg) {
        if (!rg) return null;
        if (rg.type === 'rect') return { x: rg.x, y: rg.y, w: rg.w, h: rg.h };
        if (rg.type === 'polygon' && rg.points && rg.points.length) {
            var xs = rg.points.map(function (p) { return p[0]; }), ys = rg.points.map(function (p) { return p[1]; });
            var x = Math.min.apply(null, xs), y = Math.min.apply(null, ys);
            return { x: x, y: y, w: Math.max.apply(null, xs) - x, h: Math.max.apply(null, ys) - y };
        }
        return null;
    }

    // ------------------------------------------------------------------ the controls
    function bind() {
        el.close.addEventListener('click', close);
        el.zin.addEventListener('click', function () { zoomBy(1.4); });
        el.zout.addEventListener('click', function () { zoomBy(1 / 1.4); });
        el.fit.addEventListener('click', function () { fitView(true); });
        el.actual.addEventListener('click', function () { var st = stageSize(); zoomAt(st.w / 2, st.h / 2, 1, true); });
        el.prev.addEventListener('click', function () { go(V.i - 1); });
        el.next.addEventListener('click', function () { go(V.i + 1); });
        el.hlToggle.addEventListener('click', hlFlip);
        ['pointerdown', 'pointerup', 'dblclick', 'wheel'].forEach(function (t) { el.hlToggle.addEventListener(t, function (e) { e.stopPropagation(); }); });   // it sits on the stage: pressing it never pans, zooms or turns the page
        el.panel.addEventListener('click', function () { var open = el.panel.getAttribute('aria-expanded') !== 'true'; panelState(open); session(KEY_PANEL, open ? 'open' : 'closed'); setTimeout(function () { fitView(false); }, 0); });
        el.strip.addEventListener('click', function (e) { var b = e.target.closest('[data-i]'); if (b) go(+b.getAttribute('data-i')); });
        el.body.addEventListener('click', function (e) {
            var t = e.target.closest('[data-tab]');
            if (t) { V.tab = t.getAttribute('data-tab'); side(); var nt = el.body.querySelector('[data-tab="' + V.tab + '"]'); if (nt) nt.focus(); return; }
            var f = e.target.closest('[data-finding]');
            if (f) { select(f.getAttribute('data-finding'), true); }
        });
        el.hl.addEventListener('click', function (e) { var r = e.target.closest('[data-hl]'); if (r) { e.stopPropagation(); select(r.getAttribute('data-hl'), false); } });
        el.img.addEventListener('load', function () {
            V.iw = el.img.naturalWidth || 1; V.ih = el.img.naturalHeight || 1;
            el.layer.style.width = V.iw + 'px'; el.layer.style.height = V.ih + 'px';
            el.stage.classList.remove('is-loading');
            fitView(false);
            wanted();
        });
        // the pointer: drag to pan when zoomed in, swipe to the next item when not, two fingers to pinch, tap twice to zoom
        var st = el.stage, ptrs = {}, start = null, pinch = null, lastTap = 0;
        st.addEventListener('pointerdown', function (e) {
            if (e.target.closest('[data-hl]')) return;
            ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
            try { st.setPointerCapture(e.pointerId); } catch (_) {}
            var ids = Object.keys(ptrs);
            if (ids.length === 1) { start = { x: e.clientX, y: e.clientY, tx: V.tx, ty: V.ty, t: Date.now(), zoomed: V.s > V.fit + 1e-3 }; st.classList.add('is-panning'); }
            else if (ids.length === 2) { var a = ptrs[ids[0]], b = ptrs[ids[1]]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, s: V.s }; start = null; }
        });
        st.addEventListener('pointermove', function (e) {
            if (!ptrs[e.pointerId]) return;
            ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
            var ids = Object.keys(ptrs);
            if (ids.length >= 2 && pinch) {
                var a = ptrs[ids[0]], b = ptrs[ids[1]], r = stageSize();
                zoomAt((a.x + b.x) / 2 - r.x, (a.y + b.y) / 2 - r.y, pinch.s * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d);
                return;
            }
            if (start && start.zoomed) { V.tx = start.tx + e.clientX - start.x; V.ty = start.ty + e.clientY - start.y; apply(false); }
        });
        function up(e) {
            if (start && ptrs[e.pointerId]) {
                var dx = e.clientX - start.x, dy = e.clientY - start.y, dt = Date.now() - start.t;
                if (!start.zoomed && Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5 && dt < 700) go(V.i + (dx < 0 ? 1 : -1));
                else if (e.pointerType !== 'mouse' && Math.abs(dx) < 10 && Math.abs(dy) < 10 && dt < 300) {
                    var now = Date.now(), r = stageSize();
                    if (now - lastTap < 320) { cycleAt(e.clientX - r.x, e.clientY - r.y); lastTap = 0; } else lastTap = now;
                }
            }
            delete ptrs[e.pointerId];
            if (!Object.keys(ptrs).length) { start = null; pinch = null; st.classList.remove('is-panning'); }
        }
        st.addEventListener('pointerup', up); st.addEventListener('pointercancel', up);
        st.addEventListener('wheel', function (e) {
            e.preventDefault();
            var r = stageSize();
            zoomAt(e.clientX - r.x, e.clientY - r.y, V.s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0018)));
        }, { passive: false });
        st.addEventListener('dblclick', function (e) { var r = stageSize(); cycleAt(e.clientX - r.x, e.clientY - r.y); });
        window.addEventListener('resize', function () { if (root && !root.hidden) fitView(false); });
        doc.addEventListener('keydown', onKey, true);
    }
    // the Highlights button as the visitor's choice stands: pressed or not, the word On or Off beside it. On a picture
    // with the boxes in its pixels the button is switched off and says neither: the visitor's choice changes nothing there
    function hlState() {
        var on = HL.on();
        el.hlToggle.setAttribute('aria-pressed', String(on));
        el.hlState.textContent = el.hlToggle.disabled ? '' : I.t(on ? 'media.on' : 'media.off');
        root.classList.toggle('mv-hl-off', !on);
    }
    // the button or the H key: only where there is something to turn off (not hidden, not a picture with the boxes in its pixels)
    function hlFlip() {
        if (el.hlToggle.hidden || el.hlToggle.disabled) return false;
        var on = HL.set(!HL.on());
        hlState();
        el.live.textContent = I.t(on ? 'media.highlightsOn' : 'media.highlightsOff');
        return true;
    }
    function onKey(e) {
        if (!root || root.hidden) return;
        var inText = e.target.closest && e.target.closest('.lb-text, input, textarea');
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
        if (e.key === 'Tab') { trap(e); e.stopPropagation(); return; }
        if (inText) return;
        var handled = true;
        if (e.key === 'ArrowRight' && !e.target.closest('[role=tablist]')) go(V.i + 1);
        else if (e.key === 'ArrowLeft' && !e.target.closest('[role=tablist]')) go(V.i - 1);
        else if (e.key === '+' || e.key === '=') zoomBy(1.4);
        else if (e.key === '-' || e.key === '_') zoomBy(1 / 1.4);
        else if (e.key === '0') fitView(true);
        else if ((e.key === 'h' || e.key === 'H') && !e.ctrlKey && !e.metaKey && !e.altKey) handled = hlFlip();
        else handled = false;
        if (handled) { e.preventDefault(); e.stopPropagation(); }
        else e.stopPropagation();          // the page behind does not hear keys while the viewer is open
    }
    function trap(e) {
        var f = Array.prototype.filter.call(root.querySelectorAll('button, a[href], [tabindex]:not([tabindex="-1"])'), function (n) { return !n.disabled && !n.hidden && n.offsetParent !== null; });
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && doc.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && doc.activeElement === last) { e.preventDefault(); first.focus(); }
        else if (!root.contains(doc.activeElement)) { e.preventDefault(); first.focus(); }
    }
    function panelState(open) {
        el.panel.setAttribute('aria-expanded', String(open));
        el.panel.querySelector('.mv-sr').textContent = I.t(open ? 'media.panelHide' : 'media.panelShow');
        el.panel.setAttribute('aria-label', I.t(open ? 'media.panelHide' : 'media.panelShow'));
        el.main.classList.toggle('is-noside', !open);
    }

    // ------------------------------------------------------------------ open, close, move
    function open(items, index, opts) {
        opts = opts || {};
        items = (items || []).filter(function (x) { return x && x.file; });
        if (!items.length) return;
        build();
        var wasOpen = !root.hidden;
        V.items = items; V.label = opts.label || '';
        V.want = opts.highlight || null;      // a finding's own passage, selected once the picture and its data are in
        if (!wasOpen) {
            V.opener = opts.opener || doc.activeElement;
            V.scroll = { x: window.scrollX, y: window.scrollY };
        }
        el.strip.innerHTML = items.length > 1 ? items.map(function (m, k) {
            var t = m.title || m.caption || m.alt || '';
            return '<button type="button" data-i="' + k + '" aria-label="' + esc(I.t('media.count', { n: k + 1, total: items.length }) + (t ? ': ' + t : '')) + '"><img src="' + esc(m.thumb || m.file) + '" alt="" loading="lazy" decoding="async"></button>';
        }).join('') : '';
        root.classList.toggle('is-single', items.length < 2);
        if (!wasOpen) {
            root.hidden = false;
            html.classList.add('mv-open'); doc.body.classList.add('lb-open');
            root.classList.toggle('is-entering', !reduced());
            setTimeout(function () { root.classList.remove('is-entering'); }, 260);
        }
        hlState();
        el.live.textContent = '';
        show(clamp(index || 0, 0, items.length - 1));
        if (!wasOpen) el.close.focus({ preventScroll: true });
    }
    function close() {
        if (!root || root.hidden) return;
        root.hidden = true;
        V.want = null;
        html.classList.remove('mv-open'); doc.body.classList.remove('lb-open');
        el.img.removeAttribute('src'); el.ph.removeAttribute('src');
        var o = V.opener, sc = V.scroll;
        V.opener = null;
        try { if (o && o.focus && doc.contains(o)) o.focus({ preventScroll: true }); } catch (_) {}
        if (sc) window.scrollTo(sc.x, sc.y);
    }
    function go(i) {
        if (i < 0 || i >= V.items.length || i === V.i) return;
        V.want = null;
        show(i);
    }
    function show(i) {
        V.i = i; V.sel = null;
        var raw = V.items[i];
        var m = raw;
        V.current = m;
        render(m);
        table().then(function (t) {
            if (V.items[V.i] !== raw || root.hidden) return;
            var a = findAsset(t, raw);
            if (a) { V.current = enrich(raw, a); render(V.current, true); }
            wanted();
        });
        // the next and the previous load quietly, nothing else
        [i - 1, i + 1].forEach(function (k) { var n = V.items[k]; if (n) { var im = new Image(); im.decoding = 'async'; im.src = n.file; } });
    }
    function render(m, again) {
        var title = pick(m, 'title') || pick(m, 'caption') || m.alt || '';
        el.title.textContent = title;
        el.count.textContent = V.items.length > 1 ? I.t('media.count', { n: V.i + 1, total: V.items.length }) + (V.label ? ' · ' + V.label : '') : (V.label || '');
        el.prev.disabled = V.i <= 0; el.next.disabled = V.i >= V.items.length - 1;
        Array.prototype.forEach.call(el.strip.children, function (b, k) { b.setAttribute('aria-current', k === V.i ? 'true' : 'false'); if (k === V.i && !again) b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
        if (!again) {
            el.img.alt = m.alt || title;
            el.stage.classList.add('is-loading');
            if (m.thumb && m.thumb !== m.file) el.ph.src = m.thumb; else el.ph.removeAttribute('src');
            el.img.removeAttribute('src');
            el.img.src = m.file;
        }
        // the link at the top: the original record where there is one, else the full scan or the PDF
        var orig = m.originalUrl || (m.source && m.source.url) || m.external || '';
        var scan = m.pdf || m.original || m.file;
        el.open.href = orig || scan;
        el.open.textContent = orig ? I.t('media.openOriginal') : m.pdf ? I.t('media.openPdf') : I.t('media.openScan');
        highlights(m);
        if (!again || !V.tab) V.tab = m.transcription ? 'transcription' : m.translation ? 'translation' : m.summary ? 'summary' : null;
        side();
    }
    // the regions of an item that are drawn: none on a baked picture, and never one that is unusable or covers the page.
    // The overlay, the list of findings and "Show the passage" all read this, so a region is in all three or in none.
    function regions(m) {
        if (!m || m.bakedHighlight) return [];
        return (m.highlights || []).filter(function (h) { return h && HL.drawable(h.region); });
    }
    function highlights(m) {
        var hs = regions(m);
        var baked = !!m.bakedHighlight;
        var draw = HL.enabled();              // the owner's switch: off means no box and no button, on any picture
        el.hlToggle.hidden = !draw || (!hs.length && !baked);
        el.hlToggle.disabled = baked;
        hlState();
        el.hlToggle.title = baked ? I.t('media.highlightsBaked') : '';
        el.note.hidden = !baked;
        el.note.textContent = baked ? I.t('media.highlightsBaked') : '';
        var over = HL.overlaps(hs.map(function (h) { return h.region; }));
        el.hl.innerHTML = baked || !draw ? '' : hs.map(function (h, k) {
            var r = h.region || {}, lab = esc(pick(h, 'label') || '');
            var shape = r.type === 'polygon' && r.points ? '<polygon points="' + r.points.map(function (p) { return p[0] + ',' + p[1]; }).join(' ') + '"/>' :
                r.type === 'rect' ? '<rect x="' + r.x + '" y="' + r.y + '" width="' + r.w + '" height="' + r.h + '"/>' : '';
            return shape ? '<g class="mv-box' + (over[k] ? ' is-overlap' : '') + '" data-hl="' + esc(h.id) + '"><title>' + lab + '</title>' + shape + '</g>' : '';
        }).join('');
    }
    function wanted() {
        if (!V.want || !V.iw || el.stage.classList.contains('is-loading')) return;
        var w = V.want, m = V.current || {};
        if (!regions(m).some(function (x) { return x.id === w; })) return;       // not verified, held back or too large to draw: the picture fitted, as usual
        V.want = null;
        select(w, true);
    }
    function select(id, move) {
        var m = V.current || {}, h = regions(m).filter(function (x) { return x.id === id; })[0];
        if (!h) return;
        V.sel = id;
        Array.prototype.forEach.call(el.hl.querySelectorAll('[data-hl]'), function (g) { g.classList.toggle('is-selected', g.getAttribute('data-hl') === id); });
        if (move) focusRegion(h.region);
        side();
        var f = el.body.querySelector('[data-finding="' + id + '"]'); if (f && !move) f.scrollIntoView({ block: 'nearest' });
    }

    // ------------------------------------------------------------------ the panel: only what the data holds
    function row(label, value, cls) { return value ? '<div class="mv-row' + (cls ? ' ' + cls : '') + '"><h3>' + esc(label) + '</h3>' + value + '</div>' : ''; }
    function para(t) { return t ? '<p>' + esc(t) + '</p>' : ''; }
    function side() {
        var m = V.current || {};
        var out = '<h3 class="mv-about">' + esc(I.t('media.about')) + '</h3>';
        var desc = pick(m, 'description');
        var cap = pick(m, 'caption');
        if (desc) out += row(I.t('media.whatShows'), para(desc));
        else if (cap && cap !== (pick(m, 'title') || '')) out += para(cap);
        var tree = ((window.FamilySite || {}).pages || {}).tree;
        if (m.people && m.people.length) {
            out += row(I.t('media.people'), '<ul class="mv-people">' + m.people.map(function (p) {
                var name = esc(p.name || p.id);
                var who = p.tree !== false && tree ? '<a href="' + esc(ROOT + tree) + '#/person/' + encodeURIComponent(p.id) + '">' + name + '</a>' : name;
                var life = p.living ? '' : p.born && p.died ? I.t('media.life', { born: p.born, died: p.died }) : p.born ? I.t('media.born', { year: p.born }) : p.died ? I.t('media.died', { year: p.died }) : '';
                return '<li>' + who + (life ? ' <span class="mv-life">' + esc(life) + '</span>' : '') + '</li>';
            }).join('') + '</ul>');
        }
        var date = m.dateDisplay ? pick(m, 'dateDisplay') : m.date ? (I.date ? I.date(m.date) : m.date) : '';
        if (date) out += row(I.t('media.date'), para(date));
        if (pick(m, 'place')) out += row(I.t('media.place'), para(pick(m, 'place')));
        if (pick(m, 'establishes')) out += row(I.t('media.establishes'), para(pick(m, 'establishes')));
        if (pick(m, 'significance')) out += row(I.t('media.significance'), para(pick(m, 'significance')));
        if (m.language) out += row(I.t('media.language'), para(I.has && I.has('lang.' + m.language) ? I.t('lang.' + m.language) : m.language));
        var hs = regions(m);
        if (hs.length) {
            out += row(I.t('media.findings'), '<p class="mv-hint">' + esc(I.t('media.findingHint')) + '</p><ul class="mv-findings">' + hs.map(function (h) {
                var on = V.sel === h.id;
                return '<li><button type="button" class="mv-finding' + (on ? ' is-selected' : '') + '" data-finding="' + esc(h.id) + '" aria-pressed="' + on + '">' + esc(pick(h, 'label') || h.id) + '</button>' +
                    (on ? findingWords(h) : '') + '</li>';
            }).join('') + '</ul>');
        }
        var tabs = [];
        if (pick(m, 'transcription')) tabs.push(['transcription', pick(m, 'translation') ? I.t('media.tabOriginal') : I.t('media.tabTranscription')]);
        if (pick(m, 'translation')) tabs.push(['translation', I.t('media.tabTranslation')]);
        if (pick(m, 'summary') && pick(m, 'summary') !== desc) tabs.push(['summary', I.t('media.tabSummary')]);
        if (tabs.length) {
            if (!tabs.some(function (t) { return t[0] === V.tab; })) V.tab = tabs[0][0];
            out += '<div class="lb-tabs" role="tablist">' + tabs.map(function (t) { return '<button type="button" role="tab" data-tab="' + t[0] + '" aria-selected="' + (V.tab === t[0]) + '">' + esc(t[1]) + '</button>'; }).join('') + '</div>' +
                '<div class="lb-text" role="tabpanel" tabindex="0">' + esc(pick(m, V.tab) || '') + '</div>' +
                (pick(m, 'transcription') ? '<p class="rec">' + esc(I.t('media.scanNote')) + '</p>' : '');
        }
        var s = m.source || {};
        if (s.title) {
            var bits = [s.repository, s.date, s.note].filter(Boolean).map(esc).join('. ');
            var t = s.url ? '<a class="mv-src" href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.title) + '</a>' : esc(s.title);
            out += row(I.t('media.source'), '<p class="rec">' + t + (bits ? '. ' + bits : '') + '</p>');
        }
        var links = [];
        var orig = m.originalUrl || s.url || m.external;
        if (orig) links.push('<a href="' + esc(orig) + '" target="_blank" rel="noopener">' + esc(I.t('media.openOriginal')) + '</a>');
        if (m.pdf) links.push('<a href="' + esc(m.pdf) + '" target="_blank" rel="noopener">' + esc(I.t('media.openPdf')) + '</a>');
        links.push('<a href="' + esc(m.original || m.file) + '" target="_blank" rel="noopener">' + esc(I.t('media.openScan')) + '</a>');
        out += '<p class="mv-links">' + links.join('') + '</p>';
        el.body.innerHTML = out;
    }

    // ------------------------------------------------------------------ the site's pages: which pictures are archival, and their collections
    var SEL = null, wired = false;
    function sel() {
        if (SEL) return SEL;
        var m = (window.FamilySite || {}).media || {}, s = m.selectors || {};
        SEL = { containers: s.containers || [], images: s.images || [], never: s.never || [], minSize: s.minSize || 96 };
        return SEL;
    }
    function closestAny(node, list) { for (var i = 0; i < list.length; i++) { var c = node.closest(list[i]); if (c) return c; } return null; }
    function containerOf(img) { var s = sel(), best = null; s.containers.forEach(function (c) { var n = img.closest(c); if (n && (!best || best.contains(n))) best = n; }); return best; }
    function linkOf(img) { var a = img.closest('a[href]'); return a; }
    function isImageHref(h) { return /\.(jpe?g|png|gif|webp|svg|tiff?|pdf)(\?|#|$)/i.test(h || ''); }
    function isPageHref(h) {
        if (!h) return false;
        try { var u = new URL(h, location.href); return u.origin === location.origin && !isImageHref(u.pathname); } catch (_) { return false; }
    }
    function archival(img, t) {
        var s = sel();
        if (closestAny(img, s.never)) return false;
        if (img.getAttribute('data-archival') === 'false') return false;
        var a = linkOf(img);
        if (a && isPageHref(a.getAttribute('href')) && img.getAttribute('data-archival') == null) return false;     // a link to another page of the site
        var w = img.getAttribute('width'), h = img.getAttribute('height');
        if ((w && +w < s.minSize) || (h && +h < s.minSize)) return false;
        if (/\.(ico|svg)(\?|$)/i.test(img.getAttribute('src') || '') && !containerOf(img) && img.getAttribute('data-archival') == null) return false;
        if (img.matches && s.images.some(function (q) { return img.matches(q); })) return true;
        if (containerOf(img)) return true;
        if (img.hasAttribute('data-asset')) return true;
        return !!(t && findAsset(t, { file: img.getAttribute('src') }));
    }
    // what a picture on a page says about itself; the asset table fills the rest when the viewer opens
    function itemFrom(img) {
        var a = linkOf(img), href = a ? a.getAttribute('href') : '';
        var fig = img.closest('figure'), capEl = fig && fig.querySelector('figcaption');
        var box = img.closest('.document-image'), boxCap = box && box.querySelector('.image-caption, .caption, p');
        var cap = (capEl && capEl.textContent || boxCap && boxCap.textContent || '').replace(/\s+/g, ' ').trim();
        var full = href && isImageHref(href) && !/^https?:/i.test(href) ? href : (href && isImageHref(href) && new URL(href, location.href).origin === location.origin ? href : '');
        var item = { file: full || img.getAttribute('data-full') || img.currentSrc || img.getAttribute('src'), thumb: img.getAttribute('src'), alt: img.getAttribute('alt') || '' };
        if (cap) item.caption = cap;
        // a page can say more about its picture than a caption holds: what it is, what it shows, who, when, where, the source
        var said = img.getAttribute('data-mv-item');
        if (said) { try { var x = JSON.parse(said); Object.keys(x).forEach(function (k) { if (x[k] != null && x[k] !== '' && k !== 'file' && k !== 'thumb') item[k] = x[k]; }); } catch (_) { /* not JSON: the caption stands */ } }
        if (href && /^https?:/i.test(href) && new URL(href).origin !== location.origin) item.external = href;
        if (/\.pdf(\?|#|$)/i.test(href || '')) { item.pdf = href; item.file = img.getAttribute('src'); }
        return item;
    }
    function collectionOf(img) {
        var key = img.closest('[data-collection]');
        var scope = key || img.closest('section, article, .cp-text, .fm-panel, .pn-body, .ev, .tl-entry') || doc.querySelector('main') || doc.body;
        var list = Array.prototype.filter.call(scope.querySelectorAll('img[data-mv]'), function (n) { return n.getAttribute('data-mv') === '1'; });
        if (!key) list = list.filter(function (n) { return !n.closest('[data-collection]') || n.closest('[data-collection]') === key; });
        return list.indexOf(img) < 0 ? [img] : list;
    }
    function mark(scope, t) {
        Array.prototype.forEach.call((scope || doc).querySelectorAll('img'), function (img) {
            if (img.hasAttribute('data-mv')) return;
            var on = archival(img, t);
            img.setAttribute('data-mv', on ? '1' : '0');
            if (!on) return;
            img.classList.add('mv-arch');
            var a = linkOf(img);
            if (!a) { img.setAttribute('tabindex', '0'); img.setAttribute('role', 'button'); }
            var lab = I.t('media.openInViewer') + (img.alt ? ': ' + img.alt : '');
            (a || img).setAttribute('aria-label', lab);
            var asset = findAsset(t || {}, { file: img.getAttribute('src'), thumb: img.getAttribute('src') });
            if (a && isImageHref(a.getAttribute('href') || '') && !asset) asset = findAsset(t || {}, { file: a.getAttribute('href') });
            if (!asset) img.setAttribute('data-mv-needs', 'data');
            else if (HL.enabled() && regions(asset).length && whole(img, asset)) inline(img, asset);
        });
    }
    function openFrom(img) {
        var imgs = collectionOf(img);
        open(imgs.map(itemFrom), imgs.indexOf(img), { opener: linkOf(img) || img });
    }
    function onClick(e) {
        if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;     // a new tab, a download: as before
        var t = e.target;
        if (!t || !t.closest || (root && root.contains(t))) return;
        var img = t.tagName === 'IMG' ? t : null;
        if (!img) { var a = t.closest('a[href]'); if (a) img = a.querySelector('img[data-mv="1"]'); }
        if (!img || img.getAttribute('data-mv') !== '1') return;
        e.preventDefault();
        e.stopImmediatePropagation();
        openFrom(img);
    }
    function onKeyOpen(e) {
        if ((e.key === 'Enter' || e.key === ' ') && e.target.tagName === 'IMG' && e.target.getAttribute('data-mv') === '1') { e.preventDefault(); openFrom(e.target); }
    }

    // ------------------------------------------------------------------ on the page: a hover state, a magnifier and the caption, with no change of layout
    var tip = null;
    function hoverOn(img) {
        if (!tip) {
            tip = doc.createElement('div');
            tip.className = 'mv-tip';
            tip.setAttribute('aria-hidden', 'true');
            tip.innerHTML = '<span class="mv-mag">' + icon('M8.5 3.5a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12.2 12.2l4.3 4.3M8.5 6v5M6 8.5h5') + '</span><span class="mv-tip-text"></span>';
            doc.body.appendChild(tip);
        }
        var r = img.getBoundingClientRect();
        if (r.width < 60 || r.height < 40) return;
        table().then(function (t) {
            var a = findAsset(t, { file: img.getAttribute('src') }) || (linkOf(img) && findAsset(t, { file: linkOf(img).getAttribute('href') })) || {};
            var cap = pick(a, 'title') || itemFrom(img).caption || '';
            var src = a.source && a.source.title ? a.source.title : '';
            tip.querySelector('.mv-tip-text').textContent = [cap, src].filter(Boolean).join(' · ');
            tip.classList.toggle('has-text', !!(cap || src));
        });
        var b = img.getBoundingClientRect();
        tip.style.left = Math.round(b.left + window.scrollX) + 'px';
        tip.style.top = Math.round(b.top + window.scrollY) + 'px';
        tip.style.width = Math.round(b.width) + 'px';
        tip.style.height = Math.round(b.height) + 'px';
        tip.classList.add('is-on');
    }
    function hoverOff() { if (tip) tip.classList.remove('is-on'); }

    // verified highlights on the picture in the page too: an overlay in its own layer, placed over the picture.
    //
    // Only on the record itself, shown whole. A thumbnail is always clean: a region is a fraction of the clean file, so
    // on a cropped or smaller rendition a box would mark the wrong words, and a thumbnail is there to be recognised,
    // not read. So no overlay:
    //   * in the places the engine draws small pictures (CLEAN: the Discovery Timeline's thumbs, every panel of the
    //     map, the source preview's card and drawer, an occupation's evidence, story cards), or inside anything a
    //     site marks data-mv-clean;
    //   * on a picture that is not the asset's own file (its thumb, or another copy);
    //   * on a picture the page crops or letterboxes (object-fit, a fixed height): placeInline hides it when the
    //     shape on the page is not the shape of the file.
    // The viewer's filmstrip and the family tree are never wired at all (media-selectors.json: never).
    var CLEAN = ['[data-mv-clean]', '.tl-thumb-link', '.map-body', '.fm', '.sp-card', '.sp-drawer', '.sp-thumb', '.sp-d-img', '.occ-imgwrap', '.occ-pop', '.cp-card', '.fs-card', '.gallery'];
    function whole(img, asset) {
        if (closestAny(img, CLEAN)) return false;
        return !!asset.file && keyOf(img.currentSrc || img.getAttribute('src')) === keyOf(new URL(asset.file, location.origin + ROOT).href);
    }
    // the picture as the page shows it has the shape of the file: nothing cropped, nothing letterboxed
    function uncropped(img, b) {
        if (!img.naturalWidth || !img.naturalHeight || !b.width || !b.height) return false;
        var want = img.naturalWidth / img.naturalHeight, have = b.width / b.height;
        return Math.abs(have - want) / want < 0.02;
    }
    var inlines = [], layer = null, ro = null;
    function inline(img, asset) {
        if (!layer) {
            layer = doc.createElement('div'); layer.className = 'mv-inline-layer'; layer.setAttribute('aria-hidden', 'true');
            doc.body.appendChild(layer);
            if (window.ResizeObserver) ro = new ResizeObserver(placeInline);
            window.addEventListener('resize', placeInline);
            window.addEventListener('load', placeInline);
        }
        var svg = doc.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 1 1'); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('class', 'mv-inline');
        var hs = regions(asset), over = HL.overlaps(hs.map(function (h) { return h.region; }));
        svg.innerHTML = hs.map(function (h, k) {
            var r = h.region, c = over[k] ? ' class="is-overlap"' : '';
            return r.type === 'rect' ? '<rect' + c + ' x="' + r.x + '" y="' + r.y + '" width="' + r.w + '" height="' + r.h + '"/>' :
                r.type === 'polygon' ? '<polygon' + c + ' points="' + r.points.map(function (p) { return p[0] + ',' + p[1]; }).join(' ') + '"/>' : '';
        }).join('');
        layer.appendChild(svg);
        inlines.push({ img: img, svg: svg });
        if (ro) { ro.observe(img); ro.observe(doc.body); }
        if (!img.complete) img.addEventListener('load', placeInline);
        placeInline();
    }
    function placeInline() {
        inlines.forEach(function (x) {
            var b = x.img.getBoundingClientRect();
            var s = x.svg.style;
            s.left = (b.left + window.scrollX) + 'px'; s.top = (b.top + window.scrollY) + 'px'; s.width = b.width + 'px'; s.height = b.height + 'px';
            s.display = uncropped(x.img, b) ? '' : 'none';
        });
    }

    function wire(scope) {
        if (!(window.FamilySite || {}).media) return Promise.resolve(0);
        return table().then(function (t) {
            mark(scope || doc, t);
            if (!wired) {
                wired = true;
                doc.addEventListener('click', onClick, true);
                doc.addEventListener('keydown', onKeyOpen);
                doc.addEventListener('pointerover', function (e) { var i = e.target.closest && e.target.closest('img[data-mv="1"]'); if (i && e.pointerType !== 'touch') hoverOn(i); });
                doc.addEventListener('pointerout', function (e) { if (e.target.closest && e.target.closest('img[data-mv="1"]')) hoverOff(); });
                doc.addEventListener('focusin', function (e) { var i = e.target.querySelector ? (e.target.tagName === 'IMG' ? e.target : e.target.querySelector('img[data-mv="1"]')) : null; if (i && i.getAttribute('data-mv') === '1') hoverOn(i); else hoverOff(); });
                // pictures that arrive later (a map panel, a timeline entry) are wired as they come
                if (window.MutationObserver) new MutationObserver(function (ms) { ms.forEach(function (m) { Array.prototype.forEach.call(m.addedNodes, function (n) { if (n.nodeType === 1 && !(root && root.contains(n)) && (n.tagName === 'IMG' || n.querySelector)) mark(n.tagName === 'IMG' ? n.parentNode : n, t); }); }); })
                    .observe(doc.body, { childList: true, subtree: true });
            }
            return doc.querySelectorAll('img[data-mv="1"]').length;
        });
    }

    window.FamilyMediaViewer = {
        open: open, close: close,
        isOpen: function () { return !!root && !root.hidden; },
        asset: function (path) { return table().then(function (t) { return findAsset(t, { file: path }); }); },
        wire: wire,
        get wired() { return wired; },
        // for tests: the state of the picture
        _state: function () { return { s: V.s, fit: V.fit, tx: V.tx, ty: V.ty, iw: V.iw, ih: V.ih, i: V.i, n: V.items.length }; }
    };
    if ((window.FamilySite || {}).media) {
        if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', function () { wire(); }); else wire();
    } else if (!window.FamilySite) {
        // the settings arrive after this script on some pages
        doc.addEventListener('DOMContentLoaded', function () { if ((window.FamilySite || {}).media) wire(); });
    }
})();
