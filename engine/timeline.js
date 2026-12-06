/* @i18n timeline */
/* The Discovery Timeline page in the browser. The page arrives complete (the build wrote every finding and every
 * day, with the findings from one source under one card: build/findings.py); this script adds what needs a visitor:
 *   - "7 new findings from 3 sources since your last visit on 12 Nov", with the new findings marked, and a button to the first;
 *   - filters for family line and type of finding, applied to each finding, with each day's summary rewritten to match;
 *   - "Show all N findings" on days with many cards;
 *   - on a site with sides.enabled, "Show side" (sides.js): only the findings about someone on the chosen side, or about no one.
 * A "finding" here is a .tl-finding inside a source's card, or a .tl-card that stands alone (one finding, or none
 * with a source). data-source names its source group, so findings and sources are counted apart.
 *
 * The visit date is kept in this browser only (localStorage). Nothing is sent anywhere. "New" means published
 * after the visit before this one, not found after it: a find dated last year but first published yesterday is new.
 */
(function () {
    'use strict';
    var I = window.FamilyI18n;
    I.apply();
    // a site with more than one language has the page in each, kept in a <template>: swap in the one the visitor chose
    if (I.lang !== I.default) {
        var alt = document.getElementById('tl-lang-' + I.lang), cur = document.querySelector('.tl-root');
        if (alt && cur) cur.parentNode.replaceChild(alt.content.cloneNode(true), cur);
    }
    var root = document.querySelector('.tl-root');
    if (!root) return;
    document.documentElement.classList.add('tl-js');

    // the date headers stick just under the navigation bar, whatever height the site's bar has
    function bar() { var n = document.querySelector('.main-nav'); if (n) root.style.setProperty('--tl-nav', n.getBoundingClientRect().height + 'px'); }
    bar(); window.addEventListener('resize', bar); window.addEventListener('load', bar);

    var LINES = {}; try { LINES = JSON.parse(root.getAttribute('data-lines') || '{}'); } catch (e) {}
    var LINE_IDS = Object.keys(LINES);
    var OVER = +root.getAttribute('data-collapse-over') || 6, SHOWN = +root.getAttribute('data-collapse-shown') || 5;
    var lang = document.documentElement.lang || undefined;
    var days = [].slice.call(root.querySelectorAll('.tl-day'));
    var cards = [].slice.call(root.querySelectorAll('.tl-card'));
    var units = [].slice.call(root.querySelectorAll('.tl-finding, .tl-card:not(.tl-group)'));
    function unitsOf(el) { return el.classList.contains('tl-group') ? [].slice.call(el.querySelectorAll('.tl-finding')) : [el]; }
    var filters = { line: '', type: '' };
    var expanded = {};

    function store(kind) { try { var s = window[kind]; var k = '__tl'; s.setItem(k, '1'); s.removeItem(k); return s; } catch (e) { return null; } }
    var local = store('localStorage'), session = store('sessionStorage');
    var path = location.pathname;
    var VISIT = 'fse-timeline-visit:' + path, PREV = 'fse-timeline-prev:' + path;

    // ---------------------------------------------------------------- the visit before this one
    // It is read once per browser session and remembered for the session, so a reload does not turn "7 new finds"
    // into none. A first visit has nothing to compare with and shows no banner.
    function previousVisit() {
        var prev = null;
        if (session) prev = session.getItem(PREV);
        if (prev === null) {
            prev = local ? local.getItem(VISIT) : null;
            if (session) session.setItem(PREV, prev || '');
        }
        if (local) local.setItem(VISIT, new Date().toISOString());
        var t = prev ? Date.parse(prev) : NaN;
        return isNaN(t) ? null : t;
    }
    var prevVisit = previousVisit();

    function shortDate(t) {
        var d = new Date(t), now = new Date();
        var o = { day: 'numeric', month: 'short' };
        if (d.getFullYear() !== now.getFullYear()) o.year = 'numeric';
        if (I.lang !== 'en') {         // the engine's own month names, so this reads like every other date on the site
            var mm = d.getMonth() + 1, dd = d.getDate();
            return d.getFullYear() !== now.getFullYear() ? I.dateParts(d.getFullYear(), mm, dd, { short: true }) : I.t('date.dm', { d: dd, month: I.month(mm, true) });
        }
        try { return d.toLocaleDateString(lang, o); } catch (e) { return d.toDateString(); }
    }
    function tag(el, text) {
        var t = document.createElement('span');
        t.className = 'tl-new-tag';
        t.textContent = text;
        var type = el.querySelector('.tl-type');
        if (type) type.appendChild(t);
        return t;
    }
    var fresh = [], groupTags = [];
    if (prevVisit !== null) {
        units.forEach(function (c) {
            var t = Date.parse(c.getAttribute('data-published') || '');
            if (!isNaN(t) && t > prevVisit) {
                c.classList.add('is-new');
                tag(c, I.t('timeline.new'));
                fresh.push(c);
            }
        });
        // a source's card says how many of its findings are new, and stands out like a new card
        cards.forEach(function (g) {
            if (!g.classList.contains('tl-group')) return;
            var n = g.querySelectorAll('.tl-finding.is-new').length;
            if (!n) return;
            g.classList.add('is-new');
            groupTags.push({ group: g, tag: tag(g.querySelector('.tl-group-head'), I.t('timeline.groupNew', { n: n })) });
        });
    }
    function sourcesOf(list) {
        var seen = {};
        list.forEach(function (u) { var s = u.getAttribute('data-source'); if (s) seen[s] = true; });
        return Object.keys(seen).length;
    }
    var banner = document.getElementById('tlBanner');
    function showBanner() {
        if (!banner || !fresh.length) return;
        var list = freshShown();        // with a side showing, the new findings of that side
        banner.hidden = !list.length;
        if (!list.length) return;
        var m = sourcesOf(list), what = I.n('timeline.newFindings', list.length);
        document.getElementById('tlBannerText').textContent = m ? I.t('timeline.bannerSources', { findings: what, sources: I.n('timeline.sources', m), date: shortDate(prevVisit) })
            : I.t('timeline.bannerPlain', { findings: what, date: shortDate(prevVisit) });
        banner.hidden = false;
    }

    // ---------------------------------------------------------------- filters and collapsed days
    // the same rule as day_summary in build/timeline_page.py: findings and sources counted apart
    function summary(visible) {
        var n = visible.length, m = sourcesOf(visible), base = I.n('timeline.newFindings', n);
        var k = visible.filter(function (u) { return u.getAttribute('data-source'); }).length;
        var what = !m ? base : k === n ? I.t('timeline.sumAcross', { count: base, sources: I.n('timeline.sources', m) })
            : I.t('timeline.sumPart', { count: base, k: k, sources: I.n('timeline.sources', m) });
        var used = LINE_IDS.filter(function (id) { return visible.some(function (c) { return (c.getAttribute('data-lines') || '').split(' ').indexOf(id) >= 0; }); });
        var many = LINE_IDS.length > 1 && document.querySelector('.tl-chips[data-filter="line"]');
        if (many && used.length) return I.t('timeline.sumLines', { what: what, lines: I.list(used.map(function (id) { return LINES[id]; })) });
        return I.t('timeline.sumPlain', { what: what });
    }
    // ---- "Show side" (sides.js; only a site with sides.enabled has it). A finding is shown when one of its people is on the
    //      chosen side, or when it is about no one. Who a finding is about is read from discoveries/history.json, the same
    //      public file the page was written from, so the page itself carries nothing new.
    var SD = null, peopleOf = {};
    var ASSOC = ((((window.FamilySite || {}).map || {}).associates || {}).people) || {};
    function onSide(c) {
        var set = SD && SD.ids();
        if (!set) return true;
        var ids = (c.id ? [c.id] : []).concat([].map.call(c.querySelectorAll('.tl-alias[id]'), function (a) { return a.id; }));
        var people = [];
        ids.forEach(function (id) { people = people.concat(peopleOf[id.replace(/^find-/, '')] || []); });
        return !people.length || people.some(function (id) { return set[id] || (ASSOC[id] && set[ASSOC[id]]); });
    }
    function freshShown() { return SD && SD.ids() ? fresh.filter(onSide) : fresh; }
    function matches(c) {
        if (!onSide(c)) return false;
        if (filters.type && c.getAttribute('data-type') !== filters.type) return false;
        if (filters.line && (c.getAttribute('data-lines') || '').split(' ').indexOf(filters.line) < 0) return false;
        return true;
    }
    function apply() {
        var any = false;
        days.forEach(function (day) {
            var dc = [].slice.call(day.querySelectorAll('.tl-card'));
            var date = day.getAttribute('data-date');
            var shownUnits = [];
            var vis = dc.filter(function (c) {
                var us = unitsOf(c), on = us.filter(matches);
                us.forEach(function (u) { if (u !== c) u.hidden = on.indexOf(u) < 0; });
                shownUnits = shownUnits.concat(on);
                return on.length > 0;
            });
            dc.forEach(function (c) { c.hidden = vis.indexOf(c) < 0; });
            day.hidden = !vis.length;
            if (vis.length) any = true;
            // the day's sentence counts what was found that day; a source's card can also hold its earlier findings, and when a
            // filter leaves only those, the sentence counts what is showing
            var today = shownUnits.filter(function (u) { return u.getAttribute('data-day') === date; });
            day.querySelector('.tl-summary').textContent = summary(today.length ? today : shownUnits);
            var more = day.querySelector('.tl-more');
            var fold = vis.length > OVER && !expanded[date];
            vis.forEach(function (c, i) { c.classList.toggle('tl-extra', vis.length > OVER && i >= SHOWN); c.classList.toggle('is-folded', fold && i >= SHOWN); });
            if (more) {
                more.hidden = vis.length <= OVER;
                more.textContent = expanded[date] ? I.t('timeline.showFewer') : I.n('timeline.showAll', shownUnits.length);
                more.setAttribute('aria-expanded', expanded[date] ? 'true' : 'false');
            }
        });
        document.getElementById('tlEmpty').hidden = any;
        var box = document.getElementById('tlFilters');
        if (box) { if (filters.line || filters.type || (SD && SD.active())) box.setAttribute('data-active', ''); else box.removeAttribute('data-active'); }
    }
    days.forEach(function (day) {
        var more = day.querySelector('.tl-more');
        if (more) more.addEventListener('click', function () {
            var date = day.getAttribute('data-date');
            expanded[date] = !expanded[date];
            apply();
            if (!expanded[date]) day.querySelector('.tl-day-head').scrollIntoView({ block: 'start' });
        });
    });
    var box = document.getElementById('tlFilters');
    if (box) {
        box.hidden = false;
        [].forEach.call(box.querySelectorAll('.tl-chips'), function (group) {
            group.addEventListener('click', function (ev) {
                var b = ev.target.closest('.tl-chip');
                if (!b) return;
                filters[group.getAttribute('data-filter')] = b.getAttribute('data-value');
                [].forEach.call(group.querySelectorAll('.tl-chip'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
                apply();
            });
        });
    }

    // ---------------------------------------------------------------- going to a finding, even one in a folded day or a folded source
    function reveal(card, flash) {
        if (card.classList.contains('tl-alias')) card = card.closest('.tl-finding') || card;      // a finding that repeats another is shown as that one
        var day = card.closest('.tl-day'), outer = card.closest('.tl-card') || card;
        if (card.hidden || outer.hidden) { filters.line = filters.type = ''; resetChips(); if (SD && SD.active()) SD.set(null); apply(); }
        if (outer.classList.contains('is-folded')) { expanded[day.getAttribute('data-date')] = true; apply(); }
        var more = card.closest('details.tl-findings-more');
        if (more) more.open = true;
        var reduce = (window.FamilyPrefs ? window.FamilyPrefs.reduceMotion() : !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches));
        card.setAttribute('tabindex', '-1');
        card.scrollIntoView({ block: 'start', behavior: reduce ? 'auto' : 'smooth' });
        card.focus({ preventScroll: true });
        if (flash) { card.classList.add('is-flash'); setTimeout(function () { card.classList.remove('is-flash'); }, 1800); }
    }
    function resetChips() {
        [].forEach.call(root.querySelectorAll('.tl-chips[data-filter]'), function (g) {
            [].forEach.call(g.querySelectorAll('.tl-chip'), function (x, i) { x.setAttribute('aria-pressed', i === 0 ? 'true' : 'false'); });
        });
    }
    var jump = document.getElementById('tlJump');
    if (jump) jump.addEventListener('click', function () {
        var first = freshShown()[0];
        if (first) reveal(first, true);
    });

    // the side's choice sits with the other filters; its chip stays in view under them while they are folded away
    function setupSides() {
        var FS = window.FamilySides, K = window.FamilyKinship, SITE = window.FamilySite || {};
        if (!FS || !K || !FS.enabled('timeline') || !(SITE.data && SITE.data.people)) return;
        var json = function (url) { return fetch(url).then(function (r) { return r.ok ? r.json() : null; }); };
        Promise.all([json(SITE.data.people), json('discoveries/history.json')]).then(function (got) {
            if (!got[0] || !got[1]) return;
            var meta = Object.assign({}, got[0].meta || {}, SITE.tree || {});
            (got[1].entries || []).forEach(function (e) { peopleOf[e.id] = e.personIds || []; });
            SD = FS.start({ page: 'timeline', people: K.pruneHidden(got[0].people || [], meta), meta: meta });
            if (!SD) return;
            var box = document.getElementById('tlFilters'), empty = document.getElementById('tlEmpty');
            if (!box) {     // a page with no line and no type to filter by has no filter bar yet
                box = document.createElement('details');
                box.className = 'tl-filters'; box.id = 'tlFilters';
                box.innerHTML = '<summary></summary>';
                box.firstChild.textContent = I.t('timeline.filter');
                empty.parentNode.insertBefore(box, empty);
            }
            var line = box.querySelector('.tl-chips[data-filter="line"]'), set = SD.chipControl({ box: 'tl-fset', list: 'tl-chips', chip: 'tl-chip' });
            if (line && line.closest('.tl-fset')) box.insertBefore(set, line.closest('.tl-fset').nextSibling); else box.insertBefore(set, box.querySelector('.tl-fset'));
            box.parentNode.insertBefore(SD.chip('tl-side-chip'), box.nextSibling);
            SD.onChange(function () { sideChanged(); });
            if (SD.active()) { sideChanged(); toHash(); }      // a link to a finding the side hides: everyone, so it can be read
        }).catch(function () { /* without the people the page stays as it is: every finding */ });
    }
    function sideChanged() {
        apply();
        groupTags.forEach(function (x) {
            var n = [].filter.call(x.group.querySelectorAll('.tl-finding.is-new'), onSide).length;
            x.tag.textContent = I.t('timeline.groupNew', { n: n });
            x.tag.hidden = !n;
        });
        showBanner();
    }

    function toHash() {
        if (!/^#(find|src)-/.test(location.hash)) return;
        var target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
        if (target) reveal(target, true);
    }
    window.addEventListener('hashchange', toHash);
    apply();
    showBanner();
    toHash();
    setupSides();
    window.__timeline = { fresh: fresh.length, prev: prevVisit };
})();
