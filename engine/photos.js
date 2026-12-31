/* @i18n photos */
/* Family site engine: the Photos page. Every picture on the site as one wall, with a search (build/photos.py makes the page).
 *
 * There are two arrangements of the same pictures: by person (the page as it is built: a picture of two people is under both)
 * and by time, whose tiles are copied from the first the first time it is asked for. A "cell" is a place on the wall, that is
 * a tile of the arrangement on show; its picture is the tile's number (data-n) in the index.
 *
 * The tiles are in the page already, in order. This script fetches one small index (photos-index.json), filters the tiles as
 * the visitor types, moves between them with the keyboard, and opens them in the archival viewer (FamilyMediaViewer, in
 * media-viewer.js), which it gives the tiles on show, in the order on show. There is no second viewer here.
 *
 * The address holds the view, so it can be shared:   #q=words&kind=photo&person=<id>&view=timeline&photo=<id>&page=<n>
 *   q, kind, person, view   replaced as they change: Back leaves the page, it does not undo the typing
 *   photo              added when a picture opens, so Back closes it; replaced while moving in the viewer
 *
 * The search: every word typed must match the beginning of a word of the picture. A word that is a name read another way
 * finds the name too (Hartly finds Hartley), with the sound-alike key and the letter distance of archive-search.js.
 * See docs/photos.md.
 */
(function () {
    'use strict';
    var doc = document, box = doc.getElementById('ph');
    if (!box) return;
    var I = window.FamilyI18n, A = window.ArchiveSearch, MV = window.FamilyMediaViewer;
    var KINDS = ['photo', 'document', 'newspaper'];
    var $ = function (s, r) { return (r || doc).querySelector(s); }, $$ = function (s, r) { return Array.prototype.slice.call((r || doc).querySelectorAll(s)); };
    var bar = $('.ph-bar', box), input = $('#ph-q'), clearBtn = $('.ph-clear', box), names = $('#ph-names'), count = $('.ph-count', box),
        none = $('.ph-none', box), chips = $$('.ph-chip', box), turns = $$('.ph-by button', box);
    var state = { q: '', kind: '', person: '' };
    var IX = null;                       // the index, once it is here
    // the arrangement on show: its groups, the strip that goes to them, its tiles (the cells) and the picture of each
    var views = {}, view = '', root, strip, sections, grids, jumps, jumpOf, tiles, num, shown = [], current = 0;
    function link(i) { return tiles[i].firstElementChild; }
    I.syncHtml();
    $$('.ph-view', box).forEach(function (r) {
        var name = r.getAttribute('data-view'), v = views[name] = { root: r, strip: $('.ph-strip[data-view=' + name + ']', box), sections: $$('.ph-group', r) };
        v.grids = v.sections.map(function (s) { return $('.ph-grid', s); });
        v.jumps = $$('.ph-jump', v.strip);
        v.jumpOf = v.sections.map(function (s) { return v.jumps.map(function (b) { return b.getAttribute('data-group'); }).indexOf(s.getAttribute('data-group')); });
    });
    var MAIN = views.people ? 'people' : 'time', TOTAL = 0;
    function turnTo(name) {
        if (!views[name]) name = MAIN;
        if (name === view) return;
        var v = views[name], was = tiles && tiles.length ? num[current] : -1;
        if (!v.tiles) {
            if (name !== MAIN) fill(v);
            v.tiles = $$('.ph-tile', v.root);
            v.num = v.tiles.map(function (t) { return +t.getAttribute('data-n'); });
            v.tiles.forEach(function (t) { t.firstElementChild.tabIndex = -1; });
            if (name === MAIN) TOTAL = v.num.reduce(function (a, n) { return Math.max(a, n + 1); }, 0);
        }
        view = name; root = v.root; strip = v.strip; sections = v.sections; grids = v.grids; jumps = v.jumps; jumpOf = v.jumpOf; tiles = v.tiles; num = v.num;
        for (var k in views) { views[k].root.hidden = views[k].strip.hidden = k !== name; }
        turns.forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-view') === name)); });
        shown = tiles.map(function (_, i) { return i; });
        current = Math.max(0, num.indexOf(was));
        marked = chosen = -1;
        shutList();
        if (all) all.parentNode.hidden = name !== 'people';
    }
    // the other arrangement, from the tiles there are: the pictures of its groups follow each other in the index
    function fill(v) {
        var one = [], from = v.sections.map(function (s) { return +s.getAttribute('data-from'); });
        views[MAIN].tiles.forEach(function (t, i) { var n = views[MAIN].num[i]; if (!one[n]) one[n] = t; });
        v.grids.forEach(function (g, k) {
            var part = doc.createDocumentFragment(), end = k + 1 < from.length ? from[k + 1] : one.length;
            for (var n = from[k]; n < end; n++) { var t = one[n].cloneNode(true); t.removeAttribute('id'); t.hidden = false; part.appendChild(t); }
            g.appendChild(part);
        });
        watchPictures($$('.ph-pic img', v.root));
    }

    // ------------------------------------------------------------------ pictures load a little before they are seen
    var loading = null;
    function load(img) { var s = img.getAttribute('data-src'); if (s) { img.removeAttribute('data-src'); img.src = s; } }
    if (window.IntersectionObserver) loading = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { loading.unobserve(e.target); load(e.target); } }); }, { rootMargin: '400px 0px' });
    function watchPictures(imgs) {
        imgs.forEach(function (img) {
            if (!img.getAttribute('data-src')) return;
            if (loading) loading.observe(img); else load(img);
        });
    }
    watchPictures($$('.ph-pic img', box));
    // paper needs every picture, not only the ones on screen
    window.addEventListener('beforeprint', function () { $$('.ph-pic img', root).forEach(load); });

    // ------------------------------------------------------------------ room for the groups that are not drawn yet (content-visibility)
    // The height of a group is worked out from the shapes of its pictures, so the scroll bar is right before anything is drawn.
    function px(name) { return parseFloat(getComputedStyle(box).getPropertyValue(name)) || 0; }
    function measure() {
        var w = box.clientWidth, h = px('--ph-row-px'), phone = w < 640;
        if (phone) h = w * 0.33;
        box.style.setProperty('--ph-bar-h', bar.offsetHeight + 'px');
        var gap = px('--ph-gap');
        sections.forEach(function (s, k) {
            if (s.hidden) return;
            var need = parseFloat(s.style.getPropertyValue('--sum')) * h + parseFloat(s.style.getPropertyValue('--n')) * gap, one = need <= w;
            var rows = one ? 1 : Math.ceil(need / (w * 0.88));
            grids[k].style.containIntrinsicSize = 'auto ' + Math.round(one ? need : w) + 'px auto ' + Math.round(rows * (h * (one ? 1 : 1.14) + 62)) + 'px';
        });
    }
    window.addEventListener('resize', measure);
    if (window.ResizeObserver) new ResizeObserver(function () { box.style.setProperty('--ph-bar-h', bar.offsetHeight + 'px'); }).observe(bar);

    // ------------------------------------------------------------------ words: the same rule as fold() in build/photos.py
    var LETTERS = { 'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ø': 'o', 'ł': 'l', 'đ': 'd', 'þ': 'th', 'ı': 'i' };
    function words(s) { return A.norm(String(s || '').toLowerCase().replace(/[ßæœøłđþı]/g, function (c) { return LETTERS[c]; })).split(' ').filter(Boolean); }

    // the index, turned round once: each word and the pictures that have it
    function prepare(d) {
        var post = Object.create(null), nameSet = Object.create(null);
        d.people.forEach(function (p) { p.words = p.w ? p.w.split(' ') : []; p.count = 0; p.words.forEach(function (w) { if (w.length > 2) nameSet[w] = 1; }); });
        d.items.forEach(function (it, i) {
            var add = function (w) { var l = post[w]; if (!l) post[w] = [i]; else if (l[l.length - 1] !== i) l.push(i); };
            it.w.split(' ').forEach(add);
            (it.p || []).forEach(function (k) { d.people[k].count++; d.people[k].words.forEach(add); });
            (it.s || []).forEach(function (pg) { pg.w.split(' ').forEach(add); });
        });
        delete post[''];
        var by = Object.create(null);
        d.items.forEach(function (it, i) { by[it.i] = { i: i }; });
        d.items.forEach(function (it, i) {
            (it.o || []).forEach(function (id) { if (!by[id]) by[id] = { i: i }; });
            (it.s || []).forEach(function (pg, k) { if (!by[pg.i]) by[pg.i] = { i: i, page: k + 1 }; });
        });
        return { d: d, post: post, vocab: Object.keys(post).sort(), names: Object.keys(nameSet).map(function (n) { return { n: n, key: A.soundKey(n) }; }), by: by, cache: {} };
    }
    function from(vocab, w) { var a = 0, b = vocab.length; while (a < b) { var m = (a + b) >> 1; if (vocab[m] < w) a = m + 1; else b = m; } return a; }
    // the words of the index one typed word stands for: the ones it begins, and the names it may be a spelling of
    function meant(w) {
        if (IX.cache[w]) return IX.cache[w];
        var out = Object.create(null), any = false, i;
        for (i = from(IX.vocab, w); i < IX.vocab.length && IX.vocab[i].lastIndexOf(w, 0) === 0; i++) { out[IX.vocab[i]] = 1; any = true; }
        if (w.length > 3 && !/\d/.test(w)) {
            var key = A.soundKey(w);
            IX.names.forEach(function (x) {
                var n = x.n;
                if (out[n]) return;
                var same = key === x.key, d;
                if (any) { if (same && n.length > 4 && Math.abs(n.length - w.length) <= 2 && A.lev(w, n) <= 2) out[n] = 1; return; }
                // nothing begins with the word: it is read more freely, as Stuart reads a misspelt name
                if (same && n.length > 4 || key.length > 3 && x.key.lastIndexOf(key, 0) === 0) { out[n] = 1; return; }
                if (Math.abs(n.length - w.length) > 2) return;
                d = A.lev(w, n);
                if (n.length > 3 && d <= 1 || n.length > 5 && d <= 2 && n[0] === w[0]) out[n] = 1;
            });
        }
        return (IX.cache[w] = out);
    }
    function matching(q, person) {
        var n = IX.d.items.length, ok = new Uint8Array(n).fill(1), pk = -1;
        if (person) {
            IX.d.people.forEach(function (p, k) { if (p.i === person) pk = k; });
            IX.d.items.forEach(function (it, i) { if (!it.p || it.p.indexOf(pk) < 0) ok[i] = 0; });
        }
        words(q).forEach(function (w) {
            var hit = new Uint8Array(n), m = meant(w);
            for (var k in m) { var l = IX.post[k]; if (l) for (var j = 0; j < l.length; j++) hit[l[j]] = 1; }
            for (var i = 0; i < n; i++) ok[i] &= hit[i];
        });
        return ok;
    }

    // the people a search names: those with every typed word that is part of anybody's name. Nobody when no word is one.
    function namesakes(q) {
        var ms = words(q).map(meant).filter(function (m) { return IX.d.people.some(function (p) { return p.words.some(function (w) { return m[w]; }); }); });
        return !ms.length ? [] : IX.d.people.filter(function (p) { return ms.every(function (m) { return p.words.some(function (w) { return m[w]; }); }); }).map(function (p) { return p.i; });
    }
    function theirs(it, ids) { return (it.p || []).some(function (k) { return ids.indexOf(IX.d.people[k].i) >= 0; }); }

    // ------------------------------------------------------------------ the filter
    function filtered() { return !!(state.kind || state.person || words(state.q).length); }
    function apply() {
        if (!IX) return;
        var ok = matching(state.q, state.person), items = IX.d.items, per = [0, 0, 0], total = 0, i;
        for (i = 0; i < ok.length; i++) if (ok[i]) { per[items[i].k]++; total++; }
        var k = KINDS.indexOf(state.kind);
        if (k >= 0 && !per[k]) { state.kind = ''; k = -1; }          // its chip is about to go: show the kinds there are
        chips.forEach(function (c) {
            var ck = KINDS.indexOf(c.getAttribute('data-kind')), n = ck < 0 ? total : per[ck];
            $('.ph-n', c).textContent = I.number(n);
            c.hidden = ck >= 0 && !n;
            c.setAttribute('aria-pressed', String(ck === k));
        });
        // a name in the search shows the people it is the name of, and not everyone they were pictured with
        var only = view === 'people' && (state.person ? [state.person] : namesakes(state.q)), pictures = 0, people = 0, seen = [];
        shown = [];
        i = 0;
        var strips = jumps.map(function () { return false; });
        sections.forEach(function (s, g) {
            var kids = grids[g].children, here = 0, sum = 0, id = s.getAttribute('data-person'), out = only && only.length && id !== null && only.indexOf(id) < 0;
            for (var c = 0; c < kids.length; c++, i++) {
                var n = num[i], on = !!ok[n] && (k < 0 || items[n].k === k) && !(out && theirs(items[n], only));
                if (kids[c].hidden === on) kids[c].hidden = !on;
                if (on) { here++; shown.push(i); if (!seen[n]) { seen[n] = 1; pictures++; } sum += Math.max(0.45, Math.min(3.2, parseFloat(kids[c].style.getPropertyValue('--r')))); }
            }
            s.style.setProperty('--sum', sum.toFixed(2));
            s.style.setProperty('--n', here);
            s.classList.toggle('is-one', here === 1);
            if (s.hidden === !!here) s.hidden = !here;
            if (here) { strips[jumpOf[g]] = true; if (id !== null) people++; }
            $('.ph-n', s).textContent = I.number(here);
        });
        jumps.forEach(function (b, j) { b.hidden = !strips[j]; });
        var some = filtered();
        count.removeAttribute('data-label-' + I.lang);
        count.textContent = some ? I.n('photos.found', pictures, { total: I.number(TOTAL) }) : I.n('photos.count', TOTAL);
        if (people) count.textContent = I.n('photos.people', people) + ' · ' + count.textContent;
        clearBtn.hidden = !(state.person || input.value);
        none.hidden = !!shown.length;
        if (!shown.length) $('p', none).textContent = input.value.trim() ? I.t('photos.none', { q: input.value.trim() }) : I.t('photos.noneHere');
        rove(shown.indexOf(current) >= 0 ? current : shown[0]);
        measure();
        mark();
    }
    function change(part, quiet) {
        for (var k in part) state[k] = part[k];
        apply();
        if (!quiet) later();
    }
    function clear() {
        input.value = '';
        shut();
        change({ q: '', person: '', kind: '' });
    }

    // ------------------------------------------------------------------ the address
    function hash(photo, page) {
        var out = [];
        [['q', state.person ? '' : state.q.trim()], ['kind', state.kind], ['person', state.person], ['view', view === MAIN ? '' : 'timeline'], ['photo', photo], ['page', photo && page > 1 ? page : '']].forEach(function (x) {
            if (x[1]) out.push(x[0] + '=' + encodeURIComponent(x[1]).replace(/%20/g, '+'));
        });
        return out.length ? '#' + out.join('&') : '';
    }
    function here(h) { return location.pathname + location.search + h; }
    function read() {
        var p = new URLSearchParams(location.hash.slice(1));
        return { q: p.get('q') || '', kind: KINDS.indexOf(p.get('kind')) >= 0 ? p.get('kind') : '', person: p.get('person') || '', view: p.get('view') === 'timeline' ? 'time' : MAIN, photo: p.get('photo') || '', page: +p.get('page') || 0 };
    }
    // a browser allows only so many changes of address a minute, so typing is written down when it pauses
    var timer = null;
    function flush() { if (timer) { clearTimeout(timer); timer = null; if (!V.on) history.replaceState(history.state, '', here(hash())); } }
    function later() { if (timer) clearTimeout(timer); timer = setTimeout(flush, 180); }
    function take(h) {
        var who = h.person && IX.d.people.filter(function (p) { return p.i === h.person; })[0];
        state = { q: who ? '' : h.q, kind: h.kind, person: who ? h.person : '' };
        input.value = who ? who.n : h.q;
        turnTo(h.view);
    }

    // ------------------------------------------------------------------ the search box and the names under it
    var list = [], at = -1;
    function suggest() {
        var ws = words(input.value);
        list = [];
        if (IX && ws.length && !state.person) {
            var ms = ws.map(meant), whole = words(input.value).join(' ');
            list = IX.d.people.filter(function (p) {
                return p.count && p.words.length && ms.every(function (m) { return p.words.some(function (w) { return m[w]; }); });
            }).map(function (p) {
                var exact = ws.every(function (w) { return p.words.some(function (x) { return x.lastIndexOf(w, 0) === 0; }); });
                return { p: p, s: (words(p.n).join(' ').lastIndexOf(whole, 0) === 0 ? 2000 : exact ? 1000 : 0) + p.count };
            }).sort(function (a, b) { return b.s - a.s || (a.p.n < b.p.n ? -1 : 1); }).slice(0, 6).map(function (x) { return x.p; });
        }
        at = -1;
        input.removeAttribute('aria-activedescendant');
        names.textContent = '';
        list.forEach(function (p, i) {
            var li = doc.createElement('li'), n = doc.createElement('span'), m = doc.createElement('span');
            li.id = 'ph-name-' + i; li.setAttribute('role', 'option'); li.setAttribute('aria-selected', 'false'); li.setAttribute('data-n', i);
            n.textContent = p.n; m.className = 'ph-name-more';
            m.textContent = [p.l ? p.l.join('-').replace(/^-|-$/g, '') : '', I.n('photos.count', p.count)].filter(Boolean).join(' · ');
            li.appendChild(n); li.appendChild(m); names.appendChild(li);
        });
        names.hidden = !list.length;
        input.setAttribute('aria-expanded', String(!!list.length));
    }
    function shut() { list = []; at = -1; names.hidden = true; names.textContent = ''; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }
    function pickName(i) { var p = list[i]; if (!p) return; input.value = p.n; shut(); change({ person: p.i, q: '' }); }
    function mover(step) {
        var o = names.children;
        if (at >= 0) o[at].setAttribute('aria-selected', 'false');
        at = at + step; if (at >= o.length) at = 0; if (at < 0) at = o.length - 1;
        o[at].setAttribute('aria-selected', 'true');
        input.setAttribute('aria-activedescendant', o[at].id);
        o[at].scrollIntoView({ block: 'nearest' });
    }
    input.addEventListener('input', function () { change({ q: input.value, person: '' }); suggest(); });
    input.addEventListener('keydown', function (e) {
        if (e.isComposing) return;
        if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && list.length) { e.preventDefault(); mover(e.key === 'ArrowDown' ? 1 : -1); }
        else if (e.key === 'Enter') { e.preventDefault(); if (at >= 0) pickName(at); else { shut(); flush(); } }
        else if (e.key === 'Escape') { e.preventDefault(); clear(); }
    });
    input.addEventListener('blur', function () { setTimeout(shut, 120); });
    names.addEventListener('pointerdown', function (e) { e.preventDefault(); });          // the box keeps the focus
    names.addEventListener('click', function (e) { var li = e.target.closest('[data-n]'); if (li) pickName(+li.getAttribute('data-n')); });
    clearBtn.addEventListener('click', function () { clear(); input.focus(); });
    $('.ph-again', none).addEventListener('click', function () { clear(); input.focus(); });
    chips.forEach(function (c) { c.addEventListener('click', function () { change({ kind: c.getAttribute('data-kind') }); }); });

    // ------------------------------------------------------------------ the strip of decades or families
    function top() { return bar.getBoundingClientRect().bottom; }
    // At once, not a long glide past hundreds of pictures. The groups near the new place take their real height as they are drawn,
    // so the heading is held where it belongs for a moment, unless the visitor scrolls on.
    var holding = 0, chosen, chosenY = 0;           // the group gone to is marked until the page is scrolled, however short it is
    ['wheel', 'touchstart', 'keydown', 'pointerdown'].forEach(function (n) { window.addEventListener(n, function () { holding = 0; }, { passive: true }); });
    function jump(g, frames) {
        var by = sections[g].getBoundingClientRect().top - top() + 1, me = holding = Date.now() + Math.random();
        if (Math.abs(by) > 1) window.scrollBy({ top: by, behavior: 'instant' });
        chosen = g; chosenY = window.scrollY;
        if (frames) requestAnimationFrame(function () { if (holding === me) jump(g, frames - 1); });
        else mark();
    }
    function land(g) {
        jump(g, 24);
        $$('.is-here', box).forEach(function (h) { h.classList.remove('is-here'); });
        var h = $('.ph-h', sections[g]);
        h.classList.add('is-here');                    // two people can be side by side, so the one gone to is marked
        h.focus({ preventScroll: true });
    }
    $$('.ph-strip', box).forEach(function (r) {
        r.addEventListener('click', function (e) {
            var j = jumps.indexOf(e.target.closest('.ph-jump')), g = 0;
            if (j < 0) return;
            while (g < sections.length && (jumpOf[g] !== j || sections[g].hidden)) g++;
            if (sections[g]) land(g);
        });
    });
    // everyone on the page, in a list that opens under the bar
    var all = $('.ph-all', box), roll = $('.ph-people', box);
    function shutList() { if (roll && !roll.hidden) { roll.hidden = true; all.setAttribute('aria-expanded', 'false'); } }
    function openList() {
        roll.textContent = '';
        var last = null, part = null;
        sections.forEach(function (s, g) {
            if (s.hidden) return;
            var word = jumps[jumpOf[g]].textContent;
            if (word !== last || !part) { part = doc.createElement('div'); part.className = 'ph-family'; roll.appendChild(part); last = word; }
            var b = doc.createElement('button'), n = doc.createElement('span'), m = doc.createElement('span'), life = $('.ph-life', s);
            b.type = 'button'; b.setAttribute('data-g', g);
            n.textContent = $('.ph-h span', s).textContent; m.className = 'ph-name-more'; m.textContent = [life ? life.textContent : '', $('.ph-h .ph-n', s).textContent].filter(Boolean).join(' · ');
            b.appendChild(n); b.appendChild(doc.createTextNode(' ')); b.appendChild(m); part.appendChild(b);
        });
        roll.hidden = false;
        all.setAttribute('aria-expanded', 'true');
        roll.scrollTop = 0;
        var first = $('button', roll);
        if (first) first.focus({ preventScroll: true });
    }
    if (all) {
        all.addEventListener('click', function () { if (roll.hidden) openList(); else shutList(); });
        roll.addEventListener('click', function (e) { var b = e.target.closest('[data-g]'); if (b) { shutList(); land(+b.getAttribute('data-g')); } });
        roll.addEventListener('keydown', function (e) {
            var bs = $$('button', roll), at_ = bs.indexOf(doc.activeElement), to = e.key === 'ArrowDown' ? at_ + 1 : e.key === 'ArrowUp' ? at_ - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? bs.length - 1 : -2;
            if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); shutList(); all.focus(); }
            else if (to > -2) { e.preventDefault(); if (bs[to]) bs[to].focus(); }
        });
        doc.addEventListener('pointerdown', function (e) { if (!roll.contains(e.target) && !all.contains(e.target)) shutList(); });
    }
    turns.forEach(function (b) {
        b.addEventListener('click', function () {
            if (b.getAttribute('data-view') === view) return;
            turnTo(b.getAttribute('data-view'));
            if (IX) { apply(); later(); } else { rove(current); measure(); mark(); }
            var up = root.getBoundingClientRect().top - top();
            if (up < 0) window.scrollBy({ top: up, behavior: 'instant' });       // from its start
            mark();
        });
    });
    var marked, waiting = false;
    function mark() {
        waiting = false;
        var line = top() + 40, now = -1, end = window.innerHeight + window.scrollY >= doc.documentElement.scrollHeight - 2 && window.scrollY > 0;
        if (chosen >= 0 && (sections[chosen].hidden || Math.abs(window.scrollY - chosenY) > 40)) chosen = -1;
        var low = -1e9;
        for (var g = 0; g < sections.length; g++) {
            if (sections[g].hidden) continue;
            var r = sections[g].getBoundingClientRect();
            if (now >= 0 && !end && r.top > line) break;
            if (now < 0 || end || r.bottom > low + 2) { now = g; low = r.bottom; }          // the first of the people side by side
        }
        now = jumpOf[chosen >= 0 ? chosen : now];
        if (now === marked) return;
        if (jumps[marked]) jumps[marked].removeAttribute('aria-current');
        marked = now;
        if (!jumps[now]) return;
        jumps[now].setAttribute('aria-current', 'true');
        var b = jumps[now];
        strip.scrollLeft = b.offsetLeft - strip.offsetLeft - (strip.clientWidth - b.offsetWidth) / 2;      // the strip only: the page stays where it is
    }
    window.addEventListener('scroll', function () { if (!waiting) { waiting = true; requestAnimationFrame(mark); } }, { passive: true });

    // ------------------------------------------------------------------ the keyboard on the wall: one tile takes the Tab key, the arrows move
    function rove(i) {
        if (tiles[current]) link(current).tabIndex = -1;
        if (i === undefined) return;
        current = i;
        link(i).tabIndex = 0;
    }
    function go(i) { rove(i); link(i).focus({ preventScroll: true }); see(i); }
    // brought into view between the bar and the bottom of the window, and not moved at all when it is there already.
    // Groups above it may take their real height only now that they are drawn, so it is looked at again when they have.
    function see(i, again) {
        var r = tiles[i].getBoundingClientRect(), t = top() + 48, b = window.innerHeight - 12, by = 0;
        if (r.top < t || r.height > b - t) by = r.top - t; else if (r.bottom > b) by = r.bottom - b;
        if (Math.abs(by) > 1) window.scrollBy({ top: by, behavior: 'instant' });
        if ((again || 0) < 3) requestAnimationFrame(function () { if (current === i) see(i, (again || 0) + 1); });
    }
    function rowStep(pos, dir) {
        var from_ = tiles[shown[pos]].getBoundingClientRect(), mid = from_.left + from_.width / 2, best = -1, far = 1e9, row = null;
        for (var p = pos + dir; p >= 0 && p < shown.length; p += dir) {
            var r = tiles[shown[p]].getBoundingClientRect();
            if (Math.abs(r.top - from_.top) < 2) continue;
            if (row === null) row = r.top;
            if (Math.abs(r.top - row) > 2) break;
            var d = Math.abs(r.left + r.width / 2 - mid);
            if (d < far) { far = d; best = p; }
        }
        return best;
    }
    box.addEventListener('focusin', function (e) { var t = e.target.closest('.ph-tile'); if (t) { var i = tiles.indexOf(t); if (i !== current) rove(i); } });
    box.addEventListener('keydown', function (e) {
        var t = e.target.closest && e.target.closest('.ph-tile');
        if (!t || e.altKey || e.ctrlKey || e.metaKey) return;
        var pos = shown.indexOf(tiles.indexOf(t)), to = -1;
        if (e.key === 'ArrowRight') to = pos + 1;
        else if (e.key === 'ArrowLeft') to = pos - 1;
        else if (e.key === 'ArrowDown') to = rowStep(pos, 1);
        else if (e.key === 'ArrowUp') to = rowStep(pos, -1);
        else if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); if (!e.repeat) openAt(shown[pos]); return; }
        else return;
        e.preventDefault();
        if (to >= 0 && to < shown.length) go(shown[to]);
    });
    doc.addEventListener('keydown', function (e) {
        if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || V.on) return;
        var t = e.target, typing = t && t.closest && t.closest('input, textarea, select, [contenteditable], .st-panel, [role=dialog]');
        if (typing) return;
        if (e.key === '/') { e.preventDefault(); input.focus(); input.select(); }
        else if (e.key === 'Escape' && filtered() && !doc.querySelector('.st-panel:not([hidden])')) { clear(); if (box.contains(t) && shown.length) see(current); }
    });

    // ------------------------------------------------------------------ the viewer
    // V.map: which tile, and which page of it, each picture in the viewer is. A document opened from the wall is there page by page;
    // a document only passed on the way to another picture is its first page.
    var V = { on: false, map: [], at: 0, pushed: false, popping: false, watched: false };
    function item(it, pg) {
        var x = pg || it, o = { file: x.f, thumb: x.g || x.f, alt: x.a || x.t || it.t };
        for (var k in it) if (/^t(_[a-z]{2})?$/.test(k)) o['title' + k.slice(1)] = it[k];
        if (pg) {
            var n = it.s.indexOf(pg) + 1;
            o = { file: pg.f, thumb: pg.g || pg.f, alt: o.alt, title: I.pick(o, 'title') + ' · ' + I.t('photos.pageOf', { n: I.number(n), total: I.number(it.s.length) }), caption: pg.c || (pg.t !== it.t ? pg.t : '') };
        } else if (it.s) {
            o.title = I.pick(o, 'title') + ' · ' + I.t('photos.pages', { n: I.number(it.s.length) });
            delete o['title_' + I.lang];
        }
        if (it.c && !pg) o.caption = it.c;
        if (it.d) o.pdf = it.d;
        if (it.r) o.original = it.r;
        if (it.y) o.date = it.y;
        if (it.pp && it.p) o.people = it.p.map(function (k) { var p = IX.d.people[k]; return p.l ? { id: p.i, name: p.n, born: p.l[0], died: p.l[1] } : { id: p.i, name: p.n, living: true }; });
        return o;
    }
    // the first page that has every word typed, for a document found by what one of its pages says
    function pageFor(it) {
        var ws = words(state.q);
        if (!it.s || !ws.length) return 1;
        for (var k = 0; k < it.s.length; k++) {
            var have = ' ' + it.s[k].w + ' ';
            if (ws.every(function (w) { for (var m in meant(w)) if (have.indexOf(' ' + m + ' ') >= 0) return true; return false; })) return k + 1;
        }
        return 1;
    }
    // how: 'push' (a new step for Back), 'keep' (the address is right already)
    function openAt(i, page, how) {
        if (!IX) return;
        var it = IX.d.items[num[i]], items = [], start = 0, run = [];
        flush();
        page = it.s ? Math.max(1, Math.min(it.s.length, page || pageFor(it))) : 0;
        V.map = [];
        // one picture under several people who follow each other on the wall is passed once
        shown.forEach(function (c) {
            if (run.length && num[run[run.length - 1]] === num[c]) { if (c === i) run[run.length - 1] = c; }
            else run.push(c);
        });
        run.forEach(function (k) {
            var x = IX.d.items[num[k]];
            if (k === i && x.s) x.s.forEach(function (pg, n) { if (n + 1 === page) start = items.length; items.push(item(x, pg)); V.map.push({ i: k, page: n + 1 }); });
            else { if (k === i) start = items.length; items.push(item(x)); V.map.push({ i: k, page: 0 }); }
        });
        rove(i);
        V.at = start;
        V.on = true;
        history.scrollRestoration = 'manual';          // the wall stays where it is while the viewer is over it
        if (how !== 'keep') { history.pushState({ ph: 1 }, '', here(hash(it.i, page))); V.pushed = true; }
        MV.open(items, start, { opener: link(i) });
        watch();
    }
    // the viewer says nothing when it moves or closes, so its own markup is watched: the picture marked in its strip, and whether it is hidden
    function watch() {
        if (V.watched) return;
        var root = doc.getElementById('lightbox');
        if (!root) return;
        V.watched = true;
        var strip = $('#lbStrip', root);
        new MutationObserver(function () {
            if (!V.on) return;
            var b = $('[aria-current=true]', strip), k = b ? +b.getAttribute('data-i') : 0, m = V.map[k];
            if (!m || k === V.at) return;
            V.at = k;
            history.replaceState(history.state, '', here(hash(IX.d.items[num[m.i]].i, m.page)));
        }).observe($('.mv-count', root), { childList: true, characterData: true, subtree: true });
        new MutationObserver(function () { if (root.hidden && V.on) closed(); }).observe(root, { attributes: true, attributeFilter: ['hidden'] });
    }
    function closed() {
        var m = V.map[V.at];
        V.on = false;
        if (m) go(m.i);
        if (V.popping) { V.popping = false; settle(); return; }
        if (V.pushed) { V.pushed = false; V.back = true; history.back(); }
        else { history.replaceState(null, '', here(hash())); settle(); }
    }
    function settle() { history.scrollRestoration = 'auto'; }
    window.addEventListener('popstate', function () {
        if (!IX) return;
        if (V.back) { V.back = false; settle(); return; }             // the step our own closing took
        var h = read();
        if (V.on) {
            if (!h.photo) { V.popping = true; V.pushed = false; MV.close(); }
            else { V.on = V.pushed = false; MV.close(); follow(h); }          // another picture's address, typed over this one
            return;
        }
        take(h); apply();
        if (h.photo) follow(h);
    });
    // a link to one picture: opened over the wall it is on. When the filter in the same link hides it, the filter goes.
    function follow(h) {
        var f = IX.by[h.photo];
        if (!f) { history.replaceState(null, '', here(hash())); return; }
        var cell = function () { return shown.indexOf(current) >= 0 && num[current] === f.i ? current : shown.filter(function (c) { return num[c] === f.i; })[0]; };
        if (cell() === undefined) { state = { q: '', kind: '', person: '' }; input.value = ''; apply(); }
        var at_ = cell();
        V.pushed = !!(history.state && history.state.ph);
        if (!V.pushed) history.replaceState(null, '', here(hash()));  // Back closes the picture and stays on the page
        see(at_);
        openAt(at_, h.page || f.page, V.pushed ? 'keep' : 'push');
    }
    box.addEventListener('click', function (e) {
        var a = e.target.closest('.ph-tile a');
        if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;       // a new tab, as any link
        e.preventDefault();
        openAt(tiles.indexOf(a.parentNode));
    });

    // ------------------------------------------------------------------ start
    turnTo(MAIN);
    turnTo(read().view);              // before the first picture is asked for
    rove(0);
    measure();
    mark();
    fetch(box.getAttribute('data-index'), { credentials: 'same-origin' }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        IX = prepare(d);
        var h = read();
        if (input.value && !h.q && !h.person) h.q = input.value;           // typed before the index was here
        take(h); apply();
        box.setAttribute('data-ready', '1');
        if (h.photo) follow(h);
    }).catch(function (e) {
        count.textContent = I.t('photos.failed');
        if (window.console) console.error(e);
    });
})();
