/* Family map: the page. Explore mode, the key and filters, the peek, the place and person panels,
 * Street View, map styles, then and now, the list view and the URL state. Timeline mode lives in
 * map-timeline.js and registers itself as a mode. */
(function () {
    'use strict';
    var FM = window.FM = window.FM || {};
    FM.sp = window.FamilySourcePreview;
    var I = window.FamilyI18n;
    I.apply();      // the words already in the page, in the visitor's language
    // site settings: map keys, home region, historic maps, families (window.FamilySite, from site.config.json)
    var SITE = window.FamilySite || {}, MAPC = SITE.map || {}, PAGES = SITE.pages || {};
    // read each time, so a key set or cleared after the page loads takes effect
    var CFG = {
        get MAPTILER_KEY() { return MAPC.maptilerKey || (window.FM_CONFIG || {}).MAPTILER_KEY || ''; },
        get GOOGLE_EMBED_KEY() { return MAPC.googleEmbedKey || (window.FM_CONFIG || {}).GOOGLE_EMBED_KEY || ''; }
    };
    var ENGINE = (SITE.engine && SITE.engine.base) || '';
    var TREE_PAGE = PAGES.tree || 'family-tree.html';
    var $ = function (id) { return document.getElementById(id); };
    var esc = FM.data.esc, glyph = FM.glyph;
    var BASE = location.href.replace(/[?#].*$/, '').replace(/[^/]*$/, '');
    // the home region the map frames first; places outside it are "beyond" it
    var HOME = MAPC.home || { name: 'England', bounds: [[-6.4, 49.85], [1.9, 55.9]] };
    var ENGLAND = HOME.bounds;
    // historic maps: "uk-os" (the original name) or "vintage". Then is offered where a sheet covers the
    // place (historic-maps.js): Ordnance Survey for Great Britain, Bartholomew's Ireland, and a USGS
    // historical sheet for the United States (about 1900, or the oldest sheet when that window is empty).
    // null leaves Then off, as before.
    var HISTORIC = (MAPC.historicMaps === 'uk-os' || MAPC.historicMaps === 'vintage') ? MAPC.historicMaps : null;
    function outsideHome(pl) { return pl && (pl.inHomeRegion === false || (pl.inHomeRegion === undefined && pl.inEngland === false)); }
    var TYPE_PRIORITY = ['married', 'buried', 'died', 'baptised', 'born', 'served', 'lived', 'worked', 'sailed', 'photographed', 'civil case', 'celebrated'];
    var CONF_RANK = { 'confirmed': 0, 'probable': 1, 'family tradition': 2, 'unverified': 3 };
    var MIN_YEAR = 1400, MAX_YEAR = 2030;
    var reducedMQ = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

    var S = {
        mode: 'explore', style: 'today', place: null, person: null, scope: 'self', from: null, to: null,
        hidden: {}, orkney: false, sat: false, fam: null, gen: 3, sib: false, streets: false, compare: false, beyond: false, event: null
    };
    var DATA = null, map = null, cmap = null, camera = null;
    var markers = {}, markerOrder = '', peekTimer = null, peekFor = null, peekHideTimer = null, lastTapKey = null;
    var styleCache = {}, styleState = { failed: false, current: null };
    var modes = {}, modeOrder = [];
    var personStops = [];
    var ready = false;

    // ================================================================== helpers
    function yearOf(d) { return d ? +String(d).slice(0, 4) : null; }
    function announce(t) { var l = $('live'); if (!l) return; l.textContent = ''; setTimeout(function () { l.textContent = t; }, 30); }
    function note(t, ms) {
        var n = $('note'); if (!n) return;
        n.textContent = t; n.hidden = false;
        clearTimeout(note._t); note._t = setTimeout(function () { n.hidden = true; }, ms || 5200);
    }
    function reduced() { return window.FamilyPrefs ? window.FamilyPrefs.reduceMotion() : !!reducedMQ.matches; }
    function initials(p) { return String(p.displayName || '').split(/\s+/).filter(Boolean).map(function (w) { return w[0]; }).slice(0, 2).join('').toUpperCase(); }
    function avatar(p, cls) {
        var img = p.photo || p.portrait;
        if (img && !DATA.orkney[p.id]) return '<span class="av ' + (cls || '') + '"><img src="' + esc(img) + '" alt="" loading="lazy"></span>';
        return '<span class="av av--mono ' + (cls || '') + '" aria-hidden="true">' + esc(initials(p)) + '</span>';
    }
    function lifeYears(p) {
        var b = p.birth && (p.birth.date || '').slice(0, 4), d = p.death && (p.death.date || '').slice(0, 4);
        if (!b && !d) return '';
        var bs = b ? (p.birth.dateQualifier || /about|probably/i.test(p.birth.display || '') ? I.t('map.circaYear', { y: b }) : b) : '?';
        return I.t('map.lifeSpan', { from: bs, to: d || '?' });
    }
    function confLabel(c) { return c === 'family tradition' ? I.t('map.conf.family') : c === 'confirmed' ? I.t('map.conf.confirmed') : c === 'probable' ? I.t('map.conf.probable') : (c || ''); }
    function confClass(c) { return c === 'confirmed' ? 'c-conf' : c === 'probable' ? 'c-prob' : 'c-fam'; }
    function placeLL(pl) { return [pl.lng, pl.lat]; }
    function personName(id) { var p = DATA.people[id]; return p ? p.displayName : id; }
    function fmtISO(iso, prec) {
        if (!iso) return '';
        var p = String(iso).split('-'), m = +p[1], d = +p[2];
        if (prec === 'day' && d) return I.dateParts(+p[0], m, d);
        if (prec === 'month' && m) return I.dateParts(+p[0], m, 0);
        return p[0];
    }
    // the date as the site records it, without the place or age words that
    // some recorded dates carry ("10 May 1895, Edgbaston, aged 64" reads "10 May 1895")
    function dateLabel(e) {
        if (!e.dateStart) {
            if (e.voyageEnd === 'arrival') return I.t('map.dateArrivalNone');
            if (e.voyageEnd === 'departure') return I.t('map.dateSailingNone');
            return I.t('map.dateUnknown');
        }
        var d = String(e.date || '').replace(/\s*\(family\)/i, '').trim();
        if (d && !e.isVoyage) {
            var out = d.split(/,\s*/).filter(function (x, i) { return i === 0 || (/\b\d{4}\b/.test(x) && !/^(as\s+)?aged\b|^under\b/i.test(x)); }).join(', ');
            if (e.type === 'baptised') out = out.replace(/^(probably\s+|about\s+)?baptised\s+/i, '$1');
            if (/\d{4}|\d0s\b/.test(out) && out.length <= 44) return I.localizeDisplay(out);
        }
        var prec = e.datePrecision === 'day' || e.datePrecision === 'month' ? e.datePrecision : 'year';
        var label = fmtISO(e.dateStart, prec);
        if (e.isVoyage && e.dateEnd && e.dateEnd !== e.dateStart) label += ' ' + I.t('q.to') + ' ' + fmtISO(e.dateEnd, prec);
        return (e.approximate && !e.isVoyage ? I.t('q.about') + ' ' : '') + label;
    }
    function spanOf(evs) {
        var ys = []; evs.forEach(function (e) { if (e.dateStart) { ys.push(yearOf(e.dateStart)); ys.push(yearOf(e.dateEnd)); } });
        if (!ys.length) return I.t('map.dateUnknown');
        var a = Math.min.apply(null, ys), b = Math.max.apply(null, ys);
        return a === b ? String(a) : a + ' ' + I.t('q.to') + ' ' + b;
    }
    function headline(e) { return FM.data.headline(e, DATA.people, DATA.places); }
    // what a place is, in a few words: its main event, and how many more
    function placeHeadline(evs) {
        var seen = [], order = evs.slice().sort(function (a, b) { return (TYPE_PRIORITY.indexOf(a.type) - TYPE_PRIORITY.indexOf(b.type)) || FM.data.byDate(a, b); });
        order.forEach(function (e) { var h = headline(e); if (seen.indexOf(h) < 0) seen.push(h); });
        return { text: seen[0] || '', more: Math.max(0, seen.length - 1), all: seen };
    }
    function approxLine(pl) {
        if (pl.drawAs === 'area') return I.t('map.approxArea', { name: !/^(the|a)\s/i.test(pl.name) && (pl.kind === 'registration district' || pl.kind === 'district' || pl.kind === 'parish') ? I.t('map.theArea', { name: pl.name }) : pl.name });
        if (pl.drawAs === 'halo') return I.t('map.approxHalo', { distance: metresText(pl.uncertaintyMetres) });
        return '';
    }
    function metresText(m) { return m >= 1500 ? I.t('map.aboutKm', { n: Math.round(m / 1000) }) : I.t('map.aboutM', { n: Math.round(m / 10) * 10 }); }

    // ================================================================== filters and scope
    function scopeIds() {
        if (!S.person || !DATA.people[S.person]) return null;
        var p = DATA.people[S.person], out = {};
        out[p.id] = true;
        function parents(x) { return (x.parents || []).map(function (r) { return typeof r === 'string' ? r : r.id; }).filter(function (id) { return DATA.people[id]; }); }
        function children(x) { return (x.children || []).map(function (r) { return typeof r === 'string' ? r : r.id; }).filter(function (id) { return DATA.people[id]; }); }
        if (S.scope === 'spouse') (p.spouses || []).forEach(function (s) { out[s.id] = true; });
        if (S.scope === 'family') { parents(p).concat(children(p)).forEach(function (id) { out[id] = true; }); }
        if (S.scope === 'ancestors') { var q = parents(p); while (q.length) { var id = q.shift(); if (!out[id]) { out[id] = true; q = q.concat(parents(DATA.people[id])); } } }
        if (S.scope === 'descendants') { var r = children(p); while (r.length) { var c = r.shift(); if (!out[c]) { out[c] = true; r = r.concat(children(DATA.people[c])); } } }
        Object.keys(out).forEach(function (id) { if (!DATA.visible(id)) delete out[id]; });
        return out;
    }
    // ---- family: the families in map.families ([{ id, label, roots }]), back a chosen number of generations
    var FAMILIES = {}; (MAPC.families || []).forEach(function (f) { FAMILIES[f.id] = f; });
    var GENS = [1, 2, 3, 4, 5, 0].map(function (n) { return [n, I.t('map.gen.' + n), I.t('map.genChip.' + n)]; });
    var famCache = { key: null, set: null };
    function refIds(list) { return (list || []).map(function (r) { return typeof r === 'string' ? r : r && r.id; }).filter(function (id) { return id && DATA.people[id]; }); }
    function familySet() {
        if (!S.fam || !FAMILIES[S.fam]) return null;
        var key = S.fam + '|' + S.gen + '|' + (S.sib ? 1 : 0);
        if (famCache.key === key) return famCache.set;
        var out = {}, front = FAMILIES[S.fam].roots.slice(), depth = 0;
        front.forEach(function (id) { out[id] = 0; });
        while (front.length && (!S.gen || depth < S.gen)) {
            depth++;
            var next = [];
            front.forEach(function (id) { refIds(DATA.people[id].parents).forEach(function (pid) { if (!(pid in out)) { out[pid] = depth; next.push(pid); } }); });
            front = next;
        }
        if (S.sib) Object.keys(out).forEach(function (id) {
            refIds(DATA.people[id].parents).forEach(function (pid) { refIds(DATA.people[pid].children).forEach(function (c) { if (!(c in out)) out[c] = out[id]; }); });
        });
        var set = {}; Object.keys(out).forEach(function (id) { if (DATA.visible(id)) set[id] = true; });
        famCache = { key: key, set: set };
        return set;
    }
    FM.familySet = familySet;
    // ---- "Show side" (sides.js; only a site with sides.enabled has it): the people of the chosen side, or null for everyone.
    //      It narrows the events in the same place as the Family filter, so the pins, the counts, the list, the tray and the
    //      map's timeline all follow. An associate goes with the family member they are filed under.
    var SD = null, applying = false;
    function sideSet() { return SD ? SD.ids() : null; }
    function onSide(id, set) { return !!(set[id] || (DATA.associateOf[id] && set[DATA.associateOf[id]])); }
    function sidePasses(e, set) { return !set || e.personIds.some(function (id) { return onSide(id, set); }); }
    // someone the chosen side leaves out is asked for by a link or a name in a panel: everyone is shown, and the chip says why
    function revealForPerson(id) {
        var set = sideSet(), p = id && DATA.people[id];
        if (set && p && !onSide(id, set)) SD.set(null, { notice: SD.revealText(p.displayName) });
    }
    function onSideChange(active, info) {
        var set = sideSet();
        if (S.person && set && !onSide(S.person, set)) { S.person = null; S.scope = 'self'; if (S.mode === 'explore' && !$('panel').hidden) closePanel({ silent: true }); clearPersonPath(); }
        renderFamily(); renderKey(); renderChips(); renderPersonBox(); refreshOverlays();
        if (!$('listView').hidden) openListQuiet();
        if (FM.onFiltersChanged) FM.onFiltersChanged();
        if (!(info && info.pop)) writeURL();        // on Back and Forward the address is already right, and applyState reads it next
    }
    function setupSides() {
        if (!window.FamilySides || !DATA.treePeople.length) return;
        SD = window.FamilySides.start({ page: 'map', people: DATA.treePeople, meta: Object.assign({}, DATA.meta.people || {}, SITE.tree || {}), writeURL: function () { writeURL(); }, defer: true });
        if (!SD) return;
        var before = $('familyBox') || $('keyBody').firstChild;
        before.parentNode.insertBefore(SD.selectControl({ box: 'fm-family fm-side', label: 'fm-label', select: 'fm-select' }), before);
        $('chips').insertBefore(SD.chip('fm-chip fm-chip--side'), $('chips').firstChild);
        SD.onChange(onSideChange);
    }
    function eventPasses(e, opts) {
        opts = opts || {};
        if (S.hidden[e.group]) return false;
        var fam = familySet();
        if (fam && !e.personIds.some(function (id) { return fam[id] || (DATA.associateOf[id] && fam[DATA.associateOf[id]]); })) return false;
        if (!sidePasses(e, sideSet())) return false;
        if (e.orkney && !S.orkney) return false;
        if (!opts.ignoreYears && (S.from != null || S.to != null)) {
            if (e.dateStart) {
                if (S.to != null && yearOf(e.dateStart) > S.to) return false;
                if (S.from != null && yearOf(e.dateEnd) < S.from) return false;
            }
        }
        return true;
    }
    function visiblePlaceEvents(pid, opts) {
        return (DATA.placeEvents[pid] || []).filter(function (e) { return eventPasses(e, opts); });
    }
    // "Follow a person": with a person followed, only the events of the people in the chosen scope are shown on the map
    // (the pins, the counts on the chips, the list and the tray). Other people's pins are not drawn, not even faded.
    function inScope(e, scope) {
        if (scope === undefined) scope = scopeIds();
        return !scope || e.personIds.some(function (id) { return scope[id]; });
    }
    // the events a place shows on the map: every other filter, then the followed people
    function shownPlaceEvents(pid, opts) {
        var scope = scopeIds();
        return visiblePlaceEvents(pid, opts).filter(function (e) { return inScope(e, scope); });
    }
    function shownUnplaced() {
        var scope = scopeIds();
        return DATA.unplaced.filter(function (u) { return eventPasses(u) && inScope(u, scope); });
    }
    FM.filters = { eventPasses: eventPasses, scopeIds: scopeIds, inScope: inScope, state: S };

    // ================================================================== map styles
    // A heritage style (docs/themes.md) recolours the Atlas look's land, water and roads. With none, the style is left exactly as it is.
    var TINT = { '#f4ecdb': 'land', '#efe6d3': 'land', '#e8dcc6': 'land', '#c9d5d3': 'water', '#b3c4c3': 'water', '#e6e3cc': 'park', '#e1dfc6': 'park',
                 '#e6d6ba': 'road', '#dcc6a0': 'roadmajor', '#d4b98d': 'roadmajor', '#cdb48a': 'line', '#b8a283': 'line', '#c9b79b': 'line', '#3d3328': 'label' };
    function themed(s) {
        var H = window.FamilyHeritage;
        if (!H || H.current() === 'classic') return s;
        var t = JSON.stringify(s);
        Object.keys(TINT).forEach(function (k) { var v = H.cv('--h-map-' + TINT[k]); if (v) t = t.split(k).join(v); });
        return JSON.parse(t);
    }
    // a colour from the heritage style, or today's colour when there is none
    function HC(name, fallback) { var H = window.FamilyHeritage; return (H && H.current() !== 'classic' && H.cv(name)) || fallback; }
    function loadStyleJson(name) {
        return rawStyleJson(name).then(themed);
    }
    function rawStyleJson(name) {
        if (styleCache[name]) return Promise.resolve(JSON.parse(JSON.stringify(styleCache[name])));
        return fetch(BASE + ENGINE + 'map-styles/' + name + '.json').then(function (r) { return r.json(); }).then(function (s) {
            var t = JSON.stringify(s).split('{GLYPHS}').join(BASE + ENGINE + 'fonts/{fontstack}/{range}.pbf').split('{BASE}').join(BASE + ENGINE);
            styleCache[name] = JSON.parse(t);
            return JSON.parse(t);
        });
    }
    // answers already received from the USGS coverage query: a sheet choice, false when none exists, or null when the service did not answer
    var usDone = {}, usPending = {}, thenToken = 0, usgsReady = false;
    function homeCenter() {
        var b = HOME && HOME.bounds;
        if (!b || !b[0] || !b[1]) return null;
        return [(+b[0][0] + +b[1][0]) / 2, (+b[0][1] + +b[1][1]) / 2];
    }
    function placeArg(lngLat, place) {
        if (place && place.lat != null && place.lng != null) return place;
        if (lngLat) return { lat: lngLat[1], lng: lngLat[0] };
        var c = homeCenter();
        return c ? { lat: c[1], lng: c[0] } : null;
    }
    function present(ed, arg) {
        if (!ed) return null;
        return {
            id: ed.id, kind: ed.kind, needsCheck: !!ed.needsCheck, credit: ed.credit || 'nls',
            name: I.t(ed.nameKey), note: ed.noteKey ? I.t(ed.noteKey) : '',
            from: ed.from, to: ed.to, london: !!ed.london,
            lat: arg ? +arg.lat : null, lng: arg ? +arg.lng : null
        };
    }
    // the vintage sheet for a year and a place, with its name filled in, or null when nothing covers it
    function sheetFor(year, lngLat, place) {
        var H = window.FamilyHistoricMaps, arg = placeArg(lngLat, place);
        if (!H) return null;
        return present(H.sheet(arg, year), arg);
    }
    FM.editionFor = function (year, lngLat) { return sheetFor(year, lngLat, null); };
    function nlsSource(ed) {
        return { type: 'raster', url: 'https://api.maptiler.com/tiles/' + ed.id + '/tiles.json?key=' + encodeURIComponent(CFG.MAPTILER_KEY), tileSize: 256,
                 attribution: I.t('map.nlsAttrib', { nls: '<a href="https://maps.nls.uk/projects/subscription-api/" target="_blank" rel="noopener">National Library of Scotland</a>', maptiler: '<a href="https://www.maptiler.com/copyright/" target="_blank" rel="noopener">MapTiler</a>' }) };
    }
    function ensureUsgsProtocol() {
        if (usgsReady || !window.maplibregl || !maplibregl.addProtocol) return;
        usgsReady = true;
        maplibregl.addProtocol('usgs', function (params, abortController) {
            var H = window.FamilyHistoricMaps;
            var m = /usgs:\/\/([^/]+)\/(\d+)\/(\d+)\/(\d+)/.exec(params.url || '');
            if (!H || !m) return Promise.reject(new Error('usgs'));
            var signal = abortController && abortController.signal;
            return fetch(H.usgsTileUrl(+m[2], +m[3], +m[4], m[1]), signal ? { signal: signal } : undefined).then(function (r) {
                var ct = (r.headers && r.headers.get('content-type')) || '';
                if (!r.ok || ct.indexOf('image/') !== 0) throw new Error('usgs');
                return r.arrayBuffer();
            }).then(function (data) { return { data: data }; });
        });
    }
    function usgsSource(ed) {
        ensureUsgsProtocol();
        var mode = (ed && ed.mode) || 'near1900';
        return { type: 'raster', tiles: ['usgs://' + mode + '/{z}/{x}/{y}'], tileSize: 512, minzoom: 6, maxzoom: 15,
                 attribution: I.t('map.usgsAttrib', { usgs: '<a href="https://www.usgs.gov/programs/national-geospatial-program/historical-topographic-maps" target="_blank" rel="noopener">U.S. Geological Survey</a>' }) };
    }
    function styleFor(name, ctx) {
        if (name === 'today') return styleState.failed ? loadStyleJson('fallback') : Promise.resolve('https://tiles.openfreemap.org/styles/liberty');
        if (name === 'fallback') return loadStyleJson('fallback');
        return loadStyleJson(styleState.failed ? 'fallback' : 'atlas').then(function (s) {
            if (name === 'then') {
                var ed = sheetFor(ctx && ctx.year, ctx && ctx.lngLat, ctx && ctx.place);
                // the Ordnance Survey and Bartholomew layers are part of the style. A USGS sheet is added
                // after the coverage query, so a place with no sheet never sits under a blank image.
                if (ed && ed.kind === 'nls' && CFG.MAPTILER_KEY) {
                    s.sources.nls = nlsSource(ed);
                    var firstSymbol = 0; for (var i = 0; i < s.layers.length; i++) { if (s.layers[i].type === 'symbol') { firstSymbol = i; break; } }
                    s.layers.splice(firstSymbol || s.layers.length, 0, { id: 'nls', type: 'raster', source: 'nls', paint: { 'raster-opacity': 1, 'raster-fade-duration': 300 } });
                    s.metadata = Object.assign({}, s.metadata, { edition: ed });
                }
            }
            return s;
        });
    }
    function thenContext() {
        var pl = S.place && DATA && DATA.places[S.place];
        var y = null;
        if (FM.timelineYear && S.mode === 'timeline') y = FM.timelineYear();
        else if (pl) { var ev = visiblePlaceEvents(pl.id)[0]; y = ev && yearOf(ev.dateStart); }
        else if (S.to != null) y = S.to;
        var ll = pl ? placeLL(pl) : (map && map.getCenter && map.getCenter()) ? map.getCenter().toArray() : homeCenter();
        return { year: y || 1900, lngLat: ll, place: pl || null };
    }
    function sheetForContext() { var c = thenContext(); return sheetFor(c.year, c.lngLat, c.place); }
    function setStyle(name, opts) {
        opts = opts || {};
        // comparing only makes sense with the old map on one side: another style ends it
        if (S.compare && name !== 'then') setCompare(false);
        var ctx = null;
        if (name === 'then') {
            if (!HISTORIC) { note(I.t('map.noOldMaps')); renderStyleSwitch(); return Promise.resolve(); }
            ctx = thenContext();
            var picked = sheetFor(ctx.year, ctx.lngLat, ctx.place);
            if (!picked) { note(I.t('map.oldMapsNone')); renderStyleSwitch(); return Promise.resolve(); }
            // Great Britain and Ireland need the MapTiler key. The United States does not.
            if (picked.kind === 'nls' && !CFG.MAPTILER_KEY) { note(I.t('map.noOldMaps')); renderStyleSwitch(); return Promise.resolve(); }
        }
        S.style = name;
        renderStyleSwitch();
        ctx = ctx || thenContext();
        return styleFor(name, ctx).then(function (st) {
            styleState.current = name;
            map.setStyle(st, { diff: false });
            if (name === 'then' && st.metadata && st.metadata.edition) {
                map._fmEdition = st.metadata.edition.id;
                showEdition(st.metadata.edition);
            } else if (name === 'then') {
                // the USGS sheet is added once the new style has loaded; adding it in the same turn is ignored
                map._fmEdition = null;
                showEdition(null);
                var year = ctx.year, ll = ctx.lngLat, pl = ctx.place;
                map.once('style.load', function () { if (S.style === 'then') FM.setThenEdition(year, ll, pl); });
            } else showEdition(null);
            if (!opts.silent) writeURL();
        });
    }
    function showEdition(ed) {
        var el = $('edition');
        if (!el) return;
        if (!ed) { el.hidden = true; return; }
        var usgs = ed.credit === 'usgs';
        var link = usgs
            ? '<a href="https://www.usgs.gov/programs/national-geospatial-program/historical-topographic-maps" target="_blank" rel="noopener">U.S. Geological Survey</a>'
            : '<a href="https://maps.nls.uk/" target="_blank" rel="noopener">National Library of Scotland</a>';
        el.hidden = false;
        el.innerHTML = '<strong>' + esc(ed.name) + '</strong>' + (ed.note ? ' (' + esc(ed.note) + ')' : '') + '<br>' + I.t(usgs ? 'map.mapCreditUsgs' : 'map.mapCredit', { link: link });
    }
    // getSource throws while a new style is replacing the old one. isStyleLoaded is stricter than that and is often false while the map can still be drawn.
    function styleUsable() { if (!map) return false; try { map.getSource('fm-areas'); return true; } catch (e) { return false; } }
    function clearHistoric() {
        map._fmEdition = null;
        if (!styleUsable()) { showEdition(null); return; }
        try {
            (map.getStyle().layers || []).slice().forEach(function (l) { if (/^nls/.test(l.id)) { try { map.removeLayer(l.id); } catch (e) { /* already gone */ } } });
            Object.keys(map.getStyle().sources || {}).forEach(function (s) { if (/^nls/.test(s)) { try { map.removeSource(s); } catch (e) { /* still in use */ } } });
        } catch (e) { /* style changed */ }
        showEdition(null);
    }
    function applyHistoric(ed) {
        if (!styleUsable()) return;
        if (map._fmEdition === ed.id && (map.getSource('nls') || map.getSource('nls-' + ed.id))) { showEdition(ed); return; }
        map._fmEdition = ed.id;
        var src = ed.kind === 'usgs' ? usgsSource(ed) : nlsSource(ed), nid = 'nls-' + ed.id;
        if (map.getSource(nid)) { showEdition(ed); return; }
        try {
            map.addSource(nid, src);
            var before = map.getLayer('nls') ? 'nls' : firstSymbolLayer();
            map.addLayer({ id: nid, type: 'raster', source: nid, paint: { 'raster-opacity': 0, 'raster-opacity-transition': { duration: reduced() ? 0 : 900 } } }, before);
            if (before) map.moveLayer(nid, before);
            // by the time these run a new map style may be loading (Timeline switching to the old map): leave it alone
            requestAnimationFrame(function () { try { if (styleUsable() && map.getLayer(nid)) map.setPaintProperty(nid, 'raster-opacity', 1); } catch (e) { /* style changed */ } });
            setTimeout(function () {
                if (!styleUsable()) return;
                try {
                    (map.getStyle().layers || []).slice().forEach(function (l) { if (/^nls/.test(l.id) && l.id !== nid) { try { map.removeLayer(l.id); } catch (e) { /* already gone */ } } });
                    Object.keys(map.getStyle().sources).forEach(function (s) { if (/^nls/.test(s) && s !== nid) { try { map.removeSource(s); } catch (e) { /* still in use */ } } });
                } catch (e) { /* style changed */ }
            }, reduced() ? 50 : 1000);
            showEdition(ed);
        } catch (e) { /* style not ready yet */ }
    }
    function usKey(lat, lng) { return (+lat).toFixed(3) + ',' + (+lng).toFixed(3); }
    function usCovered(hit) { return !!(hit && typeof hit === 'object'); }
    // The coverage answer names the year. A sheet from about 1900 keeps that label. Any other year is written out,
    // so a 1926 or 1952 sheet is not called "about 1900".
    function editionFromPick(ed, pick) {
        var about = !!pick.about;
        return {
            id: pick.id, kind: 'usgs', needsCheck: false, credit: 'usgs',
            name: about ? I.t('map.ed.usgs1900') : I.t('map.ed.usgsYear', { year: String(pick.year) }),
            note: '', from: ed.from, to: ed.to, london: false,
            lat: ed.lat, lng: ed.lng, mode: pick.mode, year: pick.year
        };
    }
    function confirmUs(lat, lng) {
        var H = window.FamilyHistoricMaps;
        if (!H || lat == null || lng == null) return Promise.resolve(false);
        var k = usKey(lat, lng);
        if (Object.prototype.hasOwnProperty.call(usDone, k) && usDone[k] !== null) return Promise.resolve(usDone[k]);
        if (usPending[k]) return usPending[k];
        usPending[k] = fetch(H.usgsCoverageUrl(lat, lng)).then(function (r) {
            if (!r.ok) throw new Error('usgs');
            return r.json();
        }).then(function (j) {
            if (!j || j.error) throw new Error('usgs');
            var pick = H.usgsPick(j);
            usDone[k] = pick || false;
            delete usPending[k];
            return usDone[k];
        }).catch(function () {
            delete usPending[k];
            usDone[k] = null;
            return null;
        });
        return usPending[k];
    }
    FM.setThenEdition = function (year, lngLat, place) {
        if (S.style !== 'then' || !styleUsable()) return;
        var token = ++thenToken;
        var ed = sheetFor(year, lngLat, place);
        if (!ed || (ed.kind === 'nls' && !CFG.MAPTILER_KEY)) { clearHistoric(); return; }
        if (ed.needsCheck) {
            // leave a USGS sheet up while the next place is checked; a different country's sheet comes off at once
            if (map._fmEdition && String(map._fmEdition).indexOf('usgs-') !== 0) clearHistoric();
            confirmUs(ed.lat, ed.lng).then(function (hit) {
                if (token !== thenToken || S.style !== 'then') return;
                if (usCovered(hit)) applyHistoric(editionFromPick(ed, hit));
                else clearHistoric();
            });
            return;
        }
        applyHistoric(ed);
    };
    function renderStyleSwitch() {
        if ($('satBtn')) renderSatBtn();
        var box = $('styleSwitch');
        var opts = [['today', I.t('map.today')], ['atlas', I.t('map.styleAtlas')]].concat(HISTORIC ? [['then', I.t('map.then')]] : []);
        var ed = HISTORIC ? sheetForContext() : null;
        box.innerHTML = opts.map(function (o) {
            var title = '';
            if (o[0] === 'then' && (!ed || ed.kind === 'nls') && !CFG.MAPTILER_KEY) title = ' title="' + esc(I.t('map.needsKey')) + '"';
            return '<button type="button" role="radio" aria-checked="' + (S.style === o[0]) + '" data-style="' + o[0] + '"' + title + '>' + o[1] + '</button>';
        }).join('');
    }
    // whether Then can be pressed for this place: yes, no, wait (the USGS query is still out), nokey, down, off
    function thenState(pl) {
        if (!HISTORIC || !pl || pl.lat == null) return 'off';
        var ed = sheetFor(null, placeLL(pl), pl);
        if (!ed) return 'no';
        if (ed.kind === 'nls' && !CFG.MAPTILER_KEY) return 'nokey';
        if (ed.needsCheck) {
            var hit = usDone[usKey(pl.lat, pl.lng)];
            if (usCovered(hit)) return 'yes';
            if (hit === false) return 'no';
            if (hit === null) return 'down';
            return 'wait';
        }
        return 'yes';
    }
    function thenTitle(st) {
        if (st === 'wait') return I.t('map.oldMapsLook');
        if (st === 'down') return I.t('map.oldMapsUnreachable');
        if (st === 'nokey' || st === 'off') return CFG.MAPTILER_KEY ? I.t('map.oldMapsGbOnly') : I.t('map.needsKeyShort');
        return I.t('map.oldMapsNone');
    }
    function thenControls(pl) {
        var on = false, title = '';
        if (!HISTORIC) title = CFG.MAPTILER_KEY ? I.t('map.oldMapsGbOnly') : I.t('map.needsKeyShort');
        else {
            var st = thenState(pl);
            on = st === 'yes';
            if (!on) title = thenTitle(st);
        }
        var dis = on ? '' : ' disabled title="' + esc(title) + '"';
        var cmp = on ? '<button type="button" class="fm-btn fm-btn--sm" data-compare="1">' + esc(I.t('map.compare')) + '</button>' : '';
        return '<div class="pn-tn" role="group" aria-label="' + esc(I.t('map.thenNowLabel')) + '"><button type="button" class="fm-btn fm-btn--sm" data-style-set="then"' + dis + '>' + esc(I.t('map.then')) + '</button><button type="button" class="fm-btn fm-btn--sm" data-style-set="today">' + esc(I.t('map.today')) + '</button>' + cmp + '</div>';
    }
    function refreshThen(pl) {
        var box = document.querySelector('#panelBody .pn-tn');
        if (!box || S.place !== pl.id) return;
        var st = thenState(pl), btn = box.querySelector('[data-style-set="then"]');
        if (!btn) return;
        var on = st === 'yes';
        btn.disabled = !on;
        if (on) btn.removeAttribute('title');
        else btn.title = thenTitle(st);
        var cmp = box.querySelector('[data-compare]');
        if (on && !cmp) {
            cmp = document.createElement('button');
            cmp.type = 'button';
            cmp.className = 'fm-btn fm-btn--sm';
            cmp.setAttribute('data-compare', '1');
            cmp.textContent = I.t('map.compare');
            box.appendChild(cmp);
        } else if (!on && cmp) cmp.remove();
    }
    function watchThen(pl) {
        if (!HISTORIC || !pl || pl.lat == null) return;
        var k = usKey(pl.lat, pl.lng);
        if (usDone[k] === null) delete usDone[k];
        if (thenState(pl) !== 'wait') return;
        confirmUs(+pl.lat, +pl.lng).then(function () { if (S.place === pl.id) refreshThen(pl); });
    }

    // ================================================================== overlays
    function circlePoly(lng, lat, r, n) {
        n = n || 64; var out = [];
        for (var i = 0; i <= n; i++) {
            var a = (i / n) * Math.PI * 2;
            var dx = r * Math.cos(a), dy = r * Math.sin(a);
            out.push([lng + (dx / (111320 * Math.cos(lat * Math.PI / 180))), lat + dy / 110540]);
        }
        return out;
    }
    function firstSymbolLayer() {
        var ls = map.getStyle().layers || [];
        for (var i = 0; i < ls.length; i++) if (ls[i].type === 'symbol') return ls[i].id;
        return undefined;
    }
    // ---- satellite: MapTiler's aerial photographs under the map's roads names and labels
    function applySat() {
        if (!map || !map.getStyle()) return;
        var want = S.sat && S.style !== 'then' && !!CFG.MAPTILER_KEY;
        if (!want) { if (map.getLayer('fm-sat')) map.removeLayer('fm-sat'); return; }
        if (!map.getSource('fm-sat')) map.addSource('fm-sat', { type: 'raster', url: 'https://api.maptiler.com/tiles/satellite-v2/tiles.json?key=' + encodeURIComponent(CFG.MAPTILER_KEY), tileSize: 256,
            attribution: I.t('map.satAttrib', { maptiler: '<a href="https://www.maptiler.com/copyright/" target="_blank" rel="noopener">MapTiler</a>' }) });
        if (!map.getLayer('fm-sat')) map.addLayer({ id: 'fm-sat', type: 'raster', source: 'fm-sat', paint: { 'raster-fade-duration': 200 } }, ['fm-area-fill', 'fm-area-line', 'fm-halo', 'fm-trails'].filter(function (id) { return map.getLayer(id); })[0] || firstSymbolLayer());
    }
    function setSat(on, quiet) {
        if (on && !CFG.MAPTILER_KEY) { note(I.t('map.satNeedsKey')); on = false; }
        S.sat = !!on;
        $('satBtn').setAttribute('aria-pressed', S.sat ? 'true' : 'false');
        applySat();
        if (!quiet) { writeURL(); announce(I.t(S.sat ? 'map.satOn' : 'map.satOff')); }
    }
    function renderSatBtn() { $('satBtn').disabled = S.style === 'then'; $('satBtn').title = S.style === 'then' ? I.t('map.satWorksWith') : I.t('map.satTitle'); $('satBtn').setAttribute('aria-pressed', S.sat ? 'true' : 'false'); }
    // shop, bus-stop and other point-of-interest icons only clutter a family map
    function hidePois(m) {
        var st = m && m.getStyle(); if (!st) return;
        st.layers.forEach(function (l) { if (l['source-layer'] === 'poi' && l.type === 'symbol') m.setLayoutProperty(l.id, 'visibility', 'none'); });
    }
    function addOverlays() {
        if (!map.getStyle()) return;
        hidePois(map);
        applySat();
        var before = firstSymbolLayer();
        function src(id) { if (!map.getSource(id)) map.addSource(id, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } }); }
        ['fm-areas', 'fm-halos', 'fm-path', 'fm-arcs', 'fm-trails', 'fm-hl'].forEach(src);
        function layer(def) { if (!map.getLayer(def.id)) map.addLayer(def, before); }
        layer({ id: 'fm-area-fill', type: 'fill', source: 'fm-areas', paint: { 'fill-color': ['case', ['get', 'orkney'], HC('--h-accent', '#8b0000'), HC('--h-brown', '#704214')], 'fill-opacity': 0.08 } });
        layer({ id: 'fm-area-line', type: 'line', source: 'fm-areas', paint: { 'line-color': ['case', ['get', 'orkney'], HC('--h-accent', '#8b0000'), HC('--h-brown', '#704214')], 'line-width': ['case', ['get', 'hl'], 2, 1.1], 'line-dasharray': [3, 2.4], 'line-opacity': ['case', ['get', 'faded'], 0.25, 0.65] } });
        layer({ id: 'fm-halo', type: 'circle', source: 'fm-halos', paint: {
            'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 0, ['get', 'k'], 22, ['*', ['get', 'k'], 4194304]],
            'circle-color': ['case', ['get', 'orkney'], HC('--h-accent', '#8b0000'), HC('--h-gold', '#b8860b')],
            'circle-opacity': 0.14, 'circle-blur': 0.55,
            'circle-stroke-width': ['case', ['get', 'hl'], 1.2, 0], 'circle-stroke-color': HC('--h-accent', '#8b0000'), 'circle-stroke-opacity': 0.5 } });
        layer({ id: 'fm-trails', type: 'line', source: 'fm-trails', layout: { 'line-cap': 'round' }, paint: { 'line-color': HC('--h-accent', '#8b0000'), 'line-width': 1.6, 'line-opacity': ['get', 'o'], 'line-dasharray': [1, 2.2] } });
        layer({ id: 'fm-path-casing', type: 'line', source: 'fm-path', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': HC('--h-card', '#fffdf9'), 'line-width': 5, 'line-opacity': 0.8 } });
        layer({ id: 'fm-path', type: 'line', source: 'fm-path', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': HC('--h-accent', '#8b0000'), 'line-width': 2, 'line-dasharray': [2, 2] } });
        layer({ id: 'fm-arcs', type: 'line', source: 'fm-arcs', layout: { 'line-cap': 'round' }, paint: { 'line-color': HC('--h-goldtext', '#7f5c0b'), 'line-width': 2, 'line-opacity': 0.85, 'line-dasharray': [0.5, 2] } });
        refreshOverlays();
        if (FM.onOverlays) FM.onOverlays();
    }
    var areaFocus = null; // the place whose area is shown while its peek is open
    var lastData = FM.lastData = {};
    function setData(id, fc) { lastData[id] = fc; if (!styleUsable()) return; var s = map.getSource(id); if (s) s.setData(fc); }
    FM.setData = setData;

    // ================================================================== markers
    function placeSummary(pid, evs) {
        var pl = DATA.places[pid];
        var types = {}; evs.forEach(function (e) { types[e.type] = true; });
        var head = TYPE_PRIORITY.filter(function (t) { return types[t]; })[0] || 'lived';
        var best = evs.map(function (e) { return CONF_RANK[e.familyStatement ? 'family tradition' : e.confidence] || 0; });
        var conf = best.length ? Math.min.apply(null, best) : 1;
        var confName = conf === 0 ? 'confirmed' : conf === 1 ? 'probable' : 'family tradition';
        if (evs.length && evs.every(function (e) { return e.familyStatement; })) confName = 'family tradition';
        return { place: pl, events: evs, head: head, conf: confName, orkney: !!pl.noProvenLink || evs.every(function (e) { return e.orkney; }), associate: !!evs.length && evs.every(function (e) { return e.associate; }), types: Object.keys(types) };
    }
    function currentItems() {
        var items = [];
        Object.keys(DATA.places).forEach(function (pid) {
            var pl = DATA.places[pid];
            if (pl.lat == null) return;
            var evs = shownPlaceEvents(pid);
            if (FM.timelineFilter && S.mode === 'timeline') evs = FM.timelineFilter(evs, pid);
            if (!evs.length) return;
            var sm = placeSummary(pid, evs);
            if (FM.timelineState && S.mode === 'timeline') { var ts = FM.timelineState(pid, evs); sm.tl = ts; }
            items.push(sm);
        });
        return items;
    }
    function refreshOverlays() {
        if (!styleUsable() || !map.getSource('fm-areas')) return;
        var items = currentItems();
        lastItems = items;
        refreshAreas();
        updateMarkers(items);
    }
    // the soft area round an approximate place is drawn only while that place is in focus
    // (its peek is open, its panel is open, or it is the timeline's current event)
    function refreshAreas() {
        if (!map || !map.getSource('fm-areas')) return;
        var areas = [], halos = [];
        lastItems.forEach(function (it) {
            var pl = it.place;
            if (pl.drawAs === 'pin') return;
            var hl = (S.place === pl.id) || (it.tl && it.tl.current) || pl.id === areaFocus;
            if (!hl) return;
            if (pl.drawAs === 'area') areas.push({ type: 'Feature', properties: { id: pl.id, faded: false, hl: true, orkney: it.orkney }, geometry: { type: 'Polygon', coordinates: [circlePoly(pl.lng, pl.lat, pl.uncertaintyMetres || 2000)] } });
            else halos.push({ type: 'Feature', properties: { id: pl.id, k: (pl.uncertaintyMetres || 500) / (156543.03392 * Math.cos(pl.lat * Math.PI / 180)), faded: false, hl: true, orkney: it.orkney }, geometry: { type: 'Point', coordinates: placeLL(pl) } });
        });
        setData('fm-areas', { type: 'FeatureCollection', features: areas });
        setData('fm-halos', { type: 'FeatureCollection', features: halos });
    }
    FM.refresh = function () { refreshOverlays(); renderKey(); renderChips(); };
    // the ids of the places the map is drawing now (used by the browser checks)
    FM.shownPlaceIds = function () { return lastItems.map(function (it) { return it.place.id; }); };
    // "Relationships to" changed: the words on pins, the open panel, the list and the cards. Nothing moves and focus stays where it is.
    window.addEventListener('fm:viewpoint', function () {
        if (!DATA) return;
        hidePeek();
        refreshOverlays();
        FM.rel.refreshChips($('panelBody'));
        if (!$('listView').hidden) openListQuiet();
        if (FM.afterViewpoint) FM.afterViewpoint();
    });

    var lastItems = [], tapZoomParked = false;
    function updateMarkers(items) {
        if (items) lastItems = items; else items = lastItems;
        if (!map) return;
        var z = map.getZoom();
        // screen-space clustering. A smaller radius, and no clustering from zoom 11 up,
        // so a mid zoom of England shows the towns instead of one blob.
        var pts = items.map(function (it) { var p = map.project(placeLL(it.place)); return { it: it, x: p.x, y: p.y }; });
        pts.sort(function (a, b) { return b.it.events.length - a.it.events.length; });
        var clusters = [];
        var R = z >= 11 ? 0 : (z >= 8 ? 16 : 24);
        pts.forEach(function (p) {
            var hit = null;
            for (var i = 0; i < clusters.length && R; i++) {
                var c = clusters[i];
                if (Math.abs(c.x - p.x) < R && Math.abs(c.y - p.y) < R) { hit = c; break; }
            }
            if (hit) { hit.members.push(p.it); }
            else clusters.push({ x: p.x, y: p.y, members: [p.it], seed: p.it });
        });
        var keep = {};
        clusters.forEach(function (c) {
            c.members.sort(function (a, b) { return (a.events[0].dateStart || '9') < (b.events[0].dateStart || '9') ? -1 : 1; });
            var key = c.members.map(function (m) { return m.place.id; }).sort().join('|');
            keep[key] = true;
            var lngLat = placeLL(c.seed.place);
            var mk = markers[key];
            var html = markerHTML(c.members);
            if (!mk) {
                var el = document.createElement('button');
                el.type = 'button';
                el.className = 'mk-wrap';
                el.innerHTML = html.inner;
                mk = { key: key, el: el, members: c.members, marker: new maplibregl.Marker({ element: el, anchor: html.anchor }).setLngLat(lngLat).addTo(map) };
                bindMarker(mk);
                markers[key] = mk;
                mk.isNew = true;
            } else {
                mk.members = c.members;
                mk.marker.setLngLat(lngLat);
                if (mk.el._html !== html.inner) mk.el.innerHTML = html.inner;
            }
            mk.el._html = html.inner;
            // keep MapLibre's own classes (they position the marker) and replace only ours
            var ml = Array.prototype.filter.call(mk.el.classList, function (c) { return c.indexOf('maplibregl-') === 0; }).join(' ');
            mk.el.className = 'mk-wrap ' + html.cls + (ml ? ' ' + ml : '');
            if (mk.isNew) {
                mk.isNew = false;
                var nel = mk.el; nel.classList.add('is-new');
                requestAnimationFrame(function () { requestAnimationFrame(function () { nel.classList.remove('is-new'); }); });
            }
            mk.el.setAttribute('aria-label', html.label);
            mk.el.dataset.places = key;
            mk.first = (c.members.map(function (m) { return m.events[0].dateStart || '9999'; }).sort()[0]);
        });
        Object.keys(markers).forEach(function (k) { if (!keep[k]) { markers[k].marker.remove(); delete markers[k]; } });
        // keyboard order follows the dates
        var order = Object.keys(markers).sort(function (a, b) { return markers[a].first < markers[b].first ? -1 : markers[a].first > markers[b].first ? 1 : (a < b ? -1 : 1); });
        var sig = order.join(',');
        if (sig !== markerOrder) {
            markerOrder = sig;
            var active = document.activeElement;
            var parent = map.getCanvasContainer();
            order.forEach(function (k) { var w = markers[k].marker.getElement(); if (w !== active) parent.appendChild(w); });
        }
        if (FM.afterMarkers) FM.afterMarkers(markers);
    }
    function placePeople(evs) { var ids = []; evs.forEach(function (e) { e.personIds.forEach(function (id) { if (ids.indexOf(id) < 0) ids.push(id); }); }); return ids; }
    // the one relationship to put on a pin's visible label: only when everyone at the place who has one is the same person
    function singleRel(evs) {
        if (!FM.rel.id) return '';
        var ids = placePeople(evs).filter(function (id) { return FM.rel.of(id); });
        return ids.length === 1 ? FM.rel.phrase(ids[0]) : '';
    }
    function markerHTML(members) {
        if (members.length > 1) {
            var n = members.reduce(function (a, m) { return a + m.events.length; }, 0);
            var allFaded = members.every(function (m) { return m.faded; });
            var anyOrk = members.every(function (m) { return m.orkney; });
            var allAsc = members.every(function (m) { return m.associate; });
            var tlCur = members.some(function (m) { return m.tl && m.tl.current; });
            var tlPast = members.every(function (m) { return m.tl && m.tl.past; });
            var tlFut = members.every(function (m) { return m.tl && m.tl.future; });
            return {
                anchor: 'center', cls: 'mk--cluster' + (allFaded ? ' is-faded' : '') + (anyOrk ? ' is-orkney' : '') + (allAsc ? ' is-associate' : '') + (tlCur ? ' is-current' : '') + (tlPast ? ' is-past' : '') + (tlFut ? ' is-future' : ''),
                inner: '<span class="mk-c"><span class="mk-n">' + members.length + '</span><span class="mk-sub">' + esc(I.t('map.placesWord')) + '</span></span>',
                label: I.t('map.clusterLabel', { places: I.n('map.nPlaces', members.length), events: I.n('map.nEvents', n),
                    list: members.map(function (m) { return placeHeadline(m.events).text + ', ' + m.place.name; }).slice(0, 6).join('; '), more: members.length > 6 ? I.t('map.andMoreSemi') : '' })
            };
        }
        var m = members[0], pl = m.place;
        var approx = pl.drawAs !== 'pin';
        var cls = 'mk--pin' + (approx ? ' mk--approx' : '') + ' mk-conf--' + (m.conf === 'family tradition' ? 'family' : m.conf) + (m.faded ? ' is-faded' : '') + (m.orkney ? ' is-orkney' : '') + (m.associate ? ' is-associate' : '') + (S.place === pl.id ? ' is-selected' : '') +
                  (m.tl ? (m.tl.current ? ' is-current' : '') + (m.tl.past ? ' is-past' : '') + (m.tl.future ? ' is-future' : '') : '');
        var count = m.events.length > 1 ? '<span class="mk-count" aria-hidden="true">' + m.events.length + '</span>' : '';
        var hd = placeHeadline(m.events);
        var shape = '<span class="mk-pin"><svg class="mk-pin-bg" viewBox="0 0 30 40" aria-hidden="true"><path d="M15 39C15 39 3 24.5 3 15a12 12 0 0 1 24 0c0 9.5-12 24-12 24z"/></svg>' + glyph(m.head, 'mk-gl') + '</span>';
        var tagRel = singleRel(m.events);
        var tag = '<span class="mk-label" aria-hidden="true">' + esc(hd.text) + (hd.more ? ' <i>+' + hd.more + '</i>' : '') + (tagRel ? ' <em class="mk-rel">' + esc(tagRel) + '</em>' : '') + '</span>';
        var whoRel = FM.rel.names(placePeople(m.events), 3);
        var label = hd.text + (hd.more ? ' ' + I.t('map.andMore', { n: hd.more }) : '') + (whoRel ? ' (' + whoRel + ')' : '') + ', ' + pl.name + ', ' + spanOf(m.events) +
                    (approx ? I.t('map.ariaApprox') : '') + (m.orkney ? '. ' + I.t('map.noProven') : '') + (m.associate ? '. ' + DATA.associateLabel + ', ' + DATA.associateNote.toLowerCase() : '') + '.';
        return { anchor: 'bottom', cls: cls, inner: shape + count + tag, label: label };
    }
    // the area chip's label: the name before its first comma, never cut mid-word
    function shortName(pl) {
        var reg = /\s*registration district$/i, raw = String(pl.name);
        var n = (reg.test(raw) ? I.t('map.district', { name: raw.replace(reg, '') }) : raw).split(',')[0].trim();
        if (n.length <= 26) return n;
        var cut = n.slice(0, 26), sp = cut.lastIndexOf(' ');
        return (sp > 10 ? cut.slice(0, sp) : cut) + '\u2026';
    }

    function bindMarker(mk) {
        var el = mk.el;
        el.addEventListener('pointerenter', function (e) {
            if (e.pointerType === 'touch') return;
            clearTimeout(peekHideTimer);
            clearTimeout(peekTimer);
            peekTimer = setTimeout(function () { showPeek(mk); }, $('fm').classList.contains('fb-on') ? 40 : 120);
        });
        el.addEventListener('pointerleave', function (e) { if (e.pointerType === 'touch') return; clearTimeout(peekTimer); schedulePeekHide(); }); // a finger lifting is not leaving
        el.addEventListener('focus', function () { showPeek(mk); });
        el.addEventListener('blur', function () { schedulePeekHide(); });
        el.addEventListener('click', function (e) {
            e.stopPropagation();
            var touch = e.pointerType === 'touch' || (e.detail && el._lastPointer === 'touch');
            if (mk.members.length > 1) { zoomToCluster(mk); return; }
            if (touch && peekFor !== mk.key) { showPeek(mk); return; }
            // in Timeline a marker moves the playhead to its event; elsewhere it opens the place
            if (S.mode === 'timeline' && FM.timelineJumpToPlace) { hidePeek(); FM.timelineJumpToPlace(mk.members[0].place.id); return; }
            openPlace(mk.members[0].place.id, { opener: el, push: true });
        });
        el.addEventListener('pointerdown', function (e) { el._lastPointer = e.pointerType; });
        // two quick taps on a marker are peek then open, not the map's double-tap zoom
        el.addEventListener('touchstart', function () { if (map.doubleClickZoom.isEnabled()) { map.doubleClickZoom.disable(); tapZoomParked = true; } }, { passive: true });
        el.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') { hidePeek(); }
        });
    }
    function zoomToCluster(mk) {
        var b = new maplibregl.LngLatBounds(placeLL(mk.members[0].place), placeLL(mk.members[0].place));
        mk.members.forEach(function (m) { b.extend(placeLL(m.place)); });
        var sw = b.getSouthWest(), ne = b.getNorthEast();
        if (FM.geo.dist([sw.lng, sw.lat], [ne.lng, ne.lat]) < 30 || map.getZoom() >= 15.4) {
            showPeek(mk, { chooser: true });
            return;
        }
        hidePeek();
        fitTo(b, cameraPadding(80), { maxZoom: 15.6, duration: reduced() ? 0 : 900 });
    }

    // ================================================================== peek (level 1)
    function schedulePeekHide() {
        clearTimeout(peekHideTimer);
        peekHideTimer = setTimeout(function () {
            var pk = $('peek');
            if (pk.matches(':hover') || pk.contains(document.activeElement)) return;
            var f = document.activeElement && document.activeElement.closest && document.activeElement.closest('.mk-wrap');
            if (f && peekFor && markers[peekFor] && markers[peekFor].el === f) return;
            hidePeek();
        }, 220);
    }
    function hidePeek() { var pk = $('peek'); pk.hidden = true; pk.classList.remove('is-auto'); peekFor = null; setAreaFocus(null); }
    // the card of one place, opened without a hover (the timeline opens each place's card as it plays). Only when its pin is in view.
    function peekPlace(pid) {
        var mk = null;
        Object.keys(markers).forEach(function (k) { if (!mk && markers[k].members.some(function (m) { return m.place.id === pid; })) mk = markers[k]; });
        if (!mk) return false;
        var r = mk.el.getBoundingClientRect(), st = $('stage').getBoundingClientRect();
        if (!r.width || r.right < st.left || r.left > st.right || r.bottom < st.top || r.top > st.bottom) return false;
        var one = mk.members.length > 1 ? { key: mk.key, el: mk.el, members: mk.members.filter(function (m) { return m.place.id === pid; }) } : mk;
        clearTimeout(peekHideTimer);
        showPeek(one);
        $('peek').classList.add('is-auto');
        return true;
    }
    function setAreaFocus(pid) { if (areaFocus === pid) return; areaFocus = pid; refreshAreas(); }
    function showPeek(mk, opts) {
        opts = opts || {};
        var pk = $('peek');
        pk.classList.remove('is-auto');
        peekFor = mk.key;
        if (mk.members.length > 1) {
            pk.innerHTML = '<p class="pk-kicker">' + esc(I.t('map.placesHere', { n: mk.members.length })) + '</p><ul class="pk-choose">' + mk.members.map(function (m) {
                var hd = placeHeadline(m.events);
                return '<li><button type="button" data-open-place="' + esc(m.place.id) + '">' + glyph(m.head) + '<span>' + esc(hd.text) + (hd.more ? ' <em>' + esc(I.t('map.andMore', { n: hd.more })) + '</em>' : '') +
                    '</span><small>' + esc(m.place.name) + ', ' + esc(spanOf(m.events)) + (m.place.drawAs !== 'pin' ? esc(I.t('map.somewhereInArea')) : '') + '</small></button></li>';
            }).join('') + '</ul>' + (opts.chooser ? '' : '<p class="pk-hint">' + esc(I.t('map.pkHint')) + '</p>');
            setAreaFocus(null);
        } else {
            var m = mk.members[0], pl = m.place;
            var hd = placeHeadline(m.events);
            var rows = m.events.slice(0, 4).map(function (e) {
                return '<li>' + glyph(e.type) + '<span>' + esc(headline(e)) + '</span><small>' + esc(dateLabel(e)) + '</small></li>';
            }).join('') + (m.events.length > 4 ? '<li class="pk-ev-more">' + esc(I.t('map.andMore', { n: m.events.length - 4 })) + '</li>' : '');
            var approx = approxLine(pl);
            pk.innerHTML =
                '<p class="pk-kicker">' + esc(kindLabel(pl)) + ' · ' + esc(spanOf(m.events)) + '</p>' +
                '<h3 class="pk-name">' + esc(hd.text) + '</h3>' +
                '<p class="pk-where">' + esc(pl.name) + '</p>' +
                (approx ? '<p class="pk-approx">' + esc(approx) + '</p>' : '') +
                peekPeople(m.events) +
                (m.events.length > 1 ? '<ul class="pk-evs">' + rows + '</ul>' : '<p class="pk-line">' + esc(m.events[0].summary) + '</p>') +
                (m.orkney ? '<p class="pk-badges"><span class="badge badge--npl">' + esc(I.t('map.noProvenShort')) + '</span></p>' : '') +
                (m.associate ? '<p class="pk-badges"><span class="badge badge--assoc">' + esc(DATA.associateLabel) + '. ' + esc(DATA.associateNote) + '</span></p>' : '') +
                '<div class="pk-actions"><button type="button" class="fm-btn fm-btn--sm" data-open-place="' + esc(pl.id) + '">' + esc(I.t('map.open')) + '</button>' + (pl.streetView ? FM.sv.button(pl, { small: true }) : '') + '</div>';
            setAreaFocus(pl.drawAs !== 'pin' ? pl.id : null);
        }
        pk.hidden = false;
        positionPeek(mk);
    }
    // with "Relationships to" chosen: the people at this place who have a relationship to show, each with what they are
    function peekPeople(evs) {
        if (!FM.rel.id) return '';
        var ids = []; evs.forEach(function (e) { e.personIds.forEach(function (id) { if (ids.indexOf(id) < 0) ids.push(id); }); });
        var rows = ids.filter(function (id) { return FM.rel.of(id); }).slice(0, 4).map(function (id) { return '<li>' + esc(personName(id)) + FM.rel.chip(id) + '</li>'; });
        return rows.length ? '<ul class="pk-rel">' + rows.join('') + '</ul>' : '';
    }
    function positionPeek(mk) {
        var pk = $('peek'), stage = $('stage').getBoundingClientRect();
        var r = mk.el.getBoundingClientRect();
        var w = pk.offsetWidth, h = pk.offsetHeight;
        var x = r.left + r.width / 2 - stage.left - w / 2;
        var above = r.top - stage.top - h - 12;
        var y = above >= 8 ? above : (r.bottom - stage.top + 12);
        if (y + h > stage.height - 8) y = Math.max(8, stage.height - h - 8);
        x = Math.max(8, Math.min(stage.width - w - 8, x));
        pk.style.left = x + 'px'; pk.style.top = y + 'px';
        pk.classList.toggle('is-below', above < 8);
    }
    function kindLabel(pl) {
        var key = 'map.kind.' + String(pl.kind || '').replace(/\W/g, '');
        return I.t(I.has(key) ? key : 'map.kind.other');
    }

    // ================================================================== panel (levels 2 and 3)
    var panelOpener = null;
    function cameraPadding(extra) {
        extra = extra || 40;
        var pad = { top: extra + 10, bottom: extra, left: extra, right: extra };
        var panel = $('panel'), key = $('key'), tl = $('timeline'), tlp = $('tlPanel');
        var wide = window.innerWidth > 820;
        if (wide) {
            if (!panel.hidden) pad.right += panel.offsetWidth;
            if (!tlp.hidden) pad.right += tlp.offsetWidth;
            if (key && !key.classList.contains('is-collapsed')) pad.left += Math.min(key.offsetWidth, 320);
        } else {
            if (!panel.hidden) pad.bottom += panel.offsetHeight * 0.55;
            if (!tlp.hidden) pad.bottom += tlp.offsetHeight;
        }
        if (!tl.hidden) pad.bottom += tl.offsetHeight;
        if (FM.follow) pad.bottom += FM.follow.space();     // the follow bar floats over the bottom of the map
        return pad;
    }
    FM.cameraPadding = cameraPadding;
    function crumbs(parts) {
        $('crumbs').innerHTML = '<ol>' + parts.map(function (p, i) {
            var last = i === parts.length - 1;
            return '<li>' + (last ? '<span aria-current="page">' + esc(p.label) + '</span>' : '<button type="button" data-crumb="' + i + '">' + esc(p.label) + '</button>') + '</li>';
        }).join('') + '</ol>';
        $('crumbs')._parts = parts;
    }
    function openPanel(html, title, parts) {
        var panel = $('panel');
        $('panelBody').innerHTML = html;
        crumbs(parts);
        panel.hidden = false;
        panel.classList.remove('is-peek'); panel.classList.add('is-half');
        $('panelBody').scrollTop = 0;
        hidePeek();
        if (FM.follow) FM.follow.onPanel(true);
        var h = $('panelTitle'); if (h) h.focus({ preventScroll: true });
    }
    function closePanel(opts) {
        opts = opts || {};
        $('panel').hidden = true;
        var had = S.place || S.person;
        S.place = null;
        // with the follow bar (map-follow.js, map.followBar) the bar holds who is followed, so closing the panel keeps them
        var keep = opts.keepPerson || (FM.follow && !opts.dropPerson);
        if (!keep) { S.person = null; clearPersonPath(); }
        refreshOverlays();
        renderChips();
        if (FM.follow) { renderPersonBox(); FM.follow.onPanel(false); }
        if (!opts.silent) writeURL(true);
        if (panelOpener && document.contains(panelOpener)) panelOpener.focus();
        panelOpener = null;
        return had;
    }
    function lifeKey(e) { return !e.dateStart ? '9999' : (/^(year|range|decade)$/.test(e.datePrecision) ? e.dateStart.slice(0, 4) + '~' : e.dateStart); }
    function lifeOrder(a, b) { var x = lifeKey(a), y = lifeKey(b); return x < y ? -1 : x > y ? 1 : FM.data.byDate(a, b); }
    function openPlace(pid, opts) {
        opts = opts || {};
        var pl = DATA.places[pid]; if (!pl) return;
        if (opts.opener) panelOpener = opts.opener;
        S.place = pid;
        var evs = (DATA.placeEvents[pid] || []).filter(function (e) { return eventPasses(e, { ignoreYears: true }); });
        if (!evs.length) evs = DATA.placeEvents[pid] || [];
        evs = evs.slice().sort(lifeOrder);
        var sm = placeSummary(pid, evs);
        var parts = [{ label: I.t('map.crumbMap'), act: 'map' }];
        if (S.person && DATA.people[S.person]) parts.push({ label: DATA.people[S.person].displayName, act: 'person', id: S.person });
        parts.push({ label: pl.name, act: 'place', id: pid });
        openPanel(placeHTML(pl, evs, sm), pl.name, parts);
        refreshOverlays();
        if (!opts.noFly) {
            // open on the neighbourhood, not the doorstep: at least the streets within about 600 metres
            var target = { points: [placeLL(pl)], radius: Math.max(pl.uncertaintyMetres || 0, 600) };
            if (camera) { camera.following = true; camera.frame(target, { mode: 'follow', force: true, noJourney: true }); }
        }
        if (S.style === 'then') FM.setThenEdition(yearOf(evs[0] && evs[0].dateStart), placeLL(pl), pl);
        watchThen(pl);
        writeURL(opts.push);
        announce(I.t('map.placeOpened', { place: pl.name, events: I.n('map.nEvents', evs.length) }));
    }
    FM.openPlace = openPlace;
    function placeHTML(pl, evs, sm) {
        var hero = '';
        var img = (pl.images || [])[0];
        var crop = null; evs.some(function (e) { if (e.recordCrops && e.recordCrops.length) { crop = { file: 'images/records/' + e.recordCrops[0], caption: e.summary }; return true; } return false; });
        var then = '';
        if (img) hero = '<figure class="pn-hero"><a class="record-link" href="' + esc(img.file) + '"><img src="' + esc(img.thumb || img.file) + '" alt="' + esc(img.caption) + '" loading="lazy"></a><figcaption>' + esc(img.caption) + ' <span class="pn-credit">' + esc(img.credit) + ', ' + esc(img.year) + '</span></figcaption></figure>';
        else if (crop) hero = '<figure class="pn-hero pn-hero--record"><a class="record-link" href="' + esc(crop.file) + '"><img src="' + esc(crop.file) + '" alt="' + esc(crop.caption) + '" loading="lazy"></a><figcaption>' + esc(I.t('map.theRecord', { text: crop.caption })) + '</figcaption></figure>';
        else hero = '<div class="pn-hero pn-hero--plate" aria-hidden="true">' + glyph(sm.head, 'pn-plate-gl') + '<span>' + esc(kindLabel(pl)) + '</span></div>';
        if (pl.streetView && CFG.GOOGLE_EMBED_KEY) {
            // today's street at the top; the old photo or record follows as "then"
            if (img || crop) then = hero.replace('class="pn-hero', 'class="pn-then pn-hero').replace('<figcaption>', '<figcaption><span class="then-k">' + esc(I.t('map.then')) + '</span>');
            hero = '<div class="pn-sv"><div class="pn-sv-frame"><iframe src="' + esc(FM.sv.embedUrl(pl)) + '" title="' + esc(I.t('map.svTitleToday', { place: pl.name })) + '" loading="lazy" referrerpolicy="no-referrer-when-downgrade" tabindex="-1"></iframe>' +
                '<button type="button" class="pn-sv-open" data-sv="' + esc(pl.id) + '" aria-label="' + esc(I.t('map.svOpenHere', { place: pl.name })) + '"><span class="pn-sv-hint">' + '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>' + esc(I.t('map.exploreStreet')) + '</span></button></div>' +
                '<p class="pn-sv-cap"><span class="then-k">' + esc(I.t('map.today')) + '</span>' + esc(FM.sv.caption(pl)) + ' <a href="' + esc(FM.sv.mapsUrl(pl)) + '" target="_blank" rel="noopener">' + esc(I.t('map.openNewTab')) + '</a></p></div>';
        }
        var precision = pl.drawAs === 'area' ? I.t(pl.kind === 'registration district' ? 'map.prec.district' : 'map.prec.area')
                      : pl.drawAs === 'halo' ? I.t('map.prec.halo', { distance: metresText(pl.uncertaintyMetres) })
                      : I.t('map.prec.pin');
        // no Street View for a place: nothing is said about it (no message, no empty button)
        var sv = pl.streetView ? FM.sv.button(pl) : '';
        var thenNow = thenControls(pl);
        var today = todayText(pl, evs);
        var bomb = pl.id === '23-sutton-court-road' ? '<p class="pn-bomb">Henry George, Rosina and Sidney were killed here on 19 April 1941. <a href="http://bombsight.org/#17/51.52567/0.03349" target="_blank" rel="noopener">See the bomb census for this street on Bomb Sight</a> (October 1940 to June 1941).</p>' : '';
        var srcIds = []; evs.forEach(function (e) { e.sourceIds.forEach(function (s) { if (srcIds.indexOf(s) < 0) srcIds.push(s); }); });
        (pl.blurbSourceIds || []).forEach(function (s) { if (srcIds.indexOf(s) < 0) srcIds.push(s); });
        // what each person here did for a living: the occupation that belongs with this place and time first, each under its own person
        var work = occupationsHere(pl, evs);
        var num = {}; srcIds.forEach(function (s, i) { num[s] = i + 1; });
        var locIds = (pl.coordinateSourceIds || []).filter(function (s) { return DATA.sources[s]; });
        return '<article class="pn" data-place="' + esc(pl.id) + '">' + hero + then +
            '<p class="pn-kicker">' + esc(kindLabel(pl)) + (sm.orkney ? ' · <span class="badge badge--npl">' + esc(I.t('map.noProven')) + '</span>' : '') + (sm.associate ? ' · <span class="badge badge--assoc">' + esc(DATA.associateLabel) + '. ' + esc(DATA.associateNote) + '</span>' : '') + '</p>' +
            '<h2 class="pn-title" id="panelTitle" tabindex="-1">' + esc(pl.name) + '</h2>' +
            ((pl.historicName && pl.historicName !== pl.name) || (pl.variants || []).length ? '<p class="pn-also">' + esc(I.t('map.alsoWritten', { names: [pl.historicName].concat(pl.variants || []).filter(function (v) { return v && v !== pl.name; }).join('; ') })) + '</p>' : '') +
            (pl.blurb ? '<p class="pn-blurb">' + esc(pl.blurb) + fn(pl.blurbSourceIds, num) + '</p>' : '') +
            '<p class="pn-prec">' + esc(precision) + '</p>' +
            '<div class="pn-actions">' + sv + thenNow + '</div>' +
            '<h3 class="pn-h">' + esc(I.t('map.atThisPlace')) + '</h3><ol class="pn-events">' + evs.map(function (e) { return eventRow(e, num, { hidePlace: true }); }).join('') + '</ol>' +
            work +
            '<h3 class="pn-h">' + esc(I.t('map.hereToday')) + '</h3><p class="pn-today">' + esc(today) + '</p>' + bomb +
            '<h3 class="pn-h">' + esc(I.t('map.sources')) + '</h3><ol class="pn-src">' + srcIds.map(function (s) { return srcItem(s, num[s]); }).join('') + '</ol>' +
            (locIds.length || pl.coordinateMethod ? '<details class="pn-where"><summary>' + esc(I.t('map.howPlaced')) + '</summary><p>' + esc(pl.coordinateMethod || '') + '</p>' + (locIds.length ? '<ul>' + locIds.map(function (s) { return '<li>' + srcLine(s) + '</li>'; }).join('') + '</ul>' : '') + '</details>' : '') +
            '</article>';
    }
    // "What they did": for each person with an event here, the occupation that goes with this place and these years (occupations.js)
    function occupationsHere(pl, evs) {
        var OCC = window.FamilyOccupations;
        if (!OCC) return '';
        var order = [], range = {};
        evs.forEach(function (e) {
            e.personIds.forEach(function (id) {
                var y1 = yearOf(e.dateStart), y2 = yearOf(e.dateEnd || e.dateStart);
                if (!range[id]) { range[id] = { lo: y1, hi: y2 }; order.push(id); }
                else { if (y1 != null && (range[id].lo == null || y1 < range[id].lo)) range[id].lo = y1; if (y2 != null && (range[id].hi == null || y2 > range[id].hi)) range[id].hi = y2; }
            });
        });
        var blocks = order.map(function (id) {
            var p = DATA.people[id];
            if (!p || !DATA.visible(id)) return '';
            var h = OCC.mapHTML(p, { placeId: pl.id, yearStart: range[id].lo, yearEnd: range[id].hi, placeName: function (pid) { return DATA.places[pid] ? DATA.places[pid].name : ''; } });
            return h ? '<div class="occ-who"><p class="occ-who-n"><button type="button" class="chip" data-person="' + esc(id) + '">' + avatar(p, 'av--xs') + esc(p.displayName) + '</button></p>' + h + '</div>' : '';
        }).filter(Boolean);
        return blocks.length ? '<h3 class="pn-h">' + esc(I.t('occ.hereHeading')) + '</h3><div class="occ-here">' + blocks.join('') + '</div>' : '';
    }
    function todayText(pl, evs) {
        var st = pl.standsToday;
        if (pl.todayNote) return pl.todayNote;
        if (st === 'yes' || st === 'standing') return I.t('map.td.stands');
        if (st === 'rebuilt') return I.t('map.td.rebuilt');
        if (st === 'demolished' || st === 'gone') return I.t('map.td.gone');
        if (pl.drawAs === 'area') return I.t('map.td.area');
        return I.t('map.td.unchecked');
    }
    function fn(ids, num) {
        var l = (ids || []).filter(function (s) { return num[s]; }).map(function (s) { return '<a href="#fm-src-' + num[s] + '" class="fn" data-fn="' + num[s] + '">' + num[s] + '</a>'; });
        return l.length ? '<sup>' + l.join(',') + '</sup>' : '';
    }
    function srcLine(s) {
        var x = DATA.sources[s] || { title: s };
        return FM.sp.titleHTML(x) + (x.repository ? '. ' + esc(x.repository) : '') + (x.url ? ' <a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(I.t('map.open')) + '</a>' : '');
    }
    function srcItem(s, n) {
        var x = DATA.sources[s] || { title: s };
        return '<li id="fm-src-' + n + '">' + srcLine(s) + (x.note ? '<span class="pn-src-note">' + esc(x.note) + '</span>' : '') + '</li>';
    }
    // " (family)" after a statement the family made and no record has confirmed
    function famMark(e) { return e.familyStatement && !/\(family|\(Familien/.test(e.summary) ? I.t('map.familySuffix') : ''; }
    FM.famMark = famMark;
    function eventRow(e, num, opts) {
        opts = opts || {};
        var pl = DATA.places[e.placeId];
        var people = e.personIds.filter(function (id) { return id !== opts.skipPerson; }).map(function (id) { var p = DATA.people[id]; return '<button type="button" class="chip" data-person="' + esc(id) + '">' + avatar(p, 'av--xs') + esc(p.displayName) + FM.rel.chip(id) + '</button>'; }).join('');
        var crops = (e.recordCrops || []).slice(0, 3).map(function (c) { return '<a class="record-link ev-crop" href="images/records/' + esc(c) + '"><img src="images/records/' + esc(c) + '" alt="' + esc(e.summary) + '" loading="lazy"></a>'; }).join('');
        var voyage = e.voyage ? '<span class="ev-ship">' + esc(e.voyage.ship) + ': ' + esc(e.voyage.display) + '</span>' : '';
        return '<li class="ev ev--' + esc(e.type.replace(/\s+/g, '-')) + (e.familyStatement ? ' is-family' : '') + (e.orkney ? ' is-orkney' : '') + (e.associate ? ' is-associate' : '') + '" data-event="' + esc(e.id) + '">' +
            '<span class="ev-gl" title="' + esc(FM.data.TYPE_LABEL[e.type]) + '">' + glyph(e.type) + '</span>' +
            '<div class="ev-body"><p class="ev-date">' + esc(dateLabel(e)) + '</p>' +
            '<p class="ev-text">' + esc(e.summary) + esc(famMark(e)) + (num ? fn(e.sourceIds, num) : '') + '</p>' +
            (opts.hidePlace || !pl ? '' : '<p class="ev-place"><button type="button" class="ev-plbtn" data-open-place="' + esc(pl.id) + '">' + esc(pl.name) + '</button></p>') +
            voyage + (people ? '<div class="ev-people">' + people + '</div>' : '') + (crops ? '<div class="ev-crops">' + crops + '</div>' : '') +
            (e.note ? '<p class="ev-note">' + esc(e.note) + '</p>' : '') + '</div></li>';
    }
    FM.eventRow = eventRow;

    // person mode (level 3)
    function openPerson(id, opts) {
        opts = opts || {};
        var p = DATA.people[id];
        if (!p || !DATA.visible(id)) return;
        if (!applying) revealForPerson(id);
        S.person = id; S.place = null;
        if (opts.scope) S.scope = opts.scope;
        renderPersonBox();
        var evs = (DATA.personEvents[id] || []).filter(function (e) { return !S.hidden[e.group]; }).slice().sort(lifeOrder);
        var placed = evs.filter(function (e) { return e.placeId; });
        var html = '<article class="pp">' +
            '<div class="pp-head">' + avatar(p, 'av--lg') + '<div><p class="pn-kicker">' + (DATA.associate[id] ? '<span class="badge badge--assoc">' + esc(DATA.associateLabel) + '. ' + esc(DATA.associateNote) + '</span>' : DATA.orkney[id] ? '<span class="badge badge--npl">' + esc(I.t('map.noProven')) + '</span>' : esc(I.t('map.person'))) + '</p>' +
            '<h2 class="pn-title" id="panelTitle" tabindex="-1">' + esc(p.displayName) + '</h2>' + (p.disambiguator ? '<p class="pn-also">' + esc(p.disambiguator) + '</p>' : '') +
            '<p class="pp-years">' + esc(lifeYears(p)) + '</p></div></div>' +
            (p.summary ? '<p class="pn-blurb">' + esc(p.summary) + '</p>' : '') +
            (window.FamilyOccupations ? (function () { var f = window.FamilyOccupations.fieldHTML(p); return f ? '<div class="pp-occ">' + f + '</div>' : ''; })() : '') +
            '<div class="pn-actions"><button type="button" class="fm-btn" data-play-person="' + esc(id) + '">' + '<svg viewBox="0 0 24 24" aria-hidden="true" class="i"><path d="M8 5l11 7-11 7z"/></svg> ' + esc(I.t('map.playLife')) + '</button>' +
            '<a class="fm-btn fm-btn--ghost" href="' + esc(TREE_PAGE) + '#/person/' + esc(id) + '">' + esc(I.t('map.fullProfile')) + '</a></div>' +
            '<h3 class="pn-h">' + esc(I.n('map.eventsOnMap', placed.length)) + '</h3><ol class="pn-events pn-events--person">' + evs.map(function (e, i) {
                var stop = e.placeId ? (placed.indexOf(e) + 1) : null;
                return eventRow(e, null, { skipPerson: id }).replace('<span class="ev-gl"', (stop ? '<span class="ev-stop">' + stop + '</span>' : '<span class="ev-stop ev-stop--none" title="' + esc(I.t('map.notOnMap')) + '">&middot;</span>') + '<span class="ev-gl"');
            }).join('') + '</ol></article>';
        openPanel(html, p.displayName, [{ label: I.t('map.crumbMap'), act: 'map' }, { label: p.displayName, act: 'person', id: id }]);
        drawPersonPath(id, placed);
        refreshOverlays();
        renderChips();
        writeURL(opts.push !== false);
        announce(I.t('map.showingPerson', { name: p.displayName, events: I.n('map.eventsOnMap', placed.length) }));
    }
    FM.openPerson = openPerson;
    // follow someone from anywhere (the follow bar, the tree overlay, the family walk): in Explore their panel and path,
    // in Timeline their life from the start
    function followPerson(id, opts) {
        opts = opts || {};
        if (!DATA.people[id] || !DATA.visible(id)) return false;
        S.scope = opts.scope || 'self';
        if (S.mode !== 'timeline') { openPerson(id, { push: opts.push }); return true; }
        revealForPerson(id);
        S.person = id;
        renderPersonBox();
        setMode('timeline', { force: true, silent: true, state: { fromPerson: true } });
        writeURL(opts.push !== false);
        announce(I.t('map.showingPerson', { name: DATA.people[id].displayName, events: I.n('map.eventsOnMap', (DATA.personEvents[id] || []).filter(function (e) { return e.placeId; }).length) }));
        return true;
    }
    FM.followPerson = followPerson;
    // stop following: every pin comes back, other filters stay as they are
    function stopFollowing(opts) {
        opts = opts || {};
        if (!S.person) return;
        S.person = null; S.scope = 'self';
        clearPersonPath();
        if (!$('panel').hidden) closePanel({ silent: true, dropPerson: true });
        renderPersonBox(); refreshOverlays(); renderChips();
        if (FM.onFiltersChanged) FM.onFiltersChanged();
        writeURL(opts.push !== false);
        announce(I.t('map.showingAll'));
    }
    FM.stopFollowing = stopFollowing;
    // after the scope widens or narrows, bring the pins that are now shown into view
    function frameShown() {
        var b = null;
        lastItems.forEach(function (it) { var ll = placeLL(it.place); if (!b) b = new maplibregl.LngLatBounds(ll, ll); else b.extend(ll); });
        if (b) fitTo(b, cameraPadding(70), { maxZoom: 12, duration: reduced() ? 0 : 900 });
    }
    function clearPersonPath() {
        personStops.forEach(function (m) { m.remove(); }); personStops = [];
        setData('fm-path', { type: 'FeatureCollection', features: [] });
        if (S.mode === 'explore') setData('fm-arcs', { type: 'FeatureCollection', features: [] });
    }
    function arc(a, b, n) {
        n = n || 48;
        var out = [], dx = b[0] - a[0], dy = b[1] - a[1], len = Math.sqrt(dx * dx + dy * dy);
        var nx = -dy / (len || 1), ny = dx / (len || 1), lift = len * 0.18;
        for (var i = 0; i <= n; i++) {
            var t = i / n, k = 4 * t * (1 - t);
            out.push([a[0] + dx * t + nx * lift * k, a[1] + dy * t + ny * lift * k]);
        }
        return out;
    }
    FM.arc = arc;
    function drawPersonPath(id, placed) {
        clearPersonPath();
        var coords = [], seen = {}, arcs = [];
        var dated = placed.filter(function (e) { return e.dateStart && !e.voyageId; });
        dated.forEach(function (e) { var pl = DATA.places[e.placeId]; coords.push(placeLL(pl)); });
        var p = DATA.people[id];
        Object.keys(DATA.voyages).forEach(function (vid) {
            var v = DATA.voyages[vid]; if (v.personIds.indexOf(id) < 0) return;
            var a = DATA.places[v.fromPlaceId], b = DATA.places[v.toPlaceId];
            if (a && b) arcs.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: arc(placeLL(a), placeLL(b)) } });
        });
        var legs = [];
        var vEnds = Object.keys(DATA.voyages).map(function (vid) { return DATA.voyages[vid]; }).filter(function (v) { return v.personIds.indexOf(id) >= 0 && DATA.places[v.fromPlaceId] && DATA.places[v.toPlaceId]; })
            .map(function (v) { return [placeLL(DATA.places[v.fromPlaceId]), placeLL(DATA.places[v.toPlaceId])]; });
        var near = function (a, b) { return FM.geo.dist(a, b) < 400000; };
        for (var li = 1; li < coords.length; li++) {
            var a0 = coords[li - 1], b0 = coords[li];
            if (a0[0] === b0[0] && a0[1] === b0[1]) continue;
            if (FM.geo.dist(a0, b0) > 1500000) {
                // a long journey: a recorded voyage already draws it; otherwise it gets an arc of its own
                var covered = vEnds.some(function (v) { return (near(a0, v[0]) && near(b0, v[1])) || (near(a0, v[1]) && near(b0, v[0])); });
                if (!covered) arcs.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: arc(a0, b0) } });
                continue;
            }
            legs.push([a0, b0]);
        }
        if (legs.length) setData('fm-path', { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates: legs } }] });
        setData('fm-arcs', { type: 'FeatureCollection', features: arcs });
        var n = 0;
        placed.forEach(function (e) {
            var pl = DATA.places[e.placeId]; n++;
            var key = pl.id;
            if (seen[key]) { seen[key].nums.push(n); seen[key].el.firstChild.textContent = seen[key].nums.slice(0, 3).join(',') + (seen[key].nums.length > 3 ? '…' : ''); return; }
            var el = document.createElement('span'); el.className = 'stop'; el.setAttribute('aria-hidden', 'true');
            el.innerHTML = '<span>' + n + '</span>';
            var m = new maplibregl.Marker({ element: el, anchor: 'bottom-left', offset: [8, -8] }).setLngLat(placeLL(pl)).addTo(map);
            seen[key] = { el: el, nums: [n] };
            personStops.push(m);
        });
        if (coords.length || arcs.length) {
            var b = null;
            placed.forEach(function (e) { var pl = DATA.places[e.placeId]; if (!b) b = new maplibregl.LngLatBounds(placeLL(pl), placeLL(pl)); else b.extend(placeLL(pl)); });
            if (b) fitTo(b, cameraPadding(70), { maxZoom: 12, duration: reduced() ? 0 : 1200 });
        }
    }

    // ================================================================== key and filters
    function renderKey() {
        var counts = {};
        var fam = familySet(), side = sideSet();
        DATA.events.forEach(function (e) { if (fam && !e.personIds.some(function (id) { return fam[id]; })) return; if (!sidePasses(e, side)) return; counts[e.group] = (counts[e.group] || 0) + 1; });
        $('types').innerHTML = FM.data.KEY_GROUPS.filter(function (g) { return counts[g.id]; }).map(function (g) {
            var on = !S.hidden[g.id];
            return '<li><button type="button" class="kt" aria-pressed="' + on + '" data-group="' + esc(g.id) + '">' + glyph(g.types[0], 'kt-gl') +
                '<span class="kt-l">' + esc(g.label) + '</span><span class="kt-n" aria-label="' + esc(I.n('map.nEvents', counts[g.id])) + '">' + counts[g.id] + '</span></button></li>';
        }).join('');
        $('confKey').innerHTML = '<p class="fm-label">' + esc(I.t('map.pins')) + '</p><ul class="kc kc--prec"><li><span class="kc-pin"></span>' + esc(I.t('map.pinKnown')) + '</li><li><span class="kc-pin kc-pin--approx"></span>' + esc(I.t('map.pinApprox')) + '</li></ul>';
    }
    function initYears() {
        var ys = [];
        DATA.events.forEach(function (e) { if (e.dateStart && !e.orkney) { ys.push(yearOf(e.dateStart)); ys.push(yearOf(e.dateEnd)); } });
        if (FM.empty) {
            // nothing placed yet: an empty list would make the slider read "Infinity to Infinity"
            $('yearsBox').hidden = true;
            if (!ys.length) ys = [MIN_YEAR, MAX_YEAR];
        }
        var lo = Math.floor(Math.min.apply(null, ys) / 10) * 10, hi = Math.ceil(Math.max.apply(null, ys) / 10) * 10;
        FM.yearBounds = [lo, hi];
        [$('yearFrom'), $('yearTo')].forEach(function (inp) { inp.min = lo; inp.max = hi; inp.step = 1; });
        $('yearFrom').value = S.from != null ? S.from : lo;
        $('yearTo').value = S.to != null ? S.to : hi;
        showYears();
    }
    function showYears() {
        var a = +$('yearFrom').value, b = +$('yearTo').value;
        $('yearsOut').textContent = (a === FM.yearBounds[0] && b === FM.yearBounds[1]) ? I.t('map.allYears') : a + ' ' + I.t('q.to') + ' ' + b;
    }
    function onYears() {
        var a = +$('yearFrom').value, b = +$('yearTo').value;
        if (a > b) { if (this === $('yearFrom')) $('yearTo').value = a; else $('yearFrom').value = b; a = +$('yearFrom').value; b = +$('yearTo').value; }
        S.from = a === FM.yearBounds[0] ? null : a;
        S.to = b === FM.yearBounds[1] ? null : b;
        showYears(); refreshOverlays(); renderChips(); writeURL();
    }
    // on a wide screen the key folds away to a small button, and stays folded on the next visit
    var PEG_SVG = '<svg viewBox="0 0 24 32" aria-hidden="true"><circle cx="12" cy="5.5" r="4.2"/><path d="M6.2 12.2c0-1.3 1-2.3 2.3-2.3h7c1.3 0 2.3 1 2.3 2.3v7.6h-2.6V30H11.4V22h-.8v8H8.8V19.8H6.2z"/></svg>';
    function dropPegman(lngLat) {
        var spot = { name: '', lat: lngLat.lat, lng: lngLat.lng, streetView: { targetLat: lngLat.lat, targetLng: lngLat.lng, pitch: 5, fov: 80 } };
        if (CFG.GOOGLE_EMBED_KEY) FM.sv.open(spot, $('pegman'));
        else { FM.sv.linkClicked(spot); window.open(FM.sv.mapsUrl(spot), '_blank', 'noopener'); }
    }
    function bindPegman(peg) {
        var ghost = null, start = null, moved = false;
        peg.addEventListener('pointerdown', function (e) {
            if (e.button !== 0) return;
            e.preventDefault();
            start = { x: e.clientX, y: e.clientY }; moved = false;
            peg.setPointerCapture(e.pointerId);
        });
        peg.addEventListener('pointermove', function (e) {
            if (!start) return;
            if (!moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6) return;
            if (!moved) { moved = true; ghost = document.createElement('div'); ghost.className = 'fm-peg-ghost'; ghost.innerHTML = PEG_SVG; document.body.appendChild(ghost); $('map').classList.add('is-pegging'); }
            ghost.style.left = e.clientX + 'px'; ghost.style.top = e.clientY + 'px';
        });
        function end(e, cancel) {
            if (!start) return;
            var wasMoved = moved; start = null; moved = false;
            if (ghost) { ghost.remove(); ghost = null; }
            $('map').classList.remove('is-pegging');
            if (!wasMoved || cancel) return;
            var r = map.getCanvas().getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return;
            var hit = document.elementsFromPoint(e.clientX, e.clientY).filter(function (el) { return el.closest && el.closest('.fm-key, .fm-panel, .fm-tl, .fm-events, .fm-zoom, .fm-chips'); })[0];
            if (hit) return;
            dropPegman(map.unproject([e.clientX - r.left, e.clientY - r.top + 14]));
        }
        peg.addEventListener('pointerup', function (e) { end(e); });
        peg.addEventListener('pointercancel', function (e) { end(e, true); });
        peg.addEventListener('click', function (e) {
            if (e.detail === 0) { dropPegman(map.getCenter()); return; } // keyboard
            if (!e.defaultPrevented) note(I.t('map.dragFigure'));
        });
    }
    function setKeyCollapsed(on, quiet) {
        var k = $('key');
        k.classList.toggle('is-collapsed', on);
        $('keyPill').setAttribute('aria-expanded', on ? 'false' : 'true');
        $('fm').classList.toggle('key-collapsed', on);
        try { localStorage.setItem('fm-key-collapsed', on ? '1' : '0'); } catch (e) {}
        if (!quiet) { announce(I.t(on ? 'map.keyHidden' : 'map.keyShown')); if (map) updateMarkers(); }
    }
    function renderFamily() {
        $('famSel').value = S.fam || '';
        $('genSel').innerHTML = GENS.map(function (g) { return '<option value="' + g[0] + '"' + (g[0] === S.gen ? ' selected' : '') + '>' + g[1] + '</option>'; }).join('');
        $('sibChk').checked = !!S.sib;
        $('famMore').hidden = !S.fam;
        var set = familySet();
        if (set) {
            var nPeople = Object.keys(set).length, nPlaces = Object.keys(DATA.placeEvents).filter(function (pid) { return visiblePlaceEvents(pid).length; }).length;
            $('famCount').textContent = I.t('map.famCount', { people: I.n('map.nPeople', nPeople), places: I.n('map.nPlaces', nPlaces) });
        }
        var chip = $('famChip');
        chip.hidden = !S.fam;
        if (S.fam) {
            var g = GENS.filter(function (x) { return x[0] === S.gen; })[0];
            chip.innerHTML = esc(FAMILIES[S.fam].label) + ': ' + esc(g ? g[2] : '') + (S.sib ? esc(I.t('map.withSiblings')) : '') + ' <span aria-hidden="true">&times;</span>';
            chip.setAttribute('aria-label', I.t('map.famAria', { label: FAMILIES[S.fam].label }));
        }
        if (SD) {       // a side and a family that share nothing: the side's chip says so, so an empty map is not a puzzle
            var side = sideSet();
            var none = !!(side && set) && !DATA.events.concat(DATA.unplaced).some(function (e) {
                return sidePasses(e, side) && e.personIds.some(function (id) { return set[id] || (DATA.associateOf[id] && set[DATA.associateOf[id]]); });
            });
            SD.setStatus(none ? SD.emptyText() : '');
        }
    }
    function setFamily(fam, gen, sib) {
        S.fam = fam; S.gen = gen; S.sib = sib;
        if (S.person && familySet() && !familySet()[S.person]) { S.person = null; S.scope = 'self'; if (S.mode === 'explore' && !$('panel').hidden) closePanel({ silent: true }); clearPersonPath(); }
        renderFamily(); renderKey(); renderChips(); renderPersonBox(); refreshOverlays();
        if (FM.onFiltersChanged) FM.onFiltersChanged();
        writeURL();
        announce(fam ? I.t('map.showingFam', { label: FAMILIES[fam].label }) : I.t('map.showingAll'));
    }
    function renderChips() {
        var beyond = Object.keys(DATA.places).filter(function (pid) { var pl = DATA.places[pid]; return outsideHome(pl) && pl.lat != null && shownPlaceEvents(pid).length; });
        var b = $('beyondBtn');
        b.hidden = !beyond.length || S.beyond;
        b.textContent = I.t('map.beyond', { home: HOME.name, places: I.n('map.nPlaces', beyond.length) });
        b._places = beyond;
        $('backEngland').hidden = !S.beyond;
        $('backEngland').textContent = MAPC.home && MAPC.home.name ? I.t('map.backTo', { place: MAPC.home.name }) : I.t('map.backHome');
        var nUn = shownUnplaced().length;
        $('trayBtn').textContent = I.t('map.trayChip', { n: nUn });
        $('trayBtn').hidden = !nUn;
    }
    function frameEngland(duration) { fitTo(ENGLAND, cameraPadding(30), { duration: duration == null ? (reduced() ? 0 : 1100) : duration }); }
    function fitTo(b, pad, opts) {
        opts = opts || {};
        var cam = FM.geo.fitCamera(map, b, pad, opts.maxZoom);
        if (!opts.duration) map.jumpTo(cam); else map.easeTo(Object.assign({ duration: opts.duration, essential: true }, cam));
    }
    FM.frameEngland = frameEngland;

    // person combobox
    var comboItems = [], comboActive = -1;
    function personPlaces(id) {
        var set = {}; (DATA.personEvents[id] || []).forEach(function (e) { if (e.placeId) set[e.placeId] = true; });
        return Object.keys(set).length;
    }
    // the words each person is found by, worked out once
    var hayCache = {};
    function hayOf(p) {
        return hayCache[p.id] || (hayCache[p.id] = [p.displayName, p.givenNames + ' ' + p.surname, p.disambiguator].concat((p.nameVariants || []).map(function (v) { return v.name; })).join(' ').toLowerCase());
    }
    // the name with the letters typed marked (only with the follow bar; the plain search is unchanged)
    function nameHTML(p, q) {
        var n = p.displayName, i = q && FM.follow ? n.toLowerCase().indexOf(q) : -1;
        return i < 0 ? esc(n) : esc(n.slice(0, i)) + '<mark>' + esc(n.slice(i, i + q.length)) + '</mark>' + esc(n.slice(i + q.length));
    }
    // with the follow bar, a name that starts with what was typed comes before one that only contains it
    function matchRank(p, q) {
        var n = p.displayName.toLowerCase();
        return n.indexOf(q) === 0 ? 0 : (' ' + n).indexOf(' ' + q) >= 0 ? 1 : n.indexOf(q) >= 0 ? 2 : 3;
    }
    function renderPersonList(q) {
        q = String(q || '').toLowerCase().trim();
        var groups = FM.data.BRANCHES.map(function (b) { return { b: b, people: [] }; });
        var famSet = familySet();
        Object.keys(DATA.branchOf).forEach(function (id) {
            var p = DATA.people[id], g = DATA.branchOf[id];
            if (famSet && !famSet[id]) return;
            if (q && hayOf(p).indexOf(q) < 0) return;
            groups.filter(function (x) { return x.b.id === g; })[0].people.push(p);
        });
        comboItems = [];
        var side = sideSet();       // people the chosen side leaves out are still found here, with a line saying where they are
        function row(p, pre) {
            var n = personPlaces(p.id), idx = comboItems.length, off = !!side && !onSide(p.id, side), el = 'opt-' + pre + p.id;
            comboItems.push({ id: p.id, disabled: !n, off: off, el: el });
            return '<li role="option" id="' + esc(el) + '" data-idx="' + idx + '" aria-selected="false"' + (n ? '' : ' aria-disabled="true"') + ' class="lb-opt' + (n ? '' : ' is-off') + '"' + (FM.follow && idx < 10 ? ' style="--i:' + idx + '"' : '') + '>' +
                avatar(p, 'av--sm') + '<span class="lb-t"><span class="lb-n">' + nameHTML(p, q) + '</span><span class="lb-d">' + esc(p.disambiguator || lifeYears(p)) + '</span>' +
                (off ? '<span class="fm-opt-side">' + esc(SD.whereText(DATA.associateOf[p.id] || p.id)) + '</span>' : '') + '</span>' +
                '<span class="lb-c">' + esc(n ? I.n('map.nPlaces', n) : I.t('map.noPlacesYet')) + '</span></li>';
        }
        // with the follow bar, the people followed lately come first while nothing is typed
        var recent = !q && FM.follow ? FM.follow.recentIds().filter(function (id) { return DATA.branchOf[id] && (!famSet || famSet[id]); }) : [];
        groups = groups.filter(function (g) { return g.people.length; });
        if (FM.follow && q) {       // and the family with the best match comes first, so Enter takes the name that was typed
            var best = function (g) { return Math.min.apply(null, g.people.map(function (p) { return matchRank(p, q); })); };
            groups = groups.map(function (g, i) { return { g: g, r: best(g), i: i }; }).sort(function (a, b) { return (a.r - b.r) || (a.i - b.i); }).map(function (x) { return x.g; });
        }
        var html = (recent.length ? '<li role="presentation" class="lb-group lb-group--recent">' + esc(I.t('map.fb.recent')) + '</li>' + recent.map(function (id) { return row(DATA.people[id], 'r-'); }).join('') : '') +
            groups.map(function (g) {
            g.people.sort(function (a, b) { return (FM.follow && q ? matchRank(a, q) - matchRank(b, q) : 0) || (a.generation - b.generation) || a.displayName.localeCompare(b.displayName); });
            return '<li role="presentation" class="lb-group">' + esc(g.b.label) + '</li>' + g.people.map(function (p) { return row(p, ''); }).join('');
        }).join('');
        $('personList').innerHTML = html || '<li class="lb-empty" role="presentation">' + esc(I.t('map.noOne')) + '</li>';
        comboActive = -1;
    }
    function openCombo() {
        if (FM.follow && FM.follow.comboOpening($('personInput').value) === false) return;
        var was = $('personList').hidden;
        renderPersonList($('personInput').value); $('personList').hidden = false; $('personInput').setAttribute('aria-expanded', 'true');
        if (FM.follow && was) FM.follow.comboOpened();
    }
    function closeCombo() { $('personList').hidden = true; $('personInput').setAttribute('aria-expanded', 'false'); $('personInput').removeAttribute('aria-activedescendant'); }
    function moveCombo(d) {
        if (!comboItems.length) return;
        var i = comboActive;
        for (var k = 0; k < comboItems.length; k++) { i = (i + d + comboItems.length) % comboItems.length; if (!comboItems[i].disabled) break; }
        comboActive = i;
        Array.prototype.forEach.call($('personList').querySelectorAll('.lb-opt'), function (li) { li.setAttribute('aria-selected', li.dataset.idx == i ? 'true' : 'false'); });
        var el = $(comboItems[i].el || 'opt-' + comboItems[i].id);
        if (el) { el.scrollIntoView({ block: 'nearest' }); $('personInput').setAttribute('aria-activedescendant', el.id); }
    }
    // someone the chosen side leaves out: say where they are and offer everyone, rather than changing the side unasked
    function offerCombo(it) {
        var p = DATA.people[it.id], where = SD.whereText(DATA.associateOf[it.id] || it.id);
        comboItems = [{ id: it.id, offer: true }]; comboActive = 0;
        $('personList').innerHTML = '<li role="option" id="opt-' + esc(it.id) + '" data-idx="0" data-offer aria-selected="true" class="lb-opt">' + avatar(p, 'av--sm') +
            '<span class="lb-t"><span class="lb-n">' + esc(p.displayName) + '</span><span class="fm-opt-side">' + esc(where) + '</span><span class="fm-opt-act">' + esc(SD.offerText()) + '</span></span></li>';
        $('personList').hidden = false; $('personInput').setAttribute('aria-expanded', 'true'); $('personInput').setAttribute('aria-activedescendant', 'opt-' + it.id);
        announce(p.displayName + ': ' + where + '. ' + SD.offerText());
    }
    function chooseCombo(i) {
        var it = comboItems[i]; if (!it || it.disabled) return;
        if (it.off) { offerCombo(it); return; }
        closeCombo();
        if (it.offer) SD.set(null);
        S.scope = 'self';
        if (FM.follow) { FM.follow.chosen(it.id); return; }
        openPerson(it.id);
    }
    var SCOPES = ['self', 'spouse', 'family', 'ancestors', 'descendants'].map(function (k) { return [k, I.t('map.scope.' + k)]; });
    FM.SCOPES = SCOPES;
    function renderPersonBox() {
        if (FM.follow) { FM.follow.render(); return; }
        var p = S.person && DATA.people[S.person];
        $('personInput').value = p ? p.displayName : '';
        $('personClear').hidden = !p && !Object.keys(S.hidden).length && S.from == null && S.to == null;
        var sc = $('scopes');
        sc.hidden = !p;
        sc.innerHTML = p ? SCOPES.map(function (s) { return '<button type="button" class="chip chip--scope" aria-pressed="' + (S.scope === s[0]) + '" data-scope="' + s[0] + '">' + esc(s[1]) + '</button>'; }).join('') : '';
    }
    function clearAll() {
        S.person = null; S.scope = 'self'; S.hidden = {}; S.from = null; S.to = null; S.fam = null; S.sib = false; S.gen = 3; renderFamily();
        clearPersonPath();
        initYears(); renderPersonBox(); renderKey(); refreshOverlays(); renderChips();
        if (!$('panel').hidden) closePanel({ silent: true });
        if (FM.onFiltersChanged) FM.onFiltersChanged();
        writeURL();
        announce(I.t('map.filtersCleared'));
    }
    // the key's filters only (the follow bar's "Clear filters"): whoever is followed stays followed
    FM.clearFilters = function () {
        S.hidden = {}; S.from = null; S.to = null; S.fam = null; S.sib = false; S.gen = 3;
        renderFamily(); initYears(); renderPersonBox(); renderKey(); refreshOverlays(); renderChips();
        if (FM.onFiltersChanged) FM.onFiltersChanged();
        writeURL();
        announce(I.t('map.filtersCleared'));
    };

    // ================================================================== Street View
    FM.sv = (function () {
        function viewOf(t) {
            var sv = t.streetView || {};
            var lat = sv.panoLat != null ? sv.panoLat : (sv.targetLat != null ? sv.targetLat : t.lat);
            var lng = sv.panoLng != null ? sv.panoLng : (sv.targetLng != null ? sv.targetLng : t.lng);
            return { lat: lat, lng: lng, heading: sv.heading != null ? sv.heading : null, pitch: sv.pitch != null ? sv.pitch : 5, fov: sv.fov != null ? sv.fov : 80 };
        }
        function f(n) { return (Math.round(n * 1e6) / 1e6).toFixed(6).replace(/0+$/, '').replace(/\.$/, ''); }
        function mapsUrl(t) {
            var v = viewOf(t);
            return 'https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=' + f(v.lat) + ',' + f(v.lng) +
                (v.heading != null ? '&heading=' + Math.round(v.heading) : '') + '&pitch=' + Math.round(v.pitch) + '&fov=' + Math.round(v.fov);
        }
        function embedUrl(t) {
            var v = viewOf(t);
            return 'https://www.google.com/maps/embed/v1/streetview?key=' + encodeURIComponent(CFG.GOOGLE_EMBED_KEY) + '&location=' + f(v.lat) + ',' + f(v.lng) +
                (v.heading != null ? '&heading=' + Math.round(v.heading) : '') + '&pitch=' + Math.round(v.pitch) + '&fov=' + Math.round(v.fov) + '&language=' + I.t('map.svLanguage');
        }
        var ICON = glyph('streetview', 'sv-gl');
        function button(pl, opts) {
            opts = opts || {};
            var cls = 'sv-btn' + (opts.small ? ' sv-btn--sm' : '');
            if (CFG.GOOGLE_EMBED_KEY) return '<button type="button" class="' + cls + '" data-sv="' + esc(pl.id) + '">' + ICON + '<span>' + esc(I.t('map.streetView')) + '</span></button>';
            return '<a class="' + cls + '" data-sv-link="' + esc(pl.id) + '" href="' + esc(mapsUrl(pl)) + '" target="_blank" rel="noopener" aria-label="' + esc(I.t('map.svLinkAria', { place: pl.name })) + '">' + ICON + '<span>' + esc(I.t('map.streetView')) + '</span></a>';
        }
        function caption(pl) {
            var sv = pl.streetView || {};
            if (sv.caption) return sv.caption;
            var ev = (DATA.placeEvents[pl.id] || [])[0];
            var why = pl.blurb || (ev ? ev.summary : '');
            var subj = sv.subject;
            var lead = subj === 'original building' ? I.t('map.sv.original', { name: pl.name }) :
                       subj === 'rebuilt on the site' ? I.t('map.sv.rebuilt', { name: pl.name }) :
                       subj === 'site only' ? I.t('map.sv.siteOnly') :
                       I.t('map.sv.street');
            return lead + (why ? ' ' + why : '') + (sv.checked ? '' : I.t('map.sv.unchecked'));
        }
        // the title on the Street View card: the place's own title if it has one, otherwise who and what
        function svTitleFor(pl, evs) {
            if (pl.title) return pl.title;
            var order = evs.slice().sort(function (a, b) { return TYPE_PRIORITY.indexOf(a.type) - TYPE_PRIORITY.indexOf(b.type); });
            var first = order[0] ? headline(order[0]) : pl.name;
            var second = order.filter(function (e) { return e.type !== (order[0] || {}).type; })[0];
            if (!second) return first;
            var noun = FM.data.nounOf(second, DATA.places[second.placeId]);
            return first + ' & ' + noun;
        }
        function thenOf(pl) {
            var im = (pl.images || [])[0];
            if (im) return { file: im.file, thumb: im.thumb || im.file, alt: im.caption, caption: im.caption };
            var evs = DATA.placeEvents[pl.id] || [];
            for (var i = 0; i < evs.length; i++) {
                var c = (evs[i].recordCrops || [])[0];
                if (c) return { file: 'images/records/' + c, thumb: 'images/records/' + c, alt: evs[i].summary, caption: I.t('map.theRecord', { text: evs[i].summary }) };
            }
            return null;
        }
        var opener = null, resumeAfter = false;
        function open(target, from) {
            var pl = typeof target === 'string' ? DATA.places[target] : target;
            if (!pl) return;
            opener = from || document.activeElement;
            resumeAfter = !!(FM.player && FM.player.playing);
            if (FM.player && FM.player.playing) FM.player.pause();
            var box = $('sv');
            $('svTitle').textContent = pl.name ? I.t('map.svTitleNamed', { name: pl.name }) : I.t('map.streetView');
            $('svTab').href = mapsUrl(pl); $('svTab').setAttribute('aria-label', I.t('map.svOpenGoogle'));
            $('svFrame').innerHTML = '<iframe title="' + esc(I.t('map.svTitleOf', { place: pl.name || I.t('map.thisSpot') })) + '" src="' + esc(embedUrl(pl)) + '" loading="lazy" allowfullscreen referrerpolicy="no-referrer-when-downgrade"></iframe>';
            $('svCap').textContent = pl.id ? caption(pl) : I.t('map.svDropped');
            var evs = pl.id ? (DATA.placeEvents[pl.id] || []) : [];
            $('svHead').textContent = pl.id ? svTitleFor(pl, evs) : I.t('map.streetView');
            $('svKicker').textContent = pl.id ? pl.name + (evs.length ? ' \u00b7 ' + spanOf(evs) : '') : I.t('map.svWherever');
            // then and now: the place's old photo or record sits over the corner of today's view
            var then = pl.id ? thenOf(pl) : null;
            $('svThen').innerHTML = then ? '<a class="record-link" href="' + esc(then.file) + '"><img src="' + esc(then.thumb) + '" alt="' + esc(then.alt) + '" loading="lazy"></a><figcaption><span class="then-k">' + esc(I.t('map.then')) + '</span>' + esc(then.caption) + '</figcaption>' : '';
            $('svThen').hidden = !then;
            box.hidden = false;
            document.body.classList.add('sv-open');
            if (pl.lat != null) map.easeTo({ center: [pl.lng, pl.lat], zoom: Math.max(map.getZoom(), 15), duration: reduced() ? 0 : 700, padding: { left: 0, right: Math.round(window.innerWidth * 0.62), top: 0, bottom: 0 } });
            $('svClose').focus();
        }
        function close() {
            var box = $('sv');
            if (box.hidden) return;
            box.hidden = true;
            $('svFrame').innerHTML = ''; $('svThen').innerHTML = ''; $('svThen').hidden = true;
            document.body.classList.remove('sv-open');
            if (opener && document.contains(opener)) opener.focus();
            if (resumeAfter && FM.player) FM.player.play();
            resumeAfter = false;
        }
        function linkClicked(pl) {
            // without a key the button is a link to Google Maps in a new tab: pause now, resume when the visitor comes back
            if (FM.player && FM.player.playing) {
                FM.player.pause();
                var back = function () { if (document.visibilityState === 'visible') { document.removeEventListener('visibilitychange', back); FM.player.play(); } };
                document.addEventListener('visibilitychange', back);
            }
        }
        return { button: button, mapsUrl: mapsUrl, embedUrl: embedUrl, open: open, close: close, caption: caption, linkClicked: linkClicked, isOpen: function () { return !$('sv').hidden; } };
    })();

    // ================================================================== then and now
    function compareState() {
        var pl = S.place && DATA && DATA.places[S.place];
        if (pl) return thenState(pl);
        var ed = sheetForContext();
        if (!ed) return 'no';
        if (ed.kind === 'nls' && !CFG.MAPTILER_KEY) return 'nokey';
        if (ed.needsCheck) return usCovered(usDone[usKey(ed.lat, ed.lng)]) ? 'yes' : 'no';
        return 'yes';
    }
    function setCompare(on) {
        if (on && !HISTORIC) on = false;
        if (on) {
            var st = compareState();
            if (st === 'nokey') { note(I.t('map.compareNeedsKey')); on = false; }
            else if (st !== 'yes') { note(I.t('map.oldMapsNone')); on = false; }
        }
        S.compare = on;
        $('compareBtn').setAttribute('aria-pressed', on ? 'true' : 'false');
        var wrap = $('compareWrap');
        wrap.hidden = !on;
        if (on) {
            if (S.style !== 'then') setStyle('then');
            if (!cmap) {
                cmap = new maplibregl.Map({ container: 'compareMap', style: 'https://tiles.openfreemap.org/styles/liberty', center: map.getCenter(), zoom: map.getZoom(), interactive: false, attributionControl: false });
                cmap.on('style.load', function () { hidePois(cmap); });
                map.on('move', function () { if (S.compare) cmap.jumpTo({ center: map.getCenter(), zoom: map.getZoom(), bearing: map.getBearing(), pitch: map.getPitch() }); });
            }
            cmap.resize(); cmap.jumpTo({ center: map.getCenter(), zoom: map.getZoom() });
            setDivider(50);
            $('cmpEdition').textContent = map.getStyle() && map.getStyle().metadata && map.getStyle().metadata.edition ? map.getStyle().metadata.edition.name : I.t('map.then');
        }
        writeURL();
    }
    function setDivider(pct) {
        pct = Math.max(0, Math.min(100, pct));
        $('compareMap').style.clipPath = 'inset(0 ' + (100 - pct) + '% 0 0)';
        $('divider').style.left = pct + '%';
        $('divider').setAttribute('aria-valuenow', Math.round(pct));
    }

    // ================================================================== list view and tray
    function openList() { buildList(); showSheet('listView', $('listOpen')); }
    function openListQuiet() { var b = $('listBody'), top = b.scrollTop; buildList(); b.scrollTop = top; }
    function buildList() {
        var placesSorted = Object.keys(DATA.places).map(function (pid) { return { pl: DATA.places[pid], evs: shownPlaceEvents(pid) }; })
            .filter(function (x) { return x.evs.length; })
            .sort(function (a, b) { return (a.evs[0].dateStart || '9') < (b.evs[0].dateStart || '9') ? -1 : 1; });
        $('listBody').innerHTML = '<ol class="lv">' + placesSorted.map(function (x) {
            return '<li class="lv-place"><h3><button type="button" class="lv-open" data-open-place="' + esc(x.pl.id) + '">' + esc(x.pl.name) + '</button></h3>' +
                '<p class="lv-meta">' + esc(kindLabel(x.pl)) + '. ' + esc(x.pl.drawAs === 'area' ? I.t('map.lv.area') : x.pl.drawAs === 'halo' ? I.t('map.lv.halo', { distance: metresText(x.pl.uncertaintyMetres) }) : I.t('map.lv.pin')) + (x.pl.noProvenLink ? esc(' ' + I.t('map.noProven') + '.') : '') + '</p>' +
                '<ol class="lv-events">' + x.evs.map(function (e) { return '<li><strong>' + esc(dateLabel(e)) + '</strong>, ' + esc(FM.data.TYPE_LABEL[e.type].toLowerCase()) + ': ' + esc(e.summary) + ' <span class="lv-people">(' + e.personIds.map(function (id) { return esc(personName(id)) + FM.rel.chip(id); }).join(', ') + ')</span></li>'; }).join('') + '</ol></li>';
        }).join('') + '</ol>';
    }
    function openTray() {
        var items = shownUnplaced().sort(FM.data.byDate);
        $('trayList').innerHTML = items.map(function (u) {
            var p = DATA.people[u.personIds[0]];
            return '<li><span class="ev-gl">' + glyph(u.type) + '</span><div><p class="ev-date">' + esc(dateLabel(u)) + '</p><p class="ev-text">' + esc(p.displayName) + ': ' + esc(u.summary) + '</p><p class="ev-note">' + esc(I.t('map.whatWouldPlace', { what: u.what })) + '</p></div></li>';
        }).join('');
        showSheet('tray', $('trayBtn'));
    }
    var sheetOpener = null;
    function showSheet(id, opener) { sheetOpener = opener; $(id).hidden = false; var x = $(id).querySelector('.fm-x'); if (x) x.focus(); }
    function hideSheet(id) { $(id).hidden = true; if (sheetOpener && document.contains(sheetOpener)) sheetOpener.focus(); }

    // ================================================================== URL state
    function readURL() {
        var q = new URLSearchParams(location.search);
        var st = {};
        st.mode = q.get('mode') || 'explore';
        st.place = q.get('place'); st.person = q.get('person'); st.scope = q.get('scope') || 'self';
        st.sat = q.get('sat') === '1';
        st.fam = FAMILIES[q.get('family')] ? q.get('family') : null; st.gen = q.get('gen') != null ? +q.get('gen') : 3; st.sib = q.get('siblings') === '1';
        st.from = q.get('from') ? +q.get('from') : null; st.to = q.get('to') ? +q.get('to') : null;
        st.style = q.get('style') || 'today';
        st.hidden = {}; (q.get('hide') || '').split(',').filter(Boolean).forEach(function (g) { st.hidden[g] = true; });
        st.compare = q.get('compare') === '1';
        st.event = q.get('event'); st.speed = q.get('speed'); st.camera = q.get('camera'); st.playing = q.get('playing') === '1';
        st.pace = q.get('pace');
        return st;
    }
    var urlTimer = null;
    function writeURL(push) {
        if (!ready) return;
        var q = new URLSearchParams();
        if (S.mode !== 'explore') q.set('mode', S.mode);
        if (S.place) q.set('place', S.place);
        if (S.sat) q.set('sat', '1');
        if (S.fam) { q.set('family', S.fam); if (S.gen !== 3) q.set('gen', String(S.gen)); if (S.sib) q.set('siblings', '1'); }
        if (SD && SD.active()) q.set(SD.param, SD.active());
        if (S.person) { q.set('person', S.person); if (S.scope !== 'self') q.set('scope', S.scope); }
        if (S.from != null) q.set('from', S.from);
        if (S.to != null) q.set('to', S.to);
        if (S.style !== 'today') q.set('style', S.style);
        var hid = Object.keys(S.hidden); if (hid.length) q.set('hide', hid.join(','));
        if (S.compare) q.set('compare', '1');
        if (modes[S.mode] && modes[S.mode].urlState) { var extra = modes[S.mode].urlState(); Object.keys(extra).forEach(function (k) { if (extra[k] != null && extra[k] !== '') q.set(k, extra[k]); }); }
        var url = location.pathname + (q.toString() ? '?' + q.toString() : '');
        if (url === location.pathname + location.search) return;
        if (push) history.pushState({ fm: 1 }, '', url); else history.replaceState({ fm: 1 }, '', url);
    }
    FM.writeURL = writeURL;
    function applyState(st, opts) {
        opts = opts || {};
        applying = true;
        try { applyStateNow(st, opts); } finally { applying = false; }
        revealForPerson(S.person);      // a link to someone the chosen side leaves out
    }
    function applyStateNow(st, opts) {
        S.hidden = st.hidden || {}; S.orkney = false;
        S.from = st.from; S.to = st.to; S.scope = st.scope || 'self';
        if (!!st.sat !== S.sat) setSat(!!st.sat, true);
        S.fam = st.fam || null; S.gen = st.gen != null && !isNaN(st.gen) ? st.gen : 3; S.sib = !!st.sib; renderFamily();
        // the person belongs to the page, so it is set before the mode starts (Timeline scopes its beats by it)
        var person = st.person && DATA.people[st.person] && DATA.visible(st.person) ? st.person : null;
        S.person = person;
        initYears(); renderKey(); renderChips(); renderPersonBox();
        if ((st.style || 'today') !== S.style) setStyle(st.style || 'today', { silent: true });
        var targetMode = modes[st.mode] ? st.mode : 'explore';
        if (targetMode !== S.mode) setMode(targetMode, { silent: true, state: st });
        else if (modes[S.mode] && modes[S.mode].applyState) modes[S.mode].applyState(st);
        if (S.mode === 'explore') {
            if (person) {
                if (st.place && DATA.places[st.place]) { drawPersonPath(person, (DATA.personEvents[person] || []).filter(function (e) { return e.placeId; })); openPlace(st.place, {}); }
                else openPerson(person, { push: false, scope: st.scope });
            } else if (st.place && DATA.places[st.place]) { clearPersonPath(); openPlace(st.place, {}); }
            else { if (!$('panel').hidden) closePanel({ silent: true }); clearPersonPath(); }
        } else if (FM.onFiltersChanged) FM.onFiltersChanged();
        if (st.compare && !S.compare) setCompare(true);
        refreshOverlays();
    }

    // ================================================================== modes
    function registerMode(id, def) {
        modes[id] = def; if (modeOrder.indexOf(id) < 0) modeOrder.push(id);
        renderModes();
    }
    FM.registerMode = registerMode;
    function renderModes() {
        var box = $('modeSwitch'); if (!box) return;
        box.innerHTML = modeOrder.filter(function (id) { return !modes[id].hidden; }).map(function (id) {
            return '<button type="button" role="tab" id="tab-' + id + '" aria-selected="' + (S.mode === id) + '" data-mode="' + id + '" tabindex="' + (S.mode === id ? 0 : -1) + '">' + esc(modes[id].label) + '</button>';
        }).join('');
    }
    function setMode(id, opts) {
        opts = opts || {};
        if (!modes[id] || (FM.empty && id !== 'explore')) id = 'explore';
        if (id === S.mode && !opts.force) return;
        var prev = S.mode;
        if (modes[prev] && modes[prev].leave) modes[prev].leave();
        S.mode = id;
        $('fm').dataset.mode = id;
        renderModes();
        if (modes[id].enter) modes[id].enter(opts.state || {});
        refreshOverlays();
        if (FM.follow) FM.follow.onMode();
        if (!opts.silent) writeURL(true);
        announce(I.t('map.modeAnnounce', { label: modes[id].label }));
    }
    FM.setMode = setMode;
    FM.state = S;

    registerMode('explore', {
        label: I.t('map.modeExplore'),
        enter: function () { hidePeek(); },
        leave: function () { hidePeek(); }
    });

    // ================================================================== events
    function bindUI() {
        $('modeSwitch').addEventListener('click', function (e) { var b = e.target.closest('[data-mode]'); if (b) setMode(b.dataset.mode); });
        $('modeSwitch').addEventListener('keydown', function (e) {
            if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
            var tabs = Array.prototype.slice.call(this.querySelectorAll('[role=tab]'));
            var i = tabs.indexOf(document.activeElement); if (i < 0) return;
            var n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
            n.focus(); setMode(n.dataset.mode);
        });
        $('styleSwitch').addEventListener('click', function (e) { var b = e.target.closest('[data-style]'); if (b) setStyle(b.dataset.style); });
        if (!HISTORIC) $('compareBtn').hidden = true;
        if (!Object.keys(FAMILIES).length && $('familyBox')) $('familyBox').hidden = true;
        $('compareBtn').addEventListener('click', function () { setCompare(!S.compare); });
        $('cmpDone').addEventListener('click', function () { setCompare(false); $('compareBtn').focus(); });
        $('satBtn').addEventListener('click', function () { setSat(!S.sat); });
        $('famSel').addEventListener('change', function () { setFamily(this.value || null, S.gen, S.sib); });
        $('genSel').addEventListener('change', function () { setFamily(S.fam, +this.value, S.sib); });
        $('sibChk').addEventListener('change', function () { setFamily(S.fam, S.gen, this.checked); });
        $('famChip').addEventListener('click', function () { setFamily(null, S.gen, S.sib); $('famSel').focus(); });
        $('listOpen').addEventListener('click', openList);
        $('listClose').addEventListener('click', function () { hideSheet('listView'); });
        $('trayBtn').addEventListener('click', openTray);
        $('trayClose').addEventListener('click', function () { hideSheet('tray'); });
        $('beyondBtn').addEventListener('click', function () {
            var ps = $('beyondBtn')._places || []; if (!ps.length) return;
            var b = new maplibregl.LngLatBounds(placeLL(DATA.places[ps[0]]), placeLL(DATA.places[ps[0]]));
            ps.forEach(function (pid) { b.extend(placeLL(DATA.places[pid])); });
            b.extend([-0.1, 51.5]);
            S.beyond = true; renderChips();
            fitTo(b, cameraPadding(50), { duration: reduced() ? 0 : 1600 });
            $('backEngland').focus();
        });
        $('backEngland').addEventListener('click', function () { S.beyond = false; renderChips(); frameEngland(); $('beyondBtn').focus(); });
        $('panelClose').addEventListener('click', function () { closePanel(); });
        $('svClose').addEventListener('click', function () { FM.sv.close(); });
        $('keyPill').addEventListener('click', function () {
            var k = $('key');
            if (window.matchMedia('(min-width: 821px)').matches) { setKeyCollapsed(false); $('famSel').focus(); return; }
            var open = !k.classList.contains('is-open');
            k.classList.toggle('is-open', open); this.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
        $('keyHide').addEventListener('click', function () { setKeyCollapsed(true); $('keyPill').focus(); });
        try { if (localStorage.getItem('fm-key-collapsed') === '1') setKeyCollapsed(true, true); } catch (e) {}
        $('types').addEventListener('click', function (e) {
            var b = e.target.closest('[data-group]'); if (!b) return;
            var g = b.dataset.group;
            if (S.hidden[g]) delete S.hidden[g]; else S.hidden[g] = true;
            renderKey(); refreshOverlays(); renderChips(); renderPersonBox();
            if (FM.onFiltersChanged) FM.onFiltersChanged();
            writeURL();
            var nb = $('types').querySelector('[data-group="' + g + '"]'); if (nb) nb.focus();
        });
        $('yearFrom').addEventListener('input', onYears); $('yearTo').addEventListener('input', onYears);
        // combobox
        var inp = $('personInput');
        inp.addEventListener('focus', openCombo);
        inp.addEventListener('input', function () { openCombo(); });
        inp.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown') { e.preventDefault(); if ($('personList').hidden) openCombo(); moveCombo(1); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); moveCombo(-1); }
            else if (e.key === 'Enter') { e.preventDefault(); if (comboActive >= 0) chooseCombo(comboActive); else { var f = comboItems.filter(function (x) { return !x.disabled; })[0]; if (f) chooseCombo(comboItems.indexOf(f)); } }
            else if (e.key === 'Escape') { closeCombo(); }
        });
        inp.addEventListener('blur', function () { setTimeout(function () { if (!$('personBox').contains(document.activeElement)) closeCombo(); }, 150); });
        $('personList').addEventListener('mousedown', function (e) { e.preventDefault(); });
        $('personList').addEventListener('click', function (e) { var li = e.target.closest('.lb-opt'); if (li && li.getAttribute('aria-disabled') !== 'true') chooseCombo(+li.dataset.idx); });
        $('personClear').addEventListener('click', clearAll);
        $('scopes').addEventListener('click', function (e) {
            var b = e.target.closest('[data-scope]'); if (!b) return;
            S.scope = b.dataset.scope; renderPersonBox(); refreshOverlays(); renderChips();
            if (S.mode === 'explore') frameShown();
            if (FM.onFiltersChanged) FM.onFiltersChanged();
            writeURL();
            var ids = scopeIds(); announce(I.t('map.showingPeople', { people: I.n('map.nPeople', Object.keys(ids || {}).length) }));
        });
        // delegated actions anywhere on the page
        document.addEventListener('click', function (e) {
            var t;
            if ((t = e.target.closest('[data-open-place]'))) { e.preventDefault(); if (!$('listView').hidden) hideSheet('listView'); if (S.mode === 'timeline' && FM.timelineOpenPlace) { FM.timelineOpenPlace(t.dataset.openPlace); return; } openPlace(t.dataset.openPlace, { opener: t, push: true }); return; }
            if ((t = e.target.closest('[data-person]')) && !e.target.closest('a')) { e.preventDefault(); if (S.mode !== 'explore') setMode('explore'); openPerson(t.dataset.person); return; }
            if ((t = e.target.closest('[data-sv]'))) { e.preventDefault(); FM.sv.open(t.dataset.sv, t); return; }
            if ((t = e.target.closest('[data-sv-link]'))) { FM.sv.linkClicked(t.dataset.svLink); return; }
            if ((t = e.target.closest('[data-style-set]'))) { setStyle(t.dataset.styleSet); return; }
            if ((t = e.target.closest('[data-compare]'))) { setCompare(true); return; }
            if ((t = e.target.closest('[data-play-person]'))) { var pid = t.dataset.playPerson; S.person = pid; S.scope = 'self'; renderPersonBox(); setMode('timeline', { state: { fromPerson: true } }); return; }
            if ((t = e.target.closest('[data-crumb]'))) {
                var parts = $('crumbs')._parts, part = parts[+t.dataset.crumb];
                if (part.act === 'map') closePanel();
                else if (part.act === 'person') openPerson(part.id);
                return;
            }
            if ((t = e.target.closest('.fn[data-fn]'))) { e.preventDefault(); var li = document.getElementById('fm-src-' + t.dataset.fn); if (li) { li.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'center' }); li.setAttribute('tabindex', '-1'); li.focus({ preventScroll: true }); li.classList.add('is-flash'); setTimeout(function () { li.classList.remove('is-flash'); }, 1600); } return; }
        });
        $('peek').addEventListener('pointerleave', schedulePeekHide);
        $('peek').addEventListener('pointerenter', function () { clearTimeout(peekHideTimer); });
        $('peek').addEventListener('click', function (e) {
            var t = e.target.closest('[data-open-place]');
            if (t) return; // handled above
            if (e.target.closest('a,button')) return;
            // tapping the card opens level 2
            var mk = peekFor && markers[peekFor];
            if (mk && mk.members.length === 1) openPlace(mk.members[0].place.id, { opener: mk.el, push: true });
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                var lb = document.querySelector('.record-lightbox'); // the site's record lightbox closes first
                if (lb) { lb.remove(); e.preventDefault(); return; }
                if (FM.sv.isOpen()) { FM.sv.close(); e.preventDefault(); return; }
                if (!$('listView').hidden) { hideSheet('listView'); return; }
                if (!$('tray').hidden) { hideSheet('tray'); return; }
                if (!$('peek').hidden) { hidePeek(); return; }
                if (FM.stepStage && FM.stepStage.active()) { FM.stepStage.stop(); return; }
                if (!$('panel').hidden && !e.target.closest('input,select,textarea')) { closePanel(); return; }
            }
            if (FM.sv.isOpen() && e.key === 'Tab') {
                var f = $('sv').querySelectorAll('button, iframe, a');
                if (f.length) { var first = f[0], last = f[f.length - 1]; if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); } else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); } }
            }
        });
        window.addEventListener('popstate', function () {
            if (FM.follow && FM.follow.onPop()) return;      // Back closed the follow sheet; the address did not change
            applyState(readURL());
        });
        // compare divider
        var div = $('divider'), dragging = false;
        div.addEventListener('pointerdown', function (e) { dragging = true; div.setPointerCapture(e.pointerId); });
        div.addEventListener('pointermove', function (e) { if (!dragging) return; var r = $('stage').getBoundingClientRect(); setDivider((e.clientX - r.left) / r.width * 100); });
        div.addEventListener('pointerup', function () { dragging = false; });
        div.addEventListener('keydown', function (e) {
            var v = +div.getAttribute('aria-valuenow');
            if (e.key === 'ArrowLeft') { setDivider(v - 5); e.preventDefault(); }
            if (e.key === 'ArrowRight') { setDivider(v + 5); e.preventDefault(); }
            if (e.key === 'Home') { setDivider(0); e.preventDefault(); }
            if (e.key === 'End') { setDivider(100); e.preventDefault(); }
        });
        $('thenOpacity').addEventListener('input', function () {
            var v = +this.value / 100;
            (map.getStyle().layers || []).forEach(function (l) { if (/^nls/.test(l.id)) map.setPaintProperty(l.id, 'raster-opacity', v); });
        });
        window.addEventListener('resize', function () { if (!$('peek').hidden && peekFor && markers[peekFor]) positionPeek(markers[peekFor]); });
    }

    // ================================================================== map
    function hasWebGL() {
        try { var c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch (e) { return false; }
    }
    function initMap(st) {
        var opened = st.place && DATA && DATA.places[st.place];
        var hc = homeCenter();
        var ctx0 = opened
            ? { year: 1900, lngLat: placeLL(opened), place: opened }
            : { year: 1900, lngLat: hc, place: hc ? { lat: hc[1], lng: hc[0] } : null };
        var first = st.style === 'then' && HISTORIC && CFG.MAPTILER_KEY ? 'then' : (st.style === 'atlas' ? 'atlas' : 'today');
        // a link that asks for Then where no sheet covers the opening view stays on Today
        if (first === 'then' && !sheetFor(ctx0.year, ctx0.lngLat, ctx0.place)) first = 'today';
        return styleFor(first, ctx0).then(function (style) {
            S.style = first;
            renderStyleSwitch();
            map = new maplibregl.Map({
                container: 'map', style: style, bounds: ENGLAND, fitBoundsOptions: { padding: 30 },
                attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false,
                maxPitch: 0, minZoom: 1.5, maxZoom: 18, cooperativeGestures: false, fadeDuration: 150
            });
            map.touchZoomRotate.disableRotation();
            map.keyboard.disableRotation && map.keyboard.disableRotation();
            map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: I.t('map.attribution') }), 'bottom-right');
            FM.map = map;
            // fall back to the shipped style if the free tile service does not answer
            var gotTiles = false;
            map.on('data', function (e) { if (e.sourceId === 'openmaptiles' && e.isSourceLoaded) gotTiles = true; });
            map.on('error', function (e) {
                var src = e && e.sourceId;
                var msg = String((e && e.error && e.error.message) || '');
                if (!styleState.failed && (src === 'openmaptiles' || /openfreemap|Failed to fetch|NetworkError|AJAXError/i.test(msg)) && (S.style === 'atlas' || S.style === 'today' || S.style === 'then') && !gotTiles) {
                    styleState.failed = true;
                    // an empty map already says there are no places; this line would claim they are all here
                    if (!FM.empty) note(I.t('map.modernMapDown'), 7000);
                    loadStyleJson('fallback').then(function (fb) {
                        if (S.style === 'then' && CFG.MAPTILER_KEY) styleFor('then', thenContext()).then(function (s2) { map.setStyle(s2); });
                        else map.setStyle(fb);
                    });
                }
            });
            setTimeout(function () {
                if (!gotTiles && !styleState.failed && (S.style === 'atlas' || S.style === 'today')) {
                    styleState.failed = true;
                    loadStyleJson('fallback').then(function (fb) { map.setStyle(fb); if (!FM.empty) note(I.t('map.modernMapSlow'), 6000); });
                }
            }, 8000);
            map.on('style.load', addOverlays);
            // a heritage style tried or applied on this page: the lines, rings and the Atlas colours are drawn by script, so draw them again
            document.addEventListener('heritage:change', function () {
                if (!map || !map.getStyle()) return;
                if (S.style === 'atlas' || styleState.failed) { setStyle(S.style, { silent: true }); return; }
                ['fm-area-fill', 'fm-area-line', 'fm-halo', 'fm-trails', 'fm-path-casing', 'fm-path', 'fm-arcs'].forEach(function (id) { if (map.getLayer(id)) map.removeLayer(id); });
                addOverlays();
            });
            map.on('styledata', function () { if (map.isStyleLoaded() && !map.getSource('fm-areas')) addOverlays(); });
            var raf = null;
            map.on('move', function () { if (raf) return; raf = requestAnimationFrame(function () { raf = null; updateMarkers(); if (!$('peek').hidden && peekFor && markers[peekFor]) positionPeek(markers[peekFor]); }); });
            map.on('moveend', function () { updateMarkers(); });
            // names under the pins once the map is close enough to read them
            var labelsAt = function () { map.getContainer().classList.toggle('fm-labels', map.getZoom() >= 13); };
            map.on('zoom', labelsAt); labelsAt();
            map.on('click', function (e) {
                var t = e.originalEvent && e.originalEvent.target;
                if (t && t.closest && t.closest('.mk-wrap')) return; // a marker handles its own click (a first tap shows its peek)
                hidePeek();
            });
            // zoom controls in the site's style
            var zc = document.createElement('div');
            zc.className = 'fm-zoom';
            zc.innerHTML = '<button type="button" aria-label="' + esc(I.t('map.zoomIn')) + '">+</button><button type="button" aria-label="' + esc(I.t('map.zoomOut')) + '">&minus;</button><button type="button" aria-label="' + esc(I.t('map.showAllOf', { home: HOME.name })) + '" class="fm-zoom-home"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11.5 12 4.5l8 7M6 10v9.5h12V10"/></svg></button>';
            $('stage').appendChild(zc);
            zc.children[0].addEventListener('click', function () { map.zoomIn({ duration: reduced() ? 0 : 300 }); });
            zc.children[1].addEventListener('click', function () { map.zoomOut({ duration: reduced() ? 0 : 300 }); });
            zc.children[2].addEventListener('click', function () { S.beyond = false; renderChips(); frameEngland(); });
            // the little figure: drag it onto any street to see Street View there (Enter drops it in the middle of the map)
            var peg = document.createElement('button');
            peg.type = 'button'; peg.className = 'fm-peg'; peg.id = 'pegman';
            peg.setAttribute('aria-label', I.t('map.pegAria'));
            peg.title = I.t('map.pegTitle');
            peg.innerHTML = PEG_SVG;
            $('stage').appendChild(peg);
            bindPegman(peg);
            map.getCanvasContainer().addEventListener('touchstart', function (e) {
                if (tapZoomParked && !(e.target.closest && e.target.closest('.mk-wrap'))) { map.doubleClickZoom.enable(); tapZoomParked = false; }
            }, { passive: true, capture: true });
            camera = new FM.Camera(map, { reducedMotion: reduced, padding: function () { return cameraPadding(50); }, onUnfollow: function () { if (FM.onUnfollow) FM.onUnfollow(); } });
            FM.camera = camera;
            return new Promise(function (res) {
                map.once('load', function () {
                    var meta = map.getStyle() && map.getStyle().metadata;
                    if (S.style === 'then' && meta && meta.edition) map._fmEdition = meta.edition.id;
                    else if (S.style === 'then') FM.setThenEdition(ctx0.year, ctx0.lngLat, ctx0.place);
                    res();
                });
            });
        });
    }

    // ================================================================== a map with no places yet
    function emptyText() {
        var own = I.pick(MAPC, 'emptyNote');
        return (typeof own === 'string' && own.trim()) ? own : I.t('map.emptyNote');
    }
    function showEmpty(st) {
        $('fm').classList.add('is-empty');
        ['personBox', 'listOpen', 'modeSwitch', 'yearsBox'].forEach(function (id) { if ($(id)) $(id).hidden = true; });
        var note = $('emptyNote');
        if (!note) {
            note = document.createElement('div');
            note.className = 'fm-empty';
            note.id = 'emptyNote';
            note.setAttribute('role', 'status');
            var p = document.createElement('p');
            p.id = 'emptyText';
            note.appendChild(p);
            $('stage').appendChild(note);
        }
        $('emptyText').textContent = emptyText();
        note.hidden = false;
        // nothing to open or follow: the map opens on the home region in Explore
        st.place = null; st.person = null; st.mode = 'explore';
    }

    function start() {
        var st = readURL();
        FM.data.load().then(function (d) {
            DATA = d; FM.DATA = d;
            // no places at all yet: say so, and leave out what has nothing to work on.
            // a site that has places never takes this path, so its map is unchanged.
            FM.empty = !Object.keys(d.places || {}).length;
            if (FM.empty) showEmpty(st);
            FM.rel.setup(d);
            FM.sp.resolver(function (id) { return DATA && DATA.sources[id] || null; });
            if (window.FamilyOccupations) window.FamilyOccupations.configure({
                person: function (id) { return DATA && DATA.people[id] || null; }, source: function (id) { return DATA && DATA.sources[id] || null; },
                profileUrl: function (id) { return TREE_PAGE + '#/person/' + encodeURIComponent(id); }
            });
            S.style = st.style === 'atlas' || (st.style === 'then' && HISTORIC && CFG.MAPTILER_KEY) ? st.style : 'today';
            renderStyleSwitch();
            setupSides();
            renderFamily(); renderKey(); initYears(); renderPersonBox(); bindUI();
            if (!hasWebGL() || !window.maplibregl) {
                document.body.classList.add('no-webgl');
                $('listHint').textContent = FM.empty ? emptyText() : I.t('map.noWebgl');
                ready = true;
                if (SD) SD.ready();
                openList();
                FM.ready = true;
                document.dispatchEvent(new CustomEvent('fm:ready'));
                return;
            }
            return initMap(st).then(function () {
                ready = true;
                addOverlays();
                renderChips();
                if (!st.place && !st.person) frameEngland(0);
                if (FM.onReady) FM.onReady();
                applyState(st, { initial: true });
                document.body.classList.add('fm-ready');
                FM.ready = true;
                writeURL();
                if (SD) SD.ready();
                document.dispatchEvent(new CustomEvent('fm:ready'));
            });
        }).catch(function (err) {
            console.error(err);
            note(I.t('map.loadFail'), 20000);
        });
    }
    FM.start = start;
    FM.util = { yearOf: yearOf, avatar: avatar, dateLabel: dateLabel, confLabel: confLabel, confClass: confClass, placeLL: placeLL, announce: announce, note: note,
                reduced: reduced, spanOf: spanOf, metresText: metresText, kindLabel: kindLabel, refreshOverlays: function () { refreshOverlays(); }, hidePeek: hidePeek, peekPlace: peekPlace,
                oldMaps: function () { return !!(CFG.MAPTILER_KEY && HISTORIC); }, hasMapKey: function () { return !!CFG.MAPTILER_KEY; },
                closePanel: closePanel, openPanel: openPanel, clearPersonPath: clearPersonPath, renderPersonBox: renderPersonBox, setStyle: setStyle, lifeYears: lifeYears,
                sideSet: function () { return sideSet(); }, onSide: onSide, personPlaces: personPlaces, openCombo: openCombo, closeCombo: closeCombo, esc: esc };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { setTimeout(start, 0); });
    else setTimeout(start, 0);
})();
