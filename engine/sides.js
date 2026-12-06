/* @i18n side */
/* =====================================================================
   FAMILY SITE ENGINE: SHOW SIDE
   ---------------------------------------------------------------------
   One optional choice, "Show side", shared by the family tree, the family map and the Discovery Timeline:
   the visitor picks one side of the family and each page shows only the people on it. Sent to a page only
   when the site sets sides.enabled (docs/sides.md). This file is the one place that says who is on a side,
   which sides are offered, and what is chosen. The pages ask it and draw their own way.

   A side is worked out from parents, children and partners, never from a surname or a family line:
     blood       the side's root, every ancestor of the root, and every descendant of any of them
     married in  a husband, wife or partner of someone on the side (sides.marriedIn, default true)
     include     people the site always puts on the side; exclude: people it never does
   Someone reached from two sides is on both. Someone reached from none is shown only under All.

   Which sides are offered:
     - the site's own sides (sides.list, or the one-root entries of map.families when the list is empty);
     - when the visitor has said who they are, or a "Relationships to" person is saved: that person's
       father's side and mother's side, before the site's own. One that holds the same people as one of
       the site's sides takes its place, so the address keeps the site's id.
   The person is read through FamilyKinship.viewpoint, as the tree and the map do. Their id is never
   written to the address or to storage here.

   The choice: ?side=<id> in the address wins, then localStorage "fse-side.v1:<site path>". A choice is
   written to both. An id that is not offered (any more) means All, quietly.

     var SD = FamilySides.start({ page: 'tree', people: people, meta: meta });   // null when off for the page
     SD.ids()            the people of the chosen side { id: true }, or null for All
     SD.has(id)          is this person showing
     SD.set(id, info)    choose a side (null for All); info.notice is said in the chip
     SD.onChange(fn)     called after the choice, or the people behind it, changed
   No dependencies beyond kinship.js (who is on the tree, and the viewpoint).
   ===================================================================== */
(function () {
    'use strict';
    var I = window.FamilyI18n;
    var SITE = window.FamilySite || {};
    var CFG = SITE.sides || null;
    var PAGES = (CFG && CFG.pages) || ['tree', 'map', 'timeline'];
    var PARAM = 'side';
    // the same scoping as fse-prefs.v1 and fs.visitor.v1: two sites at one address keep their own choice
    var ROOT = '/';
    try { var me = document.currentScript; if (me && me.src) ROOT = new URL('../../', me.src).pathname; } catch (_) {}
    var KEY = 'fse-side.v1:' + ROOT;

    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
    function idOf(r) { return typeof r === 'string' ? r : r && r.id; }
    function size(set) { return Object.keys(set).length; }
    function same(a, b) { var ka = Object.keys(a); return ka.length === size(b) && ka.every(function (k) { return b[k]; }); }
    function enabled(page) { return !!(CFG && CFG.enabled) && PAGES.indexOf(page) >= 0; }

    // ---------------------------------------------------------------- who is on a side
    // people: the people the page shows (after FamilyKinship.pruneHidden), so a hidden region is on no side and in no count
    function family(people) {
        var by = {}, kids = {};
        people.forEach(function (p) { by[p.id] = p; });
        function refs(p, k) { return (p[k] || []).map(idOf).filter(function (id) { return id && by[id]; }); }
        // a child is whoever a person lists as a child, and whoever lists that person as a parent
        people.forEach(function (p) {
            refs(p, 'children').forEach(function (c) { (kids[p.id] = kids[p.id] || {})[c] = true; });
            refs(p, 'parents').forEach(function (par) { (kids[par] = kids[par] || {})[p.id] = true; });
        });
        function blood(roots) {
            var up = {}, q = roots.filter(function (id) { return by[id]; });
            while (q.length) { var id = q.shift(); if (up[id]) continue; up[id] = true; refs(by[id], 'parents').forEach(function (x) { q.push(x); }); }
            var out = {}; q = Object.keys(up);
            while (q.length) { var d = q.shift(); if (out[d]) continue; out[d] = true; Object.keys(kids[d] || {}).forEach(function (x) { q.push(x); }); }
            return out;
        }
        function side(roots, opts) {
            opts = opts || {};
            var set = blood(roots || []);
            if (opts.marriedIn !== false) Object.keys(set).forEach(function (id) { refs(by[id], 'spouses').forEach(function (s) { set[s] = true; }); });
            (opts.include || []).forEach(function (id) { if (by[id]) set[id] = true; });
            (opts.exclude || []).forEach(function (id) { delete set[id]; });
            return set;
        }
        return { by: by, refs: refs, side: side, total: people.length };
    }

    // the site's own sides: sides.list, or the one-root entries of map.families (never the one called "both")
    function configured(cfg, families) {
        var list = (cfg.list || []).filter(function (s) { return s && s.id; });
        if (list.length) return list.map(function (s) { return { id: s.id, label: s.label || s.id, option: s.label || s.id, roots: s.roots || [], include: s.include || [], exclude: s.exclude || [] }; });
        return (families || []).filter(function (f) { return f && f.id && f.id !== 'both' && (f.roots || []).length === 1; })
            .map(function (f) { return { id: f.id, label: f.label || f.id, option: f.option || f.label || f.id, roots: f.roots, include: [], exclude: [] }; });
    }

    // Everything that is offered, in order. vp: { id, me, chosen } or null.
    //   me      the visitor said this is who they are ("My father's side")
    //   chosen  a person was chosen (the visitor, or a saved "Relationships to"); not just the tree's root person
    function compute(people, cfg, families, vp, names) {
        var F = family(people), opts = { marriedIn: cfg.marriedIn };
        var base = configured(cfg, families).map(function (s) {
            return { id: s.id, kind: 'site', label: s.label, option: s.option, roots: s.roots.filter(function (r) { return F.by[r]; }),
                     set: F.side(s.roots, { marriedIn: cfg.marriedIn, include: s.include, exclude: s.exclude }) };
        });
        var own = [];
        var isRoot = vp && base.some(function (s) { return s.roots.indexOf(vp.id) >= 0; });
        if (vp && F.by[vp.id] && !isRoot && (vp.chosen || !base.length)) {
            var parents = F.refs(F.by[vp.id], 'parents'), father = null, mother = null;
            parents.forEach(function (pid) {
                var sex = F.by[pid].sex, kind = sex === 'M' && !father ? 'father' : sex === 'F' && !mother ? 'mother' : 'parent';
                if (kind === 'father') father = pid; if (kind === 'mother') mother = pid;
                var n = own.filter(function (o) { return o.kind === 'parent'; }).length + 1;
                own.push({ id: kind === 'parent' ? 'my-parent' + n : 'my-' + kind, kind: kind, parent: pid, roots: [pid], set: F.side([pid], opts) });
            });
            // both parents hold the same people (neither has anyone further back): the two tell nothing apart
            if (own.length > 1 && own.every(function (o) { return same(o.set, own[0].set); })) own = [];
            own.forEach(function (o) {
                var who = names(F.by[vp.id]), par = names(F.by[o.parent]);
                o.label = o.option = o.kind === 'parent' ? I.t('side.ofPerson', { poss: par.poss, name: par.name })
                    : vp.me ? I.t(o.kind === 'father' ? 'side.myFather' : 'side.myMother')
                    : I.t(o.kind === 'father' ? 'side.theirFather' : 'side.theirMother', { poss: who.poss, name: who.name });
            });
        }
        var out = [], taken = {};
        own.forEach(function (o) {
            // the same people as one of the site's sides: one choice, under the site's id
            var twin = base.filter(function (b) { return !taken[b.id] && same(b.set, o.set); })[0];
            if (twin) { o.id = twin.id; o.roots = twin.roots; taken[twin.id] = true; }
            out.push(o);
        });
        base.forEach(function (b) { if (!taken[b.id]) out.push(b); });
        var seen = {};
        return {
            total: F.total,
            options: out.filter(function (o) {
                o.count = size(o.set);
                // nobody on it, everybody on it (that is All), or the same people as a choice already listed
                if (!o.count || o.count === F.total || seen[o.id]) return false;
                if (out.some(function (x) { return x !== o && out.indexOf(x) < out.indexOf(o) && same(x.set, o.set); })) return false;
                seen[o.id] = true;
                return true;
            })
        };
    }

    // ---------------------------------------------------------------- the page's instance
    function start(o) {
        o = o || {};
        if (!enabled(o.page)) return null;
        var cfg = I.localize(JSON.parse(JSON.stringify(CFG)), { dates: false });
        var families = I.localize(JSON.parse(JSON.stringify((SITE.map || {}).families || [])), { dates: false });
        var meta = o.meta || {};
        var people = o.people || [], by = {};
        people.forEach(function (p) { by[p.id] = p; });
        var K = window.FamilyKinship, kin = K ? K.create({ people: people, byId: by }) : null;
        var model = { total: people.length, options: [] }, active = null, notice = '', status = '';
        var listeners = [], controls = [], chips = [], live = null;

        function names(p) { var n = kin ? kin.shortName(p) : p.displayName; return { name: n, poss: kin ? kin.poss(n) : n }; }
        function viewpoint() {
            var VP = K && K.viewpoint, v = VP && VP.visitor(by);
            if (v) return { id: v, me: true, chosen: true };
            var s = VP && VP.saved(by);
            if (s) return { id: s, me: false, chosen: true };
            return meta.rootPersonId && by[meta.rootPersonId] ? { id: meta.rootPersonId, me: false, chosen: false } : null;
        }
        function find(id) { return id ? model.options.filter(function (x) { return x.id === id; })[0] || null : null; }
        function current() { return find(active); }

        function stored() { try { return localStorage.getItem(KEY) || null; } catch (_) { return null; } }
        function fromURL() { try { return new URLSearchParams(location.search).get(PARAM) || null; } catch (_) { return null; } }
        function writeURL() {
            if (o.writeURL) { o.writeURL(); return; }
            try {
                var u = new URL(location.href);
                if (active) u.searchParams.set(PARAM, active); else u.searchParams.delete(PARAM);
                var next = u.pathname + u.search + u.hash;
                if (next !== location.pathname + location.search + location.hash) history.replaceState(history.state, '', next);
            } catch (_) { /* file:// */ }
        }
        function remember() {
            try { if (active) localStorage.setItem(KEY, active); else localStorage.removeItem(KEY); } catch (_) { /* storage blocked: the address and the page still hold it */ }
        }
        function persist() { remember(); writeURL(); }

        function say(text) {
            if (!live) {
                live = document.createElement('div');
                live.className = 'fs-live'; live.setAttribute('aria-live', 'polite');
                document.body.appendChild(live);
            }
            live.textContent = '';
            setTimeout(function () { live.textContent = text; }, 30);
        }
        function showingText(c) { return I.t('side.showing', { label: c.label, n: c.count, total: model.total }); }

        // ---- what the visitor sees: the control (a select, or chips on the timeline) and the "Showing" chip
        function render() {
            var c = current();
            controls.forEach(function (ctl) {
                ctl.box.hidden = !model.options.length;
                if (ctl.select) {
                    ctl.select.innerHTML = '<option value="">' + esc(I.t('side.all')) + '</option>' + model.options.map(function (x) {
                        return '<option value="' + esc(x.id) + '">' + esc(I.t('side.option', { label: x.option, n: x.count })) + '</option>';
                    }).join('');
                    ctl.select.value = active || '';
                } else {
                    ctl.list.innerHTML = '<button type="button" class="' + esc(ctl.chipClass) + '" data-side="" aria-pressed="' + (!active) + '">' + esc(I.t('side.all')) + '</button>' + model.options.map(function (x) {
                        return '<button type="button" class="' + esc(ctl.chipClass) + '" data-side="' + esc(x.id) + '" aria-pressed="' + (active === x.id) + '">' + esc(x.option) + '</button>';
                    }).join('');
                }
            });
            chips.forEach(function (chip) {
                var text = c ? showingText(c) + (status ? ' ' + status : '') : notice;
                chip.hidden = !text;
                if (!text) return;
                chip.innerHTML = '<span class="fs-chip-t">' + esc(text) + '</span> <span class="fs-chip-x" aria-hidden="true">&times;</span>';
                chip.setAttribute('aria-label', c ? I.t('side.chipAria', { label: c.label, n: c.count, total: model.total }) + (status ? ' ' + status : '') : I.t('side.noticeAria', { text: notice }));
                chip.classList.toggle('is-notice', !c);
            });
        }
        function onPick(id) { set(id || null); }
        // a label and a select (the tree's header, the map's key), in the classes of the page it sits in
        function selectControl(cls) {
            cls = cls || {};
            var box = document.createElement('div');
            box.className = 'fs-side ' + (cls.box || '');
            box.innerHTML = '<label for="sideSel"' + (cls.label ? ' class="' + esc(cls.label) + '"' : '') + '>' + esc(I.t('side.label')) + '</label>' +
                            '<select id="sideSel"' + (cls.select ? ' class="' + esc(cls.select) + '"' : '') + '></select>';
            var sel = box.querySelector('select');
            sel.addEventListener('change', function () { onPick(sel.value); });
            controls.push({ box: box, select: sel });
            render();
            return box;
        }
        // chips beside the timeline's own filters
        function chipControl(cls) {
            cls = cls || {};
            var box = document.createElement('fieldset');
            box.className = 'fs-side ' + (cls.box || '');
            box.innerHTML = '<legend>' + esc(I.t('side.label')) + '</legend><div class="' + esc(cls.list || '') + '" data-side-chips></div>';
            var list = box.querySelector('[data-side-chips]');
            list.addEventListener('click', function (e) { var b = e.target.closest('[data-side]'); if (b) onPick(b.getAttribute('data-side')); });
            controls.push({ box: box, list: list, chipClass: cls.chip || '' });
            render();
            return box;
        }
        // "Showing: Arthur's family (15 of 22)" with a cross: one click goes back to All. With All, it holds a short notice or is hidden.
        function chip(cls) {
            var b = document.createElement('button');
            b.type = 'button'; b.id = 'sideChip'; b.className = 'fs-chip ' + (cls || ''); b.hidden = true;
            b.addEventListener('click', function () { if (active) set(null); else { notice = ''; render(); } });
            chips.push(b);
            render();
            return b;
        }

        // ---- the choice
        function fire(info) { listeners.forEach(function (fn) { fn(active, info || {}); }); }
        function set(id, info) {
            info = info || {};
            var was = active, c = find(id);
            active = c ? c.id : null;
            notice = !c && info.notice ? info.notice : '';
            if (!c) status = '';
            persist();
            render();
            if (was !== active || info.notice) say(c ? I.t('side.announce', { label: c.label, n: c.count, total: model.total }) : notice || I.t('side.announceAll'));
            if (was !== active) fire(info);
        }
        // the viewpoint may have changed (the visitor said who they are, or forgot; "Relationships to" changed)
        function refresh() {
            var before = current(), beforeSet = before && before.set;
            model = compute(people, cfg, families, viewpoint(), names);
            var now = current();
            if (active && !now) {       // the side that was showing is no longer offered: everyone, and say so
                active = null; status = '';
                notice = I.t('side.gone');
                persist(); render(); say(notice); fire({ gone: true });
                return;
            }
            render();
            if (now && beforeSet && !same(beforeSet, now.set)) { say(I.t('side.announce', { label: now.label, n: now.count, total: model.total })); fire({}); }
        }

        model = compute(people, cfg, families, viewpoint(), names);
        var want = fromURL() || stored();
        active = find(want) ? want : null;
        function ready() { persist(); render(); }      // once the page can write the address: a link's side is remembered, an unknown one is dropped
        if (!o.defer) ready();

        window.addEventListener('familyvisitor:change', refresh);
        window.addEventListener('fm:viewpoint', refresh);
        window.addEventListener('storage', function (e) { if (K && K.viewpoint && e.key === K.viewpoint.key) refresh(); });
        // Back and Forward: the address says which side. It is not written again here, so the page's own history handling is left alone.
        window.addEventListener('popstate', function () {
            var c = find(fromURL()), id = c ? c.id : null;
            if (id === active) return;
            active = id; notice = ''; status = '';
            remember(); render(); fire({ pop: true });
        });

        var api = {
            page: o.page, param: PARAM, key: KEY,
            active: function () { return active; },
            current: current,
            options: function () { return model.options.slice(); },
            total: function () { return model.total; },
            ids: function () { var c = current(); return c ? c.set : null; },
            has: function (id) { var c = current(); return !c || !!c.set[id]; },
            // where a person the side is hiding can be seen: another side that holds them, else only All
            whereText: function (id) {
                var other = model.options.filter(function (x) { return x.id !== active && x.set[id]; })[0];
                return other ? I.t('side.hiddenIn', { label: other.label }) : I.t('side.hiddenAll');
            },
            revealText: function (name) { return I.t('side.revealed', { name: name }); },
            offerText: function () { return I.t('side.showAllFor'); },
            failedText: function () { return I.t('side.failed'); },
            emptyText: function () { return I.t('side.emptyWithFamily'); },
            set: set, refresh: refresh, ready: ready,
            setStatus: function (text) { text = text || ''; if (text === status) return; status = text; render(); if (text && active) say(text); },
            onChange: function (fn) { listeners.push(fn); },
            selectControl: selectControl, chipControl: chipControl, chip: chip
        };
        window.FamilySides.current = api;
        return api;
    }

    window.FamilySides = { enabled: enabled, start: start, compute: compute, family: family, key: KEY, param: PARAM, current: null };
})();
