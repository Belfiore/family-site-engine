/* @i18n map kin */
/* Family map: data. Builds the event index in the browser from data/people.json (the facts) and
 * data/places.json (the places, and the facts the pages publish that people.json does not hold).
 * Each fact lives in one place: events that mirror a people.json fact take their dates, wording and
 * confidence from people.json; places.json adds the record crops and the pages.
 * People in a hidden region (site settings, tree.hiddenRegions) stay out, except suspected relatives
 * kept beside someone (tree.suspectedRelatives), whose events are marked as having no proven link.
 */
(function () {
    'use strict';
    var FM = window.FM = window.FM || {};
    var I = window.FamilyI18n;
    // dates the site wrote as English words are written again in the chosen language, after they have been read as dates
    function L(s) { return I.localizeDisplay(s); }

    var MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];
    var SEASON = { early: [1, 3], spring: [4, 6], summer: [7, 9], late: [10, 12] };
    function pad(n, w) { n = String(n); while (n.length < (w || 2)) n = '0' + n; return n; }
    function lastDay(y, m) { return new Date(Date.UTC(y, m, 0)).getUTCDate(); }
    function monthIndex(s) {
        s = String(s || '').toLowerCase();
        for (var i = 0; i < 12; i++) if (MONTHS[i] === s || MONTHS[i].slice(0, 3) === s || (s === 'sept' && i === 8)) return i + 1;
        return 0;
    }
    function rangeYears(text) {
        var ys = (text.match(/\b(1[0-9]{3}|20[0-9]{2})(?:s)?\b/g) || []).map(function (y) { return parseInt(y, 10); });
        if (ys.length >= 2 && /\bto\b|\band\b|between|,/.test(text)) {
            var lo = Math.min.apply(null, ys), hi = Math.max.apply(null, ys);
            if (new RegExp('\\b' + hi + 's\\b').test(text)) hi += 9;
            return [lo, hi];
        }
        return null;
    }
    function D(s, e, p, a) { return { dateStart: s, dateEnd: e, datePrecision: p, approximate: !!a }; }

    // Mirrors deriveDates() in the Phase 1 tools: the earliest date the record allows, the end of a range, the precision.
    function deriveDates(date, display, qualifier) {
        var text = String(display || '').trim();
        var approx = !!qualifier || /\b(about|probably|likely|circa|c\.)\s/i.test(text);
        var m;
        if (date) {
            date = String(date);
            if (/^\d{4}-\d{2}-\d{2}$/.test(date)) return D(date, date, 'day', approx);
            if (/^\d{4}-\d{2}$/.test(date)) {
                var y = +date.slice(0, 4), mo = +date.slice(5, 7);
                return D(date + '-01', date + '-' + pad(lastDay(y, mo)), 'month', approx);
            }
            if (/^\d{4}$/.test(date)) {
                var yy = +date;
                m = text.match(/\b(early|spring|summer|late)\s+(\d{4})\b/i);
                if (m && +m[2] === yy) {
                    var q = SEASON[m[1].toLowerCase()];
                    return D(yy + '-' + pad(q[0]) + '-01', yy + '-' + pad(q[1]) + '-' + pad(lastDay(yy, q[1])), 'quarter', approx);
                }
                var r = rangeYears(text);
                if (r && r[0] <= yy && yy <= r[1] && r[0] !== r[1]) return D(r[0] + '-01-01', r[1] + '-12-31', 'range', approx);
                return D(yy + '-01-01', yy + '-12-31', 'year', approx);
            }
        }
        return deriveFromText(text, approx);
    }
    function deriveFromText(t, approx) {
        t = String(t || '').trim();
        if (!t) return D(null, null, 'unknown', approx);
        approx = approx || /\b(about|probably|likely|circa)\b/i.test(t);
        var days = [], re = /\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b/g, m;
        while ((m = re.exec(t))) { var mi = monthIndex(m[2]); if (mi) days.push([+m[1], mi, +m[3]]); }
        if (days.length) {
            var d0 = days[0], start = d0[2] + '-' + pad(d0[1]) + '-' + pad(d0[0]);
            if (days.length > 1 && /\bto\b/.test(t)) {
                var d1 = days[days.length - 1];
                return D(start, d1[2] + '-' + pad(d1[1]) + '-' + pad(d1[0]), 'range', approx);
            }
            return D(start, start, 'day', approx);
        }
        m = t.match(/\b([A-Z][a-z]+)\s+(\d{4})\b/);
        if (m && monthIndex(m[1]) && !/\bto\b/.test(t)) {
            var mo2 = monthIndex(m[1]), y2 = +m[2];
            return D(y2 + '-' + pad(mo2) + '-01', y2 + '-' + pad(mo2) + '-' + pad(lastDay(y2, mo2)), 'month', approx);
        }
        m = t.match(/\b(early|spring|summer|late)\s+(\d{4})\b/i);
        if (m && !/\bto\b/.test(t)) {
            var y3 = +m[2], q3 = SEASON[m[1].toLowerCase()];
            return D(y3 + '-' + pad(q3[0]) + '-01', y3 + '-' + pad(q3[1]) + '-' + pad(lastDay(y3, q3[1])), 'quarter', approx);
        }
        var r2 = rangeYears(t);
        if (r2) return D(r2[0] + '-01-01', r2[1] + '-12-31', /^(the\s+)?\d{4}s$/.test(t) ? 'decade' : 'range', approx);
        m = t.match(/\b(\d{3})0s\b/);
        if (m) { var y4 = +m[1] * 10; return D(y4 + '-01-01', (y4 + 9) + '-12-31', 'decade', approx); }
        m = t.match(/\b(1[0-9]{3}|20[0-9]{2})\b/);
        if (m) return D(m[1] + '-01-01', m[1] + '-12-31', 'year', approx);
        return D(null, null, 'unknown', approx);
    }

    function factKind(ref) { var k = ref.split('.').slice(1).join('.'); return k.replace(/\[\d+\]$/, ''); }
    function getFact(people, ref) {
        var parts = ref.split('.'), p = people[parts[0]];
        if (!p) return null;
        var path = parts.slice(1).join('.'), obj = p;
        var toks = path.match(/[^.\[\]]+|\[\d+\]/g) || [];
        for (var i = 0; i < toks.length; i++) {
            if (obj == null) return null;
            obj = toks[i].charAt(0) === '[' ? obj[+toks[i].slice(1, -1)] : obj[toks[i]];
        }
        return obj;
    }
    function factDates(ref, f) {
        var k = factKind(ref);
        if (k === 'birth' || k === 'death' || k === 'burial') return deriveDates(f.date, f.display || '', f.dateQualifier);
        if (k === 'spouses') return deriveDates(f.marriageDate, f.marriageDisplay || '', null);
        if (k === 'timeline') return deriveDates(f.date, f.label || '', null);
        return deriveDates(null, f.years || '', null);
    }
    function factDisplay(ref, f) {
        var k = factKind(ref);
        if (k === 'birth' || k === 'death' || k === 'burial') return f.display || f.date || '';
        if (k === 'spouses') return f.marriageDisplay || f.marriageDate || '';
        if (k === 'timeline') return f.label || f.date || '';
        return f.years || '';
    }

    var TYPE_ORDER = ['born', 'baptised', 'lived', 'married', 'worked', 'served', 'sailed', 'civil case', 'photographed', 'celebrated', 'died', 'buried'];
    function typeKey(t) { return String(t).replace(/\W/g, ''); }
    var TYPE_LABEL = {};
    TYPE_ORDER.forEach(function (t) { TYPE_LABEL[t] = I.t('map.type.' + typeKey(t)); });
    // The key groups born and baptised, and worked and studied, as one row each.
    var KEY_GROUPS = [
        { id: 'born', label: I.t('map.group.born'), types: ['born', 'baptised'] },
        { id: 'lived', label: TYPE_LABEL['lived'], types: ['lived'] },
        { id: 'married', label: TYPE_LABEL['married'], types: ['married'] },
        { id: 'worked', label: I.t('map.group.worked'), types: ['worked'] },
        { id: 'served', label: TYPE_LABEL['served'], types: ['served'] },
        { id: 'sailed', label: TYPE_LABEL['sailed'], types: ['sailed'] },
        { id: 'civil case', label: TYPE_LABEL['civil case'], types: ['civil case'] },
        { id: 'photographed', label: TYPE_LABEL['photographed'], types: ['photographed'] },
        { id: 'celebrated', label: TYPE_LABEL['celebrated'], types: ['celebrated'] },
        { id: 'died', label: TYPE_LABEL['died'], types: ['died'] },
        { id: 'buried', label: TYPE_LABEL['buried'], types: ['buried'] }
    ];
    function keyGroupOf(type) { for (var i = 0; i < KEY_GROUPS.length; i++) if (KEY_GROUPS[i].types.indexOf(type) >= 0) return KEY_GROUPS[i].id; return type; }

    // The branches the map's filters and colours use come from site settings (map.branches):
    // [{ id, label, pages: [story pages], people: [ids], regions: [hidden regions], default: true }].
    var SITE = window.FamilySite || {};
    var MAPC = SITE.map || {}, TREEC = SITE.tree || {};
    I.localize(MAPC, { dates: false });      // the site's own words for this language (label_de and so on) replace the originals
    var BRANCHES = MAPC.branches && MAPC.branches.length ? MAPC.branches : [{ id: 'family', label: I.t('map.branchDefault'), pages: [], default: true }];
    var HIDDEN = {}; (TREEC.hiddenRegions || []).forEach(function (r) { HIDDEN[r] = true; });
    var KEEP = TREEC.suspectedRelatives || {};
    // map.associates: people who are not family but belong to the story (a business partner, a firm's founder).
    // They sit in a hidden region, so the tree leaves them off; the map draws their places, marked as
    // associates and never as family. { label, note, people: { associateId: familyPersonId } }
    var ASSOC = MAPC.associates || {};
    var ASSOC_OF = ASSOC.people || {};
    var ASSOC_LABEL = ASSOC.label || I.t('map.associate');
    var ASSOC_NOTE = ASSOC.note || I.t('map.notFamily');

    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

    function load(base) {
        base = base || '';
        var urls = SITE.data || { people: 'data/people.json', places: 'data/places.json', sources: 'data/sources.json' };
        function get(u) { return fetch(base + u, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); }); }
        return Promise.all([get(urls.people), get(urls.places), get(urls.sources)]).then(function (all) {
            // the dates stay as written here: they are read as dates first, then written in the chosen language
            all.forEach(function (doc) { I.localize(doc, { dates: false }); });
            return build(all[0], all[1], all[2]);
        });
    }

    function build(peopleDoc, placesDoc, sourcesDoc) {
        var people = {}, living = {}, orkney = {}, placeholder = {}, associate = {};
        peopleDoc.people.forEach(function (p) {
            people[p.id] = p;
            if (p.isLiving) living[p.id] = true;
            if (p.region && HIDDEN[p.region]) orkney[p.id] = true;
            if (p.placeholder) placeholder[p.id] = true;
            if (ASSOC_OF[p.id]) associate[p.id] = true;
        });
        var sources = {}; sourcesDoc.sources.forEach(function (s) { sources[s.id] = s; });
        var places = {}; placesDoc.places.forEach(function (p) { places[p.id] = p; });
        // people in a hidden region stay off the map, except the suspected relatives kept beside someone
        function visible(pid) { return pid && people[pid] && (!orkney[pid] || KEEP[pid] || associate[pid]); }

        // ---- events
        var events = [], byId = {}, byFactRef = {};
        function add(ev) {
            if (byId[ev.id]) return;
            ev.personIds = (ev.personIds || []).filter(visible);
            if (!ev.personIds.length && ev.type !== 'photographed') return;
            ev.group = keyGroupOf(ev.type);
            var asc = !!(ev.personIds.length && ev.personIds.every(function (id) { return associate[id]; }));
            var ork = !asc && (!!(ev.personIds.length && ev.personIds.every(function (id) { return orkney[id]; })) || !!(places[ev.placeId] && places[ev.placeId].noProvenLink));
            if (ork && !ev.personIds.some(function (id) { return KEEP[id]; })) return;
            ev.noProvenLink = ork; ev.orkney = false; ev.associate = asc;
            events.push(ev); byId[ev.id] = ev;
            (ev.factRefs || []).forEach(function (r) { byFactRef[r] = ev; });
        }

        placesDoc.places.forEach(function (pl) {
            (pl.events || []).forEach(function (e) {
                var ev = {
                    id: e.id, placeId: pl.id, type: e.type, personIds: (e.personIds || []).slice(),
                    date: L(e.date), dateStart: e.dateStart, dateEnd: e.dateEnd, datePrecision: e.datePrecision, approximate: !!e.approximate,
                    factRef: e.factRef || '', factRefs: [], recordCrops: e.recordCrops || [], pages: e.pages || [],
                    sourceIds: (e.sourceIds || []).slice(), confidence: e.confidence, familyStatement: !!e.familyStatement,
                    summary: e.summary || '', voyageId: e.voyageId || null, voyageEnd: e.voyageEnd || null, note: e.note || ''
                };
                if (e.factRef && !e.voyageId) {
                    // the fact in people.json is the truth
                    var refs = [e.factRef].concat(e.alsoFactRefs || []);
                    var f0 = getFact(people, e.factRef);
                    if (!f0 || (f0.placeId && f0.placeId !== pl.id && factKind(e.factRef) !== 'timeline')) return; // moved or gone: the people.json fact is built below
                    var d = factDates(e.factRef, f0);
                    ev.dateStart = d.dateStart; ev.dateEnd = d.dateEnd; ev.datePrecision = d.datePrecision; ev.approximate = d.approximate;
                    ev.date = L(factDisplay(e.factRef, f0));
                    ev.confidence = f0.confidence || ev.confidence;
                    ev.familyStatement = f0.confidence === 'family tradition';
                    ev.factRefs = refs;
                    ev.fact = f0;
                }
                add(ev);
            });
        });

        // any placed fact in people.json not yet in places.json (new research shows up automatically)
        peopleDoc.people.forEach(function (p) {
            if (!visible(p.id)) return;
            function consider(ref, f, type) {
                if (!f || !f.placeId || byFactRef[ref] || !places[f.placeId]) return;
                var d = factDates(ref, f);
                add({ id: ref.replace(/[.\[\]]+/g, '-').replace(/-+$/, ''), placeId: f.placeId, type: type, personIds: [p.id].concat(type === 'married' && f.id ? [f.id] : []),
                      date: L(factDisplay(ref, f)), dateStart: d.dateStart, dateEnd: d.dateEnd, datePrecision: d.datePrecision, approximate: d.approximate,
                      factRef: ref, factRefs: [ref], recordCrops: f.recordCrops || [], pages: [], sourceIds: (f.sourceIds || []).slice(),
                      confidence: f.confidence || p.confidence, familyStatement: f.confidence === 'family tradition', summary: '', fact: f });
            }
            if (p.birth) consider(p.id + '.birth', p.birth, places[p.birth.placeId] && places[p.birth.placeId].kind === 'church' && /baptised/i.test(p.birth.display || '') ? 'baptised' : 'born');
            if (p.death && !(p.burial && /^buried/i.test(p.death.display || ''))) consider(p.id + '.death', p.death, 'died');
            if (p.burial) consider(p.id + '.burial', p.burial, 'buried');
            (p.residences || []).forEach(function (f, i) { consider(p.id + '.residences[' + i + ']', f, 'lived'); });
            (p.occupations || []).forEach(function (f, i) { consider(p.id + '.occupations[' + i + ']', f, /Aircraftman|Maintenance Unit|Army|Royal Air Force|Corps/.test((f.title || '') + ' ' + (f.employer || '')) ? 'served' : 'worked'); });
            (p.spouses || []).forEach(function (f, i) {
                var ref = p.id + '.spouses[' + i + ']';
                var other = people[f.id], twin = null;
                if (other) (other.spouses || []).forEach(function (g, j) { if (g.id === p.id && byFactRef[f.id + '.spouses[' + j + ']']) twin = true; });
                if (!twin) consider(ref, f, 'married');
            });
        });

        // voyages (people.json is the truth for the voyage; places.json carries its two ends)
        var voyages = {};
        peopleDoc.people.forEach(function (p) {
            if (!visible(p.id)) return;
            (p.voyages || []).forEach(function (v) {
                if (!voyages[v.id]) voyages[v.id] = { id: v.id, ship: v.ship, from: v.from, to: v.to, fromPlaceId: v.fromPlaceId, toPlaceId: v.toPlaceId,
                    departureDate: v.departureDate, arrivalDate: v.arrivalDate, display: L(v.display), sourceIds: v.sourceIds, confidence: v.confidence,
                    recordCrops: v.recordCrops || [], personIds: [] };
                if (voyages[v.id].personIds.indexOf(p.id) < 0) voyages[v.id].personIds.push(p.id);
            });
        });
        events.forEach(function (e) {
            if (e.voyageId && voyages[e.voyageId]) { e.voyage = voyages[e.voyageId]; e.personIds = voyages[e.voyageId].personIds.slice(); }
        });

        // timeline prose: borrow the sentence the tree already has for the same fact
        events.forEach(function (e) {
            if (e.summary) return;
            e.personIds.forEach(function (pid) {
                if (e.summary) return;
                (people[pid].timeline || []).forEach(function (t) {
                    if (e.summary || !t.event) return;
                    if (t.placeId && t.placeId !== e.placeId) return;
                    var d = deriveDates(t.date, t.label || '', null);
                    if (!d.dateStart || !e.dateStart) return;
                    var sameDay = d.dateStart === e.dateStart && e.datePrecision === 'day';
                    var overlap = d.dateStart <= e.dateEnd && d.dateEnd >= e.dateStart;
                    var typeFits = (/^Born|Baptised/.test(t.event) && (e.type === 'born' || e.type === 'baptised')) ||
                                   (/Marries|married/i.test(t.event) && e.type === 'married') ||
                                   (/Dies|Killed|dies/i.test(t.event) && e.type === 'died') ||
                                   (/Sails|Lands/.test(t.event) && e.type === 'sailed') ||
                                   (t.mapEvent && t.mapEvent === e.type) ||
                                   (e.type === 'lived' && !/Born|Marries|Dies|Killed|Baptised|Sails|Lands/.test(t.event)) ||
                                   (e.type === 'worked' && /clerk|engineer|apprentice|labourer|worker|maid/i.test(t.event));
                    if ((sameDay || overlap) && typeFits && t.placeId === e.placeId) e.summary = t.event;
                });
            });
        });
        events.forEach(function (e) { if (!e.summary) e.summary = sentenceFor(e, people, places); });

        // ---- unplaced facts (for the tray and for Timeline beats with "Place not known")
        var unplaced = [];
        // a site that already has places keeps the old rule below: a place id the file does not know is left off the map
        var mapHasPlaces = !!Object.keys(places).length;
        peopleDoc.people.forEach(function (p) {
            if (!visible(p.id) || (orkney[p.id] && !KEEP[p.id]) || placeholder[p.id]) return;
            function un(ref, f, type, what) {
                // while places.json has no places at all, a fact that already names a place waits in the tray until that place is in the file
                if (!f || (f.placeId && (places[f.placeId] || mapHasPlaces))) return;
                var disp = factDisplay(ref, f);
                if (!disp && !f.date) return;
                disp = L(disp);
                var d = factDates(ref, f);
                unplaced.push({ id: 'u-' + ref.replace(/[.\[\]]+/g, '-').replace(/-+$/, ''), placeId: null, type: type, personIds: [p.id], date: disp,
                    dateStart: d.dateStart, dateEnd: d.dateEnd, datePrecision: d.datePrecision, approximate: d.approximate, factRef: ref, factRefs: [ref],
                    recordCrops: [], pages: [], sourceIds: (f.sourceIds || []).slice(), confidence: f.confidence || p.confidence,
                    familyStatement: f.confidence === 'family tradition', unplaced: true, group: keyGroupOf(type),
                    summary: sentenceFor({ type: type, personIds: [p.id], date: disp, fact: f, factRef: ref }, people, places),
                    what: what });
            }
            if (p.birth) un(p.id + '.birth', p.birth, 'born', I.t('map.what.birth'));
            if (p.death) un(p.id + '.death', p.death, 'died', I.t('map.what.death'));
            (p.occupations || []).forEach(function (f, i) { if (f.years) un(p.id + '.occupations[' + i + ']', f, 'worked', I.t('map.what.work')); });
            (p.spouses || []).forEach(function (f, i) { if (f.marriageDisplay || f.marriageDate) un(p.id + '.spouses[' + i + ']', f, 'married', I.t('map.what.marriage')); });
        });
        unplaced.forEach(function (u) { byId[u.id] = u; });

        // ---- place summaries
        var placeEvents = {};
        events.forEach(function (e) { (placeEvents[e.placeId] = placeEvents[e.placeId] || []).push(e); });
        Object.keys(placeEvents).forEach(function (k) { placeEvents[k].sort(byDate); });

        // ---- people on the map
        var personEvents = {};
        events.concat(unplaced).forEach(function (e) { e.personIds.forEach(function (pid) { (personEvents[pid] = personEvents[pid] || []).push(e); }); });
        Object.keys(personEvents).forEach(function (k) { personEvents[k].sort(byDate); });

        var branchOf = {};
        peopleDoc.people.forEach(function (p) {
            if (!visible(p.id) || placeholder[p.id]) return;
            // a branch claims a person by region, then by name, then by a story page they appear on;
            // anyone else goes to the default branch
            var def = BRANCHES.filter(function (x) { return x.default; })[0] || BRANCHES[0];
            var byRegion = BRANCHES.filter(function (x) { return p.region && (x.regions || []).indexOf(p.region) >= 0; })[0];
            if (byRegion || orkney[p.id]) { branchOf[p.id] = (byRegion || def).id; return; }
            var pages = (p.relatedPages || []).map(function (r) { return (typeof r === 'string' ? r : (r.url || r.href || '')).split('#')[0]; });
            var b = null;
            BRANCHES.forEach(function (x) { if (!b && (x.people || []).indexOf(p.id) >= 0) b = x.id; });
            BRANCHES.forEach(function (x) { if (!b && x !== def && !(x.regions || []).length && pages.some(function (pg) { return (x.pages || []).indexOf(pg) >= 0; })) b = x.id; });
            branchOf[p.id] = b || def.id;
        });

        // How people are related (kinship.js, the same code and the same people as the family tree page). Never worked out here.
        var tree = { people: [], byId: {} }, kin = null;
        if (window.FamilyKinship) {
            tree.people = window.FamilyKinship.pruneHidden(peopleDoc.people, Object.assign({}, peopleDoc.meta || {}, SITE.tree || {}));
            tree.people.forEach(function (p) { tree.byId[p.id] = p; });
            kin = window.FamilyKinship.create(tree);
        }

        return {
            kin: kin, treePeople: tree.people, treeById: tree.byId,
            people: people, places: places, sources: sources, events: events, unplaced: unplaced, byId: byId, voyages: voyages,
            placeEvents: placeEvents, personEvents: personEvents, branchOf: branchOf, living: living, orkney: orkney,
            associate: associate, associateOf: ASSOC_OF, associateLabel: ASSOC_LABEL, associateNote: ASSOC_NOTE,
            meta: { people: peopleDoc.meta, places: placesDoc.meta }, visible: visible
        };
    }

    function byDate(a, b) {
        var x = a.dateStart || '9999', y = b.dateStart || '9999';
        if (x !== y) return x < y ? -1 : 1;
        var tx = TYPE_ORDER.indexOf(a.type), ty = TYPE_ORDER.indexOf(b.type);
        if (tx !== ty) return tx - ty;
        return a.id < b.id ? -1 : 1;
    }

    // One plain sentence from a structured fact, keeping the record's own wording for the date.
    function sentenceFor(e, people, places) {
        var f = e.fact || {}, pl = places[e.placeId] || {};
        var has = !!pl.name;
        var where = placePhrase(pl, e.type);
        var p0 = people[e.personIds[0]] || {}, who = String(p0.knownAs || '').trim() || p0.givenNames || '';
        var d = e.date || '';
        var ds = has ? stripPlace(d, pl) : d;
        var district = pl.kind === 'registration district';
        switch (e.type) {
            case 'born':
                if (district) return finish(I.t('map.s.birthReg', { district: districtName(pl) }), ds);
                if (!has) return finish(I.t('map.w.born') + ' ' + ds.replace(/,\s*born\s+/i, ', '));
                return finish(I.t('map.w.born') + ' ' + (ds ? ds + ', ' : '') + where);
            case 'baptised': return finish(I.t('map.w.baptised') + ' ' + where, ds.replace(/^baptised\s+/i, ''));
            case 'died':
                if (district) return finish(I.t('map.s.deathReg', { district: districtName(pl) }), ds);
                if (!has) return finish(I.t('map.w.died') + ' ' + ds);
                return finish(ds ? I.t('map.w.died') + ' ' + ds + ', ' + where : I.t('map.w.died') + ' ' + where);
            case 'buried': return f.display ? finish(I.t('map.w.buried') + ': ' + L(f.display)) : finish(I.t('map.w.buried') + ' ' + where);
            case 'married':
                var names = e.personIds.map(function (id) { var q = people[id] || {}; return String(q.knownAs || '').trim() || q.givenNames; }).filter(Boolean);
                var lead = names.length > 1 ? I.t('map.w.marriedMany', { names: I.list(names) }) : (who ? I.t('map.w.marriedOne', { name: who }) : I.t('map.w.marriedNone'));
                return district ? finish(I.t('map.s.marriedReg', { lead: lead, district: districtName(pl) }), ds) : finish(lead + (where ? ' ' + where : ''), d);
            case 'lived': return finish(f.address ? I.t('map.w.livedAt', { address: f.address }) : (where ? I.t('map.w.livedWhere', { where: where }) : I.t('map.w.lived')), d);
            case 'worked': case 'served': return finish(f.title ? f.title : I.t(e.type === 'served' ? 'map.w.served' : 'map.w.worked'), f.employer, pl.name, d);
            default: return finish(pl.name, d);
        }
    }
    // joins the non-empty parts with commas and ends the sentence once
    function finish() {
        var s = Array.prototype.filter.call(arguments, function (x) { return x != null && String(x).trim(); }).map(function (x) { return String(x).trim(); }).join(', ');
        s = s.replace(/\s+/g, ' ').replace(/\s+,/g, ',').replace(/,(\s*,)+/g, ',').replace(/[,\s]+$/, '');
        if (!s) return '';
        s = s.charAt(0).toUpperCase() + s.slice(1);
        return /[.!?)]$/.test(s) && !/\(family\)$/.test(s) ? s : s + '.';
    }
    function districtName(pl) { return I.t('map.district', { name: String(pl.historicName || pl.name || '').replace(/\s*registration district$/i, '').replace(/\s*district$/i, '') }); }
    // keeps the date parts of a recorded date and drops the place words after it
    // ("4 November 1829, St Dunstan's, Stepney" becomes "4 November 1829")
    function stripPlace(d) {
        var segs = String(d || '').split(/,\s*/);
        return segs.filter(function (x, i) { return i === 0 || /\d/.test(x); }).join(', ');
    }
    function placePhrase(pl, type) {
        if (!pl.name) return '';
        if (pl.kind === 'registration district' || pl.kind === 'district') return I.t('map.inDistrict', { district: districtName(pl) });
        if (pl.kind === 'church' || pl.kind === 'cemetery' || pl.kind === 'hospital' || pl.kind === 'venue' || pl.kind === 'studio' || pl.kind === 'workplace' || pl.kind === 'military site') return I.t('map.at', { place: pl.name });
        if (pl.kind === 'home') return I.t('map.at', { place: pl.name });
        return I.t('map.in', { place: pl.name });
    }


    // ---- who and what: "Edward FitzMaurice's home", "Robert and Mary Walter's wedding"
    // The name a person went by: knownAs when the data gives one (a call name such as "Bruno" for
    // Max Bruno), otherwise the first given name. Used for short labels on pins, cards and sentences.
    function callName(p) {
        if (!p) return '';
        var k = String(p.knownAs || '').trim();
        return k || String(p.givenNames || '').trim().split(/\s+/)[0];
    }
    function personShort(p) {
        if (!p) return '';
        var g = callName(p), sn = String(p.surname || '').trim();
        return g && sn ? g + ' ' + sn : p.displayName;
    }
    function whoOf(ids, people) {
        var ps = (ids || []).map(function (id) { return people[id]; }).filter(Boolean);
        if (!ps.length) return '';
        if (ps.length === 1) return personShort(ps[0]);
        var sn = ps[0].surname, same = ps.every(function (p) { return p.surname === sn; }) && sn;
        if (ps.length === 2) {
            var a = callName(ps[0]), b = callName(ps[1]);
            return same ? a + I.t('list.last') + b + ' ' + sn : personShort(ps[0]) + I.t('list.last') + personShort(ps[1]);
        }
        return same ? I.t('map.who.family', { sn: sn }) : I.t('map.who.others', { name: personShort(ps[0]), n: ps.length - 1 });
    }
    function possessive(n) { return new RegExp(I.t('kin.possEnd')).test(n) ? I.t('kin.possS', { name: n }) : I.t('kin.poss', { name: n }); }
    var NOUN = { born: 'born', baptised: 'baptised', lived: 'lived', married: 'married', worked: 'worked', served: 'served',
                 sailed: 'sailed', died: 'died', buried: 'buried', 'civil case': 'civilcase', photographed: 'photographed', celebrated: 'celebrated' };
    function headline(e, people, places) {
        var who = whoOf(e.personIds, people), pl = places && places[e.placeId];
        var noun = nounOf(e, pl);
        if (!who) return e.type === 'photographed' ? I.t('map.h.photo') : FM.data.TYPE_LABEL[e.type] || I.t('map.h.event');
        var h = I.t('map.headline', { whoPoss: possessive(who), who: who, noun: noun });
        return h.charAt(0).toUpperCase() + h.slice(1);
    }
    // the thing a place stands for in a headline: "birthplace", "grave", "voyage"
    function nounOf(e, pl) {
        var k = function (n) { return I.t('map.h.' + n); };
        var noun = k(NOUN[e.type] || 'place');
        if (pl && pl.kind === 'registration district' && (e.type === 'born' || e.type === 'died' || e.type === 'married')) noun = e.type === 'born' ? k('birth') : e.type === 'died' ? k('deathReg') : k('married');
        if (e.personIds.length > 1 && { born: 1, baptised: 1, died: 1, buried: 1 }[e.type]) noun = k({ born: 'births', baptised: 'baptisms', died: 'deaths', buried: 'graves' }[e.type]);
        if (e.voyageEnd === 'departure') noun = k('sailing');
        if (e.voyageEnd === 'arrival') noun = k('arrival');
        return noun;
    }
    // ---- how someone is related to the people named in map.kinAnchors ([{ id, name }]), for the timeline.
    // Only close family is named: no more than three steps away (a great-grandparent, an aunt, a nephew,
    // a brother-in-law). The anchors themselves, and anyone further out, get no label.
    var KIN_ANCHORS = MAPC.kinAnchors || [];
    var kinCache = {};
    function kinOf(id, people) {
        if (id in kinCache) return kinCache[id];
        var P = people[id], best = null;
        if (!P || KIN_ANCHORS.some(function (a) { return a.id === id; })) return (kinCache[id] = null);
        var sexWord = function (p, m, f, n) { return p.sex === 'M' ? m : p.sex === 'F' ? f : n; };
        var par = function (x) { return ((people[x] || {}).parents || []).filter(function (q) { return people[q]; }); };
        var kids = function (x) { return ((people[x] || {}).children || []).filter(function (q) { return people[q]; }); };
        var sps = function (x) { return ((people[x] || {}).spouses || []).map(function (s) { return s.id; }).filter(function (q) { return people[q]; }); };
        var sibs = function (x) { var out = {}; par(x).forEach(function (q) { kids(q).forEach(function (c) { if (c !== x) out[c] = true; }); }); return Object.keys(out); };
        function ups(x, max) { var d = {}, fr = [x]; d[x] = 0; for (var k = 1; k <= max; k++) { var nx = []; fr.forEach(function (y) { par(y).forEach(function (q) { if (!(q in d)) { d[q] = k; nx.push(q); } }); }); fr = nx; } return d; }
        function blood(aId) {
            var A = ups(aId, 3), B = ups(id, 3), hit = null;
            Object.keys(A).forEach(function (c) { if (c in B && A[c] + B[c] <= 3 && (!hit || A[c] + B[c] < hit.m + hit.n)) hit = { m: A[c], n: B[c] }; });
            if (!hit) return null;
            var m = hit.m, n = hit.n, w = null;
            var great = function (k) { return k > 2 ? 'great-' : ''; };
            if (n === 0) w = great(m) + (m >= 2 ? sexWord(P, 'grandfather', 'grandmother', 'grandparent') : sexWord(P, 'father', 'mother', 'parent'));
            else if (m === 0) w = great(n) + (n >= 2 ? sexWord(P, 'grandson', 'granddaughter', 'grandchild') : sexWord(P, 'son', 'daughter', 'child'));
            else if (m === 1 && n === 1) {
                var shared = par(aId).filter(function (q) { return par(id).indexOf(q) >= 0; }).length;
                w = (shared === 1 && par(aId).length > 1 && par(id).length > 1 ? 'half-' : '') + sexWord(P, 'brother', 'sister', 'sibling');
            }
            else if (m === 2 && n === 1) w = sexWord(P, 'uncle', 'aunt', 'aunt or uncle');
            else if (m === 1 && n === 2) w = sexWord(P, 'nephew', 'niece', 'nephew or niece');
            return w ? { word: w, steps: m + n, blood: true } : null;
        }
        function byMarriage(aId) {
            if (sps(aId).indexOf(id) >= 0) return { word: sexWord(P, 'husband', 'wife', 'spouse'), steps: 1 };
            if (sps(aId).some(function (s) { return par(s).indexOf(id) >= 0; })) return { word: sexWord(P, 'father-in-law', 'mother-in-law', 'parent-in-law'), steps: 2 };
            if (kids(aId).some(function (c) { return sps(c).indexOf(id) >= 0; })) return { word: sexWord(P, 'son-in-law', 'daughter-in-law', 'child-in-law'), steps: 2 };
            if (par(aId).some(function (q) { return sps(q).indexOf(id) >= 0; }) && par(aId).indexOf(id) < 0) return { word: sexWord(P, 'stepfather', 'stepmother', 'step-parent'), steps: 2 };
            if (sps(aId).some(function (s) { return sibs(s).indexOf(id) >= 0; })) return { word: sexWord(P, 'brother-in-law', 'sister-in-law', 'sibling-in-law'), steps: 2 };
            if (sibs(aId).some(function (s) { return sps(s).indexOf(id) >= 0; })) return { word: sexWord(P, 'brother-in-law', 'sister-in-law', 'sibling-in-law'), steps: 3 };
            return null;
        }
        KIN_ANCHORS.forEach(function (a) {
            if (!people[a.id]) return;
            var r = blood(a.id) || byMarriage(a.id);
            if (!r) return;
            r.owner = a.name;
            if (!best || r.steps < best.steps || (r.steps === best.steps && r.blood && !best.blood)) best = r;
        });
        if (best) { best.code = best.word; best.word = kinWord(best.code); best.label = kinPoss(best.owner) + ' ' + best.word; }
        return (kinCache[id] = best);
    }
    // "Ron's father and mother" reads better as "Ron's parents"
    var PAIRS = { 'father|mother': 'parents', 'grandfather|grandmother': 'grandparents', 'great-grandfather|great-grandmother': 'greatgrandparents', 'daughter|son': 'children' };
    // the relationships are worked out in English words, then written in the chosen language
    var KINKEY = { father: 'father', mother: 'mother', parent: 'parent', grandfather: 'grandfather', grandmother: 'grandmother', grandparent: 'grandparent',
        son: 'son', daughter: 'daughter', child: 'child', grandson: 'grandson', granddaughter: 'granddaughter', grandchild: 'grandchild',
        brother: 'brother', sister: 'sister', sibling: 'sibling', uncle: 'uncle', aunt: 'aunt', 'aunt or uncle': 'auntOrUncle', nephew: 'nephew', niece: 'niece',
        husband: 'husband', wife: 'wife', spouse: 'spouse', 'father-in-law': 'fatherInLaw', 'mother-in-law': 'motherInLaw', 'parent-in-law': 'parentInLaw',
        'son-in-law': 'sonInLaw', 'daughter-in-law': 'daughterInLaw', 'child-in-law': 'childInLaw', stepfather: 'stepfather', stepmother: 'stepmother',
        'step-parent': 'stepParent', 'brother-in-law': 'brotherInLaw', 'sister-in-law': 'sisterInLaw', 'sibling-in-law': 'siblingInLaw' };
    function prefixed(pre, w) { return /-$/.test(pre) ? pre + w : pre + w.charAt(0).toLowerCase() + w.slice(1); }
    function kinWord(code) {
        var half = /^half-/.test(code), c = code.replace(/^half-/, ''), great = /^great-/.test(c);
        c = c.replace(/^great-/, '');
        var w = c === 'nephew or niece' ? I.t('map.kinNephewOrNiece') : I.t('kin.' + (KINKEY[c] || c));
        if (great) w = prefixed(I.t('map.kinGreat'), w);
        if (half) w = prefixed(I.t('map.kinHalf'), w);
        return w;
    }
    function kinPoss(n) { return new RegExp(I.t('map.kinPossEnd')).test(n) ? I.t('map.kinPossS', { name: n }) : I.t('map.kinPoss', { name: n }); }
    function kinLine(ids, people) {
        var groups = [], byOwner = {};
        (ids || []).forEach(function (id) {
            var k = kinOf(id, people); if (!k) return;
            if (!byOwner[k.owner]) { byOwner[k.owner] = []; groups.push(k.owner); }
            if (byOwner[k.owner].indexOf(k.code) < 0) byOwner[k.owner].push(k.code);
        });
        return groups.map(function (o) {
            var ws = byOwner[o], key = ws.slice().sort().join('|');
            if (PAIRS[key]) return kinPoss(o) + ' ' + I.t('map.pair.' + PAIRS[key]);
            return kinPoss(o) + ' ' + I.list(ws.map(kinWord));
        }).join(', ');
    }
    FM.data = {
        load: load, build: build, deriveDates: deriveDates, deriveFromText: deriveFromText, byDate: byDate, esc: esc,
        TYPE_ORDER: TYPE_ORDER, TYPE_LABEL: TYPE_LABEL, KEY_GROUPS: KEY_GROUPS, keyGroupOf: keyGroupOf, BRANCHES: BRANCHES,
        districtName: districtName, nounOf: nounOf, getFact: getFact, callName: callName, personShort: personShort, whoOf: whoOf, headline: headline,
        kinOf: kinOf, kinLine: kinLine
    };
})();
