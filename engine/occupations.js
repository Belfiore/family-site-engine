/* @i18n occ sp */
/* =====================================================================
   FAMILY SITE ENGINE: OCCUPATIONS
   ---------------------------------------------------------------------
   One component for "what did this person do for a living, and how do we
   know". The family tree, the family map and the full profile all draw
   occupations through it, from the same list: the `occupations` of a
   person in people.json. Nothing is stored anywhere else.

   An occupation says: title (plain words), recorded (what the record
   wrote), explanation (what an unfamiliar trade meant), years or date,
   place, employer, confidence, verification, uncertainty and evidence
   (the records behind it, each with its own transcription, picture and
   highlighted box). Only what is written there is shown. A record with
   no picture says so; a box is drawn only when the data gives one.

     FamilyOccupations.configure({ person(id), source(id), confWord(conf), showConfidence, profileUrl(id) })
     FamilyOccupations.items(person)                the person's occupations, earliest first, each with its state and evidence
     FamilyOccupations.fieldHTML(person, opts)      the compact "Occupation" field (tree header), or '' when there is nothing to show
     FamilyOccupations.sectionHTML(person, opts)    the longer account for the full profile, or ''
     FamilyOccupations.forPlace(person, ctx)        { shown, more } the occupations that belong with a place and period
     FamilyOccupations.mapHTML(person, ctx)         the map panel's lines for one person
     FamilyOccupations.open(personId, index, opener)  the evidence panel
     FamilyOccupations.close()

   The rules for state and order are the same as build/occupations.py
   (tests/test_occupations.py compares them). No dependencies.
   ===================================================================== */
(function () {
    'use strict';
    var I = window.FamilyI18n;
    var OC = window.FamilyOccupations = {};
    var cfg = { person: function () { return null; }, source: function () { return null; }, confWord: null, showConfidence: false, profileUrl: null };
    var YEAR = /(?:^|[^\d])(\d{4})(?![\d])/g;
    var IMG = /\.(jpe?g|png|gif|webp|avif|bmp)(?:[?#].*)?$/i;

    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
    function str(v) { return typeof v === 'string' ? v.trim() : v == null ? '' : String(v).trim(); }
    function reduced() { return (window.FamilyPrefs ? window.FamilyPrefs.reduceMotion() : !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)); }
    function years(v) {
        var out = [], m, s = String(v == null ? '' : v);
        YEAR.lastIndex = 0;
        while ((m = YEAR.exec(s))) out.push(parseInt(m[1], 10));
        return out;
    }
    function safeHref(u) {
        u = str(u);
        return /^https?:\/\//i.test(u) ? u : '';
    }

    OC.configure = function (c) { for (var k in c) cfg[k] = c[k]; };

    // ------------------------------------------------------------ the rules (as in build/occupations.py)
    function evidenceOf(o) {
        var out = [], seen = {};
        (o.evidence || []).forEach(function (e) {
            if (e && e.sourceId) { var c = {}; for (var k in e) c[k] = e[k]; c.stance = e.stance || 'supports'; c.implicit = false; out.push(c); seen[e.sourceId] = true; }
        });
        (o.sourceIds || []).forEach(function (id) {
            if (id && !seen[id]) { out.push({ sourceId: id, stance: 'supports', implicit: true }); seen[id] = true; }
        });
        return out;
    }
    function stateOf(o, ev) {
        ev = ev || evidenceOf(o);
        if (o.verification === 'disputed' || ev.some(function (e) { return e.stance === 'conflicts'; })) return 'conflicting';
        if (o.confidence === 'family tradition' || o.confidence === 'unverified' || !ev.some(function (e) { return e.stance === 'supports'; })) return 'uncertain';
        return 'documented';
    }
    function sortYear(o, ev) {
        var y = years(o.date).concat(years(o.years));
        if (y.length) return y[0];
        var ys = [];
        (ev || evidenceOf(o)).forEach(function (e) {
            var s = cfg.source(e.sourceId);
            var a = years(s && s.date).concat(years(e.date));
            if (a.length) ys.push(a[0]);
        });
        return ys.length ? Math.min.apply(null, ys) : null;
    }
    function span(o) {
        var a = years(o.date).concat(years(o.dateEnd), years(o.years));
        if (!a.length) return null;
        return [Math.min.apply(null, a), Math.max.apply(null, a)];
    }
    function build(person, o, index) {
        var ev = evidenceOf(o);
        var it = {
            index: index, raw: o, title: str(o.title), recorded: str(o.recorded), explanation: str(o.explanation), employer: str(o.employer),
            place: str(o.place), placeId: o.placeId || '', when: str(o.years) || str(o.date) + (o.date && o.dateEnd ? ' ' + I.t('occ.to') + ' ' + str(o.dateEnd) : ''),
            confidence: o.confidence || '', verification: o.verification || '', uncertainty: str(o.uncertainty),
            evidence: ev, state: stateOf(o, ev), year: sortYear(o, ev), span: span(o)
        };
        it.recordedDiffers = !!it.recorded && it.recorded.toLowerCase() !== it.title.toLowerCase();
        it.detail = !!(ev.length || it.explanation || it.uncertainty || it.recordedDiffers);
        return it;
    }
    OC.state = function (o) { return stateOf(o); };
    OC.items = function (person) {
        var list = [];
        (person.occupations || []).forEach(function (o, i) { if (o && typeof o === 'object' && str(o.title)) list.push(build(person, o, i)); });
        return list.map(function (it, n) { return [it.year == null ? 1e6 : it.year, n, it]; })
            .sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; })
            .map(function (t) { return t[2]; });
    };

    // ------------------------------------------------------------ small pieces of HTML
    function whenLine(it) {
        var w = it.when;
        if (!w) return '';
        return /^\d{4}$/.test(w) ? I.t('occ.recordedIn', { when: w }) : w;
    }
    function sourceCount(it) { return it.evidence.length; }
    function pill(it) {
        if (it.state === 'documented') return '';
        return '<span class="occ-state occ-state--' + it.state + '">' + esc(I.t('occ.state.' + it.state)) + '</span>';
    }
    function confPill(it) {
        if (!cfg.showConfidence || !it.confidence || it.confidence === 'confirmed' || !cfg.confWord) return '';
        return '<span class="occ-conf">' + esc(cfg.confWord(it.confidence)) + '</span>';
    }
    var ARROW = '<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false" class="occ-arrow"><path d="M6 14L14 6M7 6h7v7"/></svg>';
    function nameBtn(person, it) {
        if (!it.detail) return '<span class="occ-name">' + esc(it.title) + '</span>';
        return '<button type="button" class="occ-name occ-btn" data-occ="' + esc(person.id) + ':' + it.index + '" aria-haspopup="dialog">' + esc(it.title) + '</button>';
    }
    function srcBtn(person, it, text) {
        if (!sourceCount(it)) return '';
        var label = I.t('occ.evidenceForN', { title: it.title, sources: I.n('occ.sources', sourceCount(it)) });
        return '<button type="button" class="occ-src" data-occ="' + esc(person.id) + ':' + it.index + '" aria-haspopup="dialog" aria-label="' + esc(label) + '">' +
            '<span aria-hidden="true">' + esc(text || I.t('occ.viewSource')) + (sourceCount(it) > 1 && !text ? ' (' + sourceCount(it) + ')' : '') + '</span>' + ARROW + '</button>';
    }

    // the tree's header field: skipped when the one occupation is already in the subtitle and there is nothing more to say about it
    function inSubtitle(person, it) {
        var sub = str(person.disambiguator).toLowerCase(), t = it.title.toLowerCase();
        if (!sub || !t) return false;
        var esc2 = t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        return new RegExp('(^|[^a-z])' + esc2 + '([^a-z]|$)').test(sub);
    }
    // one compact line for the tree: every distinct title, each a link to the "Work and trade" section
    OC.titles = function (person) {
        var seen = {}, out = [];
        OC.items(person).forEach(function (it) {
            var k = it.title.toLowerCase().replace(/\s+/g, ' ').trim();
            if (seen[k]) { if (it.state === 'documented') seen[k].state = 'documented'; return; }
            seen[k] = { title: it.title.charAt(0).toUpperCase() + it.title.slice(1), state: it.state };
            out.push(seen[k]);
        });
        return out;
    };
    OC.lineHTML = function (person) {
        var ts = OC.titles(person);
        if (!ts.length) return '';
        return '<span class="occ-line">' + ts.map(function (t) {
            return '<button type="button" class="occ-link" data-occ-go="' + esc(person.id) + '" aria-label="' + esc(I.t('occ.goToWork', { title: t.title })) + '">' + esc(t.title) + '</button>' +
                (t.state === 'documented' ? '' : ' <span class="occ-state occ-state--' + t.state + '">' + esc(I.t('occ.state.' + t.state)) + '</span>');
        }).join('<span class="occ-sep">, </span>') + '</span>';
    };
    OC.lineLabel = function () { return I.n('occ.heading', 1); };
    OC.fieldHTML = function (person, opts) {
        opts = opts || {};
        var list = OC.items(person);
        if (!list.length) return '';
        if (list.length === 1 && !list[0].detail && !list[0].when && !list[0].place && inSubtitle(person, list[0])) return '';
        var lis = list.map(function (it) {
            var meta = [it.when, it.employer ? I.t('occ.employer', { employer: it.employer }) : ''].filter(Boolean).join(' · ');
            return '<li class="occ-item occ-item--' + it.state + '">' + nameBtn(person, it) +
                (meta ? ' <span class="occ-when">' + esc(meta) + '</span>' : '') + ' ' + pill(it) + confPill(it) + srcBtn(person, it) + '</li>';
        }).join('');
        return '<div class="occ-field"><span class="occ-label">' + esc(I.n('occ.heading', list.length)) + '</span><ul class="occ-list">' + lis + '</ul></div>';
    };

    // true when the longer account says something the compact field does not
    OC.hasMore = function (person) {
        return OC.items(person).some(function (it) { return !!(it.place || it.recordedDiffers || it.explanation || it.uncertainty || it.evidence.length); });
    };
    // the full profile's longer account
    OC.sectionHTML = function (person) {
        var list = OC.items(person);
        if (!list.length) return '';
        return '<ol class="occ-full">' + list.map(function (it) {
            var bits = [whenLine(it), it.place, it.employer ? I.t('occ.employer', { employer: it.employer }) : ''].filter(Boolean).join(' · ');
            return '<li class="occ-full-item occ-item--' + it.state + '"><p class="occ-full-t">' + nameBtn(person, it) + ' ' + pill(it) + confPill(it) + '</p>' +
                (bits ? '<p class="occ-full-m">' + esc(bits) + '</p>' : '') +
                (it.recordedDiffers ? '<p class="occ-full-m">' + esc(I.t('occ.recordedAs', { text: it.recorded })) + '</p>' : '') +
                (it.explanation ? '<p class="occ-full-x">' + esc(it.explanation) + '</p>' : '') +
                (it.uncertainty ? '<p class="occ-full-u">' + esc(it.uncertainty) + '</p>' : '') +
                (sourceCount(it) ? '<p class="occ-full-s">' + srcBtn(person, it) + '</p>' : '') + '</li>';
        }).join('') + '</ol>';
    };

    // ------------------------------------------------------------ the map: which occupation belongs with this place and time
    OC.forPlace = function (person, ctx) {
        ctx = ctx || {};
        var list = OC.items(person), lo = ctx.yearStart, hi = ctx.yearEnd == null ? ctx.yearStart : ctx.yearEnd;
        var scored = list.map(function (it, n) {
            var s = 0;
            if (ctx.placeId && it.placeId === ctx.placeId) s += 4;
            if (lo != null && it.span && it.span[0] <= hi && it.span[1] >= lo) s += 2;
            if (it.state === 'documented') s += 1;
            return { it: it, s: s, n: n };
        });
        var best = scored.reduce(function (m, x) { return Math.max(m, x.s - (x.it.state === 'documented' ? 1 : 0)); }, 0);
        var matched = best > 0;
        var chosen = matched ? scored.filter(function (x) { return x.s - (x.it.state === 'documented' ? 1 : 0) === best; }) : scored;
        chosen = chosen.slice(0, matched ? 2 : 1);
        return { shown: chosen.map(function (x) { return x.it; }), more: list.length - chosen.length, matched: matched };
    };
    OC.mapHTML = function (person, ctx) {
        ctx = ctx || {};
        var pick = OC.forPlace(person, ctx);
        if (!pick.shown.length) return '';
        var html = pick.shown.map(function (it) {
            var where = it.place || (ctx.placeName && it.placeId ? ctx.placeName(it.placeId) : '');
            var line = [whenLine(it), where].filter(Boolean).join(' · ');
            return '<div class="occ-map occ-item--' + it.state + '"><p class="occ-map-t"><span class="occ-label">' + esc(I.n('occ.heading', 1)) + '</span> ' + nameBtn(person, it) + ' ' + pill(it) + '</p>' +
                (line ? '<p class="occ-map-m">' + esc(line) + '</p>' : '') +
                (it.recordedDiffers ? '<p class="occ-map-m">' + esc(I.t('occ.recordedAs', { text: it.recorded })) + '</p>' : '') +
                srcBtn(person, it) + '</div>';
        }).join('');
        if (pick.more > 0) html += '<p class="occ-more">' + esc(I.n('occ.moreInProfile', pick.more)) + '</p>';
        return '<div class="occ-map-wrap">' + html + '</div>';
    };

    // ------------------------------------------------------------ the evidence panel
    var panel = null, scrim = null, current = null, opener = null, rafPlace = 0;
    function make() {
        if (panel) return;
        scrim = document.createElement('div'); scrim.className = 'occ-scrim'; scrim.hidden = true;
        panel = document.createElement('div');
        panel.className = 'occ-pop'; panel.hidden = true; panel.tabIndex = -1;
        panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'false'); panel.setAttribute('aria-labelledby', 'occ-pop-title');
        document.body.appendChild(scrim); document.body.appendChild(panel);
        scrim.addEventListener('click', function () { OC.close(); });
        panel.addEventListener('click', function (e) { if (e.target.closest && e.target.closest('.occ-pop-x')) OC.close(); });
        panel.addEventListener('load', schedulePlace, true);        // a picture that arrives late changes the height
    }
    function row(label, value) { return value ? '<div><dt>' + esc(label) + '</dt><dd>' + value + '</dd></div>' : ''; }
    function evidenceHTML(it, e, n) {
        var src = cfg.source(e.sourceId) || { id: e.sourceId, title: e.sourceId };
        var SP = window.FamilySourcePreview, d = SP && SP.describe ? SP.describe(src) : null;
        var plainHref = !d ? (function () { var u = safeHref(src.url); return u; })() : '';
        var when = str(e.date) || str(src.date);
        var imgFile = e.image && e.image.file ? e.image.file : (src.file && IMG.test(src.file) ? src.file : '');
        var hl = e.image && e.image.file && e.image.highlight;
        // the one rule for a region (FamilyHighlights, in media-viewer.js): a box that is unusable, or that covers the page, is not drawn
        var HL = window.FamilyHighlights;
        if (hl && !(HL && HL.enabled() && HL.drawable({ type: 'rect', x: hl.x, y: hl.y, w: hl.w, h: hl.h }))) hl = null;       // nor on a site that has switched highlights off
        var fig = '';
        if (imgFile) {
            fig = '<figure class="occ-fig"><div class="occ-imgwrap"><img src="' + esc(encodeURI(imgFile)) + '" alt="' + esc((e.image && e.image.alt) || I.t('occ.imageAlt', { title: src.title })) + '" loading="lazy">' +
                (hl ? '<span class="occ-hl" aria-hidden="true" style="left:' + (hl.x * 100) + '%;top:' + (hl.y * 100) + '%;width:' + (hl.w * 100) + '%;height:' + (hl.h * 100) + '%"></span>' : '') +
                '</div>' + (hl ? '<figcaption class="occ-hl-cap">' + esc(I.t('occ.highlighted')) + '</figcaption>' : '') + '</figure>';
        } else {
            fig = '<p class="occ-noimg">' + esc(I.t('occ.noImage')) + '</p>';
        }
        var links = '';
        if (d) links += '<a class="sp-link occ-open" href="' + esc(d.href) + '" target="_blank" rel="noopener" data-sp="' + esc(src.id) + '" aria-haspopup="dialog">' + esc(I.t('occ.openRecord')) + '</a>';
        else if (plainHref) links += '<a class="occ-open" href="' + esc(plainHref) + '" target="_blank" rel="noopener noreferrer">' + esc(I.t('occ.openRecord')) + ' ↗</a>';
        var entry = safeHref(e.url);
        if (entry) links += '<a class="occ-open" href="' + esc(entry) + '" target="_blank" rel="noopener noreferrer">' + esc(I.t('occ.openEntry')) + ' ↗</a>';
        var tag = e.stance === 'conflicts' ? '<span class="occ-state occ-state--conflicting">' + esc(I.t('occ.conflicts')) + '</span>' : '';
        var sub = [src.type, src.repository].filter(Boolean).join(' · ');
        return '<details class="occ-ev"' + (n === 0 || e.stance === 'conflicts' ? ' open' : '') + '><summary><span class="occ-ev-t">' + esc(src.title) + '</span>' + tag +
            (sub ? '<span class="occ-ev-s">' + esc(sub) + '</span>' : '') + '</summary><div class="occ-ev-b">' +
            '<dl class="occ-dl">' + row(I.t('occ.recordDate'), esc(when)) +
            row(I.t('occ.reference'), esc(str(e.reference))) + row(I.t('occ.recordedHere'), e.recordedAs ? '<q>' + esc(str(e.recordedAs)) + '</q>' : '') + '</dl>' +
            (str(e.transcription) ? '<div class="occ-tr"><p class="occ-tr-h">' + esc(I.t('occ.transcription')) + '</p><blockquote>' + esc(str(e.transcription)) + '</blockquote></div>' : '') +
            (str(e.note) ? '<p class="occ-ev-n">' + esc(str(e.note)) + '</p>' : '') + fig + (links ? '<p class="occ-links">' + links + '</p>' : '') + '</div></details>';
    }
    function panelHTML(person, it) {
        var whereWhen = [whenLine(it), it.place, it.employer ? I.t('occ.employer', { employer: it.employer }) : ''].filter(Boolean).join(' · ');
        var head = '<header class="occ-pop-h"><div><p class="occ-pop-k">' + esc(I.t('occ.kicker')) + ' · ' + esc(person.displayName) + '</p>' +
            '<h2 class="occ-pop-t" id="occ-pop-title" tabindex="-1">' + esc(it.title) + '</h2>' +
            (it.recordedDiffers ? '<p class="occ-pop-r">' + esc(I.t('occ.recordedAs', { text: it.recorded })) + '</p>' : '') +
            (whereWhen ? '<p class="occ-pop-m">' + esc(whereWhen) + '</p>' : '') + '</div>' +
            '<button type="button" class="occ-pop-x" aria-label="' + esc(I.t('occ.close')) + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></header>';
        var state = '<p class="occ-pop-st">' + '<span class="occ-state occ-state--' + it.state + '">' + esc(I.t('occ.state.' + it.state)) + '</span>' + confPill(it) + '</p>';
        var meant = it.explanation ? '<section class="occ-pop-s"><h3>' + esc(I.t('occ.meant')) + '</h3><p>' + esc(it.explanation) + '</p></section>' : '';
        var unc = it.uncertainty ? '<section class="occ-pop-s occ-pop-u"><h3>' + esc(I.t(it.state === 'conflicting' ? 'occ.whyConflict' : 'occ.whyUncertain')) + '</h3><p>' + esc(it.uncertainty) + '</p></section>' : '';
        var ev = it.evidence.length ? '<section class="occ-pop-s"><h3>' + esc(I.n('occ.evidence', it.evidence.length)) + '</h3>' + it.evidence.map(function (e, n) { return evidenceHTML(it, e, n); }).join('') + '</section>'
            : '<p class="occ-noimg">' + esc(I.t('occ.noRecord')) + '</p>';
        var prof = cfg.profileUrl && cfg.profileUrl(person.id) ? '<p class="occ-pop-f"><a href="' + esc(cfg.profileUrl(person.id)) + '">' + esc(I.t('occ.fullProfile')) + '</a></p>' : '';
        return head + '<div class="occ-pop-b">' + state + meant + unc + ev + prof + '</div>';
    }
    function place() {
        if (!panel || panel.hidden) return;
        if (window.innerWidth <= 700) { panel.style.left = panel.style.top = panel.style.maxHeight = ''; panel.classList.add('is-sheet'); return; }
        panel.classList.remove('is-sheet');
        var vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
        var w = Math.min(440, vw - 16);
        panel.style.width = w + 'px';
        var r = opener && document.contains(opener) ? opener.getBoundingClientRect() : { left: vw / 2 - w / 2, right: vw / 2 + w / 2, top: vh / 3, bottom: vh / 3 };
        var below = vh - r.bottom - 16, above = r.top - 16, want = Math.min(panel.scrollHeight + 2, vh - 24);
        var left = Math.max(8, Math.min(vw - w - 8, r.left));
        var top;
        if (below >= want) { top = r.bottom + 8; panel.style.maxHeight = (vh - top - 12) + 'px'; }
        else if (above >= want) { top = r.top - want - 8; panel.style.maxHeight = want + 'px'; }
        else { top = Math.max(12, vh - 12 - want); panel.style.maxHeight = (vh - top - 12) + 'px'; }     // neither side has room: slide up over the button
        panel.style.left = left + 'px'; panel.style.top = top + 'px';
    }
    function schedulePlace() { cancelAnimationFrame(rafPlace); rafPlace = requestAnimationFrame(place); }
    OC.open = function (personId, index, from) {
        var person = cfg.person(personId);
        if (!person) return;
        var it = OC.items(person).filter(function (x) { return x.index === index; })[0];
        if (!it) return;
        make();
        if (panel.hidden) opener = from || document.activeElement; else if (from) opener = from;
        current = { person: personId, index: index };
        panel.innerHTML = panelHTML(person, it);
        panel.setAttribute('aria-label', I.t('occ.dialog', { title: it.title, name: person.displayName }));
        panel.removeAttribute('aria-labelledby');
        panel.setAttribute('aria-labelledby', 'occ-pop-title');
        panel.hidden = false; scrim.hidden = false;
        panel.classList.remove('is-in'); scrim.classList.remove('is-in');
        place();
        void panel.offsetWidth;
        panel.classList.add('is-in'); scrim.classList.add('is-in');
        panel.scrollTop = 0;
        var h = panel.querySelector('#occ-pop-title'); if (h) h.focus({ preventScroll: true });
    };
    OC.close = function () {
        if (!panel || panel.hidden) return;
        var from = opener; opener = null; current = null;
        panel.classList.remove('is-in'); scrim.classList.remove('is-in');
        var done = function () { if (!panel.classList.contains('is-in')) { panel.hidden = true; scrim.hidden = true; panel.innerHTML = ''; } };
        if (reduced()) done(); else setTimeout(done, 160);
        if (from && document.contains(from) && from.focus) from.focus({ preventScroll: true });
    };
    OC.isOpen = function () { return !!panel && !panel.hidden && panel.classList.contains('is-in'); };
    OC.current = function () { return current; };

    // ------------------------------------------------------------ listening, once, for every button there is or will be
    function spOpen() { var SP = window.FamilySourcePreview; return !!(SP && SP.isOpen && SP.isOpen()); }
    document.addEventListener('click', function (e) {
        var b = e.target && e.target.closest ? e.target.closest('[data-occ]') : null;
        if (!b || e.defaultPrevented) return;
        var k = b.getAttribute('data-occ'), cut = k.lastIndexOf(':');
        if (cut < 0) return;
        e.preventDefault();
        if (OC.isOpen() && current && current.person === k.slice(0, cut) && current.index === parseInt(k.slice(cut + 1), 10) && opener === b) { OC.close(); return; }
        OC.open(k.slice(0, cut), parseInt(k.slice(cut + 1), 10), b);
    });
    document.addEventListener('pointerdown', function (e) {
        if (!OC.isOpen()) return;
        var t = e.target;
        if (!t || !t.closest) return;
        if (t.closest('.occ-pop, [data-occ], .sp-drawer, .sp-card, .sp-scrim')) return;
        OC.close();
    });
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape' || !OC.isOpen() || spOpen()) return;
        e.preventDefault(); e.stopPropagation();
        OC.close();
    }, true);
    document.addEventListener('focusin', function (e) {
        if (!OC.isOpen() || spOpen()) return;
        var t = e.target;
        if (t && t.closest && !t.closest('.occ-pop, [data-occ], .sp-drawer, .sp-card')) OC.close();
    });
    window.addEventListener('resize', schedulePlace);
    window.addEventListener('scroll', schedulePlace, true);
})();
