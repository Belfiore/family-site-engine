/* @i18n tree kin */
/* =====================================================================
   FAMILY SITE ENGINE: INTERACTIVE FAMILY TREE
   ---------------------------------------------------------------------
   One data source (data/people.json + data/sources.json) drives:
     - the canvas (cards, orthogonal connectors, generation rail, minimap)
     - the drawer (quick view)
     - the full-screen profile at #/person/<id>
     - the document viewer (lightbox)
   Site settings come from window.FamilySite (site-config.js, written by the
   build from site.config.json). Anything under "tree" there overrides the
   same key in the data's meta: rootPersonId, generations, rootOrder,
   regions, sides, hiddenRegions, suspectedRelatives, cardPhotos,
   coupleBlocks and the labels. See docs/site-config.md in the engine.
   No dependencies.
   ===================================================================== */
(function () {
    'use strict';
    var I = window.FamilyI18n;

    // ------------------------------------------------------------ constants
    var CW = 200, CH = 134;            // card size
    var SG = 64;                       // gap between spouses (holds the marriage pill)
    var SIB = 26;                      // gap between siblings
    var GG = 46;                       // gap between child groups of one block
    var ROOT_GAP = 90;                 // gap between unrelated root blocks
    var ROW_GAP = 132;                 // vertical gap between rows
    var ROW_H = CH + ROW_GAP;
    var PAD = 220;                     // world padding
    var BAR_Y = 52;                    // marriage bar height inside a card row
    var MIN_Z = 0.14, MAX_Z = 2.2;
    var STACK_GAP = 40, STACK_V = 16;  // compact columns for large families of leaves

    // ------------------------------------------------------------ state
    var D = { people: [], byId: {}, sources: {}, meta: {} };
    // How people are related is worked out in kinship.js, shared with the family map. K is made once D is filled.
    var K = null, VP = window.FamilyKinship.viewpoint;
    function relInfo(a, b) { return K.relInfo(a, b); }
    function relationship(a, b) { return K.relationship(a, b); }
    function relPath(a, b) { return K.relPath(a, b); }
    function relNotes(path, info) { return K.relNotes(path, info); }
    function blood(a, b) { return K.blood(a, b); }
    function kw(p, m, f, n) { return K.kw(p, m, f, n); }
    function spouseWord(a, p) { return K.spouseWord(a, p); }
    function shortName(p, other) { return K.shortName(p, other); }
    function poss(s) { return K.poss(s); }
    function firstName(p) { return K.firstName(p); }
    function directLabel() { return D.meta.directLineLabel || I.t('tree.directLine'); }
    var L = { pos: {}, blocks: [], unions: [], rows: {}, width: 0, height: 0, kinBox: null, regions: [], order: [] };
    // "Show side" (sides.enabled, engine/sides.js): T is the people the canvas draws. With no side chosen, and on a site without
    // the feature, it is D itself. D always holds everyone, for profiles, relationships and search.
    var T = D, SD = null, BASE = [];
    var S = { tx: 0, ty: 0, s: 1, sel: null, hover: null, viewpoint: null, anim: null, drawerFor: null, expanded: false };
    var SITE = window.FamilySite || {};
    // the confidence badges in a person's panel (Overall, and the Confirmed / Probable / Unverified of each fact) are kept in the data
    // and left off the page unless the site sets tree.showConfidence
    var SHOW_CONF = !!(SITE.tree && SITE.tree.showConfidence);
    var PAGES = SITE.pages || {};
    var DATA_URL = SITE.data || { people: 'data/people.json', sources: 'data/sources.json' };
    var SITE_NAME = (SITE.site && SITE.site.name) || '';
    var BASE_TITLE = document.title;
    var el = {};
    var cardEls = {};
    var pathEls = [];   // {el, union, child, bar}
    var pillEls = [];

    // ------------------------------------------------------------ helpers
    function $(id) { return document.getElementById(id); }
    function esc(s) {
        return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
    function norm(s) { return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
    function initials(p) {
        if (p.placeholder) return '?';
        var g = (p.givenNames || p.displayName || '').replace(/["“”]/g, '').trim().split(/\s+/)[0] || '';
        var s = (p.surname || '').replace(/^D'/, '').trim();
        return ((g[0] || '') + (s[0] || '')).toUpperCase() || '?';
    }
    function confClass(c) { return 'conf-' + String(c || 'unverified').replace(/\s+/g, '-'); }
    function confWord(c) { var k = 'tree.conf.' + String(c || 'unverified'); return I.has(k) ? I.t(k) : String(c || 'unverified'); }
    function confLabel(c) { return confWord(c); }
    function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
    function reduced() { return (window.FamilyPrefs ? window.FamilyPrefs.reduceMotion() : !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)); }
    function isMobile() { return window.innerWidth <= 768; }

    function yearOf(ev) { return ev && ev.date ? String(ev.date).slice(0, 4) : ''; }
    function cardYear(ev) {
        if (!ev) return '';
        if (!ev.date && ev.card) return ev.card;
        var y = yearOf(ev);
        if (ev.alternates && ev.alternates.length) {
            var ys = [y].concat(ev.alternates.map(function (a) { return String(a.date).slice(0, 4); })).sort();
            y = ys[0] + '/' + ys.slice(1).map(function (x) { return x.slice(2); }).join('/');
        }
        var q = ev.dateQualifier;
        if (q === 'about') return '~' + y + (ev.confidence === 'unverified' ? '?' : '');
        if (q === 'before') return I.t('tree.beforeShort', { y: y });
        if (q === 'uncertain' || ev.confidence === 'unverified') return (String(ev.display || '').charAt(0) === '~' ? '~' : '') + y + '?';
        return y;
    }
    function lifeLine(p) {
        var b = cardYear(p.birth), d = cardYear(p.death);
        if (p.isLiving && !b && !d) return '';
        if (b && d) return I.t('tree.lifeSpan', { b: b, d: d });
        if (b) return I.t('tree.bornShort', { y: b });
        if (d) return I.t('tree.diedShort', { y: d });
        return I.t('tree.datesUnknown');
    }
    // tree.cardPhotos "best": with no photo set, use the best picture in the person's media (a photograph or
    // portrait first, then a gravestone, then anything else). Otherwise only person.photo is used.
    function photoOf(p) {
        if (p.photo) return p.photo;
        if (D.meta.cardPhotos !== 'best') return null;
        var list = (p.media || []).filter(function (m) { return m.thumb || m.file; });
        if (!list.length) return null;
        function rank(m) {
            var c = ((m.type || '') + ' ' + (m.caption || '')).toLowerCase();
            if (m.type === 'photo' || c.indexOf('portrait') >= 0 || c.indexOf('photograph') >= 0) return 0;
            if (c.indexOf('gravestone') >= 0 || c.indexOf('headstone') >= 0) return 1;
            return 2;
        }
        list.sort(function (a, b) { return rank(a) - rank(b); });
        return list[0].thumb || list[0].file;
    }
    function hasDocs(p) { return (p.media || []).some(function (m) { return m.type === 'document' || m.type === 'clipping'; }); }
    function hasPhoto(p) { return !!p.photo || (p.media || []).some(function (m) { return m.type === 'photo'; }); }
    function hasStory(p) { return (p.story || '').length > 700; }
    function uncertainCard(p) { return !!(p.nameUncertain || p.placeholder || p.uncertainLink || p.confidence === 'unverified'); }

    // ------------------------------------------------------------ boot
    document.addEventListener('DOMContentLoaded', boot);

    function boot() {
        ['stage', 'viewport', 'world', 'bands', 'links', 'linksTop', 'cards', 'genrail', 'zoomOut', 'zoomIn', 'zoomPct', 'fit', 'centerSel',
         'keyToggle', 'legend', 'minimap', 'tip', 'live', 'search', 'searchResults', 'viewpoint', 'drawer', 'drawerBody', 'drawerClose',
         'relLayer', 'relGlow', 'relLine', 'relStart', 'relRing', 'relEnd', 'relGrad', 'relBubble', 'relPop', 'drPrev', 'drNext', 'drPrevName', 'drNextName', 'drPos', 'drExpand', 'drRead', 'drReadTxt', 'drEscTxt',
        ].forEach(function (k) { el[k] = $(k); });
        el.app = $('app');
        // on a site with the Discovery Timeline, each profile also shows the person's findings, grouped by source (built
        // into discoveries/people.json by the same code as the timeline). The tree does not wait on it if it is missing.
        var finds = PAGES.timeline ? fetch('discoveries/people.json').then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }) : Promise.resolve(null);
        Promise.all([fetch(DATA_URL.people).then(function (r) { return r.json(); }), fetch(DATA_URL.sources).then(function (r) { return r.json(); }), finds])
            .then(function (res) { FINDS = res[2]; init(res[0], res[1]); })
            .catch(function (e) {
                el.viewport.innerHTML = '<p class="tc-noscript">' + I.t('tree.loadError', { message: esc(e.message) }) + '</p>';
            });
    }

    // tree.coupleBlocks "auto": when both partners have parents on the tree and the data gives no layoutJoin,
    // draw them as one couple in the family of the partner on the direct line (else the husband), so their
    // children are drawn once. The other partner's parents still connect to their own card.
    function primaryOf(a, b) {
        // the couple at the centre (tree.sides): their children are drawn on the right, in the right partner's family
        var S = D.meta.sides || {};
        if (S.left && S.right && ((a.id === S.left && b.id === S.right) || (a.id === S.right && b.id === S.left))) return a.id === S.right ? a : b;
        if (!!a.isDirectLine !== !!b.isDirectLine) return a.isDirectLine ? a : b;
        if (a.sex === 'M' && b.sex !== 'M') return a;
        if (b.sex === 'M' && a.sex !== 'M') return b;
        return a.id < b.id ? a : b;
    }
    function autoJoinCouples(people) {
        var by = {}; people.forEach(function (p) { by[p.id] = p; });
        var idOf = function (r) { return typeof r === 'string' ? r : r && r.id; };
        var hasParents = function (p) { return (p.parents || []).some(function (r) { return by[idOf(r)]; }); };
        return people.map(function (p) {
            if (p.layoutJoin || !hasParents(p)) return p;
            var partner = (p.spouses || []).map(function (sp) { return by[sp.id]; }).filter(function (q) {
                return q && !q.layoutJoin && hasParents(q) && primaryOf(p, q) === q && !(q.spouses || []).some(function (x) { return by[x.id] && by[x.id].layoutJoin === q.id; });
            })[0];
            return partner ? Object.assign({}, p, { layoutJoin: partner.id }) : p;
        });
    }
    function syncHeader() {
        var nav = document.querySelector('.main-nav');
        if (nav) document.documentElement.style.setProperty('--pc-head-h', Math.round(nav.getBoundingClientRect().height) + 'px');
    }
    function init(pdata, sdata) {
        I.apply();
        I.localize(pdata); I.localize(sdata);
        syncHeader();
        D.meta = I.localize(Object.assign({}, pdata.meta || {}, SITE.tree || {}));
        D.people = window.FamilyKinship.pruneHidden(pdata.people, D.meta);
        BASE = D.people;
        if (D.meta.coupleBlocks === 'auto') D.people = autoJoinCouples(D.people);
        D.people.forEach(function (p) { D.byId[p.id] = p; });
        K = window.FamilyKinship.create(D);
        sdata.sources.forEach(function (s) { D.sources[s.id] = s; });
        if (window.FamilySourcePreview) window.FamilySourcePreview.resolver(function (id) { return D.sources[id] || null; });
        if (window.FamilyOccupations) window.FamilyOccupations.configure({ person: function (id) { return D.byId[id] || null; }, source: function (id) { return D.sources[id] || null; }, confWord: confWord, showConfidence: SHOW_CONF });
        layout();
        renderBands();
        renderCards();
        renderLinks();
        renderRail();
        setupViewpoint();
        bindCanvas();
        bindControls();
        bindSearch();
        bindKeys();
        bindDrawer();
        bindRelate();
        bindLightbox();
        syncNarrow();
        setupSides();
        initialView();
        (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve()).then(function () { fitAllText(); });
        window.addEventListener('resize', onResize);
        window.addEventListener('hashchange', route);
        route();
        document.documentElement.classList.add('tc-ready');
    }

    // =================================================================== LAYOUT
    function layout() {
        var byId = T.byId;
        L.splitX = null;
        var blockOf = {};
        var blocks = [];

        // 0. sides (tree.sides): one partner's family is laid out on the left and the other's on the right,
        //    each with its line to the couple on the inner edge, so neither crosses the other
        var SIDE = D.meta.sides || {};
        var sideOf = {}, lineOf = {};
        (function () {
            var idOf = function (r) { return typeof r === 'string' ? r : r && r.id; };
            var nb = function (p) { return [].concat((p.parents || []).map(idOf), (p.children || []).map(idOf), (p.spouses || []).map(idOf)).filter(function (id) { return byId[id]; }); };
            var shared = {};
            var q = [];
            (byId[SIDE.left] ? byId[SIDE.left].children || [] : []).forEach(function (c) { q.push(idOf(c)); });
            while (q.length) { var c = q.shift(); if (shared[c] || !byId[c]) continue; shared[c] = true; (byId[c].children || []).forEach(function (x) { q.push(idOf(x)); }); }
            [['left', SIDE.left, SIDE.right], ['right', SIDE.right, SIDE.left]].forEach(function (t) {
                if (!byId[t[1]]) return;
                var seen = {}, queue = [t[1]];
                seen[t[2]] = true; Object.keys(shared).forEach(function (k) { seen[k] = true; });
                while (queue.length) {
                    var id = queue.shift(); if (seen[id] && id !== t[1]) continue; seen[id] = true;
                    if (!sideOf[id]) sideOf[id] = t[0];
                    nb(byId[id]).forEach(function (n) { if (!seen[n]) queue.push(n); });
                }
                // the direct line up from the grandparent
                var up = [t[1]];
                while (up.length) { var a = up.shift(); if (lineOf[a]) continue; lineOf[a] = t[0]; (byId[a].parents || []).forEach(function (r) { up.push(idOf(r)); }); }
            });
            Object.keys(shared).forEach(function (k) { sideOf[k] = 'right'; });
            sideOf[SIDE.left] = 'left';
        })();
        var sideRank = function (id) { return sideOf[id] === 'left' ? 0 : sideOf[id] === 'right' ? 1 : 2; };
        L.sideOf = sideOf;

        // 1. anchors and blocks
        function hasParents(p) { return p.parents && p.parents.length > 0; }
        T.people.forEach(function (p) {
            if (blockOf[p.id]) return;
            var spouses = (p.spouses || []).map(function (s) { return byId[s.id]; });
            // uncertainBeside: drawn beside another person, joined only by a dashed unconfirmed line
            if (p.uncertainBeside && byId[p.uncertainBeside]) return;
            // layoutJoin: a person with parents on the tree who is drawn beside their spouse, in the spouse's family
            var marriedIn = p.layoutJoin ? true : (!hasParents(p) && spouses.some(function (s) { return hasParents(s); }));
            if (marriedIn) return; // will join the spouse's block
            if (!hasParents(p) && spouses.length && spouses.every(function (s) { return !hasParents(s); })) {
                // a couple of roots: the man anchors
                var other = spouses[0];
                if (p.sex === 'F' && other && other.sex === 'M' && !blockOf[other.id]) return;
            }
            var sp = (p.spouses || []).slice().sort(function (a, b) { return a.order - b.order; }).map(function (s) { return byId[s.id]; })
                .filter(function (s) { return !blockOf[s.id] && (!hasParents(s) || s.layoutJoin === p.id); });
            var members;
            if (sp.length >= 2) members = [sp[0], p].concat(sp.slice(1));
            else if (sp.length === 1 && sp[0].layoutJoin === p.id) members = (sideOf[sp[0].id] === 'left') ? [sp[0], p] : [p, sp[0]]; // the joining partner sits on the side of their own family
            else if (sp.length === 1) members = (p.sex === 'F' && sp[0].sex === 'M') ? [sp[0], p] : [p, sp[0]];
            else members = [p];
            var b = { anchor: p, members: members, unions: [], subW: 0, x: 0, gen: p.generation, children: [] };
            members.forEach(function (m) { blockOf[m.id] = b; });
            blocks.push(b);
        });
        // attach unconfirmed people beside the card they may belong with
        T.people.forEach(function (p) {
            if (!p.uncertainBeside || blockOf[p.id]) return;
            var host = blockOf[p.uncertainBeside];
            if (!host) {
                var b = { anchor: p, members: [p], unions: [], subW: 0, x: 0, gen: p.generation, children: [] };
                blockOf[p.id] = b;
                blocks.push(b);
                return;
            }
            host.members.push(p);
            blockOf[p.id] = host;
        });

        // 2. unions and child groups
        blocks.forEach(function (b) {
            var a = b.anchor, ai = b.members.indexOf(a);
            b.members.forEach(function (m, i) {
                if (m === a) return;
                var left = Math.min(i, ai), right = Math.max(i, ai);
                b.unions.push({ id: a.id + '~' + m.id, block: b, partners: [a.id, m.id], leftIdx: left, rightIdx: right, solo: false, children: [] });
            });
            var solo = { id: a.id + '~solo', block: b, partners: [a.id], idx: ai, solo: true, children: [], joins: [] };
            b.unions.forEach(function (u) { u.joins = []; });
            (a.children || []).forEach(function (cid) {
                var c = byId[cid];
                var others = c.parents.filter(function (x) { return x !== a.id; });
                var u = b.unions.filter(function (u) { return others.length && u.partners.indexOf(others[0]) >= 0; })[0];
                // a child drawn in their spouse's family gets a connector, but is not laid out under this union
                if (c.layoutJoin) (u || solo).joins.push(c); else (u || solo).children.push(c);
            });
            // the child on the direct line sits on the inner edge: last on the left side, first on the right
            b.unions.concat([solo]).forEach(function (u) {
                u.children.sort(function (x, y) {
                    var k = function (c) { return lineOf[c.id] === 'left' ? 1 : lineOf[c.id] === 'right' ? -1 : 0; };
                    return k(x) - k(y);
                });
            });
            b.solo = solo;
        });
        // a child whose parents both head their own blocks (two families that each go back further)
        // is laid out once, under the father; the mother gets a connector to them instead
        (function () {
            var owners = {};
            blocks.forEach(function (b) { b.unions.concat([b.solo]).forEach(function (u) { u.children.forEach(function (c) { (owners[c.id] = owners[c.id] || []).push(u); }); }); });
            Object.keys(owners).forEach(function (cid) {
                var us = owners[cid]; if (us.length < 2) return;
                var keep = us.filter(function (u) { return u.partners.some(function (id) { return byId[id].sex === 'M'; }); })[0] || us[0];
                us.forEach(function (u) {
                    if (u === keep) return;
                    u.children = u.children.filter(function (c) { return c.id !== cid; });
                    u.joins.push(byId[cid]);
                });
            });
        })();
        // children of a married-in partner only (none expected)
        blocks.forEach(function (b) { var solo = b.solo; if (b.unions.indexOf(solo) < 0 && (solo.children.length || solo.joins.length)) b.unions.push(solo); });

        // 3. tree of blocks
        blocks.forEach(function (b) {
            b.unions.forEach(function (u) {
                u.childBlocks = u.children.map(function (c) { return blockOf[c.id]; });
                u.childBlocks.forEach(function (cb) { cb.parentUnion = u; });
            });
        });

        // a person with uncertainBeside sits in the host's block, in a wider gap that holds a dashed line
        var UNCERTAIN_GAP = 86;
        function memberGap(b, i) { return b.members[i] && b.members[i].uncertainBeside ? UNCERTAIN_GAP : SG; }
        function memberX(b, i) {
            var x = 0;
            for (var k = 1; k <= i; k++) x += CW + memberGap(b, k);
            return x;
        }
        function blockW(b) { return b.members.length ? memberX(b, b.members.length - 1) + CW : 0; }
        function dropX(u) { // relative to block x
            if (u.solo) return memberX(u.block, u.idx) + CW / 2;
            var endLeft = memberX(u.block, u.leftIdx) + CW;
            var startRight = memberX(u.block, u.rightIdx);
            return (endLeft + startRight) / 2;
        }
        function measure(b) {
            var groups = b.unions.filter(function (u) { return u.childBlocks.length; }).sort(function (x, y) { return dropX(x) - dropX(y); });
            b.groups = groups;
            var cw = 0;
            groups.forEach(function (u, gi) {
                u.groupW = 0;
                u.childBlocks.forEach(function (cb, i) { u.groupW += measure(cb) + (i ? SIB : 0); });
                var leaves = u.childBlocks.length >= 3 && u.childBlocks.every(function (cb) { return cb.members.length === 1 && !cb.groups.length; });
                if (leaves) {
                    u.stack = true; u.stackRows = Math.ceil(u.childBlocks.length / 2);
                    u.groupW = 2 * CW + STACK_GAP;
                    var cg = u.childBlocks[0].gen;
                    extra[cg] = Math.max(extra[cg] || 0, u.stackRows - 1);
                }
                cw += u.groupW + (gi ? GG : 0);
            });
            b.childrenW = cw;
            b.subW = Math.max(blockW(b), cw);
            return b.subW;
        }
        function place(b, left) {
            var bw = blockW(b);
            b.x = left + (b.subW - bw) / 2;
            if (!b.groups.length) return;
            var start = left + (b.subW - b.childrenW) / 2;
            if (b.groups.length === 1) {
                var u = b.groups[0];
                start = clamp(b.x + dropX(u) - u.groupW / 2, left, left + b.subW - u.groupW);
            }
            b.groups.forEach(function (u, gi) {
                var cx = start;
                if (u.stack) {
                    u.spineX = start + CW + STACK_GAP / 2;
                    u.childBlocks.forEach(function (cb, k) { cb.x = start + (k % 2) * (CW + STACK_GAP); cb.stackRow = Math.floor(k / 2); cb.stackCol = k % 2; });
                } else {
                    u.childBlocks.forEach(function (cb) { place(cb, cx); cx += cb.subW + SIB; });
                }
                start += u.groupW + GG;
            });
        }

        var extra = {};
        var rootOrder = (D.meta && D.meta.rootOrder) || [];
        var rIdx = function (b) { var i = rootOrder.indexOf(b.anchor.id); return i < 0 ? 999 : i; };
        var rootOf = function (b) { while (b.parentUnion) b = b.parentUnion.block; return b; };
        var inner = {};
        if (byId[SIDE.left] && byId[SIDE.left].parents && byId[SIDE.left].parents.length) { var pb = blockOf[typeof byId[SIDE.left].parents[0] === 'string' ? byId[SIDE.left].parents[0] : byId[SIDE.left].parents[0].id]; if (pb) inner[rootOf(pb).anchor.id] = 1; }
        if (blockOf[SIDE.right]) inner[rootOf(blockOf[SIDE.right]).anchor.id] = -1;
        var rootSide = function (b) { var r = 2; b.members.forEach(function (m) { r = Math.min(r, sideRank(m.id)); }); return r; };
        var roots = blocks.filter(function (b) { return !b.parentUnion && !b.anchor.kin; })
            .map(function (b, i) { return { b: b, i: i }; })
            .sort(function (x, y) { return (rootSide(x.b) - rootSide(y.b)) || ((inner[x.b.anchor.id] || 0) - (inner[y.b.anchor.id] || 0)) || (rIdx(x.b) - rIdx(y.b)) || (x.i - y.i); })
            .map(function (x) { return x.b; });
        var kin = blocks.filter(function (b) { return b.anchor.kin; });
        var cursor = 0;
        var SIDE_GAP = 320; // a wider gap where the left-hand family ends and the right-hand one begins
        roots.forEach(function (r, i) {
            if (i && rootSide(r) !== rootSide(roots[i - 1])) { cursor += SIDE_GAP - ROOT_GAP; if (rootSide(r) === 1) L.splitX = cursor - SIDE_GAP / 2; }
            measure(r); place(r, cursor); cursor += r.subW + ROOT_GAP;
        });
        kin.forEach(measure);

        // positions
        var pos = {}, genTop = {}, maxGen = 0;
        T.people.forEach(function (p) { maxGen = Math.max(maxGen, p.generation); });
        genTop[0] = 0;
        // generations with nobody on the tree (the Orkney line switched off, say) take no room
        var present = {}; T.people.forEach(function (p) { present[p.generation] = true; });
        for (var g = 0; g < maxGen; g++) genTop[g + 1] = genTop[g] + (present[g] ? CH + (extra[g] || 0) * (CH + STACK_V) + ROW_GAP : 0);
        function rowY(g) { return genTop[g]; }
        blocks.forEach(function (b) {
            if (b.anchor.kin) return;
            b.members.forEach(function (m, i) { pos[m.id] = { x: b.x + memberX(b, i), y: rowY(b.gen) + (b.stackRow || 0) * (CH + STACK_V), gen: b.gen, stackCol: b.stackCol }; });
        });
        // kin cluster: to the left of the anchor's block in the same row
        if (kin.length) {
            var md = D.meta.kinAnchor ? blockOf[D.meta.kinAnchor] : null;
            var kw = kin.length * CW + (kin.length - 1) * SIB;
            var kx = (md ? md.x : 0) - 150 - kw;
            kin.forEach(function (b, i) { var m = b.members[0]; pos[m.id] = { x: kx + i * (CW + SIB), y: rowY(b.gen), gen: b.gen }; });
            L.kinBox = { x: kx - 18, y: rowY(kin[0].gen) - 34, w: kw + 36, h: CH + 52 };
        }

        // normalize to padding
        var minX = Infinity, maxX = -Infinity, maxY = -Infinity;
        Object.keys(pos).forEach(function (k) { minX = Math.min(minX, pos[k].x); maxX = Math.max(maxX, pos[k].x + CW); maxY = Math.max(maxY, pos[k].y + CH); });
        if (L.kinBox) minX = Math.min(minX, L.kinBox.x);
        var dx = PAD - minX, dy = PAD;
        Object.keys(pos).forEach(function (k) { pos[k].x += dx; pos[k].y += dy; });
        blocks.forEach(function (b) { b.x += dx; b.unions.forEach(function (u) { if (u.spineX != null) u.spineX += dx; }); });
        if (L.kinBox) { L.kinBox.x += dx; L.kinBox.y += dy; }
        if (L.splitX != null) L.splitX += dx;
        L.width = maxX + dx + PAD;
        L.height = maxY + dy + PAD * 0.8;
        L.pos = pos;
        // framed groups (for example a line whose link to the family is unproven)
        L.regions = ((D.meta && D.meta.regions) || []).map(function (r) {
            var ids = T.people.filter(function (p) { return p.region === r.id && pos[p.id]; }).map(function (p) { return p.id; });
            if (!ids.length) return null;
            var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
            ids.forEach(function (id) { var q = pos[id]; x0 = Math.min(x0, q.x); y0 = Math.min(y0, q.y); x1 = Math.max(x1, q.x + CW); y1 = Math.max(y1, q.y + CH); });
            return { id: r.id, label: r.label, sub: r.sub, x: x0 - 30, y: y0 - 62, w: x1 - x0 + 60, h: y1 - y0 + 92 };
        }).filter(Boolean);
        L.blocks = blocks;
        L.blockOf = blockOf;
        L.dropX = dropX;
        L.rows = {};
        T.people.forEach(function (p) {
            var g = p.generation;
            (L.rows[g] = L.rows[g] || []).push(p.id);
        });
        Object.keys(L.rows).forEach(function (g) { L.rows[g].sort(function (a, b) { return (pos[a].x - pos[b].x) || (pos[a].y - pos[b].y); }); });
        L.genY = {}; L.genH = {};
        Object.keys(L.rows).forEach(function (g) { L.genY[g] = PAD + genTop[g]; L.genH[g] = CH + (extra[g] || 0) * (CH + STACK_V); });
        // reading order for prev/next
        L.order = T.people.map(function (p) { return p.id; }).sort(function (a, b) {
            return (pos[a].gen - pos[b].gen) || (pos[a].x - pos[b].x);
        });
    }

    // =================================================================== RENDER
    function SIDE_RIGHT() { return (D.meta.sides || {}).right; }
    function renderBands() {
        var html = '';
        Object.keys(L.genY).forEach(function (g) {
            var y = L.genY[g] - ROW_GAP / 2 + 6;
            html += '<div class="tc-band" style="top:' + y + 'px;height:' + (L.genH[g] + ROW_GAP - 12) + 'px;width:' + L.width + 'px"></div>';
        });
        if (L.splitX != null) {
            // the divide between the two families runs down to the row above the couple
            var coupleGen = (D.byId[SIDE_RIGHT()] || {}).generation;
            var bottom = coupleGen != null && L.genY[coupleGen] != null ? L.genY[coupleGen] - ROW_GAP / 2 : L.height;
            var top = PAD - ROW_GAP / 2;
            html += '<div class="tc-split" style="left:' + L.splitX + 'px;top:' + top + 'px;height:' + (bottom - top) + 'px"></div>' +
                '<div class="tc-side tc-side--l" style="left:' + (L.splitX - 24) + 'px;top:' + (top - 16) + 'px">' + esc(D.meta.sides.leftLabel || '') + ' <span aria-hidden="true">&larr;</span></div>' +
                '<div class="tc-side tc-side--r" style="left:' + (L.splitX + 24) + 'px;top:' + (top - 16) + 'px"><span aria-hidden="true">&rarr;</span> ' + esc(D.meta.sides.rightLabel || '') + '</div>';
        }
        el.bands.innerHTML = html;
        el.bands.style.width = L.width + 'px';
    }

    function cardHTML(p) {
        var ph = photoOf(p);
        var av = ph ? '<img src="' + esc(ph) + '" alt="" loading="lazy">' : esc(initials(p));
        var life = lifeLine(p);
        var foot = '<span class="ic' + (hasPhoto(p) ? ' on' : '') + '" data-ic="photo"></span>' +
                   '<span class="ic' + (hasDocs(p) ? ' on' : '') + '" data-ic="doc"></span>' +
                   '<span class="ic' + (hasStory(p) ? ' on' : '') + '" data-ic="story"></span>' +
                   '<span class="c-you">' + I.t('tree.viewpointTag') + '</span>';
        return '<div class="c-top"><div class="c-av" aria-hidden="true">' + av + '</div>' +
               '<div class="c-names"><div class="c-name">' + esc(p.displayName) + '</div>' +
               '<div class="c-dis">' + esc(p.disambiguator || '') + '</div></div></div>' +
               '<div class="c-meta">' + (life ? '<div class="c-dates">' + esc(life) + '</div>' : p.isLiving ? '<div class="c-dates"><span class="c-living">' + I.t('tree.living') + '</span></div>' : '') +
               (p.cardPlace ? '<div class="c-place">' + esc(p.cardPlace) + '</div>' : '') + '</div>' +
               '<div class="c-foot" aria-hidden="true">' + foot + '</div>' +
               '<span class="c-link" aria-hidden="true" title="' + esc(I.t('tree.dragTitle')) + '"><i></i></span>';
    }
    function cardLabel(p) {
        var parts = [p.displayName];
        if (p.disambiguator) parts.push(p.disambiguator);
        var life = lifeLine(p); if (life) parts.push(life.replace('~', I.t('tree.aboutSp')).replace('?', I.t('tree.unverifiedParen')));
        if (p.isLiving) parts.push(I.t('tree.livingLower'));
        if (p.isDirectLine) parts.push(I.t('tree.onLine', { line: directLabel() }));
        return parts.join(', ');
    }
    function renderCards() {
        var frag = document.createDocumentFragment();
        T.people.forEach(function (p) {
            var pos = L.pos[p.id];
            var c = document.createElement('div');
            c.className = 'card' + (p.isDirectLine ? ' is-direct' : '') + (uncertainCard(p) ? ' is-uncertain' : '') +
                          (p.isLiving ? ' is-living' : '') + (p.placeholder ? ' is-placeholder' : '');
            c.setAttribute('role', 'button');
            c.setAttribute('tabindex', '-1');
            c.setAttribute('aria-label', cardLabel(p));
            c.dataset.id = p.id;
            c.style.left = pos.x + 'px';
            c.style.top = pos.y + 'px';
            c.innerHTML = cardHTML(p);
            frag.appendChild(c);
            cardEls[p.id] = c;
        });
        el.cards.appendChild(frag);
        var first = cardEls[(D.meta && D.meta.rootPersonId) || D.people[0].id] || (T !== D && T.people[0] && cardEls[T.people[0].id]);
        if (first) first.setAttribute('tabindex', '0');
    }

    var SVGNS = 'http://www.w3.org/2000/svg';
    function svg(tag, attrs, parent) {
        var n = document.createElementNS(SVGNS, tag);
        Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
        if (parent) parent.appendChild(n);
        return n;
    }

    function renderLinks() {
        var W = L.width, H = L.height;
        [el.links, el.linksTop].forEach(function (s) { s.setAttribute('width', W); s.setAttribute('height', H); s.setAttribute('viewBox', '0 0 ' + W + ' ' + H); s.innerHTML = ''; });
        pathEls = []; pillEls = [];
        var gBack = svg('g', {}, el.links), gDirect = svg('g', {}, el.links);
        var byId = T.byId;

        // kin cluster frame
        if (L.kinBox) {
            var k = L.kinBox;
            svg('rect', { x: k.x, y: k.y, width: k.w, height: k.h, rx: 12, class: 'ln ln--kin' }, gBack);
            var t = svg('text', { x: k.x + 14, y: k.y + 20, class: 'kin-label' }, gBack);
            t.textContent = (D.meta && D.meta.kinLabel) || I.t('tree.kin');
        }
        L.regions.forEach(function (r) {
            svg('rect', { x: r.x, y: r.y, width: r.w, height: r.h, rx: 16, class: 'ln--region' }, gBack);
            var rt = svg('text', { x: r.x + 18, y: r.y + 26, class: 'region-label' }, gBack); rt.textContent = r.label;
            if (r.sub) { var rs = svg('text', { x: r.x + 18, y: r.y + 45, class: 'region-sub' }, gBack); rs.textContent = r.sub; }
        });

        L.blocks.forEach(function (b) {
            if (b.anchor.kin) return;
            var bx = b.x, by = L.pos[b.anchor.id].y;
            b.unions.forEach(function (u, ui) {
                var partnersDirect = u.partners.every(function (id) { return byId[id].isDirectLine; });
                var x0, y0;
                if (u.solo) {
                    x0 = bx + L.dropX(u); y0 = by + CH;
                } else {
                    var leftCard = L.pos[b.members[u.leftIdx].id], rightCard = L.pos[b.members[u.rightIdx].id];
                    var xl = leftCard.x + CW, xr = rightCard.x;
                    x0 = (xl + xr) / 2; y0 = by + BAR_Y;
                    var bar = svg('path', { d: 'M' + xl + ' ' + y0 + 'H' + xr, class: 'ln ln--bar' + (partnersDirect ? ' ln--direct' : '') }, partnersDirect ? gDirect : gBack);
                    pathEls.push({ el: bar, union: u, bar: true });
                    drawPill(u, x0, y0, partnersDirect);
                }
                // children who are drawn beside their spouse in another family
                (u.joins || []).forEach(function (c) {
                    var cp = L.pos[c.id], cx = cp.x + CW / 2;
                    var jy = L.genY[c.generation] - ROW_GAP / 2 - 18;
                    var direct = c.isDirectLine && u.partners.some(function (id) { return byId[id].isDirectLine; });
                    var dashed = c.parentLinkConfidence === 'unverified' || c.parentLinkConfidence === 'probable';
                    var path = svg('path', { d: 'M' + x0 + ' ' + y0 + 'V' + jy + 'H' + cx + 'V' + cp.y, class: 'ln ln--join' + (direct ? ' ln--direct' : '') + (dashed ? ' ln--dashed' : '') }, direct ? gDirect : gBack);
                    pathEls.push({ el: path, union: u, child: c.id });
                });
                if (!u.childBlocks || !u.childBlocks.length) return;
                var gi = b.groups.indexOf(u), ng = b.groups.length;
                var childTop = L.genY[u.children[0].generation];
                var busY = childTop - ROW_GAP / 2 + (ng > 1 ? (gi - (ng - 1) / 2) * 12 : 0);
                u.children.forEach(function (c) {
                    // each child is drawn once, under the union that placed them
                    if (!L.blockOf[c.id] || L.blockOf[c.id].parentUnion !== u) return;
                    var cp = L.pos[c.id];
                    var cx = cp.x + CW / 2;
                    var direct = c.isDirectLine && u.partners.some(function (id) { return byId[id].isDirectLine; });
                    var dashed = c.parentLinkConfidence === 'unverified' || c.parentLinkConfidence === 'probable';
                    var d = 'M' + x0 + ' ' + y0 + 'V' + busY + 'H' + cx + 'V' + cp.y;
                    if (u.stack) {
                        var my = cp.y + BAR_Y, ex = cp.stackCol ? cp.x : cp.x + CW;
                        d = 'M' + x0 + ' ' + y0 + 'V' + busY + 'H' + u.spineX + 'V' + my + 'H' + ex;
                    }
                    var path = svg('path', { d: d, class: 'ln' + (direct ? ' ln--direct' : '') + (dashed ? ' ln--dashed' : '') }, direct ? gDirect : gBack);
                    pathEls.push({ el: path, union: u, child: c.id });
                });
            });
        });
        // dashed line between a person and the card they may belong beside. Not a parent line.
        T.people.forEach(function (p) {
            if (!p.uncertainBeside) return;
            var a = L.pos[p.uncertainBeside], b = L.pos[p.id];
            if (!a || !b || a.y !== b.y) return;
            var x1 = a.x + CW, x2 = b.x, y = a.y + Math.round(CH / 2);
            if (x2 < x1) { var swap = x1; x1 = x2 + CW; x2 = swap - CW; }
            var path = svg('path', {
                d: 'M' + x1 + ' ' + y + 'H' + x2,
                class: 'ln ln--dashed ln--unconfirmed'
            }, gBack);
            var title = svg('title', {}, path);
            title.textContent = p.suspectedRelative ? I.t('tree.suspectedTip', { name: D.byId[p.uncertainBeside].displayName }) : I.t('tree.unconfirmedTip', { name: p.disambiguator || p.displayName });
            var label = svg('text', {
                x: (x1 + x2) / 2,
                y: y - 7,
                class: 'unconfirmed-label'
            }, gBack);
            label.textContent = p.suspectedRelative ? I.t('tree.suspected') : I.t('tree.unconfirmed');
            pathEls.push({ el: path, uncertain: p.id });
        });
    }

    function drawPill(u, x, y, direct) {
        var byId = D.byId;
        var a = byId[u.partners[0]];
        var rec = (a.spouses || []).filter(function (s) { return s.id === u.partners[1]; })[0] || {};
        var partner = rec.relation === 'partner';
        var yr = rec.marriageDate ? String(rec.marriageDate).slice(0, 4) : '';
        var txt = partner ? '&' : yr ? I.t('tree.marriedShort', { y: yr }) : I.t('tree.marriedBare');
        var w = partner ? 24 : yr ? (txt.length > 7 ? 60 : 46) : (txt.length > 2 ? 34 : 24);
        var g = svg('g', { class: 'pill' + (direct ? ' pill--direct' : '') + (partner ? ' pill--partner' : '') }, el.linksTop);
        svg('rect', { x: x - w / 2, y: y - 9, width: w, height: 18, rx: 9 }, g);
        var t = svg('text', { x: x, y: y + 0.5 }, g); t.textContent = txt;
        var anchorOrder = (a.spouses || []).length > 1 ? rec.order : null;
        if (anchorOrder) {
            var o = svg('text', { x: x, y: y - 17, class: 'ord' }, g);
            o.textContent = anchorOrder === 1 ? I.t('tree.ord1') : anchorOrder === 2 ? I.t('tree.ord2') : I.t('tree.ordN', { n: anchorOrder });
        }
        var b = byId[u.partners[1]];
        var tip = '<b>' + I.t('tree.pairTip', { a: esc(a.displayName), b: esc(b.displayName) }) + '</b><br>' +
                  (anchorOrder ? (anchorOrder === 1 ? I.t('tree.firstMarriage') : I.t('tree.secondMarriage')) + ' ' : '') +
                  (partner ? I.t('tree.partnersDot') : rec.marriageDisplay ? (rec.place ? I.t('tree.marriedAt', { date: esc(rec.marriageDisplay), place: esc(rec.place) }) : I.t('tree.marriedOn', { date: esc(rec.marriageDisplay) })) : I.t('tree.marriageUnknown')) +
                  (rec.note ? '<br>' + esc(rec.note) : '');
        g.addEventListener('pointerenter', function (e) { showTip(tip, e.clientX, e.clientY); });
        g.addEventListener('pointermove', function (e) { moveTip(e.clientX, e.clientY); });
        g.addEventListener('pointerleave', hideTip);
        pillEls.push({ el: g, union: u });
    }

    function showTip(html, x, y) { el.tip.innerHTML = html; el.tip.hidden = false; moveTip(x, y); }
    function moveTip(x, y) {
        var r = el.tip.getBoundingClientRect();
        el.tip.style.left = clamp(x + 14, 8, window.innerWidth - r.width - 8) + 'px';
        el.tip.style.top = clamp(y + 16, 8, window.innerHeight - r.height - 8) + 'px';
    }
    function hideTip() { el.tip.hidden = true; }

    function renderRail() {
        var html = '';
        (D.meta.generations || []).forEach(function (g) {
            if (L.genY[g.generation] == null) return;
            html += '<div class="gen" data-g="' + g.generation + '"><span class="gen-num">' + esc(g.label) + '</span><span class="gen-txt">' +
                    '<span class="gen-title">' + esc(g.title) + '</span>' + (g.range ? '<span class="gen-range">' + esc(g.range) + '</span>' : '') + '</span></div>';
        });
        el.genrail.innerHTML = html;
    }
    function syncRail() {
        var vr = el.viewport.getBoundingClientRect();
        // when the rows are close together (zoomed out), drop the date range, then the title, so labels never overlap
        var gs = Object.keys(L.genY).map(Number).sort(function (a, b) { return a - b; });
        var step = gs.length > 1 ? (L.genY[gs[1]] - L.genY[gs[0]]) * S.s : 999;
        el.genrail.classList.toggle('is-tight', step < 80);
        el.genrail.classList.toggle('is-tighter', step < 34);
        Array.prototype.forEach.call(el.genrail.children, function (n) {
            var g = +n.dataset.g;
            var y = (L.genY[g] + CH / 2) * S.s + S.ty;
            n.style.top = y + 'px';
            n.style.opacity = (y < (isMobile() ? 120 : 100) || y > vr.height - 30) ? '0' : '1';
        });
    }

    // ------------------------------------------------------------ fit text (no overflow)
    function fitAllText() {
        Object.keys(cardEls).forEach(function (id) { fitCard(cardEls[id]); });
    }
    function shrink(n, min) {
        if (!n) return;
        var fs = parseFloat(getComputedStyle(n).fontSize);
        var guard = 0;
        while ((n.scrollWidth > n.clientWidth + 0.5 || n.scrollHeight > n.clientHeight + 0.5) && fs > min && guard++ < 40) {
            fs -= 0.5; n.style.fontSize = fs + 'px';
        }
    }
    function fitCard(c) {
        var name = c.querySelector('.c-name'), dis = c.querySelector('.c-dis');
        shrink(name, 12);
        shrink(dis, 10.5);
        shrink(c.querySelector('.c-dates'), 10);
        shrink(c.querySelector('.c-place'), 9.5);
        var guard = 0;
        while (c.scrollHeight > c.clientHeight + 0.5 && guard++ < 30) {
            var nf = parseFloat(getComputedStyle(name).fontSize), df = dis ? parseFloat(getComputedStyle(dis).fontSize) : 0;
            if (dis && df > 10.5 && (df >= nf * 0.7)) dis.style.fontSize = (df - 0.5) + 'px';
            else if (nf > 11) name.style.fontSize = (nf - 0.5) + 'px';
            else break;
        }
    }

    // =================================================================== VIEW (pan/zoom)
    function syncNarrow() {
        var w = el.stage.getBoundingClientRect().width;
        el.app.classList.toggle('is-narrow', w < 880);
    }
    function apply() {
        el.world.style.transform = 'translate(' + S.tx + 'px,' + S.ty + 'px) scale(' + S.s + ')';
        el.zoomPct.textContent = Math.round(S.s * 100) + '%';
        el.world.style.setProperty('--dz', clamp(0.8 / S.s, 1, 2.4).toFixed(3));
        el.world.style.setProperty('--ds', clamp(0.9 / S.s, 1, 5).toFixed(3));
        if (R.shown) { var s0 = dotAt(R.shown.a), s1 = dotAt(R.shown.b); R.sx = s0.x; R.sy = s0.y; R.ex = s1.x; R.ey = s1.y; drawRel(); positionRelPop(); }
        syncRail();
        drawMinimap();
    }
    function stopAnim() { if (S.anim) { cancelAnimationFrame(S.anim); S.anim = null; } }
    function animateTo(tx, ty, s, ms) {
        stopAnim();
        if (reduced() || ms === 0) { S.tx = tx; S.ty = ty; S.s = s; apply(); return; }
        var t0 = performance.now(), a = { tx: S.tx, ty: S.ty, s: S.s }, dur = ms || 420;
        function step(t) {
            var k = clamp((t - t0) / dur, 0, 1); k = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
            S.tx = a.tx + (tx - a.tx) * k; S.ty = a.ty + (ty - a.ty) * k; S.s = a.s + (s - a.s) * k; apply();
            if (k < 1) S.anim = requestAnimationFrame(step); else S.anim = null;
        }
        S.anim = requestAnimationFrame(step);
    }
    function zoomAt(cx, cy, ns, animate) {
        ns = clamp(ns, MIN_Z, MAX_Z);
        var r = el.viewport.getBoundingClientRect();
        var vx = cx - r.left, vy = cy - r.top;
        var wx = (vx - S.tx) / S.s, wy = (vy - S.ty) / S.s;
        var tx = vx - wx * ns, ty = vy - wy * ns;
        if (animate) animateTo(tx, ty, ns, 220); else { S.s = ns; S.tx = tx; S.ty = ty; apply(); }
    }
    function safeArea() {
        var r = el.viewport.getBoundingClientRect();
        var top = isMobile() ? 110 : 96, bottom = isMobile() ? 70 : 76;
        if (SD && isMobile()) {     // on a phone the header also holds "Show side" and its chip: keep cards out from under it
            var hd = document.querySelector('.tc-head');
            if (hd) top = Math.max(top, hd.getBoundingClientRect().bottom - r.top + 6);
        }
        return { w: r.width, h: r.height, top: top, bottom: bottom, left: 16, right: 16 };
    }
    function fitView(animate) {
        var a = safeArea();
        var s = Math.min((a.w - a.left - a.right) / L.width, (a.h - a.top - a.bottom) / L.height);
        s = clamp(s, MIN_Z, 1);
        var tx = a.left + ((a.w - a.left - a.right) - L.width * s) / 2;
        var ty = a.top + ((a.h - a.top - a.bottom) - L.height * s) / 2;
        animateTo(tx, ty, s, animate ? 420 : 0);
    }
    function centerOn(id, scale, animate) {
        var p = L.pos[id]; if (!p) return;
        var a = safeArea();
        var s = scale || S.s;
        var cx = a.left + (a.w - a.left - a.right) / 2, cy = a.top + (a.h - a.top - a.bottom) / 2;
        animateTo(cx - (p.x + CW / 2) * s, cy - (p.y + CH / 2) * s, s, animate === false ? 0 : 450);
    }
    function ensureVisible(id) {
        var p = L.pos[id]; if (!p) return;
        var a = safeArea();
        var x = p.x * S.s + S.tx, y = p.y * S.s + S.ty, w = CW * S.s, h = CH * S.s;
        if (x < a.left || y < a.top || x + w > a.w - a.right || y + h > a.h - a.bottom) centerOn(id, Math.max(S.s, 0.55));
    }
    function initialView() {
        // with a side showing, the opening view's people and rows may not be on the canvas
        if (T !== D) { sideView(false); if (S.visitorId) centerVisitor(false); return; }
        var a = safeArea();
        var iv = (D.meta && D.meta.initialView) || { ids: [D.meta.rootPersonId], fromGen: 0, toGen: 3 };
        // on a phone only one column fits, so centre on the last id (the person whose tree this is)
        var ps = (isMobile() ? iv.ids.slice(-1) : iv.ids).map(function (id) { return L.pos[id]; }).filter(Boolean);
        var g0 = iv.fromGen, g1 = Math.min(iv.toGen, Math.max.apply(null, Object.keys(L.genY).map(Number)));
        // start below the title box, so no card opens hidden behind it
        var hd = document.querySelector('.tc-head'), top = a.top;
        if (hd) top = Math.max(a.top, hd.getBoundingClientRect().bottom - el.viewport.getBoundingClientRect().top + 4);
        var s = isMobile() ? 0.6 : clamp((a.h - top - a.bottom) / (L.genY[g1] - L.genY[g0] + CH + 40), 0.45, 0.8);
        var cx = a.left + (a.w - a.left - a.right) / 2;
        var mid = ps.reduce(function (t, q) { return t + q.x + CW / 2; }, 0) / ps.length;
        S.s = s; S.tx = cx - mid * s; S.ty = top + 14 - (L.genY[g0] - 8) * s; apply();
        if (S.visitorId) centerVisitor(false);
    }
    function onResize() { syncHeader(); syncNarrow(); apply(); positionRelPop(); }

    // =================================================================== CANVAS INTERACTION
    function bindCanvas() {
        var vp = el.viewport;
        var pointers = {}, start = null, moved = false, pinch = null, downTarget = null;

        vp.addEventListener('pointerdown', function (e) {
            if (e.button !== undefined && e.button !== 0 && e.pointerType === 'mouse') return;
            stopAnim();
            pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
            try { vp.setPointerCapture(e.pointerId); } catch (_) {}
            var ids = Object.keys(pointers);
            if (ids.length === 1) {
                start = { x: e.clientX, y: e.clientY, tx: S.tx, ty: S.ty };
                moved = false;
                downTarget = e.target.closest ? e.target.closest('.card') : null;
                S.downOnPill = !!(e.target.closest && e.target.closest('.pill'));
            } else if (ids.length === 2) {
                var a = pointers[ids[0]], b = pointers[ids[1]];
                pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), s: S.s, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2, tx: S.tx, ty: S.ty };
                moved = true;
            }
        });
        vp.addEventListener('pointermove', function (e) {
            if (!pointers[e.pointerId]) {
                if (e.pointerType === 'mouse') hoverAt(e);
                return;
            }
            pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
            var ids = Object.keys(pointers);
            if (ids.length >= 2 && pinch) {
                var a = pointers[ids[0]], b = pointers[ids[1]];
                var d = Math.hypot(a.x - b.x, a.y - b.y);
                var ns = clamp(pinch.s * d / pinch.d, MIN_Z, MAX_Z);
                var r = vp.getBoundingClientRect();
                var mx = (a.x + b.x) / 2 - r.left, my = (a.y + b.y) / 2 - r.top;
                var wx = (pinch.mx - r.left - pinch.tx) / pinch.s, wy = (pinch.my - r.top - pinch.ty) / pinch.s;
                S.s = ns; S.tx = mx - wx * ns; S.ty = my - wy * ns; apply();
                return;
            }
            if (!start) return;
            var dx = e.clientX - start.x, dy = e.clientY - start.y;
            if (!moved && Math.hypot(dx, dy) > 5) { moved = true; vp.classList.add('is-panning'); hideTip(); }
            if (moved) { S.tx = start.tx + dx; S.ty = start.ty + dy; apply(); }
        });
        function end(e) {
            if (!pointers[e.pointerId]) return;
            delete pointers[e.pointerId];
            try { vp.releasePointerCapture(e.pointerId); } catch (_) {}
            var left = Object.keys(pointers).length;
            if (left === 0) {
                vp.classList.remove('is-panning');
                if (!moved && e.type === 'pointerup') {
                    if (R.pick) pickChoose(downTarget ? downTarget.dataset.id : null);
                    else if (R.shown) { closeRelPop(false); if (downTarget) select(downTarget.dataset.id, { open: true, focus: true }); }
                    else if (downTarget) select(downTarget.dataset.id, { open: true, focus: true });
                    else if (!S.downOnPill) clearSelection();
                }
                start = null; pinch = null; downTarget = null;
            } else if (left === 1) {
                var id = Object.keys(pointers)[0];
                start = { x: pointers[id].x, y: pointers[id].y, tx: S.tx, ty: S.ty }; pinch = null;
            }
        }
        vp.addEventListener('pointerup', end);
        vp.addEventListener('pointercancel', end);
        vp.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse' && !pointers[e.pointerId]) setHover(null); });

        vp.addEventListener('wheel', function (e) {
            e.preventDefault(); stopAnim(); hideTip();
            var dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY, dx = e.deltaMode === 1 ? e.deltaX * 16 : e.deltaX;
            var trackpadPan = !e.ctrlKey && !e.metaKey && e.deltaMode === 0 && (Math.abs(dx) > 0.5 || (Math.abs(dy) < 50 && dy % 1 !== 0));
            if (trackpadPan) { S.tx -= dx; S.ty -= dy; apply(); return; }
            var k = e.ctrlKey ? 0.012 : 0.0018;
            zoomAt(e.clientX, e.clientY, S.s * Math.exp(-dy * k));
        }, { passive: false });

        el.cards.addEventListener('click', function (e) {
            if (e.detail !== 0) return; // real pointer clicks are handled on pointerup
            var c = e.target.closest('.card'); if (c) select(c.dataset.id, { open: true, focus: true });
        });
        // keyboard focus on cards follows selection
        el.cards.addEventListener('focusin', function (e) {
            var c = e.target.closest('.card'); if (!c) return;
            setRoving(c.dataset.id);
            ensureVisible(c.dataset.id);
        });

        // minimap
        var mmDrag = false;
        function mmMove(e) {
            var r = el.minimap.getBoundingClientRect(), m = el.minimap._map; if (!m) return;
            var wx = (e.clientX - r.left - m.ox) / m.k, wy = (e.clientY - r.top - m.oy) / m.k;
            var a = el.viewport.getBoundingClientRect();
            stopAnim(); S.tx = a.width / 2 - wx * S.s; S.ty = a.height / 2 - wy * S.s; apply();
        }
        el.minimap.addEventListener('pointerdown', function (e) { mmDrag = true; el.minimap.setPointerCapture(e.pointerId); mmMove(e); });
        el.minimap.addEventListener('pointermove', function (e) { if (mmDrag) mmMove(e); });
        el.minimap.addEventListener('pointerup', function () { mmDrag = false; });
    }

    function hoverAt(e) {
        if (R.on || R.shown) return;
        var c = e.target.closest ? e.target.closest('.card') : null;
        if (R.pick) { pickHover(c ? c.dataset.id : null); return; }
        setHover(c ? c.dataset.id : null);
    }
    var hoverT = null;
    function setHover(id) {
        if (S.hover === id) return;
        clearTimeout(hoverT);
        if (id) hoverT = setTimeout(function () { S.hover = id; highlight(id); }, 90);
        else { S.hover = null; highlight(S.sel); }
    }

    function drawMinimap() {
        var c = el.minimap; if (!c) return;
        var a = el.viewport.getBoundingClientRect();
        var show = !isMobile() && !el.app.classList.contains('is-narrow') && (L.width * S.s > a.width * 1.02 || L.height * S.s > a.height * 1.02);
        c.hidden = !show;
        if (!show) return;
        var dpr = window.devicePixelRatio || 1, W = 200, H = 120;
        if (c.width !== W * dpr) { c.width = W * dpr; c.height = H * dpr; }
        var ctx = c.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, W, H);
        var k = Math.min((W - 12) / L.width, (H - 12) / L.height), ox = (W - L.width * k) / 2, oy = (H - L.height * k) / 2;
        c._map = { k: k, ox: ox, oy: oy };
        // the site's own colours (tree-canvas.css and the theme): the direct line, and the frame of the view
        var cs = getComputedStyle(el.app), cv = function (n, d) { return (cs.getPropertyValue(n) || '').trim() || d; };
        var direct = cv('--pc-line-direct', '#8b0000'), frame = cv('--pc-accent-deep', '#4a0000'), tint = cv('--pc-accent-rgb', '139, 0, 0');
        T.people.forEach(function (p) {
            var q = L.pos[p.id];
            ctx.fillStyle = p.id === S.sel ? '#b8860b' : p.isDirectLine ? direct : '#c9b48e';
            ctx.fillRect(ox + q.x * k, oy + q.y * k, Math.max(2, CW * k), Math.max(1.5, CH * k));
        });
        var vx = (-S.tx / S.s) * k + ox, vy = (-S.ty / S.s) * k + oy, vw = a.width / S.s * k, vh = a.height / S.s * k;
        ctx.strokeStyle = frame; ctx.lineWidth = 1.5; ctx.fillStyle = 'rgba(' + tint + ', 0.08)';
        ctx.fillRect(vx, vy, vw, vh); ctx.strokeRect(vx, vy, vw, vh);
    }

    function bindControls() {
        var mid = function () { var r = el.viewport.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
        el.zoomIn.addEventListener('click', function () { var m = mid(); zoomAt(m[0], m[1], S.s * 1.25, true); });
        el.zoomOut.addEventListener('click', function () { var m = mid(); zoomAt(m[0], m[1], S.s / 1.25, true); });
        el.zoomPct.addEventListener('click', function () { var m = mid(); zoomAt(m[0], m[1], 1, true); });
        el.fit.addEventListener('click', function () { fitView(true); });
        el.centerSel.addEventListener('click', function () { centerOn(S.sel || S.viewpoint || D.meta.rootPersonId, Math.max(S.s, 0.8)); });
        el.keyToggle.addEventListener('click', function () {
            var open = el.legend.hidden;
            el.legend.hidden = !open; el.keyToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
    }

    // =================================================================== SELECTION + HIGHLIGHT
    function setRoving(id) {
        Object.keys(cardEls).forEach(function (k) { cardEls[k].setAttribute('tabindex', k === id ? '0' : '-1'); });
    }
    function select(id, opts) {
        opts = opts || {};
        if (!D.byId[id]) return;
        if (!T.byId[id]) revealHidden(id);      // someone the chosen side leaves out (a link, a name in a profile): show everyone, and say so
        if (S.sel && cardEls[S.sel]) cardEls[S.sel].classList.remove('is-selected');
        S.sel = id;
        cardEls[id].classList.add('is-selected');
        setRoving(id);
        highlight(S.hover || id);
        if (opts.focus) cardEls[id].focus({ preventScroll: true });
        if (opts.open !== false) openDrawer(id);
        if (opts.center) centerOn(id, Math.max(S.s, 0.75)); else if (opts.ensure !== false) setTimeout(function () { ensureVisible(id); }, 30);
        el.live.textContent = I.t('tree.selected', { name: D.byId[id].displayName });
        drawMinimap();
    }
    function clearSelection() {
        if (S.sel && cardEls[S.sel]) cardEls[S.sel].classList.remove('is-selected');
        S.sel = null; highlight(S.hover); closeDrawer(); drawMinimap();
    }

    function lineageSet(id) {
        var set = {}, byId = D.byId;
        set[id] = true;
        (function up(x) { (byId[x].parents || []).forEach(function (p) { if (!set[p]) { set[p] = true; up(p); } }); })(id);
        (function down(x) { (byId[x].children || []).forEach(function (c) { if (!set[c]) { set[c] = true; down(c); } }); })(id);
        // co-parents of descendants
        Object.keys(set).forEach(function (x) {
            (byId[x].children || []).forEach(function (c) {
                if (set[c] && x !== id) (byId[c].parents || []).forEach(function (p) { set[p] = true; });
            });
        });
        (byId[id].children || []).forEach(function (c) { (byId[c].parents || []).forEach(function (p) { set[p] = true; }); });
        return set;
    }
    function highlight(id) {
        var on = !!id;
        paint(on ? lineageSet(id) : {}, on, null, id);
    }
    // light up a set of people and the connectors between them; with a path, only the links on that path
    function paint(set, on, path, id) {
        el.app.classList.toggle('is-focus', on);
        Object.keys(cardEls).forEach(function (k) { cardEls[k].classList.toggle('is-hl', !!set[k]); });
        var pairs = null;
        if (path) { pairs = {}; for (var i = 1; i < path.length; i++) { pairs[path[i - 1].id + '|' + path[i].id] = pairs[path[i].id + '|' + path[i - 1].id] = true; } }
        var hlUnions = {};
        pathEls.forEach(function (pe) {
            if (pe.bar) return;
            var hit = on && set[pe.child] && pe.union.partners.some(function (p) { return set[p] && (!pairs || pairs[pe.child + '|' + p]); });
            pe.el.classList.toggle('ln--hl', !!hit);
            if (hit) { hlUnions[pe.union.id] = true; pe.el.parentNode.appendChild(pe.el); }
        });
        pathEls.forEach(function (pe) {
            if (!pe.bar) return;
            var ps = pe.union.partners;
            var hit = on && (hlUnions[pe.union.id] || (pairs ? ps.length > 1 && pairs[ps[0] + '|' + ps[1]] : ps.every(function (p) { return set[p]; }) && ps.indexOf(id) >= 0));
            pe.el.classList.toggle('ln--hl', !!hit);
        });
        pillEls.forEach(function (pe) {
            var ps = pe.union.partners;
            pe.el.classList.toggle('pill--hl', on && (!!hlUnions[pe.union.id] || (pairs ? ps.length > 1 && !!pairs[ps[0] + '|' + ps[1]] : ps.indexOf(id) >= 0)));
        });
    }

    // =================================================================== SHOW SIDE (sides.enabled)
    // One side of the family on the canvas: the cards of everyone else are taken away, not dimmed, and the tree is laid out
    // again for the people who are left, so there are no gaps. Who is on a side is decided in sides.js. Profiles, "how are
    // we related" and search still know everyone. A site without sides.enabled has no window.FamilySides: none of this runs.
    function setupSides() {
        if (!window.FamilySides) return;
        SD = window.FamilySides.start({ page: 'tree', people: BASE, meta: D.meta });
        if (!SD) return;
        var tools = document.querySelector('.tc-tools');
        if (tools) {
            tools.classList.add('has-side');
            tools.appendChild(SD.selectControl({ box: 'tc-showside' }));
            var row = document.createElement('div');
            row.className = 'tc-showside-row';
            row.appendChild(SD.chip('tc-showside-chip'));
            tools.appendChild(row);
        }
        SD.onChange(function () { relayout(true); });
        if (SD.ids()) relayout(false);
    }
    // the people of the chosen side, with their links to anyone not on it taken off (as pruneHidden does for a hidden region)
    function shownPeople() {
        var set = SD && SD.ids();
        if (!set) return D;
        var on = function (r) { return !!set[typeof r === 'string' ? r : r && r.id]; };
        var list = BASE.filter(function (p) { return set[p.id]; }).map(function (p) {
            var q = Object.assign({}, p);
            q.parents = (p.parents || []).filter(on); q.children = (p.children || []).filter(on); q.spouses = (p.spouses || []).filter(on);
            if (q.uncertainBeside && !set[q.uncertainBeside]) delete q.uncertainBeside;
            return q;
        });
        var by = {}; list.forEach(function (p) { by[p.id] = p; });
        // layoutJoin draws a person in their partner's family: only while that partner is drawn and has parents on the canvas
        list.forEach(function (p) { if (p.layoutJoin && !(by[p.layoutJoin] && by[p.layoutJoin].parents.length)) delete p.layoutJoin; });
        if (D.meta.coupleBlocks === 'auto') list = autoJoinCouples(list);
        by = {}; list.forEach(function (p) { by[p.id] = p; });
        return { people: list, byId: by };
    }
    function relayout(animate) {
        if (R.on) endRelate(false);
        cancelPick(false); closeRelPop(false); hideTip(); stopAnim();
        clearTimeout(hoverT); S.hover = null;
        T = shownPeople();
        try { layout(); }
        catch (err) {       // a side the layout cannot draw: the whole tree, rather than a blank canvas
            if (window.console) console.error(err);
            T = D; layout();
            if (SD && SD.ids()) { SD.set(null, { notice: SD.failedText() }); return; }
        }
        el.cards.innerHTML = ''; cardEls = {};
        renderBands(); renderCards(); renderLinks(); renderRail(); sizeRelLayer();
        fitAllText();
        markViewpoint();
        if (S.sel && !T.byId[S.sel]) { if (el.drawer.hidden) S.sel = null; else closeDrawer(); }
        if (S.sel) { cardEls[S.sel].classList.add('is-selected'); setRoving(S.sel); if (S.drawerFor) renderDrawer(S.drawerFor); }
        highlight(S.sel);
        if (S.sel) centerOn(S.sel, S.s, animate);
        else if (T === D) initialView();
        else sideView(animate);
        drawMinimap(); syncRail();
    }
    // the view once a side is chosen: the whole side when it can be read at that size, else the person the side starts from
    function sideView(animate) {
        var a = safeArea(), min = isMobile() ? 0.5 : 0.38;
        var fit = Math.min((a.w - a.left - a.right) / L.width, (a.h - a.top - a.bottom) / L.height);
        if (fit >= min) { fitView(animate); return; }
        var c = SD && SD.current();
        var focus = (c ? c.roots : []).concat(S.viewpoint, T.people.map(function (p) { return p.id; })).filter(function (id) { return id && L.pos[id]; })[0];
        centerOn(focus, isMobile() ? 0.6 : 0.5, animate);
    }
    function revealHidden(id) {
        if (SD && SD.ids()) SD.set(null, { notice: SD.revealText(D.byId[id].displayName) });
    }

    // =================================================================== SEARCH
    function bindSearch() {
        var input = el.search, list = el.searchResults, items = [], active = -1, pending = null;
        function offSide(p) { return T !== D && !T.byId[p.id]; }
        D.people.forEach(function (p) {
            p._hay = norm([p.displayName, p.givenNames, p.surname, p.disambiguator].concat((p.nameVariants || []).map(function (v) { return v.name; })).join(' | '));
        });
        function render(q) {
            pending = null;
            if (!q) { list.hidden = true; input.setAttribute('aria-expanded', 'false'); el.app.classList.remove('is-search'); return; }
            var nq = norm(q);
            items = D.people.filter(function (p) { return p._hay.indexOf(nq) >= 0; }).slice(0, 9);
            Object.keys(cardEls).forEach(function (k) { cardEls[k].classList.toggle('is-match', items.some(function (p) { return p.id === k; })); });
            el.app.classList.add('is-search');
            active = items.length ? 0 : -1;
            list.innerHTML = items.length ? items.map(function (p, i) {
                var v = (p.nameVariants || []).filter(function (x) { return norm(x.name).indexOf(nq) >= 0 && norm(p.displayName).indexOf(nq) < 0; })[0];
                return '<li role="option" id="sr-' + i + '" data-id="' + esc(p.id) + '" aria-selected="' + (i === active) + '"><span class="r-name">' + esc(p.displayName) + '</span>' +
                       '<span class="r-sub">' + esc(v ? I.t('tree.alsoRecordedAs', { name: v.name }) : (p.disambiguator || '')) + '</span>' +
                       (offSide(p) ? '<span class="r-sub r-side">' + esc(SD.whereText(p.id)) + '</span>' : '') + '</li>';
            }).join('') : '<li class="r-empty" role="option" aria-disabled="true">' + I.t('tree.noMatch') + '</li>';
            list.hidden = false; input.setAttribute('aria-expanded', 'true');
            input.setAttribute('aria-activedescendant', active >= 0 ? 'sr-' + active : '');
        }
        // someone the chosen side leaves out: say where they are and offer everyone, rather than changing the side unasked
        function offer(p) {
            pending = p; items = []; active = -1;
            list.innerHTML = '<li role="option" id="sr-0" class="r-offer" data-offer aria-selected="true"><span class="r-name">' + esc(p.displayName) + '</span>' +
                             '<span class="r-sub r-side">' + esc(SD.whereText(p.id)) + '</span><span class="r-act">' + esc(SD.offerText()) + '</span></li>';
            list.hidden = false; input.setAttribute('aria-expanded', 'true'); input.setAttribute('aria-activedescendant', 'sr-0');
            el.live.textContent = p.displayName + ': ' + SD.whereText(p.id) + ' ' + SD.offerText();
        }
        function accept() {
            var p = pending; if (!p) return;
            input.value = ''; render('');
            SD.set(null);
            select(p.id, { open: true, center: true });
            setTimeout(function () { if (cardEls[p.id]) cardEls[p.id].focus({ preventScroll: true }); }, 50);
        }
        function choose(i) {
            var p = items[i]; if (!p) return;
            if (offSide(p)) { offer(p); return; }
            input.value = ''; render('');
            select(p.id, { open: true, center: true });
            setTimeout(function () { cardEls[p.id].focus({ preventScroll: true }); }, 50);
        }
        input.addEventListener('input', function () { render(input.value.trim()); });
        input.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault(); if (!items.length) return;
                active = (active + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
                Array.prototype.forEach.call(list.children, function (li, i) { li.setAttribute('aria-selected', i === active ? 'true' : 'false'); });
                input.setAttribute('aria-activedescendant', 'sr-' + active);
            } else if (e.key === 'Enter') { e.preventDefault(); if (pending) accept(); else choose(active); }
            else if (e.key === 'Escape') { input.value = ''; render(''); }
        });
        list.addEventListener('pointerdown', function (e) {
            if (pending && e.target.closest('li[data-offer]')) { e.preventDefault(); accept(); return; }
            var li = e.target.closest('li[data-id]'); if (!li) return; e.preventDefault(); choose(+li.id.replace('sr-', ''));
        });
        input.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== input) { list.hidden = true; input.setAttribute('aria-expanded', 'false'); if (!input.value) el.app.classList.remove('is-search'); } }, 150); });
    }

    // =================================================================== KEYBOARD
    function neighbor(id, dir) {
        var p = T.byId[id];
        if (dir === 'up') {
            var ps = (p.parents || []).slice();
            if (!ps.length) { // married-in: go to spouse's parents
                var sp = (p.spouses || []).map(function (s) { return T.byId[s.id]; }).filter(function (s) { return s.parents && s.parents.length; })[0];
                if (sp) ps = sp.parents.slice();
            }
            ps.sort(function (a, b) { return (T.byId[b].isDirectLine ? 1 : 0) - (T.byId[a].isDirectLine ? 1 : 0) || L.pos[a].x - L.pos[b].x; });
            return ps[0];
        }
        if (dir === 'down') {
            var cs = (p.children || []).slice().sort(function (a, b) { return (T.byId[b].isDirectLine ? 1 : 0) - (T.byId[a].isDirectLine ? 1 : 0) || L.pos[a].x - L.pos[b].x; });
            return cs[0];
        }
        var row = L.rows[p.generation], i = row.indexOf(id);
        return row[i + (dir === 'left' ? -1 : 1)];
    }
    function stepId(id, d) { var i = L.order.indexOf(id); return i < 0 ? null : L.order[i + d] || null; }
    function bindKeys() {
        var map = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right' };
        document.addEventListener('keydown', function (e) {
            if (window.FamilyMediaViewer && window.FamilyMediaViewer.isOpen()) return;      // the viewer has the keyboard
            var t = e.target, tag = (t.tagName || '').toLowerCase();
            if (tag === 'input' || tag === 'select' || tag === 'textarea' || t.isContentEditable) return;
            if (e.altKey || e.ctrlKey || e.metaKey) return;
            var onCard = t.closest && t.closest('.card');
            var inDrawer = !!(t.closest && t.closest('.tc-drawer'));
            // compare mode: R on a card, arrows choose, Enter shows the relationship
            if (R.on && e.key === 'Escape') { e.preventDefault(); endRelate(false); return; }
            if (R.pick) {
                if (e.key === 'Escape') { e.preventDefault(); var f = R.from; cancelPick(true); if (cardEls[f]) cardEls[f].focus({ preventScroll: true }); return; }
                if (map[e.key]) {
                    e.preventDefault();
                    var cur = R.to || R.from, d2 = map[e.key];
                    var nx = d2 === 'left' ? stepId(cur, -1) : d2 === 'right' ? stepId(cur, 1) : neighbor(cur, d2);
                    if (nx === R.from) nx = d2 === 'left' ? stepId(nx, -1) : d2 === 'right' ? stepId(nx, 1) : neighbor(nx, d2);
                    if (nx) { pickHover(nx); cardEls[nx].focus({ preventScroll: true }); ensureVisible(nx); el.live.textContent = D.byId[nx].displayName + ': ' + (relationship(R.from, nx) || I.t('tree.noLinkLower')); }
                    return;
                }
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (R.to) pickChoose(R.to); else if (onCard && onCard.dataset.id !== R.from) pickChoose(onCard.dataset.id); return; }
                if (e.key === 'Tab') cancelPick(false);
                return;
            }
            if (R.shown && e.key === 'Escape') { e.preventDefault(); closeRelPop(true); return; }
            if (onCard && (e.key === 'r' || e.key === 'R')) { e.preventDefault(); startPick(onCard.dataset.id, true); return; }
            if (map[e.key] && (onCard || S.drawerFor)) {
                // arrows always move through the tree: left and right in reading order, up to a parent, down to a child
                e.preventDefault();
                var from = onCard ? onCard.dataset.id : S.drawerFor;
                var dir = map[e.key];
                var n = dir === 'left' ? stepId(from, -1) : dir === 'right' ? stepId(from, 1) : neighbor(from, dir);
                if (n) { select(n, { open: !!S.drawerFor, focus: !!onCard || !inDrawer, ensure: true }); if (inDrawer) keepDrawerFocus(); }
                else nudge(dir);
                return;
            }
            if (onCard && (e.key === 'Enter' || e.key === ' ')) {
                e.preventDefault();
                var id = onCard.dataset.id;
                if (S.drawerFor === id && e.key === 'Enter') setExpanded(true, true); else select(id, { open: true, focus: true });
                return;
            }
            if (e.key === 'Escape') {
                if (!el.legend.hidden) { el.legend.hidden = true; el.keyToggle.setAttribute('aria-expanded', 'false'); return; }
                if (S.expanded) { setExpanded(false, false); el.drRead.focus({ preventScroll: true }); return; }
                if (S.drawerFor) { var was = S.sel; closeDrawer(); if (was && cardEls[was]) cardEls[was].focus({ preventScroll: true }); return; }
                if (S.sel) clearSelection();
                return;
            }
            if (inDrawer) return;
            var r = el.viewport.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            if (e.key === '+' || e.key === '=') zoomAt(cx, cy, S.s * 1.2, true);
            else if (e.key === '-' || e.key === '_') zoomAt(cx, cy, S.s / 1.2, true);
            else if (e.key === '0') fitView(true);
        });
    }
    function nudge(dir) {
        var b = dir === 'left' ? el.drPrev : dir === 'right' ? el.drNext : null;
        var msg = I.t('tree.nudge.' + dir);
        el.live.textContent = msg;
        if (b && !el.drawer.hidden) { b.classList.remove('is-bump'); void b.offsetWidth; b.classList.add('is-bump'); }
    }
    function trapFocus(e, root) {
        var f = Array.prototype.filter.call(root.querySelectorAll('a[href], button:not([disabled]), [tabindex="0"], input, select'), function (n) { return n.offsetParent !== null; });
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }

    // =================================================================== RELATE: drag the dot on one card onto another
    var R = { on: false, pick: false, from: null, to: null, pid: null, moved: false, dx: 0, dy: 0, px: 0, py: 0, sx: 0, sy: 0, ex: 0, ey: 0, raf: null, shown: null, path: null, info: null, kbd: null };
    function dotAt(id) { var p = L.pos[id], o = 15 * clamp(0.8 / S.s, 1, 2.4); return { x: p.x + CW - o, y: p.y + CH - o }; }
    function screenToWorld(cx, cy) { var r = el.viewport.getBoundingClientRect(); return { x: (cx - r.left - S.tx) / S.s, y: (cy - r.top - S.ty) / S.s }; }
    function worldToScreen(wx, wy) { var r = el.viewport.getBoundingClientRect(); return { x: r.left + S.tx + wx * S.s, y: r.top + S.ty + wy * S.s }; }
    function cardAt(w, pad) {
        var best = null, bd = Infinity;
        Object.keys(L.pos).forEach(function (id) {
            var p = L.pos[id];
            var dx = Math.max(p.x - w.x, 0, w.x - (p.x + CW)), dy = Math.max(p.y - w.y, 0, w.y - (p.y + CH));
            var d = Math.hypot(dx, dy);
            if (d <= pad && d < bd) { bd = d; best = id; }
        });
        return best;
    }
    function overCanvas(cx, cy) {
        var n = document.elementFromPoint(cx, cy);
        return !!(n && el.viewport.contains(n));
    }
    function bindRelate() {
        if (window.ResizeObserver) new ResizeObserver(function () { positionRelPop(); }).observe(el.stage);
        sizeRelLayer();
        el.cards.addEventListener('pointerdown', function (e) {
            var dot = e.target.closest && e.target.closest('.c-link'); if (!dot) return;
            if (e.pointerType === 'mouse' && e.button !== 0) return;
            e.preventDefault(); e.stopPropagation();
            startRelate(dot.closest('.card').dataset.id, e);
            try { dot.setPointerCapture(e.pointerId); } catch (_) {}
        });
        document.addEventListener('pointermove', function (e) { if (R.on && e.pointerId === R.pid) { R.px = e.clientX; R.py = e.clientY; if (!R.moved && Math.hypot(R.px - R.dx, R.py - R.dy) > 6) { R.moved = true; el.app.classList.add('is-relating'); } } });
        document.addEventListener('pointerup', function (e) { if (R.on && e.pointerId === R.pid) endRelate(true); });
        document.addEventListener('pointercancel', function (e) { if (R.on && e.pointerId === R.pid) endRelate(false); });
        window.addEventListener('blur', function () { if (R.on) endRelate(false); });
        el.relPop.addEventListener('click', function (e) {
            if (e.target.closest('[data-rel-close]')) { closeRelPop(true); return; }
            var sw = e.target.closest('[data-rel-swap]'); if (sw) { showRelation(R.shown.b, R.shown.a, true); return; }
            var go = e.target.closest('[data-person]'); if (go) { var id = go.dataset.person; select(id, { open: true, ensure: true }); }
        });
        el.relPop.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); closeRelPop(true); } });
        el.relPop.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
    }
    function sizeRelLayer() {
        el.relLayer.setAttribute('width', L.width); el.relLayer.setAttribute('height', L.height);
        el.relLayer.setAttribute('viewBox', '0 0 ' + L.width + ' ' + L.height);
    }
    function startRelate(id, e) {
        closeRelPop(false); cancelPick(false);
        stopAnim(); hideTip(); clearTimeout(hoverT); S.hover = null;
        R.on = true; R.pick = false; R.from = id; R.to = null; R.pid = e.pointerId; R.moved = false;
        R.dx = R.px = e.clientX; R.dy = R.py = e.clientY;
        var s = dotAt(id); R.sx = R.ex = s.x; R.sy = R.ey = s.y;
        el.app.classList.remove('is-focus');
        cardEls[id].classList.add('is-rel-a');
        el.relLayer.classList.add('is-on'); el.relLayer.classList.remove('is-set');
        bubble(null);
        loop();
    }
    function loop() {
        cancelAnimationFrame(R.raf);
        R.raf = requestAnimationFrame(function step() {
            if (!R.on && !R.pick) return;
            if (R.on) {
                autoPan();
                var w = screenToWorld(R.px, R.py);
                var t = R.moved && overCanvas(R.px, R.py) ? cardAt(w, 14 / S.s) : null;
                if (t === R.from) t = null;
                if (t !== R.to) setRelTarget(t);
                var aim = R.to ? dotAt(R.to) : w;
                var k = R.to ? 0.38 : 0.62;
                R.ex += (aim.x - R.ex) * k; R.ey += (aim.y - R.ey) * k;
                if (!R.moved) { R.ex = R.sx; R.ey = R.sy; }
                drawRel();
                moveBubble(R.px, R.py);
            } else if (R.pick) {
                var anchor = cardEls[R.to || R.from];
                if (anchor) { var ar = anchor.getBoundingClientRect(); moveBubble(ar.right - 10, ar.bottom - 6); }
            }
            R.raf = requestAnimationFrame(step);
        });
    }
    function autoPan() {
        if (!R.moved) return;
        var r = el.viewport.getBoundingClientRect(), edge = 64, vx = 0, vy = 0;
        if (R.px < r.left - 40 || R.px > r.right + 40 || R.py < r.top - 40 || R.py > r.bottom + 40) return;
        if (R.px < r.left + edge) vx = (r.left + edge - R.px);
        else if (R.px > r.right - edge) vx = -(R.px - (r.right - edge));
        if (R.py < r.top + edge + 40) vy = (r.top + edge + 40 - R.py);
        else if (R.py > r.bottom - edge) vy = -(R.py - (r.bottom - edge));
        if (!vx && !vy) return;
        var sp = function (v) { var t = Math.min(1, Math.abs(v) / edge); return (v < 0 ? -1 : 1) * 26 * t * t; };
        S.tx += sp(vx); S.ty += sp(vy); apply();
    }
    function drawRel() {
        var sx = R.sx, sy = R.sy, ex = R.ex, ey = R.ey;
        var dx = ex - sx, dy = ey - sy, len = Math.hypot(dx, dy) || 1;
        var nx = -dy / len, ny = dx / len; if (ny > 0) { nx = -nx; ny = -ny; }
        var bend = Math.min(len * 0.2, 150);
        var cx = (sx + ex) / 2 + nx * bend, cy = (sy + ey) / 2 + ny * bend;
        var d = 'M' + sx.toFixed(1) + ' ' + sy.toFixed(1) + 'Q' + cx.toFixed(1) + ' ' + cy.toFixed(1) + ' ' + ex.toFixed(1) + ' ' + ey.toFixed(1);
        el.relLine.setAttribute('d', d); el.relGlow.setAttribute('d', d);
        el.relGrad.setAttribute('x1', sx); el.relGrad.setAttribute('y1', sy); el.relGrad.setAttribute('x2', ex); el.relGrad.setAttribute('y2', ey);
        var k = 1 / S.s;
        el.relStart.setAttribute('cx', sx); el.relStart.setAttribute('cy', sy); el.relStart.setAttribute('r', (5.5 * Math.min(k, 2.4)).toFixed(2));
        el.relEnd.setAttribute('cx', ex); el.relEnd.setAttribute('cy', ey); el.relEnd.setAttribute('r', ((R.to ? 7 : 5.5) * Math.min(k, 2.4)).toFixed(2));
        el.relRing.setAttribute('cx', ex); el.relRing.setAttribute('cy', ey); el.relRing.setAttribute('r', (13 * Math.min(k, 2.4)).toFixed(2));
        el.relLayer.classList.toggle('has-target', !!R.to);
        el.relLayer.style.setProperty('--rk', Math.min(k, 2.4));
    }
    function setRelTarget(id) {
        if (R.to && cardEls[R.to]) cardEls[R.to].classList.remove('is-rel-b');
        R.to = id;
        if (!id) { paint({}, false); clearRelPath(); bubble(null); return; }
        cardEls[id].classList.add('is-rel-b');
        var info = relInfo(R.from, id), path = relPath(R.from, id);
        markRelPath(path);
        bubble(info, id);
        if (navigator.vibrate && R.moved && !R.kbd) { try { navigator.vibrate(6); } catch (_) {} }
    }
    function markRelPath(path) {
        clearRelPath();
        var set = {}; (path || []).forEach(function (s) { set[s.id] = true; });
        set[R.from] = true; if (R.to) set[R.to] = true;
        Object.keys(set).forEach(function (k) { if (cardEls[k]) cardEls[k].classList.add('is-rel-path'); });
        paint(set, true, path);
    }
    function clearRelPath() { Object.keys(cardEls).forEach(function (k) { cardEls[k].classList.remove('is-rel-path'); }); }
    function bubble(info, id) {
        var b = el.relBubble;
        if (!R.moved && !R.pick) { b.hidden = true; return; }
        if (!info) {
            b.innerHTML = '<span class="rb-hint">' + (R.pick ? I.t('tree.pickHint', { name: esc(shortName(D.byId[R.from])) }) : I.t('tree.dropHint')) + '</span>';
            b.classList.remove('has-rel');
        } else {
            var to = D.byId[id];
            b.innerHTML = '<b>' + esc(to.displayName) + '</b><span>' + esc(info.label ? cap(info.label) : I.t('tree.noLink')) + '</span>';
            b.classList.add('has-rel');
        }
        b.hidden = false;
    }
    function moveBubble(x, y) {
        var b = el.relBubble; if (b.hidden) return;
        var r = el.stage.getBoundingClientRect(), w = b.offsetWidth, h = b.offsetHeight;
        var lx = x - r.left + 18, ly = y - r.top + 20;
        if (lx + w > r.width - 8) lx = x - r.left - w - 18;
        if (ly + h > r.height - 8) ly = y - r.top - h - 18;
        b.style.transform = 'translate(' + Math.round(lx) + 'px,' + Math.round(ly) + 'px)';
    }
    function endRelate(commit) {
        if (!R.on) return;
        R.on = false;
        var from = R.from, to = R.to;
        if (commit && !R.moved) { startPick(from); return; }
        if (commit && to) { showRelation(from, to); return; }
        retract();
    }
    function retract() {
        cancelAnimationFrame(R.raf);
        var ex0 = R.ex, ey0 = R.ey, t0 = performance.now(), dur = reduced() ? 0 : 170;
        el.relBubble.hidden = true;
        if (R.to && cardEls[R.to]) cardEls[R.to].classList.remove('is-rel-b');
        R.to = null; clearRelPath();
        (function step(now) {
            var t = dur ? Math.min(1, (now - t0) / dur) : 1, e = 1 - Math.pow(1 - t, 3);
            R.ex = ex0 + (R.sx - ex0) * e; R.ey = ey0 + (R.sy - ey0) * e; drawRel();
            if (t < 1) R.raf = requestAnimationFrame(step); else resetRelate();
        })(t0);
    }
    function resetRelate() {
        cancelAnimationFrame(R.raf);
        R.on = false; R.pick = false; R.kbd = null;
        if (R.from && cardEls[R.from]) cardEls[R.from].classList.remove('is-rel-a');
        if (R.to && cardEls[R.to]) cardEls[R.to].classList.remove('is-rel-b');
        R.from = null; R.to = null;
        clearRelPath();
        el.relLayer.classList.remove('is-on', 'is-set', 'has-target');
        el.app.classList.remove('is-relating', 'is-rel-pick');
        el.relBubble.hidden = true;
        highlight(S.hover || S.sel);
    }
    // tap the dot (or press R) then choose a person: works with touch, mouse and keyboard
    function startPick(id, viaKeyboard) {
        closeRelPop(false);
        if (!R.from || R.from !== id) { resetRelate(); R.from = id; var s = dotAt(id); R.sx = R.ex = s.x; R.sy = R.ey = s.y; cardEls[id].classList.add('is-rel-a'); }
        R.pick = true; R.on = false; R.moved = false; R.kbd = viaKeyboard ? id : null;
        el.app.classList.add('is-rel-pick'); el.relLayer.classList.add('is-on');
        el.app.classList.remove('is-focus');
        drawRel();
        var r = cardEls[id].getBoundingClientRect();
        R.px = r.right; R.py = r.bottom;
        bubble(null); moveBubble(r.right, r.bottom);
        loop();
        el.live.textContent = I.t('tree.comparing', { name: D.byId[id].displayName }) + ' ' + (viaKeyboard ? I.t('tree.comparingKeys') : I.t('tree.comparingTouch'));
    }
    function pickHover(id) {
        if (!R.pick || id === R.from) id = R.pick ? null : id;
        if (id === R.to) return;
        setRelTarget(id);
        var aim = id ? dotAt(id) : { x: R.sx, y: R.sy };
        R.ex = aim.x; R.ey = aim.y; drawRel();
        if (id) { var r = cardEls[id].getBoundingClientRect(); moveBubble(r.right - 10, r.bottom - 6); }
    }
    function pickChoose(id) {
        if (!R.pick) return false;
        if (!id || id === R.from) { cancelPick(true); return true; }
        if (R.to !== id) pickHover(id);
        showRelation(R.from, id);
        return true;
    }
    function cancelPick(announce) {
        if (!R.pick) return;
        resetRelate();
        if (announce) el.live.textContent = I.t('tree.compareCancelled');
    }
    function showRelation(a, b, swapped) {
        cancelAnimationFrame(R.raf);
        if (R.from && R.from !== a && cardEls[R.from]) cardEls[R.from].classList.remove('is-rel-a');
        if (R.to && R.to !== b && cardEls[R.to]) cardEls[R.to].classList.remove('is-rel-b');
        R.on = false; R.pick = false; R.from = a; R.to = b;
        cardEls[a].classList.add('is-rel-a'); cardEls[b].classList.add('is-rel-b');
        var s = dotAt(a), t = dotAt(b);
        R.sx = s.x; R.sy = s.y; R.ex = t.x; R.ey = t.y;
        el.app.classList.remove('is-rel-pick'); el.app.classList.add('is-relating');
        el.relLayer.classList.add('is-on', 'is-set'); drawRel();
        el.relBubble.hidden = true;
        var info = relInfo(a, b), back = relInfo(b, a), path = relPath(a, b);
        markRelPath(path);
        R.shown = { a: a, b: b, info: info, path: path };
        el.relPop.innerHTML = relPopHTML(info, back, path);
        el.relPop.hidden = false; el.app.classList.add('has-relpop');
        el.relPop.classList.remove('is-in'); void el.relPop.offsetWidth; el.relPop.classList.add('is-in');
        positionRelPop();
        ensureBoth(a, b);
        var x = el.relPop.querySelector('[data-rel-close]');
        if (R.kbd || swapped) x.focus({ preventScroll: true });
        R.kbd = null;
        el.live.textContent = relSentence(info) + '.';
    }
    function ensureBoth(a, b) {
        var pa = L.pos[a], pb = L.pos[b], ar = safeArea(), st = el.stage.getBoundingClientRect(), vr = el.viewport.getBoundingClientRect();
        var right = isMobile() ? ar.w - ar.right : Math.min(ar.w - ar.right, relDock().x - (vr.left - st.left) - 20);
        var bottom = isMobile() ? Math.min(ar.h - ar.bottom, el.relPop.getBoundingClientRect().top - vr.top - 12) : ar.h - ar.bottom;
        var minX = Math.min(pa.x, pb.x) - 24, maxX = Math.max(pa.x, pb.x) + CW + 24, minY = Math.min(pa.y, pb.y) - 24, maxY = Math.max(pa.y, pb.y) + CH + 24;
        var x0 = minX * S.s + S.tx, x1 = maxX * S.s + S.tx, y0 = minY * S.s + S.ty, y1 = maxY * S.s + S.ty;
        if (x0 >= ar.left && x1 <= right && y0 >= ar.top && y1 <= bottom) return;
        var aw = right - ar.left, ah = bottom - ar.top;
        var s = clamp(Math.min(aw / (maxX - minX), ah / (maxY - minY), Math.max(S.s, 0.45)), MIN_Z, MAX_Z);
        var cx = ar.left + aw / 2, cy = ar.top + ah / 2;
        animateTo(cx - (minX + maxX) / 2 * s, cy - (minY + maxY) / 2 * s, s, reduced() ? 0 : 380);
    }
    function relSentence(info) {
        var A = D.byId[info.a], B = D.byId[info.b];
        if (info.kind === 'none') return I.t('tree.relNone', { a: A.displayName, b: B.displayName });
        if (info.kind === 'marriage') return I.t('tree.relMarriage', { a: A.displayName, b: B.displayName });
        return I.t('tree.relIs', { b: B.displayName, a: poss(shortName(A, B)), label: info.label });
    }
    function relPopHTML(info, back, path) {
        var A = D.byId[info.a], B = D.byId[info.b], an = shortName(A, B), bn = shortName(B, A);
        function av(p) { return '<span class="rp-av' + (p.isLiving ? ' is-living' : '') + '" aria-hidden="true">' + (p.photo ? '<img src="' + esc(p.photo) + '" alt="">' : esc(initials(p))) + '</span>'; }
        var main;
        if (info.kind === 'none') main = '<p class="rp-main" id="relPopTitle">' + I.t('tree.relNoneHtml', { a: esc(an), b: esc(bn) }) + '</p>';
        else if (info.kind === 'marriage' && path && path.length === 3 && path[1].type === 'spouse' && path[2].type === 'spouse') main = '<p class="rp-main" id="relPopTitle">' + I.t('tree.relBothMarried', { b: esc(B.displayName), a: esc(an), x: esc(D.byId[path[1].id].displayName) }) + '</p>';
        else if (info.kind === 'marriage') main = '<p class="rp-main" id="relPopTitle">' + I.t('tree.relMarriageHtml', { b: esc(B.displayName), a: esc(an) }) + '</p>';
        else main = '<p class="rp-main" id="relPopTitle">' + I.t('tree.relIsHtml', { b: esc(B.displayName), a: esc(poss(an)), label: esc(info.label) }) + '</p>' +
                    (back.label && back.kind !== 'marriage' ? '<p class="rp-rev">' + I.t('tree.relRev', { a: esc(an), b: esc(poss(bn)), label: esc(back.label) }) + '</p>' : '');
        var anc = '';
        if (info.kind === 'blood' && info.m > 0 && info.n > 0) {
            var names = info.commons.map(function (id) { return '<button type="button" class="rp-link" data-person="' + esc(id) + '">' + esc(D.byId[id].displayName) + '</button>'; }).join(' ' + I.t('q.and') + ' ');
            var pl = info.commons.length > 1 ? 's' : '';
            var term = function (k) { return k <= 3 ? I.t('tree.anc' + k + pl) : I.t('tree.ancN' + pl, { n: k - 2 }); };
            var how = info.m === info.n ? I.t('tree.ancBoth', { term: cap(term(info.m)) }) : I.t('tree.ancEach', { t1: cap(term(info.m)), a: an, t2: term(info.n), b: bn });
            anc = '<div class="rp-anc"><span class="rp-k">' + (info.commons.length > 1 ? I.t('tree.sharedAncestors') : I.t('tree.sharedAncestor')) + '</span>' + names +
                  '<small>' + esc(how) + (info.half ? I.t(D.byId[info.commons[0]].sex === 'M' ? 'tree.halfMothers' : 'tree.halfFathers') : '') + '</small></div>';
        } else if (info.kind === 'blood') {
            anc = '<div class="rp-anc"><small>' + esc(info.m === 0 ? I.n('tree.descends', info.n, { b: bn, a: an }) : I.n('tree.descends', info.m, { b: an, a: bn })) + '</small></div>';
        } else if ((info.kind === 'inlaw' || info.kind === 'step') && info.via) {
            anc = '<div class="rp-anc"><span class="rp-k">' + I.t('tree.throughMarriage') + '</span><button type="button" class="rp-link" data-person="' + esc(info.via) + '">' + esc(D.byId[info.via].displayName) + '</button></div>';
        }
        var steps = '';
        if (path && path.length > 1) {
            steps = path.map(function (s, i) {
                var p = D.byId[s.id], w = '';
                if (i > 0) { var prevP = D.byId[path[i - 1].id]; w = s.type === 'parent' ? kw(p, 'father', 'mother', 'parent') : s.type === 'child' ? kw(p, 'son', 'daughter', 'child') : spouseWord(prevP.id, p); w = poss(shortName(prevP)) + ' ' + w; }
                return '<li class="' + (i === 0 || i === path.length - 1 ? 'is-end' : '') + '">' + (w ? '<span class="rp-w">' + esc(w) + '</span>' : '') +
                       '<button type="button" data-person="' + esc(p.id) + '">' + av(p) + '<span>' + esc(p.displayName) + '</span></button></li>';
            }).join('');
            var n = path.length - 1;
            steps = '<details class="rp-path"' + (n <= 6 ? ' open' : '') + '><summary>' + I.t('tree.howConnect') + ' <span>' + I.n('tree.steps', n) + '</span></summary><ol>' + steps + '</ol></details>';
        }
        var notes = relNotes(path, info);
        if (info.kind === 'none') {
            [A, B].forEach(function (p) { if (!(p.parents || []).length && !(p.children || []).length && !(p.spouses || []).length) notes.push(I.t('tree.noteNoKin', { name: p.displayName })); });
        }
        var nh = notes.length ? '<ul class="rp-notes">' + notes.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>' : '';
        return '<div class="rp-head">' + av(A) + '<span class="rp-join" aria-hidden="true"></span>' + av(B) +
               '<button type="button" class="rp-icon" data-rel-swap aria-label="' + esc(I.t('tree.swap')) + '" title="' + esc(I.t('tree.swap')) + '"><svg class="i" viewBox="0 0 20 20" aria-hidden="true"><path d="M4 7h11l-3-3M16 13H5l3 3"/></svg></button>' +
               '<button type="button" class="rp-icon" data-rel-close aria-label="' + esc(I.t('tree.close')) + '" title="' + esc(I.t('tree.closeEsc')) + '"><svg class="i" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15"/></svg></button></div>' +
               main + anc + steps + nh;
    }
    // desktop: the card docks to the right of the canvas and the two people are kept in view beside it
    function relDock() {
        var st = el.stage.getBoundingClientRect(), w = Math.min(360, st.width - 24);
        var top = el.app.classList.contains('is-narrow') ? 64 : 136;
        return { x: st.width - w - 14, y: top, w: w };
    }
    function positionRelPop() {
        if (!R.shown || el.relPop.hidden) return;
        if (isMobile()) { el.relPop.style.transform = ''; return; }
        var d = relDock();
        el.relPop.style.transform = 'translate(' + Math.round(d.x) + 'px,' + Math.round(d.y) + 'px)';
    }
    function closeRelPop(restoreFocus) {
        if (!R.shown) return;
        var b = R.shown.b;
        R.shown = null;
        el.relPop.hidden = true; el.relPop.innerHTML = ''; el.app.classList.remove('has-relpop');
        resetRelate();
        if (restoreFocus && cardEls[b]) cardEls[b].focus({ preventScroll: true });
    }
    function setupViewpoint() {
        var sel = el.viewpoint;
        var people = D.people.slice().sort(function (a, b) { return a.generation - b.generation || L.pos[a.id].x - L.pos[b.id].x; });
        sel.innerHTML = people.map(function (p) { return '<option value="' + esc(p.id) + '">' + esc(p.displayName) + '</option>'; }).join('');
        var saved = VP.saved(D.byId);
        S.visitorId = visitorId();       // who the visitor said they are (visitor.enabled), if they are on this tree
        S.viewpoint = S.visitorId || saved || D.meta.rootPersonId;
        sel.value = S.viewpoint;
        markViewpoint();
        sel.addEventListener('change', function () {
            S.viewpoint = sel.value; if (!S.visitorId) VP.save(S.viewpoint);
            if (SD) SD.refresh();       // whose father's and mother's side
            markViewpoint(); if (S.drawerFor) renderDrawer(S.drawerFor);
        });
        window.addEventListener('familyvisitor:change', onVisitorChange);
    }
    // =================================================================== THE VISITOR (visitor.enabled)
    // The tree opens centred on the person the visitor said they are, and that person is the viewpoint for
    // "how are we related". Nothing is hidden or locked: the whole tree is still there to move around.
    // A site without visitor.enabled has no window.FamilyVisitor, so none of this does anything.
    function visitorId() {
        return VP.visitor(D.byId);
    }
    function centerVisitor(animate) { centerOn(S.visitorId, isMobile() ? 0.65 : 0.7, animate); }
    function onVisitorChange() {
        S.visitorId = visitorId();
        S.viewpoint = S.visitorId || VP.saved(D.byId) || D.meta.rootPersonId;
        el.viewpoint.value = S.viewpoint;
        if (SD) SD.refresh();
        markViewpoint();
        if (S.drawerFor) renderDrawer(S.drawerFor);
        if (/#\/person\//.test(location.hash)) return;   // a link to someone stays where it points
        if (S.visitorId) centerVisitor(true); else initialView();
    }
    function markViewpoint() {
        Object.keys(cardEls).forEach(function (k) {
            var on = k === S.viewpoint;
            cardEls[k].classList.toggle('is-viewpoint', on);
            var y = on && cardEls[k].querySelector('.c-you');
            if (y) y.textContent = S.visitorId && k === S.visitorId ? I.t('tree.youTag') : I.t('tree.viewpointTag');
        });
    }

    // =================================================================== DRAWER
    // Scroll a section to the top of the drawer by moving the drawer's own scroll box. scrollIntoView also moves every
    // ancestor that can scroll, and for the last section (which cannot reach the top) that pushed the drawer's frame up
    // and left a blank screen.
    function scrollToInDrawer(tg) {
        var body = el.drawerBody, toc = body.querySelector('.pf-toc');
        var top = tg.getBoundingClientRect().top - body.getBoundingClientRect().top + body.scrollTop - (toc ? toc.offsetHeight : 0) - 6;
        body.scrollTo({ top: Math.max(0, top), behavior: reduced() ? 'auto' : 'smooth' });
        tg.setAttribute('tabindex', '-1'); tg.focus({ preventScroll: true });
        [el.drawer, el.drawer.parentNode].forEach(function (n) { if (n && n.scrollTop) n.scrollTop = 0; });
    }
    // an occupation title opens the full profile (if the summary is showing) and goes to "Work and trade"
    function goToWork() {
        var go = function () { var tg = $('pf-work'); if (tg) scrollToInDrawer(tg); };
        if (S.expanded) { go(); return; }
        setExpanded(true, false);
        go();
        // the drawer is still widening, so the text reflows: settle once it has finished
        setTimeout(go, reduced() ? 0 : 360);
    }
    function bindDrawer() {
        el.drawerClose.addEventListener('click', function () { var was = S.sel; closeDrawer(); if (was && cardEls[was]) cardEls[was].focus({ preventScroll: true }); });
        el.drRead.addEventListener('click', function () { setExpanded(!S.expanded, true); });
        el.drExpand.addEventListener('click', function () { setExpanded(!S.expanded, true); });
        el.drPrev.addEventListener('click', function () { var n = stepId(S.drawerFor, -1); if (n) select(n, { open: true, ensure: true }); });
        el.drNext.addEventListener('click', function () { var n = stepId(S.drawerFor, 1); if (n) select(n, { open: true, ensure: true }); });
        el.drawerBody.addEventListener('click', function (e) {
            var sc = e.target.closest('[data-scroll]');
            if (sc) {
                e.preventDefault();
                var tg = document.getElementById(sc.dataset.scroll);
                if (tg) scrollToInDrawer(tg);
                return;
            }
            var og = e.target.closest('[data-occ-go]');
            if (og) { e.preventDefault(); goToWork(); return; }
            var go = e.target.closest('[data-go], [data-person]');
            if (go) { e.preventDefault(); select(go.dataset.go || go.dataset.person, { open: true, center: true }); keepDrawerFocus(); return; }
            var m = e.target.closest('[data-media]'); if (m) { openLightbox(S.drawerFor, +m.dataset.media, m); }
        });
        var tick = false;
        el.drawerBody.addEventListener('scroll', function () { if (!tick && S.expanded) { tick = true; requestAnimationFrame(function () { tick = false; spy(); }); } }, { passive: true });
    }
    function openDrawer(id) {
        var same = S.drawerFor === id;
        S.drawerFor = id;
        renderDrawer(id);
        if (el.drawer.hidden) { el.drawer.hidden = false; }
        syncNarrow();
        if (!same) el.drawerBody.scrollTop = 0;
        syncHash();
        drawMinimap(); syncRail();
    }
    function closeDrawer() {
        if (el.drawer.hidden) return;
        if (S.expanded) setExpanded(false, false, true);
        el.drawer.hidden = true; S.drawerFor = null; syncNarrow(); syncHash();
        if (S.sel && cardEls[S.sel]) cardEls[S.sel].classList.remove('is-selected');
        S.sel = null; highlight(S.hover); drawMinimap();
        setTimeout(afterResize, 0);
    }
    function setExpanded(on, moveFocus, quiet) {
        on = !!on;
        var changed = on !== S.expanded;
        S.expanded = on;
        el.drawer.classList.toggle('is-expanded', on);
        el.app.classList.toggle('is-expanded', on);
        document.body.classList.toggle('dr-expanded', on);
        el.drRead.setAttribute('aria-expanded', String(on));
        el.drExpand.setAttribute('aria-expanded', String(on));
        el.drExpand.setAttribute('aria-label', on ? I.t('tree.collapse') : I.t('tree.expand'));
        el.drExpand.title = on ? I.t('tree.collapse') : I.t('tree.expand');
        el.drReadTxt.textContent = on ? I.t('tree.backToSummary') : I.t('tree.readFull');
        el.drEscTxt.textContent = on ? I.t('tree.keysSummary') : I.t('tree.keysClose');
        if (quiet) return;
        if (S.drawerFor) { renderDrawer(S.drawerFor); el.drawerBody.scrollTop = 0; }
        syncHash();
        if (changed) setTimeout(afterResize, reduced() ? 0 : 320);
        if (moveFocus) {
            if (on) { var h = $('drawerName'); if (h) h.focus({ preventScroll: true }); }
            else el.drRead.focus({ preventScroll: true });
        }
        el.live.textContent = on ? I.t('tree.showingFull') : I.t('tree.showingSummary');
    }
    function keepDrawerFocus() {
        // the panel content is re-rendered; keep keyboard focus inside the panel instead of dropping it to the page
        if (!el.drawer.contains(document.activeElement)) el.drawerBody.focus({ preventScroll: true });
    }
    function afterResize() {
        syncNarrow(); apply();
        if (S.sel && L.pos[S.sel]) centerOn(S.sel, S.s);
    }
    function syncHash() {
        var want = S.expanded && S.drawerFor ? '#/person/' + S.drawerFor : '';
        if ((location.hash || '') !== want) {
            try { history.replaceState(null, '', location.pathname + location.search + want); } catch (err) { /* file:// */ }
        }
        document.title = S.drawerFor && S.expanded ? D.byId[S.drawerFor].displayName + (SITE_NAME ? ' · ' + SITE_NAME : '') : BASE_TITLE;
    }
    function syncBar(id) {
        var i = L.order.indexOf(id), prev = L.order[i - 1], next = L.order[i + 1];
        [[el.drPrev, el.drPrevName, prev, 'prev'], [el.drNext, el.drNextName, next, 'next']].forEach(function (x) {
            var btn = x[0], q = x[2] ? D.byId[x[2]] : null, dir = x[3];
            btn.disabled = !q;
            x[1].textContent = q ? q.displayName : (dir === 'prev' ? I.t('tree.startOfTree') : I.t('tree.endOfTree'));
            btn.setAttribute('aria-label', q ? I.t(dir === 'prev' ? 'tree.prevPerson' : 'tree.nextPerson', { name: q.displayName }) : I.t(dir === 'prev' ? 'tree.noPrev' : 'tree.noNext'));
            btn.title = q ? I.t(dir === 'prev' ? 'tree.prevTitle' : 'tree.nextTitle', { name: q.displayName }) : '';
        });
        el.drPos.textContent = I.t('tree.position', { i: i + 1, n: L.order.length });
        el.drPos.title = I.t('tree.positionTitle');
    }
    function spy() {
        var b = el.drawerBody, toc = b.querySelector('.pf-toc'); if (!toc) return;
        var line = b.getBoundingClientRect().top + toc.offsetHeight + 24, cur = null;
        b.querySelectorAll('.pf-sec').forEach(function (sec) { if (sec.getBoundingClientRect().top <= line) cur = sec.id; });
        if (b.scrollTop + b.clientHeight >= b.scrollHeight - 4) { var all = b.querySelectorAll('.pf-sec'); if (all.length) cur = all[all.length - 1].id; }
        toc.querySelectorAll('a').forEach(function (a) {
            var on = a.dataset.scroll === cur;
            a.classList.toggle('is-current', on);
            if (on) { a.setAttribute('aria-current', 'location'); var l = a.offsetLeft - 16; if (l < toc.scrollLeft || a.offsetLeft + a.offsetWidth > toc.scrollLeft + toc.clientWidth) toc.scrollLeft = l; }
            else a.removeAttribute('aria-current');
        });
    }
    function monoHTML(p, cls) { return '<div class="mono' + (p.isLiving ? ' is-living' : '') + (cls ? ' ' + cls : '') + '" aria-hidden="true">' + esc(initials(p)) + '</div>'; }
    function famList(p) {
        var byId = D.byId, out = [];
        (p.parents || []).forEach(function (id) { out.push({ id: id, rel: byId[id].sex === 'F' ? 'mother' : 'father' }); });
        (p.spouses || []).slice().sort(function (a, b) { return a.order - b.order; }).forEach(function (s) { out.push({ id: s.id, rel: s.relation === 'partner' ? (byId[s.id].sex === 'F' ? 'partnerF' : 'partner') : (byId[s.id].sex === 'F' ? 'wife' : 'husband'), ord: s.relation !== 'partner' && (p.spouses || []).length > 1 ? s.order : 0 }); });
        siblings(p).forEach(function (id) { out.push({ id: id, rel: byId[id].sex === 'F' ? 'sister' : byId[id].sex === 'M' ? 'brother' : 'sibling' }); });
        (p.children || []).forEach(function (id) { out.push({ id: id, rel: byId[id].sex === 'F' ? 'daughter' : byId[id].sex === 'M' ? 'son' : 'child' }); });
        return out;
    }
    // a family member's relation to the person, in words: "wife (1st)"
    function famRelText(f) { return I.t('kin.' + f.rel) + (f.ord ? ' (' + I.t(f.ord === 1 ? 'tree.firstParen' : 'tree.secondParen') + ')' : ''); }
    function siblings(p) {
        var set = {};
        (p.parents || []).forEach(function (pid) { (D.byId[pid].children || []).forEach(function (c) { if (c !== p.id) set[c] = true; }); });
        return Object.keys(set).sort(function (a, b) { return (D.byId[a].order || 0) - (D.byId[b].order || 0); });
    }
    function chipAv(p) { return '<span class="ch-av" aria-hidden="true">' + (p.photo ? '<img src="' + esc(p.photo) + '" alt="">' : esc(initials(p))) + '</span>'; }
    function renderDrawer(id) {
        var p = D.byId[id];
        syncBar(id);
        if (S.expanded) {
            el.drawerBody.innerHTML = '<article class="pf-article dr-article">' + profileHTML(p) + '</article>';
            spy();
            return;
        }
        var hero = p.portrait ? '<div class="dr-hero"><img src="' + esc(p.portrait) + '" alt="' + esc(I.t('tree.portraitOf', { name: p.displayName })) + '"></div>'
                 : p.photo ? '<div class="dr-hero is-mono"><div class="mono mono--photo"><img src="' + esc(p.photo) + '" alt="' + esc(I.t('tree.portraitOf', { name: p.displayName })) + '"></div></div>'
                 : '<div class="dr-hero is-mono">' + monoHTML(p) + '</div>';
        var variants = (p.nameVariants || []).filter(function (v) { return v.name !== p.displayName; });
        var life = '';
        {
            if (p.birth) life += '<dt>' + I.t('tree.born') + '</dt><dd>' + esc(p.birth.display) + (p.birth.place ? ', ' + esc(p.birth.place) : '') + (p.birth.alternates ? ' <span class="note">' + esc(I.t('tree.orAlt', { dates: p.birth.alternates.map(function (a) { return a.display; }).join(', ') })) + '</span>' : '') + '</dd>';
            if (p.death) life += '<dt>' + I.t('tree.died') + '</dt><dd>' + esc(p.death.display) + (p.death.place ? ', ' + esc(p.death.place) : '') + '</dd>';
            if (p.burial) life += '<dt>' + I.t('tree.buried') + '</dt><dd>' + esc(p.burial.display) + '</dd>';
            var occ = window.FamilyOccupations, occLine = occ ? occ.lineHTML(p) : '';
            if (occLine) life += '<dt>' + esc(occ.lineLabel(p)) + '</dt><dd>' + occLine + '</dd>';
            if (p.immigration && p.immigration.ship) life += '<dt>' + I.t('tree.arrived') + '</dt><dd>' + esc(p.immigration.ship) + ', ' + esc(fmtDate(p.immigration.date)) + '</dd>';
            var places = uniq((p.residences || []).map(function (r) { return r.place; }));
            if (places.length) life += '<dt>' + I.t('tree.lived') + '</dt><dd>' + esc(places.join('; ')) + '</dd>';
        }
        if (p.isLiving && !life) life = '<dt>' + I.t('tree.status') + '</dt><dd>' + I.t('tree.living') + '</dd>';
        var rel = relationship(S.viewpoint, id);
        var vp = D.byId[S.viewpoint];
        var media = (p.media || []).map(function (m, i) {
            return '<button type="button" data-media="' + i + '" aria-label="' + esc(I.t('tree.openItem', { caption: m.caption })) + '"><img src="' + esc(m.thumb) + '" alt="" loading="lazy"></button>';
        }).join('');
        var fam = famList(p).map(function (f) { var q = D.byId[f.id]; return '<button type="button" class="chip" data-go="' + esc(q.id) + '">' + chipAv(q) + esc(q.displayName) + ' <small>' + esc(famRelText(f)) + '</small></button>'; }).join('');
        el.drawerBody.innerHTML =
            hero + '<div class="dr-in">' +
            '<p class="dr-kicker">' + (p.isDirectLine ? esc(directLabel()) + ' · ' : '') + esc(I.t('tree.generation', { g: genLabel(p.generation) })) + '</p>' +
            '<h2 class="dr-name" id="drawerName">' + esc(p.displayName) + '</h2>' +
            (p.disambiguator ? '<p class="dr-dis">' + esc(p.disambiguator) + '</p>' : '') +
            (variants.length ? '<p class="dr-variants"><b>' + I.t('tree.alsoRecordedBold') + '</b> ' + esc(variants.map(function (v) { return v.name; }).join(' · ')) + '</p>' : '') +
            '<dl class="dr-life">' + life + '</dl>' +
            (rel ? '<p class="dr-rel"><span>' + esc(I.t('tree.relationshipTo', { name: vp.givenNames || vp.displayName })) + '</span>' + esc(cap(rel)) + '</p>' : '') +
            '<p class="dr-summary">' + esc(p.summary) + '</p>' +
            (media ? '<div class="dr-sec"><h3>' + I.t('tree.recordsPhotos') + '</h3><div class="strip">' + media + '</div></div>' : '') +
            (fam ? '<div class="dr-sec"><h3>' + I.t('tree.family') + '</h3><div class="chips">' + fam + '</div></div>' : '') +
            '</div>';
    }
    function genLabel(g) { var x = (D.meta.generations || []).filter(function (r) { return r.generation === g; })[0]; return x ? x.label : String(g + 1); }
    function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
    function uniq(a) { var o = []; a.forEach(function (x) { if (x && o.indexOf(x) < 0) o.push(x); }); return o; }
    var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    function fmtDate(d) {
        if (!d) return '';
        if (I.lang !== 'en') return I.date(d, { short: true });
        var m = String(d).match(/^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/); if (!m) return d;
        if (m[3]) return (+m[3]) + ' ' + MONTHS[+m[2] - 1] + ' ' + m[1];
        if (m[2]) return MONTHS[+m[2] - 1] + ' ' + m[1];
        return m[1];
    }

    // =================================================================== ROUTER
    // #/person/<id> opens that person's full story in the expanded panel. The panel keeps the hash in step with replaceState.
    function route() {
        var m = location.hash.match(/^#\/person\/([a-z0-9\-]+)/);
        if (m && D.byId[m[1]]) {
            var id = m[1];
            if (!S.expanded) setExpanded(true, false, true);
            if (S.sel !== id) select(id, { open: true, ensure: false }); else openDrawer(id);
            el.drawerBody.scrollTop = 0;
            var h = $('drawerName'); if (h) h.focus({ preventScroll: true });
            setTimeout(afterResize, 0);
        } else if (S.expanded) {
            setExpanded(false, false);
        }
    }
    // ---- markdown with footnotes
    function sourceNumbers(p) {
        var order = [], seen = {};
        function add(id) { if (id && !seen[id] && D.sources[id]) { seen[id] = true; order.push(id); } }
        (p.story || '').replace(/\[\^([a-z0-9\-]+)\]/g, function (_, id) { add(id); return ''; });
        function addAll(a) { (a || []).forEach(add); }
        ['birth', 'death', 'burial'].forEach(function (k) { if (p[k]) { addAll(p[k].sourceIds); (p[k].alternates || []).forEach(function (x) { addAll(x.sourceIds); }); } });
        (p.voyages || []).forEach(function (v) { addAll(v.sourceIds); });
        if (p.immigration) addAll(p.immigration.sourceIds);
        (p.residences || []).forEach(function (r) { addAll(r.sourceIds); });
        (p.occupations || []).forEach(function (r) { addAll(r.sourceIds); (r.evidence || []).forEach(function (e) { add(e.sourceId); }); });
        (p.spouses || []).forEach(function (r) { addAll(r.sourceIds); });
        (p.facts || []).forEach(function (r) { addAll(r.sourceIds); });
        (p.nameVariants || []).forEach(function (r) { addAll(r.sourceIds); });
        (p.timeline || []).forEach(function (r) { addAll(r.sourceIds); });
        (p.media || []).forEach(function (m) { add(m.sourceId); });
        var num = {}; order.forEach(function (id, i) { num[id] = i + 1; });
        return { order: order, num: num };
    }
    function inline(s, num) {
        s = esc(s);
        s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/\*([^*]+)\*/g, '<em>$1</em>');
        s = s.replace(/\[([^\]]+)\]\((https?:[^)\s]+|[a-z0-9\-\.\/#]+)\)/g, '<a href="$2">$1</a>');
        s = s.replace(/(?:\[\^[a-z0-9\-]+\])+/g, function (run) {
            var ids = run.match(/[a-z0-9\-]+/g) || [];
            var links = ids.filter(function (id) { return num[id]; }).map(function (id) {
                var n = num[id];
                return '<a href="#src-' + n + '" data-scroll="src-' + n + '" aria-label="' + esc(I.t('tree.sourceN', { n: n })) + '">' + n + '</a>';
            });
            return links.length ? '<sup class="fn">' + links.join(',') + '</sup>' : '';
        });
        return s;
    }
    function md(text, num) {
        var out = [], list = null;
        String(text || '').split(/\n\s*\n/).forEach(function (block) {
            block = block.trim(); if (!block) return;
            if (/^## /.test(block)) { out.push('<h4>' + inline(block.slice(3), num) + '</h4>'); return; }
            if (/^- /m.test(block) && block.split('\n').every(function (l) { return /^- /.test(l.trim()) || !l.trim(); })) {
                out.push('<ul>' + block.split('\n').filter(function (l) { return l.trim(); }).map(function (l) { return '<li>' + inline(l.trim().slice(2), num) + '</li>'; }).join('') + '</ul>');
                return;
            }
            out.push('<p>' + inline(block.replace(/\n/g, ' '), num) + '</p>');
        });
        return out.join('');
    }
    function srcRefs(ids, num) {
        var links = (ids || []).filter(function (id) { return num[id]; }).map(function (id) {
            return '<a href="#src-' + num[id] + '" data-scroll="src-' + num[id] + '" aria-label="' + esc(I.t('tree.sourceN', { n: num[id] })) + '">' + num[id] + '</a>';
        });
        return links.length ? '<sup class="fn">' + links.join(',') + '</sup>' : '';
    }
    function confTag(c) { return '<span class="conf-tag ' + confClass(c) + '">' + esc(confLabel(c)) + '</span>'; }

    // true when any fact of this person has a place on the family map
    function hasMapPlace(p) {
        var found = false;
        (function walk(o) {
            if (found || !o || typeof o !== 'object') return;
            if (Array.isArray(o)) { o.forEach(walk); return; }
            Object.keys(o).forEach(function (k) { if (/^(placeId|fromPlaceId|toPlaceId)$/.test(k) && o[k]) found = true; else if (o[k] && typeof o[k] === 'object') walk(o[k]); });
        })(p);
        return found;
    }
    var FINDS = null;
    function findsHTML(id) {
        if (!FINDS || !FINDS.people) return '';
        var by = FINDS.people[I.lang] || FINDS.people[FINDS['default']] || {};
        return by[id] || '';
    }
    function profileHTML(p) {
        var sn = sourceNumbers(p), num = sn.num;
        var byId = D.byId;
        var OCC = window.FamilyOccupations;
        var hero;
        if (p.portrait) hero = '<div class="pf-portrait"><img src="' + esc(p.portrait) + '" alt="' + esc(I.t('tree.portraitOf', { name: p.displayName })) + '"></div>';
        else if (p.photo) hero = '<div class="pf-portrait is-mono"><div class="mono mono--photo"><img src="' + esc(p.photo) + '" alt="' + esc(I.t('tree.portraitOf', { name: p.displayName })) + '"></div><div class="pf-place">' + esc(p.cardPlace || '') + '</div></div>';
        else hero = '<div class="pf-portrait is-mono">' + monoHTML(p) + '<div class="pf-place">' + esc(p.cardPlace || (p.isLiving ? I.t('tree.living') : '')) + '</div></div>';
        var variants = (p.nameVariants || []).filter(function (v) { return v.name !== p.displayName; });
        var dates = '';
        {
            if (p.birth) dates += '<div><span>' + I.t('tree.born') + '</span>' + esc(p.birth.display) + (p.birth.alternates ? ' ' + I.t('q.or') + ' ' + esc(p.birth.alternates.map(function (a) { return a.display; }).join(', ')) : '') + (p.birth.place ? '<small>' + esc(p.birth.place) + '</small>' : '') + '</div>';
            if (p.death) dates += '<div><span>' + I.t('tree.died') + '</span>' + esc(p.death.display) + (p.death.place ? '<small>' + esc(p.death.place) + '</small>' : '') + '</div>';
            if (p.burial) dates += '<div><span>' + I.t('tree.buried') + '</span>' + esc(p.burial.display) + '</div>';
            if (p.immigration && p.immigration.ship) dates += '<div><span>' + I.t('tree.arrived') + '</span>' + esc(p.immigration.ship) + ', ' + esc(fmtDate(p.immigration.date)) + '</div>';
        }
        var badges = (p.isDirectLine ? '<span class="badge badge--direct">' + esc(directLabel()) + '</span>' : '') +
                     (p.isLiving ? '<span class="badge badge--living">' + I.t('tree.living') + '</span>' : '') +
                     '<span class="badge">' + esc(I.t('tree.generation', { g: genLabel(p.generation) })) + '</span>' +
                     (p.confidence && SHOW_CONF ? '<span class="badge ' + confClass(p.confidence) + '">' + esc(I.t('tree.overall', { conf: confWord(p.confidence) })) + '</span>' : '');
        var rel = relationship(S.viewpoint, p.id), vp = byId[S.viewpoint];

        // sections
        var secs = [];
        secs.push(['pf-story', I.t('tree.secStory'), '<div class="pf-story">' + md(p.story, num) + '</div>']);

        {
            var rows = [];
            function row(label, value, ids, conf, note) { rows.push('<tr><th scope="row">' + esc(label) + '</th><td>' + value + (note ? '<span class="note">' + esc(note) + '</span>' : '') + '</td>' + (SHOW_CONF ? '<td class="conf">' + confTag(conf) + '</td>' : '') + '<td class="src">' + (srcRefs(ids, num) || '<span class="note">' + I.t('tree.none') + '</span>') + '</td></tr>'); }
            if (p.birth) {
                row(I.t('tree.born'), esc(p.birth.display) + (p.birth.place ? ', ' + esc(p.birth.place) : ''), p.birth.sourceIds, p.birth.confidence, p.birth.note);
                (p.birth.alternates || []).forEach(function (a) { row(I.t('tree.bornOther'), esc(a.display), a.sourceIds, 'confirmed', a.note ? I.t('tree.asRecorded', { note: a.note }) : null); });
            }
            if (p.death) row(I.t('tree.died'), esc(p.death.display) + (p.death.place ? ', ' + esc(p.death.place) : ''), p.death.sourceIds, p.death.confidence, p.death.note);
            if (p.burial) row(I.t('tree.buried'), esc(p.burial.display), p.burial.sourceIds, p.burial.confidence, p.burial.note);
            (p.voyages || []).forEach(function (v) { row(I.t('tree.voyage'), esc(v.display), v.sourceIds, v.confidence, v.note); });
            if (p.immigration) {
                var im = p.immigration;
                row(I.t('tree.immigration'), esc([im.ship, im.date ? fmtDate(im.date) : null, im.port, im.age ? I.t('tree.ageN', { n: im.age }) : null].filter(Boolean).join(', ') || I.t('tree.notFound')), im.sourceIds, im.confidence, im.note);
            }
            (p.spouses || []).slice().sort(function (a, b) { return a.order - b.order; }).forEach(function (s) {
                row(s.relation === 'partner' ? I.t('tree.partner') : (p.spouses.length > 1 ? (s.order === 1 ? I.t('tree.firstMarriageLabel') : I.t('tree.secondMarriageLabel')) : I.t('tree.marriage')),
                    '<a href="#/person/' + esc(s.id) + '" data-person="' + esc(s.id) + '">' + esc(byId[s.id].displayName) + '</a>' + (s.marriageDisplay ? ', ' + esc(s.marriageDisplay) : '') + (s.place ? ', ' + esc(s.place) : ''),
                    s.sourceIds, s.confidence, s.note);
            });
            (p.residences || []).forEach(function (r) { row(I.t('tree.residence') + (r.years ? ' (' + r.years + ')' : ''), esc([r.address, r.place].filter(Boolean).join(', ')), r.sourceIds, r.confidence); });
            // with the occupation module the occupations have a field under the dates and a section of their own; without it, a row here as before
            if (!window.FamilyOccupations) (p.occupations || []).forEach(function (o) { row(I.t('tree.occupation') + (o.years ? ' (' + o.years + ')' : ''), esc([o.title, o.employer, o.place].filter(Boolean).join(', ')), o.sourceIds, o.confidence); });
            (p.facts || []).forEach(function (f) { row(f.label, esc(f.value), f.sourceIds, f.confidence); });
            (p.nameVariants || []).forEach(function (v) { if (v.name !== p.displayName) row(I.t('tree.alsoRecordedBold'), esc(v.name), v.sourceIds, v.confidence || (v.sourceIds.length ? 'confirmed' : 'unverified'), v.note); });
            if (rows.length) secs.push(['pf-glance', I.t('tree.secGlance'), '<table class="facts"><thead class="visually-hidden"><tr><th>' + I.t('tree.thFact') + '</th><th>' + I.t('tree.thDetail') + '</th>' + (SHOW_CONF ? '<th>' + I.t('tree.thConfidence') + '</th>' : '') + '<th>' + I.t('tree.thSources') + '</th></tr></thead><tbody>' + rows.join('') + '</tbody></table>']);

            var tl = (p.timeline || []).slice().sort(function (a, b) { return String(a.date).localeCompare(String(b.date)); });
            if (tl.length) secs.push(['pf-timeline', I.t('tree.secTimeline'), '<ol class="tline">' + tl.map(function (t) {
                return '<li class="' + (t.kind === 'context' ? 'is-context' : '') + '"><span class="t-date">' + esc(t.label) + (t.kind === 'context' ? I.t('tree.context') : '') + '</span>' + esc(t.event) +
                       (SHOW_CONF && t.kind !== 'context' && t.confidence !== 'confirmed' ? '<span class="t-note">' + esc(confWord(t.confidence)) + '</span>' : '') + srcRefs(t.sourceIds, num) + '</li>';
            }).join('') + '</ol>']);
        }

        if (OCC && OCC.items(p).length) secs.push(['pf-work', I.t('occ.workSection'), OCC.sectionHTML(p)]);

        if ((p.media || []).length) secs.push(['pf-docs', I.t('tree.secDocs'), '<div class="gallery">' + p.media.map(function (m, i) {
            return '<button type="button" data-media="' + i + '"><span class="g-img"><img src="' + esc(m.thumb) + '" alt="' + esc(m.alt) + '" loading="lazy"></span>' +
                   '<span class="g-type">' + esc(m.type === 'clipping' ? I.t('tree.typeClipping') : m.type === 'photo' ? I.t('tree.typePhoto') : I.t('tree.typeRecord')) + (m.transcription ? I.t('tree.transcribed') : m.summary ? I.t('tree.summarised') : '') + '</span>' +
                   '<span class="g-cap">' + esc(m.caption) + '</span></button>';
        }).join('') + '</div>']);

        var fam = famList(p);
        if (fam.length) {
            var groups = [[I.t('tree.groupParents'), ['father', 'mother']], [I.t('tree.groupSpouses'), ['wife', 'husband', 'partner', 'partnerF']], [I.t('tree.groupSiblings'), ['brother', 'sister', 'sibling']], [I.t('tree.groupChildren'), ['son', 'daughter', 'child']]];
            var fh = '';
            groups.forEach(function (g) {
                var items = fam.filter(function (f) { return g[1].indexOf(f.rel) >= 0; });
                if (!items.length) return;
                fh += '<h4>' + esc(g[0]) + '</h4>' + items.map(function (f) {
                    var q = byId[f.id];
                    return '<button type="button" class="fam-card" data-person="' + esc(q.id) + '"><span class="c-av" aria-hidden="true">' + (q.photo ? '<img src="' + esc(q.photo) + '" alt="">' : esc(initials(q))) + '</span><span><b>' + esc(q.displayName) + '</b><small>' + esc(cap(famRelText(f))) + (lifeLine(q) ? ' · ' + esc(lifeLine(q)) : '') + '</small></span></button>';
                }).join('');
            });
            secs.push(['pf-family', I.t('tree.family'), '<div class="fam">' + fh + '</div>']);
        }

        if ((p.openQuestions || []).length) secs.push(['pf-questions', I.t('tree.secQuestions'), '<div class="oq">' + p.openQuestions.map(function (q) {
            return '<div class="oq-item"><p>' + esc(q.question) + '</p><p class="oq-rec"><b>' + I.t('tree.whereToLook') + '</b>' + esc(q.record) + '</p></div>';
        }).join('') + '</div>']);

        // what research has found about them, one card for each source with the findings under it (the Discovery Timeline's cards)
        var fh = findsHTML(p.id);
        if (fh) secs.push(['pf-finds', I.t('tree.secFinds'), fh]);
        if (sn.order.length) secs.push(['pf-sources', I.t('tree.secSources'), '<ol class="srcs">' + sn.order.map(function (id, i) {
            var s = D.sources[id];
            var link = s.url ? ' <a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + I.t('tree.open') + '</a>' : s.file ? ' <a href="' + esc(encodeURI(s.file)) + '" target="_blank" rel="noopener">' + I.t('tree.viewFile') + '</a>' : '';
            return '<li id="src-' + (i + 1) + '"><span>' + esc(s.title) + '</span>' + link + '<span class="s-meta">' + esc([s.type, s.repository, s.date].filter(Boolean).join(' · ')) + (s.note ? '. ' + esc(s.note) : '') + '</span></li>';
        }).join('') + '</ol>']);

        // the family map, for anyone it has a place for
        var mapLink = PAGES.map && !p.placeholder && hasMapPlace(p) ? '<a href="' + esc(PAGES.map) + '?person=' + encodeURIComponent(p.id) + '" class="more-map">' + I.t('tree.showOnMap') + '<svg class="i" viewBox="0 0 20 20" aria-hidden="true"><path d="M8 4l6 6-6 6"/></svg></a>' : '';
        // Ask Stuart about this person, when the site has Stuart: it opens a conversation, so it carries his portrait with
        // the sparkle (the shared .st-av component in stuart.css)
        var askLink = PAGES.ask && !p.placeholder ? '<a href="' + esc(PAGES.ask) + '?q=' + encodeURIComponent('Tell me about ' + p.displayName) + '" class="more-ask" data-stuart-open data-stuart-ask="' + esc('Tell me about ' + p.displayName) + '"><span class="st-av st-av--entry st-av--spark" aria-hidden="true"></span>' + esc(I.t('tree.askAbout', { name: p.displayName })) + '<svg class="i" viewBox="0 0 20 20" aria-hidden="true"><path d="M8 4l6 6-6 6"/></svg></a>' : '';
        mapLink += askLink;
        if (mapLink || (p.relatedPages || []).length) secs.push(['pf-more', I.t('tree.secMore'), '<div class="more">' + mapLink + (p.relatedPages || []).map(function (r) {
            return '<a href="' + esc(r.url) + '">' + esc(r.title) + '<svg class="i" viewBox="0 0 20 20" aria-hidden="true"><path d="M8 4l6 6-6 6"/></svg></a>';
        }).join('') + '</div>']);

        var toc = '<nav class="pf-toc" aria-label="' + esc(I.t('tree.sections')) + '">' + secs.map(function (s) { return '<a href="#' + s[0] + '" data-scroll="' + s[0] + '">' + esc(s[1]) + '</a>'; }).join('') + '</nav>';
        var i = L.order.indexOf(p.id), prev = L.order[i - 1], next = L.order[i + 1];
        var foot = '<div class="pf-foot">' +
            (prev ? '<button type="button" data-person="' + esc(prev) + '"><small>' + I.t('tree.previous') + '</small>' + esc(byId[prev].displayName) + '</button>' : '<span></span>') +
            (next ? '<button type="button" data-person="' + esc(next) + '"><small>' + I.t('tree.next') + '</small>' + esc(byId[next].displayName) + '</button>' : '<span></span>') + '</div>';

        return '<header class="pf-hero">' + hero + '<div>' +
               '<p class="pf-kicker">' + esc(p.isDirectLine ? directLabel() : (p.region && D.meta.regionKicker) || D.meta.familyLabel || D.meta.title) + '</p>' +
               '<h2 class="pf-name" id="drawerName" tabindex="-1">' + esc(p.displayName) + '</h2>' +
               (p.disambiguator ? '<p class="pf-dis">' + esc(p.disambiguator) + '</p>' : '') +
               (dates ? '<div class="pf-dates">' + dates + '</div>' : '') +
               (OCC ? (function () { var f = OCC.lineHTML(p); return f ? '<div class="pf-occ"><span class="occ-label">' + esc(OCC.lineLabel(p)) + '</span><div class="occ-line-wrap">' + f + '</div></div>' : ''; })() : '') +
               (variants.length ? '<p class="pf-variants"><b>' + I.t('tree.alsoRecordedBold') + '</b> ' + esc(variants.map(function (v) { return v.name; }).join(' · ')) + '</p>' : '') +
               (rel ? '<p class="pf-variants"><b>' + esc(I.t('tree.relationshipTo', { name: vp.givenNames || vp.displayName })) + ':</b> ' + esc(rel) + '</p>' : '') +
               '<div class="pf-badges">' + badges + '</div>' +
               '</div></header>' + toc +
               secs.map(function (s) { return '<section class="pf-sec" id="' + s[0] + '" aria-labelledby="' + s[0] + '-h"><h3 id="' + s[0] + '-h">' + esc(s[1]) + '</h3>' + s[2] + '</section>'; }).join('') +
               foot;
    }

    // =================================================================== THE VIEWER
    // A person's documents and photographs open in the engine's one archival viewer (media-viewer.js). Each item says
    // who else the same file is attached to; a living person by name only, and only people the tree shows.
    function bindLightbox() {}
    function mediaItems(p) {
        var who = {};
        D.people.forEach(function (q) { (q.media || []).forEach(function (m) { if (m && m.file) (who[m.file] = who[m.file] || []).push(q); }); });
        return (p.media || []).map(function (m) {
            var s = D.sources[m.sourceId] || null;
            var item = { file: m.file, thumb: m.thumb, original: m.original, pdf: m.pdf, title: m.caption, caption: m.caption, alt: m.alt || m.caption,
                         summary: m.summary, transcription: m.transcription, translation: m.translation, type: m.type };
            if (s) item.source = { title: s.title, repository: s.repository, date: s.date, note: s.note, url: s.url, file: s.file };
            var seen = {};
            item.people = (who[m.file] || []).filter(function (q) { if (seen[q.id] || q.placeholder) return false; seen[q.id] = true; return true; })
                .map(function (q) { if (q.isLiving) return { id: q.id, name: q.displayName, living: true }; var yy = yearsOf(q); return { id: q.id, name: q.displayName, born: yy.born, died: yy.died }; });
            return item;
        });
    }
    function yearsOf(q) {
        var y = function (e) { var m = /\d{4}/.exec((e && (e.date || e.display)) || ''); return m ? m[0] : ''; };
        return { born: y(q.birth), died: y(q.death) };
    }
    function openLightbox(personId, i, opener) {
        var p = D.byId[personId]; if (!p || !p.media || !p.media.length || !window.FamilyMediaViewer) return;
        window.FamilyMediaViewer.open(mediaItems(p), i || 0, { opener: opener || document.activeElement, label: p.displayName });
    }

    // expose for tests
    window.__tree = { L: L, D: D, S: S, R: R, select: select, centerOn: centerOn, fitView: fitView, relInfo: relInfo, relPath: relPath, showRelation: showRelation, CW: CW, CH: CH,
                      shown: function () { return T.people.map(function (p) { return p.id; }); } };
})();
