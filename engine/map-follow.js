/* Family map: the follow bar (map.followBar in the site's settings; sent only to a site that turns it on).
 *
 * Following someone through their life is the front door of the map:
 *   - wide screens: a bar floating at the bottom of the map. Search the family, or "Find in family tree" for a simple
 *     tree to pan, zoom and pick from. Once someone is followed the bar shows them, the scopes, Play their life and an x.
 *   - phones: one pill at the bottom. It opens a sheet with the search, the people followed lately, where to start,
 *     and a family walk (parents, partner, children, one tap at a time) instead of the tree.
 *   - Timeline: the bar becomes a chip in the timeline's dock, so there is only ever one bar at the bottom.
 *
 * The search itself, the scopes and who is followed stay in map-ui.js (FM.state, FM.followPerson, FM.stopFollowing):
 * this file moves the page's own #personBox, #scopes and #personClear into the bar and draws around them.
 * Living people need nothing here: with privacy.hideLiving the data already names them only by relationship.
 */
(function () {
    'use strict';
    var FM = window.FM;
    if (!FM || !FM.data || !document.getElementById('fm') || !document.getElementById('personBox')) return;
    var I = window.FamilyI18n;
    var $ = function (id) { return document.getElementById(id); };
    var esc = FM.data.esc;
    var SITE = window.FamilySite || {};
    var S = FM.state;
    var PHONE = window.matchMedia ? window.matchMedia('(max-width: 820px)') : { matches: false, addListener: function () {} };
    function U() { return FM.util; }
    function D() { return FM.DATA; }
    function reduced() { return U() ? U().reduced() : false; }
    function phone() { return PHONE.matches; }
    function name(id) { var p = D().people[id]; return p ? p.displayName : ''; }
    function places(id) { return U().personPlaces(id); }

    var ICON = {
        person: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><circle cx="12" cy="8" r="3.6"/><path d="M5 20c1.2-3.6 4-5.4 7-5.4s5.8 1.8 7 5.4"/></svg>',
        search: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>',
        tree: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><rect x="9" y="3" width="6" height="4.6" rx="1.2"/><rect x="3" y="16.4" width="6" height="4.6" rx="1.2"/><rect x="15" y="16.4" width="6" height="4.6" rx="1.2"/><path d="M12 7.6V12M6 16.4V12h12v4.4"/></svg>',
        play: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i fb-i--fill"><path d="M8 5.5l11 6.5-11 6.5z"/></svg>',
        chev: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M9 6l6 6-6 6"/></svg>',
        back: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M15 6l-6 6 6 6"/></svg>',
        up: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M6 15l6-6 6 6"/></svg>',
        filters: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/></svg>',
        plus: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M12 5v14M5 12h14"/></svg>',
        minus: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M5 12h14"/></svg>',
        fit: '<svg viewBox="0 0 24 24" aria-hidden="true" class="fb-i"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>'
    };

    // ================================================================== the people followed lately (this browser, this site)
    var RKEY = 'fse-follow.v1:' + ((window.FamilyPrefs && window.FamilyPrefs.root) || location.pathname.replace(/[^/]*$/, ''));
    function readRecent() { try { var r = JSON.parse(localStorage.getItem(RKEY) || '[]'); return Array.isArray(r) ? r.filter(function (x) { return typeof x === 'string'; }) : []; } catch (e) { return []; } }
    function addRecent(id) {
        var r = readRecent().filter(function (x) { return x !== id; });
        r.unshift(id);
        try { localStorage.setItem(RKEY, JSON.stringify(r.slice(0, 6))); } catch (e) {}
    }
    function recentIds() {
        var P = D() && D().people;
        return readRecent().filter(function (id) { return P && P[id] && D().visible(id) && id !== S.person && places(id); }).slice(0, 3);
    }

    // ================================================================== the bar
    var fm = $('fm'), stage = $('stage');
    var bar = document.createElement('section');
    bar.className = 'fb';
    bar.id = 'follow';
    bar.setAttribute('aria-label', I.t('map.fb.region'));
    bar.setAttribute('data-state', 'idle');
    bar.innerHTML =
        '<div class="fb-scrim" id="fbScrim" aria-hidden="true"></div>' +
        '<div class="fb-card" id="fbCard">' +
            '<div class="fb-bg" aria-hidden="true"></div>' +
            '<div class="fb-grip" id="fbGrip" aria-hidden="true"></div>' +
            '<div class="fb-head" id="fbHead"><h2 class="fb-title" id="fbTitle">' + esc(I.t('map.fb.pill')) + '</h2>' +
                '<button type="button" class="fm-x fb-close" id="fbClose" aria-label="' + esc(I.t('map.close')) + '">&times;</button></div>' +
            '<div class="fb-scopes" id="fbScopes"></div>' +
            '<div class="fb-row" id="fbRow">' +
                '<button type="button" class="fb-pill" id="fbPill" aria-expanded="false" aria-controls="fbCard">' + ICON.person + '<span>' + esc(I.t('map.fb.pill')) + '</span></button>' +
                '<button type="button" class="fb-who" id="fbWho"></button>' +
                '<button type="button" class="fb-btn fb-tree" id="fbTree" title="' + esc(I.t('map.fb.tree')) + '">' + ICON.tree + '<span class="fb-btn-t">' + esc(I.t('map.fb.tree')) + '</span></button>' +
                '<button type="button" class="fb-btn fb-play" id="fbPlay" data-play-person="">' + ICON.play + '<span class="fb-btn-t">' + esc(I.t('map.playLife')) + '</span></button>' +
            '</div>' +
            '<div class="fb-body" id="fbBody"></div>' +
        '</div>';
    stage.insertBefore(bar, $('peek'));
    var card = $('fbCard'), row = $('fbRow');

    // the page's own search moves into the bar: the same input, list, scopes and x, so everything bound to them still works
    var box = $('personBox');
    box.classList.add('fb-search');
    var label = box.querySelector('label');
    if (label) label.classList.add('visually-hidden');
    box.insertAdjacentHTML('afterbegin', ICON.search);
    var kbd = document.createElement('kbd');
    kbd.className = 'fb-kbd'; kbd.textContent = '/'; kbd.title = I.t('map.fb.shortcut'); kbd.setAttribute('aria-hidden', 'true');
    box.appendChild(kbd);
    row.insertBefore(box, $('fbTree'));
    $('fbScopes').appendChild($('scopes'));
    var stop = $('personClear');
    stop.classList.remove('fm-clear'); stop.classList.add('fb-stop');
    stop.hidden = true;
    row.appendChild(stop);
    $('personInput').setAttribute('placeholder', I.t('map.fb.placeholder'));
    fm.classList.add('fb-on');

    // what the search box used to offer while nothing was followed: clearing the key's filters. It stays in the key.
    var keyClear = document.createElement('button');
    keyClear.type = 'button'; keyClear.className = 'fb-keyclear'; keyClear.id = 'keyClear'; keyClear.hidden = true;
    keyClear.textContent = I.t('map.clearFilters');
    var keyH = $('keyBody').querySelector('.fm-h');
    if (keyH) keyH.parentNode.insertBefore(keyClear, keyH);
    // on a phone the key's pill is an icon beside the bar (its name stays for screen readers)
    var kp = $('keyPill');
    kp.innerHTML = ICON.filters + '<span class="fb-kp-t">' + esc(kp.textContent) + '</span>';

    // ================================================================== the dock chip (Timeline)
    var dock = document.createElement('div');
    dock.className = 'fb-dock'; dock.id = 'fbDock';
    var tlc = document.querySelector('#timeline .fm-tl-controls');
    if (tlc) tlc.insertBefore(dock, $('tlOpts'));

    // ================================================================== rendering
    var view = { state: 'idle', searching: false, sheet: false, tl: false, first: true, last: null, invited: false };
    function avatar(p, cls) { return U().avatar(p, cls); }
    function years(p) { return U().lifeYears(p) || ''; }
    function render() {
        if (!D()) return;
        var p = S.person && D().people[S.person];
        var state = FM.empty ? 'empty' : p ? 'following' : 'idle';
        var before = card.offsetHeight;
        if (S.person && S.person !== view.last) { addRecent(S.person); if (!view.first) invite(); }
        view.last = S.person || null;
        bar.hidden = state === 'empty';
        dock.hidden = state === 'empty';
        bar.setAttribute('data-state', state);
        bar.classList.toggle('is-searching', view.searching && state === 'following');
        if (p) {
            $('fbWho').innerHTML = avatar(p, 'av--sm') + '<span class="fb-who-t"><span class="fb-who-k">' + esc(I.t('map.fb.following')) + '</span><span class="fb-who-n">' + esc(p.displayName) + '</span>' +
                (years(p) ? '<span class="fb-who-y">' + esc(years(p)) + '</span>' : '') + '</span>' + '<span class="fb-who-c" aria-hidden="true">' + ICON.up + '</span>';
            $('fbWho').setAttribute('aria-label', I.t('map.fb.change', { name: p.displayName }));
            $('fbPlay').setAttribute('data-play-person', p.id);
            stop.setAttribute('aria-label', I.t('map.fb.stop', { name: p.displayName }));
            stop.title = stop.getAttribute('aria-label');
        }
        $('fbPlay').hidden = !p; stop.hidden = !p; $('fbWho').hidden = !p;
        var sc = $('scopes');
        sc.hidden = !p;
        sc.innerHTML = p ? FM.SCOPES.map(function (s) { return '<button type="button" class="chip chip--scope" aria-pressed="' + (S.scope === s[0]) + '" data-scope="' + s[0] + '">' + esc(s[1]) + '</button>'; }).join('') : '';
        if (document.activeElement !== $('personInput')) $('personInput').value = '';
        // the key's "Clear filters": shown while a kind of place is off or the years are narrowed
        keyClear.hidden = !Object.keys(S.hidden).length && S.from == null && S.to == null && !S.fam;
        renderDock(p);
        if (view.sheet) renderBody();
        if (!view.first && view.state !== state) morph(before);
        view.state = state;
        view.first = false;
        place();
    }
    // the bar grows into its new state: its background stretches from the old height, the new parts rise in
    function morph(h0) {
        if (reduced() || phone()) return;
        var h1 = card.offsetHeight; if (!h0 || !h1 || h0 === h1 || !card.animate) return;
        var bg = card.querySelector('.fb-bg');
        bg.animate([{ transform: 'scaleY(' + (h0 / h1) + ')' }, { transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.2,.8,.2,1)' });
        Array.prototype.forEach.call(card.querySelectorAll('.fb-scopes, .fb-who, .fb-play, .fb-stop, .fb-search, .fb-tree'), function (el, i) {
            if (el.hidden || !el.offsetParent) return;
            el.animate([{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }], { duration: 220, delay: 30 + i * 22, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards' });
        });
    }
    // Play their life asks for attention once, after the first person followed on this visit
    function invite() {
        if (view.invited || reduced()) return;
        view.invited = true;
        var b = $('fbPlay');
        setTimeout(function () { b.classList.add('is-invite'); setTimeout(function () { b.classList.remove('is-invite'); }, 2600); }, 700);
    }
    function renderDock(p) {
        if (!tlc) return;
        dock.innerHTML = p
            ? '<button type="button" class="fb-dock-b" id="fbDockBtn" aria-label="' + esc(I.t('map.fb.change', { name: p.displayName })) + '">' + avatar(p, 'av--xs') + '<span class="fb-dock-k">' + esc(I.t('map.fb.following')) + '</span><span class="fb-dock-n">' + esc(p.displayName) + '</span></button>' +
              '<button type="button" class="fb-dock-x" id="fbDockStop" aria-label="' + esc(I.t('map.fb.stop', { name: p.displayName })) + '" title="' + esc(I.t('map.fb.stop', { name: p.displayName })) + '">&times;</button>'
            : '<button type="button" class="fb-dock-b fb-dock-b--idle" id="fbDockBtn">' + ICON.person + '<span class="fb-dock-n">' + esc(I.t('map.fb.pill')) + '</span></button>';
    }

    // ================================================================== where the bar sits
    // Between the key and any panel on the right, above the dock in Timeline. The chips, notes and the old-map label rise above it.
    var placeRaf = null;
    function place() {
        if (placeRaf) return;
        placeRaf = requestAnimationFrame(function () {
            placeRaf = null;
            var st = stage.getBoundingClientRect(), L = 12, R = 12, B = 22;
            if (!phone()) {
                var key = $('key'), panel = $('panel'), tlp = $('tlPanel');
                var kr = key && !key.classList.contains('is-collapsed') && key.offsetParent ? key.getBoundingClientRect() : null;
                // the key only pushes the bar aside when it reaches down to where the bar is
                if (kr && kr.bottom > st.bottom - 110) L = Math.round(kr.right - st.left + 12);
                if (panel && !panel.hidden) R = Math.round(st.right - panel.getBoundingClientRect().left + 12);
                if (S.mode === 'timeline') {
                    if (tlp && !tlp.hidden && window.innerWidth > 980) R = Math.round(st.right - tlp.getBoundingClientRect().left + 12);
                    var tl = $('timeline'); B = (tl && !tl.hidden ? tl.offsetHeight : 0) + 14;
                }
            }
            bar.style.setProperty('--fb-l', L + 'px');
            bar.style.setProperty('--fb-r', R + 'px');
            bar.style.setProperty('--fb-b', B + 'px');
            var shown = !bar.hidden && S.mode !== 'timeline' && !phone();
            var h = shown ? card.offsetHeight : 0;
            fm.style.setProperty('--fb-space', (shown ? h + B + 10 : 0) + 'px');
            // the list opens upwards into whatever room the map has above the bar
            var cr = card.getBoundingClientRect();
            bar.style.setProperty('--fb-room', Math.max(160, Math.round(cr.top - st.top - 18)) + 'px');
        });
    }

    // ================================================================== desktop: changing who is followed, and the Timeline picker
    function startSearching(opts) {
        opts = opts || {};
        if (phone()) { openSheet(); return; }
        view.searching = true;
        if (S.mode === 'timeline') { view.tl = true; bar.classList.add('is-tl-open'); }
        bar.classList.toggle('is-searching', !!S.person);
        place();
        var inp = $('personInput');
        inp.value = opts.text || '';
        inp.focus();
        U().openCombo();
    }
    function endSearching(focusBack) {
        if (!view.searching) return;
        view.searching = false;
        U().closeCombo();
        bar.classList.remove('is-searching');
        var wasTl = view.tl;
        view.tl = false; bar.classList.remove('is-tl-open');
        $('personInput').value = '';
        place();
        if (focusBack) {
            var t = wasTl ? $('fbDockBtn') : S.person ? $('fbWho') : $('personInput');
            if (t && t !== $('personInput')) t.focus();
        }
    }

    // ================================================================== phones: the sheet
    var walk = { id: null, trail: [] };
    var sheetPushed = false, ignorePop = false, sheetOpener = null;
    function openSheet(opts) {
        opts = opts || {};
        if (view.sheet) return;
        if (!$('panel').hidden) U().closePanel({ silent: true });
        var k = $('key'); if (k.classList.contains('is-open')) { k.classList.remove('is-open'); $('keyPill').setAttribute('aria-expanded', 'false'); }
        sheetOpener = document.activeElement;
        view.sheet = true;
        walk.trail = [];
        walk.id = opts.walk || S.person || null;
        bar.classList.add('is-sheet');
        document.documentElement.classList.add('fb-sheet-open');
        card.setAttribute('role', 'dialog'); card.setAttribute('aria-modal', 'true'); card.setAttribute('aria-labelledby', 'fbTitle');
        $('fbPill').setAttribute('aria-expanded', 'true');
        $('personInput').value = '';
        U().closeCombo();
        renderBody();
        card.style.transform = '';
        if (!reduced() && card.animate) {
            card.animate([{ transform: 'translateY(100%)' }, { transform: 'none' }], { duration: 320, easing: 'cubic-bezier(.2,.8,.2,1)' });
            $('fbScrim').animate([{ opacity: 0 }, { opacity: 1 }], { duration: 280, easing: 'ease-out' });
        }
        try { history.pushState({ fm: 1, fbSheet: 1 }, '', location.href); sheetPushed = true; } catch (e) { sheetPushed = false; }
        // focus the search without the page jumping; the keyboard opens on a tap into it
        setTimeout(function () { (opts.focusSearch ? $('personInput') : $('fbClose')).focus({ preventScroll: true }); }, reduced() ? 0 : 60);
    }
    function closeSheet(opts) {
        opts = opts || {};
        if (!view.sheet) return;
        view.sheet = false;
        U().closeCombo();
        $('personInput').blur();
        $('fbPill').setAttribute('aria-expanded', 'false');
        card.removeAttribute('role'); card.removeAttribute('aria-modal'); card.removeAttribute('aria-labelledby');
        document.documentElement.classList.remove('fb-sheet-open');
        bar.classList.remove('fb-q');
        var done = function () { bar.classList.remove('is-sheet'); card.style.transform = ''; card.style.transition = ''; $('fbBody').innerHTML = ''; place(); };
        if (!reduced() && card.animate && !opts.instant) {
            var from = card.style.transform || 'none';
            var a = card.animate([{ transform: from }, { transform: 'translateY(100%)' }], { duration: 240, easing: 'cubic-bezier(.4,0,1,1)' });
            $('fbScrim').animate([{ opacity: 1 }, { opacity: 0 }], { duration: 240 });
            card.style.transform = 'translateY(100%)';
            a.onfinish = done;
        } else done();
        if (sheetPushed && !opts.fromPop && !opts.keepHistory) { ignorePop = true; history.back(); }
        sheetPushed = false;
        if (!opts.picked && sheetOpener && document.contains(sheetOpener) && sheetOpener.offsetParent) sheetOpener.focus();
        else if (!opts.picked) { var t = S.person ? $('fbWho') : $('fbPill'); if (S.mode === 'timeline') t = $('fbDockBtn'); if (t) t.focus(); }
    }

    function personRow(id, opts) {
        opts = opts || {};
        var p = D().people[id]; if (!p) return '';
        var n = places(id);
        var act = opts.walk ? 'data-fb-walk="' + esc(id) + '"' : (n ? 'data-fb-follow="' + esc(id) + '"' : 'data-fb-walk="' + esc(id) + '"');
        var side = U().sideSet(), fam = FM.familySet(), dim = (side && !U().onSide(id, side)) || (fam && !fam[id]);
        return '<li class="fw-li' + (dim ? ' is-dim' : '') + '"><button type="button" class="fw-row' + (n ? '' : ' is-none') + '" ' + act + '>' + avatar(p, 'av--sm') +
            '<span class="fw-t"><span class="fw-n">' + esc(p.displayName) + '</span><span class="fw-d">' + esc(p.disambiguator || years(p) || '') + '</span></span>' +
            '<span class="fw-c">' + esc(n ? I.n('map.nPlaces', n) : I.t('map.noPlacesYet')) + '</span>' + (opts.walk ? '<span class="fw-go" aria-hidden="true">' + ICON.chev + '</span>' : '') + '</button>' +
            (!opts.walk && hasFamily(id) ? '<button type="button" class="fw-fam" data-fb-walk="' + esc(id) + '" aria-label="' + esc(I.t('map.fb.seeFamily', { name: p.displayName })) + '" title="' + esc(I.t('map.fb.seeFamily', { name: p.displayName })) + '">' + ICON.tree + '</button>' : '') + '</li>';
    }
    function rel(id) {
        var T = D().treeById || {}, p = T[id] || D().people[id] || {};
        function ids(list) { return (list || []).map(function (r) { return typeof r === 'string' ? r : r && r.id; }).filter(function (x) { return x && D().people[x] && D().visible(x) && !D().people[x].placeholder; }); }
        var parents = ids(p.parents), children = ids(p.children), partners = ids(p.spouses);
        // the links are often recorded on one side only
        Object.keys(D().people).forEach(function (oid) {
            var o = T[oid] || D().people[oid];
            if (ids(o.children).indexOf(id) >= 0 && parents.indexOf(oid) < 0) parents.push(oid);
            if (ids(o.parents).indexOf(id) >= 0 && children.indexOf(oid) < 0) children.push(oid);
            if (ids(o.spouses).indexOf(id) >= 0 && partners.indexOf(oid) < 0) partners.push(oid);
        });
        var by = function (a, b) { return String((D().people[a].birth || {}).date || '9999').localeCompare(String((D().people[b].birth || {}).date || '9999')); };
        return { parents: parents, partners: partners, children: children.sort(by) };
    }
    var relCache = {};
    function relOf(id) { return relCache[id] || (relCache[id] = rel(id)); }
    function hasFamily(id) { var r = relOf(id); return !!(r.parents.length || r.partners.length || r.children.length); }
    function rootId() {
        var r = (SITE.tree || {}).rootPersonId || ((D().meta || {}).people || {}).rootPersonId;
        return r && D().people[r] && D().visible(r) ? r : null;
    }
    function startIds() {
        var out = [], root = rootId();
        function add(id) { if (id && out.indexOf(id) < 0 && D().people[id]) out.push(id); }
        if (root) {
            add(root);
            var ps = relOf(root).parents;
            ps.forEach(add);
            ps.forEach(function (x) { relOf(x).parents.forEach(add); });
        }
        if (out.length < 3) {      // no root person: the direct line with the most places
            Object.keys(D().branchOf).filter(function (id) { return places(id); }).sort(function (a, b) { return places(b) - places(a); }).slice(0, 6).forEach(add);
        }
        return out.slice(0, 7);
    }
    function renderBody(dir) {
        var body = $('fbBody');
        if (!view.sheet) return;
        var html;
        if (walk.id && D().people[walk.id]) html = walkHTML(walk.id);
        else {
            var rec = recentIds();
            html = '<div class="fw fw--home">' +
                (rec.length ? '<h3 class="fw-h">' + esc(I.t('map.fb.recent')) + '</h3><ul class="fw-list">' + rec.map(function (id) { return personRow(id); }).join('') + '</ul>' : '') +
                '<h3 class="fw-h">' + esc(I.t('map.fb.startWith')) + '</h3><ul class="fw-list">' + startIds().map(function (id) { return personRow(id); }).join('') + '</ul></div>';
        }
        var old = body.firstElementChild;
        if (dir && old && !reduced() && old.animate) {
            var dx = dir === 'side' ? 28 : 0, dy = dir === 'up' ? 26 : dir === 'down' ? -26 : 0;
            var nu = document.createElement('div'); nu.innerHTML = html; nu = nu.firstElementChild;
            old.style.position = 'absolute'; old.style.left = '0'; old.style.right = '0'; old.style.top = old.offsetTop + 'px';
            body.appendChild(nu);
            old.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translate(' + (-dx) + 'px,' + dy + 'px)' }], { duration: 170, easing: 'ease-in' }).onfinish = function () { old.remove(); };
            nu.animate([{ opacity: 0, transform: 'translate(' + dx + 'px,' + (-dy) + 'px)' }, { opacity: 1, transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.2,.8,.2,1)' });
            body.scrollTop = 0;
        } else { body.innerHTML = html; body.scrollTop = 0; }
    }
    function walkHTML(id) {
        var p = D().people[id], r = relOf(id), n = places(id);
        var back = walk.trail.length ? walk.trail[walk.trail.length - 1] : null;
        var act = id === S.person
            ? '<button type="button" class="fb-cta" data-play-person="' + esc(id) + '">' + ICON.play + '<span>' + esc(I.t('map.playLife')) + '</span></button>'
            : n ? '<button type="button" class="fb-cta" data-fb-follow="' + esc(id) + '">' + ICON.person + '<span>' + esc(I.t('map.fb.followName', { name: p.displayName })) + '</span></button>'
                : '<p class="fw-none">' + esc(I.t('map.fb.noPlaces', { name: p.displayName })) + '</p>';
        function group(key, ids) {
            return ids.length ? '<h3 class="fw-h">' + esc(I.t(key)) + '</h3><ul class="fw-list">' + ids.map(function (x) { return personRow(x, { walk: true }); }).join('') + '</ul>' : '';
        }
        return '<div class="fw fw--walk" data-walk="' + esc(id) + '">' +
            '<div class="fw-nav">' + (back ? '<button type="button" class="fw-back" data-fb-back="1">' + ICON.back + '<span>' + esc(I.t('map.fb.back', { name: back === '' ? I.t('map.fb.startWith') : name(back) })) + '</span></button>'
                                            : (!S.person || id !== S.person ? '<button type="button" class="fw-back" data-fb-home="1">' + ICON.back + '<span>' + esc(I.t('map.fb.backStart')) + '</span></button>' : '')) + '</div>' +
            '<div class="fw-me">' + avatar(p, 'av--lg') + '<div class="fw-me-t"><p class="fw-me-n">' + esc(p.displayName) + '</p>' +
                (years(p) ? '<p class="fw-me-y">' + esc(years(p)) + '</p>' : '') + (n ? '<p class="fw-me-c">' + esc(I.n('map.nPlaces', n)) + '</p>' : '') + '</div></div>' +
            '<div class="fw-act">' + act + '</div>' +
            group('map.fb.parents', r.parents) + group('map.fb.partner', r.partners) + group('map.fb.children', r.children) +
            (!r.parents.length && !r.partners.length && !r.children.length ? '<p class="fw-none">' + esc(I.t('map.fb.noFamily')) + '</p>' : '') +
            '</div>';
    }
    function walkTo(id, dir) {
        if (!id || id === walk.id) return;
        walk.trail.push(walk.id || '');
        walk.id = id;
        renderBody(dir);
        announceWalk(id);
    }
    function walkBack() {
        if (!walk.trail.length) return;
        var prev = walk.trail.pop(), from = walk.id;
        walk.id = prev || null;
        var r = prev ? relOf(prev) : null;
        renderBody(!r ? 'side' : r.children.indexOf(from) >= 0 ? 'down' : r.parents.indexOf(from) >= 0 ? 'up' : 'side');
        if (prev) announceWalk(prev);
    }
    function announceWalk(id) {
        var r = relOf(id);
        U().announce(name(id) + '. ' + [[r.parents, 'map.fb.parents'], [r.partners, 'map.fb.partner'], [r.children, 'map.fb.children']].filter(function (x) { return x[0].length; }).map(function (x) { return I.t(x[1]) + ': ' + x[0].length; }).join(', '));
    }

    // the sheet follows the finger down, and settles or goes with the speed of the flick
    (function () {
        var y0 = null, t0 = 0, last = 0, lastT = 0, v = 0, dragging = false;
        function down(e) {
            if (!view.sheet || e.button > 0) return;
            if (e.target.closest('button') && !e.target.closest('#fbGrip')) return;
            y0 = e.clientY; t0 = lastT = e.timeStamp; last = y0; v = 0; dragging = false;
            e.currentTarget.setPointerCapture && e.currentTarget.setPointerCapture(e.pointerId);
        }
        function move(e) {
            if (y0 == null) return;
            var dy = Math.max(0, e.clientY - y0);
            if (!dragging && dy < 4) return;
            dragging = true;
            var dt = Math.max(1, e.timeStamp - lastT); v = (e.clientY - last) / dt; last = e.clientY; lastT = e.timeStamp;
            card.style.transition = 'none';
            card.style.transform = 'translateY(' + dy + 'px)';
        }
        function up(e) {
            if (y0 == null) return;
            var dy = Math.max(0, e.clientY - y0); y0 = null;
            if (!dragging) return;
            if (dy > 110 || v > 0.55) { closeSheet(); return; }
            card.style.transition = reduced() ? 'none' : 'transform .32s cubic-bezier(.2,.8,.2,1)';
            card.style.transform = '';
            setTimeout(function () { card.style.transition = ''; }, 340);
        }
        ['fbGrip', 'fbHead'].forEach(function (id) {
            var el = $(id);
            el.addEventListener('pointerdown', down);
            el.addEventListener('pointermove', move);
            el.addEventListener('pointerup', up);
            el.addEventListener('pointercancel', up);
        });
    })();

    // ================================================================== the tree overlay (wide screens)
    var TR = { built: false, laid: null, el: null, world: null, view: { x: 0, y: 0, k: 1 }, anim: null, opener: null, open: false, seen: false };
    var CW = 150, CH = 62, CG = 26, BG = 30, LG = 112, PAD = 120;
    function layout() {
        var Dt = D(), P = {};
        (Dt.treePeople && Dt.treePeople.length ? Dt.treePeople : Object.keys(Dt.people).map(function (k) { return Dt.people[k]; }))
            .forEach(function (p) { if (Dt.visible(p.id) && !p.placeholder && Dt.people[p.id]) P[p.id] = p; });
        var ids = Object.keys(P);
        function refs(list) { return (list || []).map(function (r) { return typeof r === 'string' ? r : r && r.id; }).filter(function (x) { return x && P[x]; }); }
        var par = {}, kids = {}, sp = {};
        ids.forEach(function (id) { par[id] = []; kids[id] = []; sp[id] = []; });
        function link(a, b, kind) {
            if (kind === 'pc') { if (par[b].indexOf(a) < 0) par[b].push(a); if (kids[a].indexOf(b) < 0) kids[a].push(b); }
            else if (a !== b) { if (sp[a].indexOf(b) < 0) sp[a].push(b); if (sp[b].indexOf(a) < 0) sp[b].push(a); }
        }
        ids.forEach(function (id) {
            var p = P[id];
            refs(p.parents).forEach(function (q) { link(q, id, 'pc'); });
            refs(p.children).forEach(function (c) { link(id, c, 'pc'); });
            refs(p.spouses).forEach(function (s) { link(id, s, 'sp'); });
        });
        // 1. generations: walk the family from the root person (parents one row up, children one down, partners alongside)
        var lvl = {}, comp = {}, comps = [], root = rootId();
        var order = (root && P[root] ? [root] : []).concat(ids.slice().sort(function (a, b) { return (P[a].generation || 0) - (P[b].generation || 0); }));
        order.forEach(function (s) {
            if (s in lvl) return;
            var c = comps.length; comps.push([]); lvl[s] = 0;
            var q = [s];
            while (q.length) {
                var id = q.shift(); comp[id] = c; comps[c].push(id);
                par[id].forEach(function (x) { if (!(x in lvl)) { lvl[x] = lvl[id] - 1; q.push(x); } });
                kids[id].forEach(function (x) { if (!(x in lvl)) { lvl[x] = lvl[id] + 1; q.push(x); } });
                sp[id].forEach(function (x) { if (!(x in lvl)) { lvl[x] = lvl[id]; q.push(x); } });
            }
        });
        // separate families line up by their recorded generations where they have them
        var off = comps.map(function (m) { var g = m.filter(function (id) { return typeof P[id].generation === 'number'; }); return g.length ? g.reduce(function (s, id) { return s + P[id].generation - lvl[id]; }, 0) / g.length : null; });
        var base = off[0] == null ? 0 : off[0];
        ids.forEach(function (id) { lvl[id] += Math.round((off[comp[id]] == null ? base : off[comp[id]]) - base); });
        var minL = Math.min.apply(null, ids.map(function (id) { return lvl[id]; }));
        ids.forEach(function (id) { lvl[id] -= minL; });
        var nL = ids.length ? Math.max.apply(null, ids.map(function (id) { return lvl[id]; })) + 1 : 0;
        // 2. couples: partners in the same row stand side by side as one block
        var blockOf = {}, blocks = [];
        ids.forEach(function (id) {
            if (id in blockOf) return;
            var group = [], q = [id], seen = {}; seen[id] = 1;
            while (q.length) { var x = q.shift(); group.push(x); sp[x].forEach(function (y) { if (!seen[y] && lvl[y] === lvl[id] && !(y in blockOf)) { seen[y] = 1; q.push(y); } }); }
            // a chain: start from someone with only one partner in it
            var start = group.filter(function (x) { return sp[x].filter(function (y) { return group.indexOf(y) >= 0; }).length <= 1; })[0] || group[0];
            var chain = [start], used = {}; used[start] = 1;
            for (var k = 0; k < group.length; k++) {
                var cur = chain[chain.length - 1], nx = sp[cur].filter(function (y) { return group.indexOf(y) >= 0 && !used[y]; })[0];
                if (!nx) break; chain.push(nx); used[nx] = 1;
            }
            group.forEach(function (x) { if (!used[x]) chain.push(x); });
            var b = { id: blocks.length, m: chain, L: lvl[id], pos: 0, x: 0 };
            chain.forEach(function (x) { blockOf[x] = b.id; });
            blocks.push(b);
        });
        var layers = []; for (var l = 0; l < nL; l++) layers.push([]);
        var disc = {}; order.forEach(function (id, i) { if (!(id in disc)) disc[id] = i; });
        blocks.forEach(function (b) { layers[b.L].push(b); });
        layers.forEach(function (Ls) { Ls.sort(function (a, b) { return (comp[a.m[0]] - comp[b.m[0]]) || (disc[a.m[0]] - disc[b.m[0]]); }); Ls.forEach(function (b, i) { b.pos = i; }); });
        function width(b) { return b.m.length * CW + (b.m.length - 1) * CG; }
        // where someone stands in their row, from 0 (left) to 1 (right), so rows of any length compare
        function memberPos(id) { var b = blocks[blockOf[id]]; return (b.pos + (b.m.indexOf(id) + 0.5) / b.m.length) / layers[b.L].length; }
        function mean(a) { return a.reduce(function (s, x) { return s + x; }, 0) / a.length; }
        function born(b) { var y = b.m.map(function (id) { var d = (P[id].birth || {}).date; return d ? +String(d).slice(0, 4) : null; }).filter(function (x) { return x; }); return y.length ? Math.min.apply(null, y) : 9999; }
        function near(b, rel, dl) { var v = []; b.m.forEach(function (id) { rel[id].forEach(function (q) { if (lvl[q] === b.L + dl) v.push(memberPos(q)); }); }); return v; }
        // 3. order each row by where the parents are (going down) and the children (going up); someone with neither
        //    stays by the other side, so a brother with no children keeps to his brothers and sisters
        function sweep(Ls, first, second) {
            Ls.forEach(function (b) { var v = near(b, first[0], first[1]); if (!v.length) v = near(b, second[0], second[1]); b.key = v.length ? mean(v) : (b.pos + 0.5) / Ls.length; b.born = born(b); });
            Ls.sort(function (x, y) { return (Math.abs(x.key - y.key) > 1e-6 ? x.key - y.key : 0) || (x.born - y.born) || (x.pos - y.pos); });
            Ls.forEach(function (b, i) { b.pos = i; });
        }
        for (var it = 0; it < 8; it++) {
            for (var a = 1; a < nL; a++) sweep(layers[a], [par, -1], [kids, 1]);
            for (var c = nL - 2; c >= 0; c--) sweep(layers[c], [kids, 1], [par, -1]);
        }
        for (var a3 = 1; a3 < nL; a3++) sweep(layers[a3], [par, -1], [kids, 1]);
        // within a couple, each partner stands on the side their own parents are on
        blocks.forEach(function (b) {
            if (b.m.length !== 2) return;
            var px = b.m.map(function (id) { var v = par[id].map(memberPos); return v.length ? mean(v) : null; });
            if (px[0] != null && px[1] != null && px[0] > px[1]) b.m.reverse();
            var me = (b.pos + 0.5) / layers[b.L].length;
            if (px[0] == null && px[1] != null && px[1] < me) b.m.reverse();
            else if (px[1] == null && px[0] != null && px[0] > me) b.m.reverse();
        });
        // 4. x: pack each row, then pull blocks under their parents and over their children, keeping the gaps
        layers.forEach(function (Ls) { var x = 0; Ls.forEach(function (b) { b.x = x; x += width(b) + BG; }); });
        function cx(id) { var b = blocks[blockOf[id]]; return b.x + b.m.indexOf(id) * (CW + CG) + CW / 2; }
        function settle(Ls, want) {
            var n = Ls.length; if (!n) return;
            var d = Ls.map(function (b) { var v = want(b); return v == null ? b.x : v; });
            var A = [], B = [], i;
            for (i = 0; i < n; i++) A[i] = i ? Math.max(d[i], A[i - 1] + width(Ls[i - 1]) + BG) : d[i];
            for (i = n - 1; i >= 0; i--) B[i] = i < n - 1 ? Math.min(d[i], B[i + 1] - width(Ls[i]) - BG) : d[i];
            for (i = 0; i < n; i++) { var m = (A[i] + B[i]) / 2; Ls[i].x = i ? Math.max(m, Ls[i - 1].x + width(Ls[i - 1]) + BG) : m; }
        }
        function underParents(b) {
            var v = [];
            b.m.forEach(function (id, i) { var ps = par[id].filter(function (q) { return lvl[q] === b.L - 1; }); if (ps.length) v.push(mean(ps.map(cx)) - i * (CW + CG) - CW / 2); });
            return v.length ? mean(v) : null;
        }
        function overChildren(b) {
            var groups = {};
            b.m.forEach(function (id) { kids[id].forEach(function (c) { if (lvl[c] !== b.L + 1) return; var ps = par[c].filter(function (q) { return blockOf[q] === b.id; }); var k = ps.sort().join('|'); (groups[k] = groups[k] || { ps: ps, cs: [] }); if (groups[k].cs.indexOf(c) < 0) groups[k].cs.push(c); }); });
            var v = Object.keys(groups).map(function (k) { var g = groups[k]; var mid = mean(g.ps.map(function (q) { return b.m.indexOf(q) * (CW + CG) + CW / 2; })); return mean(g.cs.map(cx)) - mid; });
            return v.length ? mean(v) : null;
        }
        for (var r = 0; r < 10; r++) {
            for (var a2 = 1; a2 < nL; a2++) settle(layers[a2], underParents);
            for (var c2 = nL - 2; c2 >= 0; c2--) settle(layers[c2], overChildren);
        }
        var minX = Infinity, maxX = -Infinity;
        blocks.forEach(function (b) { minX = Math.min(minX, b.x); maxX = Math.max(maxX, b.x + width(b)); });
        if (!isFinite(minX)) { minX = 0; maxX = 0; }
        var nodes = {};
        blocks.forEach(function (b) { b.m.forEach(function (id, i) { nodes[id] = { id: id, x: Math.round(b.x - minX + PAD + i * (CW + CG)), y: PAD + b.L * (CH + LG), L: b.L, block: b.id }; }); });
        // 5. the lines: partners joined at mid-height, children hanging from a bar under their parents
        var d = [];
        blocks.forEach(function (b) { for (var i = 1; i < b.m.length; i++) { var a = nodes[b.m[i - 1]], z = nodes[b.m[i]]; if (sp[a.id].indexOf(z.id) >= 0) d.push('M' + (a.x + CW) + ' ' + (a.y + CH / 2) + 'H' + z.x); } });
        var fams = {};
        ids.forEach(function (id) { var ps = par[id].slice().sort(); if (!ps.length) return; var k = ps.join('|'); (fams[k] = fams[k] || { ps: ps, cs: [] }).cs.push(id); });
        // families whose bars would run along the same line in a row get a line each, a little apart
        var famList = Object.keys(fams).map(function (k) {
            var f = fams[k], pn = f.ps.map(function (q) { return nodes[q]; }), cn = f.cs.map(function (q) { return nodes[q]; });
            var adj = pn.length === 2 && pn[0].block === pn[1].block && Math.abs(pn[0].x - pn[1].x) === CW + CG;
            var sx = adj ? Math.min(pn[0].x, pn[1].x) + CW + CG / 2 : mean(pn.map(function (n) { return n.x + CW / 2; }));
            var xs = cn.map(function (n) { return n.x + CW / 2; }).concat([sx]);
            return { pn: pn, cn: cn, adj: adj, sx: sx, lo: Math.min.apply(null, xs), hi: Math.max.apply(null, xs), L: Math.min.apply(null, cn.map(function (n) { return n.L; })) };
        });
        var ends = {};
        famList.sort(function (a, b) { return a.lo - b.lo; }).forEach(function (f) {
            var row = ends[f.L] = ends[f.L] || [], lv = 0;
            while (row[lv] != null && row[lv] > f.lo - 14) lv++;
            row[lv] = f.hi; f.lv = Math.min(lv, 4);
        });
        famList.forEach(function (f) {
            var pn = f.pn, sx = f.sx, sy;
            if (f.adj) sy = pn[0].y + CH / 2;
            else {
                var bot = Math.max.apply(null, pn.map(function (n) { return n.y + CH; })) + 12;
                sy = bot;
                pn.forEach(function (n) { d.push('M' + (n.x + CW / 2) + ' ' + (n.y + CH) + 'V' + bot); });
                if (pn.length > 1) d.push('M' + Math.min.apply(null, pn.map(function (n) { return n.x + CW / 2; })) + ' ' + bot + 'H' + Math.max.apply(null, pn.map(function (n) { return n.x + CW / 2; })));
            }
            f.cn.forEach(function (c) {
                if (c.y <= sy) return;      // an unusual record (a child above a parent): no line rather than a wrong one
                var busY = c.y - 22 - f.lv * 13;
                d.push('M' + sx + ' ' + sy + 'V' + busY + 'H' + (c.x + CW / 2) + 'V' + c.y);
            });
        });
        return { nodes: nodes, w: maxX - minX + PAD * 2, h: nL * (CH + LG) - LG + PAD * 2, path: d.join(''), par: par, kids: kids, sp: sp, lvl: lvl, layers: layers.map(function (Ls) { return Ls.reduce(function (a, b) { return a.concat(b.m); }, []); }) };
    }
    function buildTree() {
        if (TR.built) return;
        TR.built = true;
        var t0 = performance.now();
        TR.laid = layout();
        var L = TR.laid;
        var el = document.createElement('div');
        el.className = 'ft'; el.id = 'ftree'; el.hidden = true;
        el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-labelledby', 'ftTitle'); el.setAttribute('aria-describedby', 'ftHint');
        el.innerHTML =
            '<div class="ft-back" data-ft-close="1"></div>' +
            '<div class="ft-panel">' +
                '<div class="ft-head">' +
                    '<div class="ft-titles"><h2 class="ft-title" id="ftTitle">' + ICON.tree + esc(I.t('map.fb.tree')) + '</h2><p class="ft-hint" id="ftHint">' + esc(I.t('map.fb.treeHint')) + '</p></div>' +
                    '<div class="ft-find"><span class="ft-find-i">' + ICON.search + '</span><input id="ftSearch" type="text" role="combobox" aria-expanded="false" aria-controls="ftResults" aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="' + esc(I.t('map.fb.treeFind')) + '" aria-label="' + esc(I.t('map.fb.treeFind')) + '"><ul class="ft-results" id="ftResults" role="listbox" hidden></ul></div>' +
                    '<div class="ft-zoom" role="group"><button type="button" data-ft-zoom="-1" aria-label="' + esc(I.t('map.zoomOut')) + '" title="' + esc(I.t('map.zoomOut')) + '">' + ICON.minus + '</button><button type="button" data-ft-zoom="1" aria-label="' + esc(I.t('map.zoomIn')) + '" title="' + esc(I.t('map.zoomIn')) + '">' + ICON.plus + '</button><button type="button" data-ft-fit="1" aria-label="' + esc(I.t('map.fb.treeFit')) + '" title="' + esc(I.t('map.fb.treeFit')) + '">' + ICON.fit + '</button></div>' +
                    '<button type="button" class="fm-x ft-x" data-ft-close="1" aria-label="' + esc(I.t('map.fb.treeClose')) + '">&times;</button>' +
                '</div>' +
                '<div class="ft-view" id="ftView"><div class="ft-world" id="ftWorld" style="width:' + L.w + 'px;height:' + L.h + 'px">' +
                    '<svg class="ft-lines" width="' + L.w + '" height="' + L.h + '" viewBox="0 0 ' + L.w + ' ' + L.h + '" aria-hidden="true"><path d="' + L.path + '"/></svg>' +
                    Object.keys(L.nodes).sort(function (a, b) { var A = L.nodes[a], B = L.nodes[b]; return (A.L - B.L) || (A.x - B.x); }).map(function (id) {
                        var n = L.nodes[id], p = D().people[id], y = years(p);
                        return '<button type="button" class="ft-card" data-ft="' + esc(id) + '" style="left:' + n.x + 'px;top:' + n.y + 'px" aria-label="' + esc(p.displayName + (y ? ', ' + y : '')) + '">' +
                            '<span class="ft-n">' + esc(p.displayName) + '</span>' + (y ? '<span class="ft-y">' + esc(y) + '</span>' : '') + '</button>';
                    }).join('') +
                '</div><p class="ft-tip" id="ftTip" role="status" hidden></p></div>' +
            '</div>';
        document.body.appendChild(el);
        TR.el = el; TR.world = $('ftWorld'); TR.viewEl = $('ftView');
        bindTree();
        TR.ms = Math.round(performance.now() - t0);
    }
    function setView(v, opts) {
        TR.view = v;
        TR.world.style.transform = 'translate3d(' + v.x.toFixed(1) + 'px,' + v.y.toFixed(1) + 'px,0) scale(' + v.k.toFixed(4) + ')';
        TR.el.style.setProperty('--ft-k', v.k);
    }
    function clampK(k) { return Math.max(0.18, Math.min(2.2, k)); }
    function stopAnim() { if (TR.anim) { cancelAnimationFrame(TR.anim); TR.anim = null; } }
    function glide(to, ms) {
        stopAnim();
        if (reduced() || !ms) { setView(to); return; }
        var from = TR.view, t0 = performance.now();
        var ease = function (t) { return 1 - Math.pow(1 - t, 3); };
        (function step(now) {
            var t = Math.min(1, (now - t0) / ms), e = ease(t);
            // zoom moves in proportion (log space), so a big zoom change does not lurch
            var k = Math.exp(Math.log(from.k) + (Math.log(to.k) - Math.log(from.k)) * e);
            setView({ x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, k: k });
            TR.anim = t < 1 ? requestAnimationFrame(step) : null;
        })(t0);
    }
    function viewSize() { var r = TR.viewEl.getBoundingClientRect(); return { w: r.width, h: r.height }; }
    function centred(id, k) {
        var n = TR.laid.nodes[id], vs = viewSize(); k = k || TR.view.k;
        return { x: vs.w / 2 - (n.x + CW / 2) * k, y: vs.h / 2 - (n.y + CH / 2) * k, k: k };
    }
    function fitView() {
        var vs = viewSize(), L = TR.laid, k = clampK(Math.min(vs.w / L.w, vs.h / L.h, 1));
        return { x: (vs.w - L.w * k) / 2, y: (vs.h - L.h * k) / 2, k: k };
    }
    function zoomAt(f, px, py, ms) {
        var v = TR.view, k = clampK(v.k * f);
        if (px == null) { var vs = viewSize(); px = vs.w / 2; py = vs.h / 2; }
        var to = { x: px - (px - v.x) * (k / v.k), y: py - (py - v.y) * (k / v.k), k: k };
        if (ms) glide(to, ms); else { stopAnim(); setView(to); }
    }
    function cardEl(id) { return TR.el.querySelector('.ft-card[data-ft="' + CSS.escape(id) + '"]'); }
    function refreshCards() {
        var side = U().sideSet(), fam = FM.familySet(), root = rootId();
        Array.prototype.forEach.call(TR.el.querySelectorAll('.ft-card'), function (c) {
            var id = c.dataset.ft;
            c.classList.toggle('is-me', id === S.person);
            c.classList.toggle('is-root', id === root);
            c.classList.toggle('is-none', !places(id));
            c.classList.toggle('is-dim', !!((side && !U().onSide(id, side)) || (fam && !fam[id])));
            c.classList.remove('is-picked', 'is-pulse');
            c.setAttribute('aria-current', id === S.person ? 'true' : 'false');
            c.tabIndex = -1;
        });
    }
    function openTree(opener) {
        if (FM.empty) return;
        if (phone()) { openSheet({ walk: S.person || rootId() }); return; }
        buildTree();
        TR.opener = opener || document.activeElement;
        endSearching();
        refreshCards();
        TR.open = true;
        TR.el.hidden = false;
        document.documentElement.classList.add('ft-open');
        // eslint-disable-next-line no-unused-expressions
        TR.el.offsetWidth;
        TR.el.classList.add('is-open');
        var target = S.person && TR.laid.nodes[S.person] ? S.person : (rootId() && TR.laid.nodes[rootId()] ? rootId() : Object.keys(TR.laid.nodes)[0]);
        var c = target && cardEl(target);
        if (c) c.tabIndex = 0;
        if (!TR.seen) {
            // the first time: the whole family for a moment, then a glide to the person
            setView(fitView());
            if (target) setTimeout(function () { if (TR.open) glide(centred(target, 1), 720); }, reduced() ? 0 : 200);
            TR.seen = true;
        } else if (target) glide(centred(target, Math.max(TR.view.k, 0.85)), 520);
        setTimeout(function () { if (c) c.focus({ preventScroll: true }); }, 30);
        U().announce(I.t('map.fb.treeHint'));
    }
    function closeTree(opts) {
        opts = opts || {};
        if (!TR.open) return;
        TR.open = false;
        stopAnim();
        TR.el.classList.remove('is-open');
        document.documentElement.classList.remove('ft-open');
        $('ftResults').hidden = true; $('ftSearch').value = '';
        setTimeout(function () { if (!TR.open) TR.el.hidden = true; }, reduced() ? 0 : 260);
        if (!opts.picked && TR.opener && document.contains(TR.opener)) TR.opener.focus();
    }
    function tip(text, c) {
        var t = $('ftTip');
        t.textContent = text; t.hidden = false;
        var r = c.getBoundingClientRect(), vr = TR.viewEl.getBoundingClientRect();
        t.style.left = Math.round(r.left - vr.left + r.width / 2) + 'px';
        t.style.top = Math.round(r.top - vr.top - 8) + 'px';
        clearTimeout(tip._t); tip._t = setTimeout(function () { t.hidden = true; }, 2600);
        U().announce(text);
    }
    function pick(id) {
        var c = cardEl(id); if (!c) return;
        if (!places(id)) { tip(I.t('map.fb.noPlaces', { name: name(id) }), c); c.classList.remove('is-shake'); void c.offsetWidth; c.classList.add('is-shake'); return; }
        c.classList.add('is-picked');
        setTimeout(function () { closeTree({ picked: true }); chosen(id); }, reduced() ? 0 : 170);
    }
    function pulse(id) {
        var c = cardEl(id); if (!c) return;
        c.classList.remove('is-pulse'); void c.offsetWidth; c.classList.add('is-pulse');
        Array.prototype.forEach.call(TR.el.querySelectorAll('.ft-card[tabindex="0"]'), function (x) { x.tabIndex = -1; });
        c.tabIndex = 0;
        c.focus({ preventScroll: true });
    }
    function bindTree() {
        var el = TR.el, vw = TR.viewEl;
        el.addEventListener('click', function (e) {
            if (e.target.closest('[data-ft-close]')) { closeTree(); return; }
            var z = e.target.closest('[data-ft-zoom]'); if (z) { zoomAt(+z.dataset.ftZoom > 0 ? 1.35 : 1 / 1.35, null, null, 220); return; }
            if (e.target.closest('[data-ft-fit]')) { glide(fitView(), 420); return; }
            var c = e.target.closest('.ft-card');
            if (c) { if (dragged) { e.preventDefault(); return; } pick(c.dataset.ft); }
        });
        // pan with a drag (inertia on release), pinch or wheel to zoom about the pointer, trackpad scroll to pan
        var pts = {}, last = null, dragged = false, vel = { x: 0, y: 0, t: 0 }, pinch = null;
        vw.addEventListener('pointerdown', function (e) {
            if (e.button > 0) return;
            stopAnim();
            pts[e.pointerId] = { x: e.clientX, y: e.clientY };
            var ks = Object.keys(pts);
            if (ks.length === 1) { last = { x: e.clientX, y: e.clientY, t: e.timeStamp }; dragged = false; vel = { x: 0, y: 0, t: e.timeStamp }; }
            if (ks.length === 2) { var a = pts[ks[0]], b = pts[ks[1]]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), k: TR.view.k }; dragged = true; }
        });
        vw.addEventListener('pointermove', function (e) {
            if (!pts[e.pointerId]) return;
            pts[e.pointerId] = { x: e.clientX, y: e.clientY };
            var ks = Object.keys(pts), r = vw.getBoundingClientRect();
            if (ks.length >= 2 && pinch) {
                var a = pts[ks[0]], b = pts[ks[1]], d = Math.hypot(a.x - b.x, a.y - b.y);
                var mx = (a.x + b.x) / 2 - r.left, my = (a.y + b.y) / 2 - r.top;
                zoomAt((pinch.k * d / pinch.d) / TR.view.k, mx, my);
                return;
            }
            if (!last) return;
            var dx = e.clientX - last.x, dy = e.clientY - last.y;
            if (!dragged && Math.hypot(e.clientX - (last.sx || last.x), e.clientY - (last.sy || last.y)) < 5) { last.sx = last.sx || last.x; last.sy = last.sy || last.y; return; }
            if (!dragged) { dragged = true; vw.classList.add('is-dragging'); try { vw.setPointerCapture(e.pointerId); } catch (x) {} }
            var dt = Math.max(1, e.timeStamp - last.t);
            vel = { x: 0.8 * dx / dt + 0.2 * vel.x, y: 0.8 * dy / dt + 0.2 * vel.y, t: e.timeStamp };
            setView({ x: TR.view.x + dx, y: TR.view.y + dy, k: TR.view.k });
            last = { x: e.clientX, y: e.clientY, t: e.timeStamp, sx: last.sx, sy: last.sy };
        });
        function end(e) {
            delete pts[e.pointerId];
            if (Object.keys(pts).length < 2) pinch = null;
            if (Object.keys(pts).length) return;
            vw.classList.remove('is-dragging');
            last = null;
            // a flick keeps the tree moving, slowing to a stop
            if (dragged && !reduced() && e.timeStamp - vel.t < 80 && Math.hypot(vel.x, vel.y) > 0.15) {
                var vx = vel.x * 16, vy = vel.y * 16;
                (function coast() {
                    vx *= 0.92; vy *= 0.92;
                    setView({ x: TR.view.x + vx, y: TR.view.y + vy, k: TR.view.k });
                    TR.anim = Math.hypot(vx, vy) > 0.4 ? requestAnimationFrame(coast) : null;
                })();
            }
            setTimeout(function () { dragged = false; }, 0);
        }
        vw.addEventListener('pointerup', end);
        vw.addEventListener('pointercancel', end);
        vw.addEventListener('wheel', function (e) {
            e.preventDefault();
            stopAnim();
            var r = vw.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
            var unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? r.height : 1;
            var dx = e.deltaX * unit, dy = e.deltaY * unit;
            var mouse = !e.ctrlKey && !dx && Math.abs(dy) >= 40 && Math.round(dy) === dy;
            if (e.ctrlKey || mouse) zoomAt(Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.0022)), px, py);
            else setView({ x: TR.view.x - dx, y: TR.view.y - dy, k: TR.view.k });
        }, { passive: false });
        // keys: arrows move between relatives, Enter follows, + and - zoom; the focused card is always kept in view
        el.addEventListener('keydown', function (e) {
            var c = e.target.closest && e.target.closest('.ft-card');
            if (e.key === '+' || e.key === '=') { zoomAt(1.35, null, null, 200); e.preventDefault(); return; }
            if (e.key === '-' || e.key === '_') { zoomAt(1 / 1.35, null, null, 200); e.preventDefault(); return; }
            if (c && /^Arrow/.test(e.key)) {
                var id = c.dataset.ft, L = TR.laid, n = L.nodes[id], next = null;
                if (e.key === 'ArrowUp') next = L.par[id].filter(function (q) { return L.nodes[q]; })[0];
                else if (e.key === 'ArrowDown') next = L.kids[id].filter(function (q) { return L.nodes[q]; })[0];
                else { var row = L.layers[n.L].slice().sort(function (a, b) { return L.nodes[a].x - L.nodes[b].x; }); next = row[row.indexOf(id) + (e.key === 'ArrowRight' ? 1 : -1)]; }
                if (next) { e.preventDefault(); c.tabIndex = -1; var nc = cardEl(next); nc.tabIndex = 0; nc.focus({ preventScroll: true }); keepInView(next); }
            }
            if (e.key === 'Tab') trap(e);
        });
        TR.el.addEventListener('focusin', function (e) { var c = e.target.closest && e.target.closest('.ft-card'); if (c && c.matches(':focus-visible')) keepInView(c.dataset.ft); });
        // the search inside the tree flies to a person
        var inp = $('ftSearch'), res = $('ftResults'), hits = [], act = -1;
        function draw() {
            var q = inp.value.toLowerCase().trim();
            hits = !q ? [] : Object.keys(TR.laid.nodes).filter(function (id) { return D().people[id].displayName.toLowerCase().indexOf(q) >= 0; }).slice(0, 8);
            act = hits.length ? 0 : -1;
            res.innerHTML = hits.map(function (id, i) { var p = D().people[id]; return '<li role="option" id="ftr-' + i + '" data-ftr="' + esc(id) + '" aria-selected="' + (i === act) + '">' + esc(p.displayName) + (years(p) ? ' <small>' + esc(years(p)) + '</small>' : '') + '</li>'; }).join('') ||
                (q ? '<li class="ft-none" role="presentation">' + esc(I.t('map.noOne')) + '</li>' : '');
            res.hidden = !q; inp.setAttribute('aria-expanded', q ? 'true' : 'false');
            if (act >= 0) inp.setAttribute('aria-activedescendant', 'ftr-0'); else inp.removeAttribute('aria-activedescendant');
        }
        function go(id) { res.hidden = true; inp.setAttribute('aria-expanded', 'false'); glide(centred(id, Math.max(TR.view.k, 1)), 480); setTimeout(function () { pulse(id); }, reduced() ? 0 : 420); }
        inp.addEventListener('input', draw);
        inp.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault(); if (!hits.length) return;
                act = (act + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length;
                Array.prototype.forEach.call(res.children, function (li, i) { li.setAttribute('aria-selected', i === act ? 'true' : 'false'); });
                inp.setAttribute('aria-activedescendant', 'ftr-' + act);
            } else if (e.key === 'Enter' && act >= 0) { e.preventDefault(); go(hits[act]); }
        });
        res.addEventListener('mousedown', function (e) { e.preventDefault(); });
        res.addEventListener('click', function (e) { var li = e.target.closest('[data-ftr]'); if (li) go(li.dataset.ftr); });
        window.addEventListener('resize', function () { if (TR.open) place(); });
    }
    function keepInView(id) {
        var n = TR.laid.nodes[id], v = TR.view, vs = viewSize(), m = 60;
        var x = n.x * v.k + v.x, y = n.y * v.k + v.y, w = CW * v.k, h = CH * v.k;
        if (x < m || y < m || x + w > vs.w - m || y + h > vs.h - m) glide(centred(id), 320);
    }
    function trap(e) {
        var f = Array.prototype.filter.call(TR.el.querySelectorAll('button:not([tabindex="-1"]), input, [tabindex="0"]'), function (x) { return x.offsetParent; });
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
        else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
    }

    // ================================================================== choosing someone, from anywhere
    function chosen(id) {
        var inSheet = view.sheet;
        if (inSheet) closeSheet({ picked: true, keepHistory: true });
        endSearching();
        // from the sheet, the person takes the sheet's place in the history, so Back goes to where the visitor was
        var push = !inSheet;
        if (inSheet) sheetPushed = false;
        FM.followPerson(id, { push: push });
    }

    // ================================================================== events
    $('fbPill').addEventListener('click', function () { openSheet({ focusSearch: false }); });
    $('fbWho').addEventListener('click', function () { if (phone()) openSheet(); else if (view.searching) endSearching(true); else startSearching(); });
    $('fbTree').addEventListener('click', function () { openTree(this); });
    $('fbClose').addEventListener('click', function () { closeSheet(); });
    $('fbScrim').addEventListener('click', function () { closeSheet(); });
    // the x stops following and closes the list, as the key's x always did. The cursor goes back to the search
    // without opening the list over the map: a click, typing or the down arrow opens it
    stop.addEventListener('click', function (e) { e.stopImmediatePropagation(); FM.stopFollowing(); U().closeCombo(); if (!phone()) quietFocus($('personInput')); else $('fbPill').focus(); }, true);
    $('personInput').addEventListener('click', function () { if ($('personList').hidden) U().openCombo(); });
    keyClear.addEventListener('click', function () {
        FM.clearFilters();
        var h = $('keyBody').querySelector('.fm-h'); if (h) { h.setAttribute('tabindex', '-1'); h.focus(); }
    });
    dock.addEventListener('click', function (e) {
        if (e.target.closest('#fbDockStop')) { FM.stopFollowing(); var b = $('fbDockBtn'); if (b) b.focus(); return; }
        if (e.target.closest('#fbDockBtn')) { if (view.tl) endSearching(true); else startSearching(); }
    });
    $('fbBody').addEventListener('click', function (e) {
        var t;
        if ((t = e.target.closest('[data-fb-follow]'))) { chosen(t.dataset.fbFollow); return; }
        if ((t = e.target.closest('[data-fb-walk]'))) {
            var id = t.dataset.fbWalk, from = walk.id, r = from ? relOf(from) : null;
            walkTo(id, !r ? 'side' : r.parents.indexOf(id) >= 0 ? 'up' : r.children.indexOf(id) >= 0 ? 'down' : 'side');
            return;
        }
        if (e.target.closest('[data-fb-back]')) { walkBack(); return; }
        if (e.target.closest('[data-fb-home]')) { walk.trail.push(walk.id); walk.id = null; renderBody('side'); }
    });
    // leaving the bar while changing who is followed puts the bar back as it was
    card.addEventListener('focusout', function () {
        setTimeout(function () { if (view.searching && !card.contains(document.activeElement) && !dock.contains(document.activeElement)) endSearching(); }, 160);
    });
    // Escape: the tree, then the sheet, then the search in the bar, before anything else on the page
    window.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            if (TR.open) { e.preventDefault(); e.stopImmediatePropagation(); if (!$('ftResults').hidden) { $('ftResults').hidden = true; return; } closeTree(); return; }
            if (view.sheet) { e.preventDefault(); e.stopImmediatePropagation(); if ($('personInput').value) { $('personInput').value = ''; U().openCombo(); return; } closeSheet(); return; }
            if (view.searching && (card.contains(document.activeElement) || dock.contains(document.activeElement))) { e.preventDefault(); e.stopImmediatePropagation(); endSearching(true); return; }
            if (document.activeElement === $('personInput') && !$('personList').hidden) { e.preventDefault(); e.stopImmediatePropagation(); U().closeCombo(); return; }
        }
        if (view.sheet && e.key === 'Tab') {
            var f = Array.prototype.filter.call(card.querySelectorAll('button, input, [tabindex="0"]'), function (x) { return x.offsetParent && !x.disabled; });
            if (f.length) { var first = f[0], last = f[f.length - 1]; if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); } else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); } }
        }
        // "/" opens the search from anywhere on the map
        if (e.key === '/' && !e.metaKey && !e.ctrlKey && !e.altKey && !FM.empty && !TR.open && !view.sheet) {
            var a = document.activeElement, tag = a && a.tagName;
            if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (a && a.isContentEditable)) return;
            if (document.querySelector('.fm-sv:not([hidden]), .fm-sheet:not([hidden]), .st-panel.is-open')) return;
            e.preventDefault();
            if (phone()) openSheet({ focusSearch: true });
            else if (S.person || S.mode === 'timeline') startSearching();
            else { $('personInput').focus(); }
        }
    }, true);
    // the search list grows upwards and its first rows rise in, once, as it opens
    var enterTimer = null;
    // the sheet's list shows only once something is typed; until then the shortcuts and the walk are there
    // focus that should not open the list (after the x)
    function quietFocus(el) { view.quiet = true; try { el.focus({ preventScroll: true }); } finally { view.quiet = false; } }
    function comboOpening(q) {
        if (view.quiet) return false;
        if (view.sheet) {
            var has = !!String(q || '').trim();
            bar.classList.toggle('fb-q', has);
            if (!has) { $('personList').hidden = true; $('personInput').setAttribute('aria-expanded', 'false'); return false; }
        }
        return true;
    }
    function comboOpened() {
        place();
        if (reduced() || view.sheet) return;
        var l = $('personList');
        l.classList.add('is-entering');
        clearTimeout(enterTimer); enterTimer = setTimeout(function () { l.classList.remove('is-entering'); }, 420);
    }
    function onPop() {
        if (ignorePop) { ignorePop = false; return true; }
        if (TR.open) { closeTree(); }
        if (view.sheet) { closeSheet({ fromPop: true }); return true; }
        return false;
    }
    function onPanel(open) {
        if (open && view.sheet) closeSheet({ instant: true });
        place();
    }
    function onMode() {
        if (S.mode !== 'timeline') { view.tl = false; bar.classList.remove('is-tl-open'); }
        bar.setAttribute('data-mode', S.mode);
        place();
    }
    PHONE.addListener && PHONE.addListener(function () { if (!phone() && view.sheet) closeSheet({ instant: true }); if (phone() && TR.open) closeTree(); endSearching(); place(); });
    window.addEventListener('resize', place);
    if (window.ResizeObserver) { var ro = new ResizeObserver(function () { place(); }); ro.observe($('key')); ro.observe(card); }
    document.addEventListener('fm:ready', function () {
        render(); onMode();
        // the tree is laid out while the page is idle, so it opens at once
        var idle = window.requestIdleCallback || function (f) { return setTimeout(f, 600); };
        if (!phone() && !FM.empty) idle(function () { buildTree(); }, { timeout: 3000 });
    });

    FM.follow = {
        render: render, chosen: chosen, recentIds: recentIds, comboOpening: comboOpening, comboOpened: comboOpened,
        onPop: onPop, onPanel: onPanel, onMode: onMode,
        // how much of the bottom of the map the bar covers, for the camera
        space: function () { if (bar.hidden || S.mode === 'timeline' || view.sheet) return 0; if (phone() && !$('panel').hidden) return 0; return card.offsetHeight + (phone() ? 10 : 22) + 6; },
        // for the browser checks
        openTree: function () { openTree($('fbTree')); }, closeTree: closeTree, openSheet: openSheet, closeSheet: closeSheet,
        debug: function () { return { sheet: view.sheet, searching: view.searching, tree: TR.open, built: TR.built, buildMs: TR.ms, walk: walk.id, trail: walk.trail.slice(), view: TR.view, nodes: TR.laid ? Object.keys(TR.laid.nodes).length : 0 }; },
        treeNode: function (id) { return TR.laid && TR.laid.nodes[id]; }
    };
})();
