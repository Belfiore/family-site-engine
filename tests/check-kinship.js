/* Kinship: the relationship code gives the same answers as the code it replaced, only faster.
 *
 *   node tests/check-kinship.js             the sample family, a made-up family of 100 people and one with number-like ids
 *   SIZE=400 node tests/check-kinship.js    a made-up family of that size as well (the old code takes minutes on it)
 *
 * engine/kinship.js (the tree and the map) and engine/archive-kin.js (Stuart) keep work between questions: each
 * person's ancestors, and the search outwards from each person. tests/kinship_reference/ holds both files as they were
 * before. For every ordered pair of people the two are asked the same questions and must give deep-equal answers,
 * errors included: relInfo, relPath, relationship, relNotes and blood in English and German, and relate, path, blood
 * and generationGap for Stuart, with his lists for every person. The new code is asked in three orders, each on a
 * fresh instance, so nothing it keeps can change an answer. It also prints how long each takes for every pair.
 * relNotes must also answer every pair without an error, and a chain through a parent link that is not confirmed
 * gets the note's own words (the sample's Ellen Hartley, in English and German).
 *
 * Needs Node only. Only made-up people are used: the sample family (sample/) and families made up here.
 */
const fs = require('fs'), path = require('path'), assert = require('assert');
const { ROOT, check, section, state } = require('./helpers');

// ------------------------------------------------------------------ the words, and the two versions of each file
const site = { FamilySite: { language: { default: 'en', available: ['en', 'de'] } } };
const runtime = fs.readFileSync(path.join(ROOT, 'engine', 'i18n.js'), 'utf8');
(0, eval)(runtime.slice(runtime.indexOf('function familyI18nRuntime')));   // as the build does: the file's opening comment is not code
const I = familyI18nRuntime(site);   // eslint-disable-line no-undef
I.add({ en: JSON.parse(fs.readFileSync(path.join(ROOT, 'engine', 'i18n', 'en.json'), 'utf8')),
        de: JSON.parse(fs.readFileSync(path.join(ROOT, 'engine', 'i18n', 'de.json'), 'utf8')) });
const setLang = l => { site.FamilySite.language.default = l; };

function loadKinship(file) {
    global.window = { FamilyI18n: I };
    (0, eval)(fs.readFileSync(file, 'utf8'));
    return global.window.FamilyKinship;
}
const OLD = loadKinship(path.join(ROOT, 'tests', 'kinship_reference', 'kinship.js'));
const NEW = loadKinship(path.join(ROOT, 'engine', 'kinship.js'));
const OLD_ARCHIVE = require(path.join(ROOT, 'tests', 'kinship_reference', 'archive-kin.js'));
const NEW_ARCHIVE = require(path.join(ROOT, 'engine', 'archive-kin.js'));

// an answer, or the error it threw (a thrown error must be the same error)
function ask(fn) { try { return { value: fn() }; } catch (e) { return { error: e.constructor.name + ': ' + e.message }; } }
function same(x, y) { try { assert.deepStrictEqual(x, y); return true; } catch (_) { return false; } }

// ------------------------------------------------------------------ made-up families
function rng(seed) {
    return function () {
        seed = (seed + 0x6D2B79F5) | 0;
        var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}
// Generations of made-up people: couples with one to three children, people who marry in from outside (some with
// their own parents and brothers and sisters), cousins who marry each other, second marriages and partners (so
// half-brothers and sisters), links written on one side only, uncertain links and people, people who are not on the
// direct line, and a few people and one small family with no link to anyone. Ids are "made-up-N", or with numberLike
// some are numbers, which Object.keys puts first.
function family(size, seed, numberLike) {
    const r = rng(seed), pick = a => a[Math.floor(r() * a.length)];
    const people = [];
    const sex = () => { const s = r(); return s < 0.47 ? 'M' : s < 0.94 ? 'F' : s < 0.97 ? 'U' : undefined; };
    const other = p => p.sex === 'M' ? 'F' : p.sex === 'F' ? 'M' : sex();
    function add(gen, sx) {
        const n = people.length;
        const p = { id: numberLike && r() < 0.3 ? String(5000 - 7 * n) : 'made-up-' + n, displayName: 'Made Up Person ' + n,
                    generation: gen, parents: [], children: [], spouses: [],
                    confidence: pick(['confirmed', 'confirmed', 'confirmed', 'confirmed', 'probable', 'unverified', undefined]),
                    isDirectLine: r() < 0.2 };
        if (sx !== undefined) p.sex = sx;
        if (r() < 0.03) p.placeholder = true;
        people.push(p);
        return p;
    }
    function marry(a, b, partner) {
        const link = (x, y) => { const s = { id: y.id, order: x.spouses.length + 1 }; if (partner) s.relation = 'partner'; x.spouses.push(s); };
        link(a, b);
        if (r() > 0.04) link(b, a);                         // now and then written on one side only
    }
    function child(c, ps) {
        ps.forEach(p => { if (r() > 0.04) p.children.push(c.id); });
        c.parents = ps.map(p => p.id).filter(() => r() > 0.04);
        if (c.parents.length && r() < 0.15) c.parentLinkConfidence = pick(['probable', 'family tradition', 'confirmed']);
    }
    const room = () => people.length < size - 8;
    let unions = [];
    for (let i = 0; i < 4; i++) { const a = add(0, 'M'), b = add(0, 'F'); marry(a, b, false); unions.push([a, b]); }
    for (let gen = 1; room() && unions.length; gen++) {
        const kids = [], next = [];
        unions.forEach(u => { for (let k = 1 + Math.floor(r() * 3); k > 0 && room(); k--) { const c = add(gen, sex()); child(c, u); kids.push(c); } });
        kids.forEach(c => {
            if (!room() || r() < 0.15) return;
            let s = null;
            if (r() < 0.2) s = kids.filter(x => x !== c && !x.spouses.length && !x.parents.some(p => c.parents.indexOf(p) >= 0))[0] || null;   // a cousin, or further
            if (!s) {
                s = add(gen, other(c));
                if (r() < 0.35 && room()) {                // married in from a family of their own
                    const f = add(gen - 1, 'M'), m = add(gen - 1, 'F');
                    marry(f, m, r() < 0.1); child(s, [f, m]);
                    if (r() < 0.6 && room()) { const sib = add(gen, sex()); child(sib, [f, m]); next.push([sib, add(gen, other(sib))]); marry(sib, next[next.length - 1][1], false); }
                }
            }
            if (s.spouses.some(x => x.id === c.id)) return;
            marry(c, s, r() < 0.12);
            next.push([c, s]);
            if (r() < 0.2 && room()) { const s2 = add(gen, other(c)); marry(c, s2, r() < 0.3); next.push([c, s2]); }   // a second marriage
            if (r() < 0.05) next.push([c]);               // a child with one known parent
        });
        unions = next;
    }
    // nobody's relatives: three people alone, and a small family of their own
    for (let i = 0; i < 3; i++) add(1, sex());
    const a = add(0, 'M'), b = add(0, 'F'); marry(a, b, false);
    for (let i = 0; i < 3; i++) child(add(1, sex()), [a, b]);
    return people;
}

// what Stuart's index holds for each person (build/archive.py), with links to people who are not in it
function archivePeople(people, seed) {
    const r = rng(seed);
    return people.map(p => {
        const q = { id: p.id, name: p.displayName, sex: p.sex, generation: p.generation, parents: p.parents.slice(), children: p.children.slice(),
                    spouses: p.spouses.map(s => ({ id: s.id, order: s.order, relation: s.relation || 'spouse' })),
                    parentLink: p.parentLinkConfidence, confidence: p.confidence, directLine: !!p.isDirectLine };
        if (r() < 0.03) q.parents.push('nobody-' + p.id);
        if (r() < 0.03) q.children.push('nobody-' + p.id);
        if (r() < 0.03) q.spouses.push({ id: 'nobody-' + p.id, order: q.spouses.length + 1, relation: 'spouse' });
        return q;
    });
}

// ------------------------------------------------------------------ the comparisons
function pairs(ids, order, seed) {
    const out = [];
    if (order === 'by first person') ids.forEach(a => ids.forEach(b => out.push([a, b])));
    else if (order === 'by second person') ids.forEach(b => ids.forEach(a => out.push([a, b])));
    else {
        ids.forEach(a => ids.forEach(b => out.push([a, b])));
        const r = rng(seed);
        for (let i = out.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); const t = out[i]; out[i] = out[j]; out[j] = t; }
    }
    return out;
}
const ORDERS = ['by first person', 'by second person', 'shuffled'];
const ms = t => (Number(process.hrtime.bigint() - t) / 1e6);
const secs = x => (x / 1000).toFixed(x < 10000 ? 2 : 1) + ' s';

function tree(name, people) {
    const D = { people: people, byId: {} };
    people.forEach(p => { D.byId[p.id] = p; });
    const ids = people.map(p => p.id).concat(['nobody-at-all']);   // and one id that is not a person
    const known = people.map(p => p.id);
    section(name + ': kinship.js, ' + people.length + ' people, ' + (known.length * known.length) + ' ordered pairs');

    // the old answers. What a site's check does is timed: relInfo and relPath for every pair, in English.
    const oldK = OLD.create(D), want = {};
    setLang('en');
    let t = process.hrtime.bigint();
    known.forEach(a => known.forEach(b => { want[a + '|' + b] = { en: { info: ask(() => oldK.relInfo(a, b)) }, path: ask(() => oldK.relPath(a, b)) }; }));
    const oldMs = ms(t);
    known.forEach(a => known.forEach(b => { want[a + '|' + b].blood = ask(() => oldK.blood(a, b)); }));
    ['en', 'de'].forEach(l => {
        setLang(l);
        known.forEach(a => known.forEach(b => {
            const w = want[a + '|' + b];
            if (l !== 'en') w[l] = { info: ask(() => oldK.relInfo(a, b)) };
            w[l].words = ask(() => oldK.relationship(a, b));
            w[l].notes = ask(() => oldK.relNotes(w.path.value, w[l].info.value));
        }));
    });
    // someone who is not a person, either way round (the old code answers one way and throws the other)
    const stray = [];
    ids.forEach(x => { stray.push([x, 'nobody-at-all']); if (x !== 'nobody-at-all') stray.push(['nobody-at-all', x]); });
    stray.forEach(([a, b]) => { want[a + '|' + b] = { path: ask(() => oldK.relPath(a, b)) }; });

    // the same, timed, on a fresh instance of the new code
    setLang('en');
    const K0 = NEW.create(D), bad0 = [];
    t = process.hrtime.bigint();
    known.forEach(a => known.forEach(b => {
        const w = want[a + '|' + b], info = ask(() => K0.relInfo(a, b)), p = ask(() => K0.relPath(a, b));
        if (!same(info, w.en.info) || !same(p, w.path)) bad0.push(a + ' -> ' + b);
    }));
    const newMs = ms(t);
    check(!bad0.length, 'en, as a site\'s check asks (relInfo, then relPath, for every pair): the same', bad0.length + ' differ, first ' + bad0.slice(0, 3).join('; '));

    // everything, in three orders, each on a fresh instance
    const threw = [];
    ['en', 'de'].forEach(l => {
        setLang(l);
        ORDERS.forEach((order, oi) => {
            const K = NEW.create(D), bad = [];
            pairs(known, order, 7 + oi).forEach(([a, b]) => {
                const w = want[a + '|' + b];
                // ask in a different sequence in each order, so the search from a is at a different point each time
                const got = {};
                if (oi === 1) { got.path = ask(() => K.relPath(a, b)); got.info = ask(() => K.relInfo(a, b)); }
                else { got.info = ask(() => K.relInfo(a, b)); got.path = ask(() => K.relPath(a, b)); }
                got.blood = ask(() => K.blood(a, b));
                got.words = ask(() => K.relationship(a, b));
                got.notes = ask(() => K.relNotes(got.path.value, got.info.value));
                if (got.notes.error) threw.push(l + ' ' + a + ' -> ' + b + ': ' + got.notes.error);
                ['path', 'blood'].forEach(k => { if (!same(got[k], w[k])) bad.push(a + ' -> ' + b + ' ' + k); });
                ['info', 'words', 'notes'].forEach(k => { if (!same(got[k], w[l][k])) bad.push(a + ' -> ' + b + ' ' + k); });
            });
            stray.forEach(([a, b]) => { if (!same(ask(() => K.relPath(a, b)), want[a + '|' + b].path)) bad.push(a + ' -> ' + b + ' path'); });
            check(!bad.length, `${l}, ${order}: relInfo, relPath, relationship, relNotes and blood are the same for every pair`, bad.length + ' differ, first ' + bad.slice(0, 3).join('; '));
        });
    });
    // a chain through a parent link that is not confirmed gets a note saying so, not an error (it threw before)
    const weakLink = p => (p || []).some((s, i) => {
        const c = s.type === 'parent' ? D.byId[p[i - 1].id] : s.type === 'child' ? D.byId[s.id] : null;
        return !!(c && c.parentLinkConfidence && c.parentLinkConfidence !== 'confirmed');
    });
    let weak = 0;
    known.forEach(a => known.forEach(b => { if (weakLink(want[a + '|' + b].path.value)) weak++; }));
    check(!threw.length, 'relNotes answers every pair in English and German, never an error (' + weak + ' pairs go through a parent link that is not confirmed)', threw.length + ' threw, first ' + threw.slice(0, 2).join('; '));
    setLang('en');
    const kinds = {};
    known.forEach(a => known.forEach(b => { const v = want[a + '|' + b].en.info.value; if (v) kinds[v.kind] = (kinds[v.kind] || 0) + 1; }));
    const ties = Object.keys(kinds).sort().map(k => k + ' ' + kinds[k]).join(', ');
    console.log(`       kinds: ${ties}`);
    console.log(`       relInfo and relPath for every pair: before ${secs(oldMs)}, after ${secs(newMs)}`);
}

function archive(name, people) {
    const list = archivePeople(people, 99);
    const ids = list.map(p => p.id), probe = ids.concat(['nobody-at-all']);
    section(name + ': archive-kin.js (Stuart), ' + list.length + ' people');
    // the old answers; what a site's check does is timed: relate for every pair
    const oldK = OLD_ARCHIVE.create(list), want = {};
    let t = process.hrtime.bigint();
    ids.forEach(a => ids.forEach(b => { want[a + '|' + b] = { relate: ask(() => oldK.relate(a, b)) }; }));
    const oldMs = ms(t);
    probe.forEach(a => probe.forEach(b => {
        const w = want[a + '|' + b] = want[a + '|' + b] || { relate: ask(() => oldK.relate(a, b)) };
        w.path = ask(() => oldK.path(a, b)); w.blood = ask(() => (a in oldK.byId && b in oldK.byId) ? oldK.blood(a, b) : 'skipped'); w.gap = ask(() => oldK.generationGap(a, b));
    }));
    // the same, timed, on a fresh instance of the new code
    const K0 = NEW_ARCHIVE.create(list), bad0 = [];
    t = process.hrtime.bigint();
    ids.forEach(a => ids.forEach(b => { if (!same(ask(() => K0.relate(a, b)), want[a + '|' + b].relate)) bad0.push(a + ' -> ' + b); }));
    const newMs = ms(t);
    check(!bad0.length, 'as a site\'s check asks (relate for every pair): the same', bad0.length + ' differ, first ' + bad0.slice(0, 3).join('; '));
    ORDERS.forEach((order, oi) => {
        const K = NEW_ARCHIVE.create(list), bad = [];
        pairs(probe, order, 17 + oi).forEach(([a, b]) => {
            const w = want[a + '|' + b], got = {};
            if (oi === 1) { got.path = ask(() => K.path(a, b)); got.relate = ask(() => K.relate(a, b)); }
            else { got.relate = ask(() => K.relate(a, b)); got.path = ask(() => K.path(a, b)); }
            got.blood = ask(() => (a in K.byId && b in K.byId) ? K.blood(a, b) : 'skipped'); got.gap = ask(() => K.generationGap(a, b));
            ['relate', 'path', 'blood', 'gap'].forEach(k => { if (!same(got[k], w[k])) bad.push(a + ' -> ' + b + ' ' + k); });
        });
        check(!bad.length, `${order}: relate, path, blood and generationGap are the same for every pair`, bad.length + ' differ, first ' + bad.slice(0, 3).join('; '));
    });
    // Stuart's lists read the children the same way (now kept); a list handed out is the caller's to change
    const RELS = ['parents', 'father', 'mother', 'children', 'sons', 'daughters', 'spouses', 'husband', 'wife', 'siblings', 'brothers', 'sisters',
        'grandparents', 'grandfathers', 'grandmothers', 'great-grandparents', 'grandchildren', 'great-grandchildren', 'aunts-uncles', 'nieces-nephews',
        'cousins', 'second-cousins', 'in-laws', 'ancestors', 'descendants'];
    const K = NEW_ARCHIVE.create(list), bad = [];
    probe.forEach(id => {
        RELS.forEach(rel => { if (!same(ask(() => K.ofRelation(id, rel)), ask(() => oldK.ofRelation(id, rel)))) bad.push(id + ' ' + rel); });
        [['children', x => K.children(x), x => oldK.children(x)], ['siblings', x => K.siblings(x), x => oldK.siblings(x)],
         ['descendants', x => K.descendants(x), x => oldK.descendants(x)], ['ancestors', x => K.ancestors(x, 3), x => oldK.ancestors(x, 3)],
         ['line', x => K.line(x, 'maternal'), x => oldK.line(x, 'maternal')]].forEach(([k, f, g]) => { if (!same(ask(() => f(id)), ask(() => g(id)))) bad.push(id + ' ' + k); });
        const kids = K.children(id); kids.push('changed by a caller');
        if (K.children(id).indexOf('changed by a caller') >= 0) bad.push(id + ' children can be changed from outside');
    });
    check(!bad.length, 'every list for every person is the same, and the children kept cannot be changed from outside', bad.slice(0, 3).join('; '));
    console.log(`       every pair, relate: before ${secs(oldMs)}, after ${secs(newMs)}`);
}

// ------------------------------------------------------------------ the families
const sample = JSON.parse(fs.readFileSync(path.join(ROOT, 'sample', 'data', 'people.json'), 'utf8'));
const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, 'sample', 'site.config.json'), 'utf8'));
const onTree = NEW.pruneHidden(sample.people, Object.assign({}, sample.meta || {}, cfg.tree || {}));
tree('The sample family as the tree shows it', onTree);
tree('The whole sample family', sample.people);
archive('The whole sample family', sample.people.map(p => Object.assign({ parents: [], children: [], spouses: [] }, p)));
const made = family(100, 1, false);
tree('A made-up family', made);
archive('A made-up family', made);
const numbers = family(60, 2, true);
tree('A made-up family with number-like ids', numbers);
archive('A made-up family with number-like ids', numbers);
if (process.env.SIZE) {
    const big = family(+process.env.SIZE, 3, false);
    tree('A made-up family of ' + process.env.SIZE, big);
    archive('A made-up family of ' + process.env.SIZE, big);
}

// ------------------------------------------------------------------ a parent link that is not confirmed, in words
section('A parent link that is not confirmed: the note says so, in English and German');
{
    // in the sample, Ellen Hartley's link to her parents is "probable"
    const D = { people: onTree, byId: {} };
    onTree.forEach(p => { D.byId[p.id] = p; });
    const K = NEW.create(D);
    const notes = (a, b) => ask(() => K.relNotes(K.relPath(a, b), K.relInfo(a, b)));
    const EN = ["Ellen Hartley's link to Thomas Hartley is probable."], DE = ['Die Verbindung von Ellen Hartley zu Thomas Hartley ist wahrscheinlich.'];
    [['ellen-hartley', 'thomas-hartley', 'her father'], ['thomas-hartley', 'ellen-hartley', 'his daughter'], ['ellen-hartley', 'arthur-hartley', 'her nephew, three steps away']].forEach(([a, b, who]) => {
        setLang('en'); const en = notes(a, b);
        setLang('de'); const de = notes(a, b);
        check(same(en, { value: EN }) && same(de, { value: DE }), D.byId[a].displayName + ' and ' + who + ': "' + EN[0] + '" / "' + DE[0] + '"', JSON.stringify([en, de]));
    });
    setLang('en');
    const sure = notes('william-hartley', 'thomas-hartley');
    check(same(sure, { value: [] }), 'a chain through confirmed links only has no such note (William Hartley and his father)', JSON.stringify(sure));
    // a confidence with no word of its own shows as written, as the tree's badges do
    const kids = [
        { id: 'made-up-father', displayName: 'Made Up Father', sex: 'M', generation: 0, parents: [], children: ['made-up-son'], spouses: [] },
        { id: 'made-up-son', displayName: 'Made Up Son', sex: 'M', generation: 1, parents: ['made-up-father'], children: [], spouses: [], parentLinkConfidence: 'family tradition' }
    ];
    const K2 = NEW.create({ people: kids, byId: Object.fromEntries(kids.map(p => [p.id, p])) });
    const told = [];
    ['en', 'de'].forEach(l => { setLang(l); told.push(ask(() => K2.relNotes(K2.relPath('made-up-son', 'made-up-father'), K2.relInfo('made-up-son', 'made-up-father')))); });
    setLang('en');
    check(same(told, [{ value: ["Made Up Son's link to Made Up Father is family tradition."] }, { value: ['Die Verbindung von Made Up Son zu Made Up Father ist family tradition.'] }]),
        'a confidence the dictionary has no word for ("family tradition") is shown as written', JSON.stringify(told));
}

// ------------------------------------------------------------------ what is kept belongs to one instance and one D
section('What is kept');
{
    const D = { people: made, byId: {} };
    made.forEach(p => { D.byId[p.id] = p; });
    const K = NEW.create(D), ids = made.map(p => p.id);
    ids.forEach(a => ids.slice(0, 20).forEach(b => { K.relInfo(a, b); K.relPath(a, b); }));
    // the page replaces its people (a rebuilt D): everything kept goes, and the answers are those for the new people
    D.people = onTree; D.byId = {}; onTree.forEach(p => { D.byId[p.id] = p; });
    const oldK = OLD.create({ people: onTree, byId: D.byId }), bad = [];
    onTree.forEach(a => onTree.forEach(b => {
        if (!same(ask(() => K.relInfo(a.id, b.id)), ask(() => oldK.relInfo(a.id, b.id)))) bad.push(a.id + ' -> ' + b.id + ' info');
        if (!same(ask(() => K.relPath(a.id, b.id)), ask(() => oldK.relPath(a.id, b.id)))) bad.push(a.id + ' -> ' + b.id + ' path');
    }));
    check(!bad.length, 'after D.people and D.byId are replaced, the answers are those for the new people', bad.slice(0, 3).join('; '));
    // two instances on two families keep apart
    const A = NEW.create({ people: onTree, byId: D.byId }), Bk = NEW.create({ people: numbers, byId: Object.fromEntries(numbers.map(p => [p.id, p])) });
    const before = A.relPath(onTree[0].id, onTree[5].id);
    numbers.forEach(a => numbers.forEach(b => Bk.relPath(a.id, b.id)));
    check(same(A.relPath(onTree[0].id, onTree[5].id), before), 'two instances keep their own work');
    // an answer handed out is the caller's: changing it changes nothing kept
    const p1 = A.relPath(onTree[0].id, onTree[5].id); if (p1) { p1.push('x'); p1[0].id = 'changed'; }
    check(same(A.relPath(onTree[0].id, onTree[5].id), before), 'changing a path that was handed out changes nothing kept');
}

console.log(state.failures ? `\n${state.failures} failed` : '\nall passed');
process.exit(state.failures ? 1 : 0);
