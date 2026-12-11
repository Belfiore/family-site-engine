/* Checks for the engine against the sample site: Stuart in Node, then every page in a browser.
 *
 *   node tests/check-sample.js              builds the sample into a temporary folder, then checks it
 *   DIST=path/to/_site node tests/check-sample.js   checks a build that is already made
 *   SHOTS=dir node tests/check-sample.js    also saves a screenshot of each page to dir
 *
 * Needs Node 18 or later and Playwright with Chromium (npm install, then npx playwright install chromium).
 * Map tiles and anything else off the machine are blocked, so the map runs on its own fallback map.
 */
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os'), cp = require('child_process');
const ROOT = path.dirname(__dirname);

let DIST = process.env.DIST;
if (!DIST) {
    DIST = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'engine-sample-')), '_site');
    cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', path.join(ROOT, 'sample'), '--out', DIST], { stdio: 'inherit' });
}
DIST = path.resolve(DIST);
const BUILD = JSON.parse(fs.readFileSync(path.join(DIST, 'engine-build.json')));
const ENGINE = path.join(DIST, 'engine', BUILD.engine);

let failures = 0;
const ok = m => console.log('  ok   ' + m);
const fail = m => { failures++; console.log('  FAIL ' + m); };
const check = (c, m, detail) => c ? ok(m) : fail(m + (detail ? ': ' + detail : ''));
const section = t => console.log('\n' + t);

// ------------------------------------------------------------------ Stuart, in Node
section('Stuart, from the index the build made');
const Kin = require(path.join(ENGINE, 'archive-kin.js'));
const Core = require(path.join(ENGINE, 'archive-core.js'));
const man = JSON.parse(fs.readFileSync(path.join(DIST, 'archive', 'manifest.json')));
const kb = JSON.parse(fs.readFileSync(path.join(DIST, 'archive', man.kb)));
const A = Core.create(kb);
const plain = r => [].concat(r.paras, r.bullets || [], r.paras2 || [], r.after ? r.after.bullets : [], (r.list || []).map(x => A.nameOf(x.id) + ' ' + (x.note || '')), (r.choices || []).map(c => A.nameOf(c.id)))
    .join(' ').replace(/\{\{p:([a-z0-9-]+)\}\}/g, (m, id) => A.nameOf(id));
const QUESTIONS = [
    ["Who was Arthur Hartley's father?", ['William Hartley']],
    ['How was Thomas Hartley related to Grandpa Arthur?', ['grandfather']],
    ['Who came from France?', ['Jean-Baptiste Moreau']],
    ['How old was Arthur Hartley when he married?', ['28']],
    ['What did Henri Moreau do?', ['Tailor']],
    ['Where did Jean-Baptiste Moreau live?', ['Greek Street']],
    ["Who are Grandma Margot's grandchildren?", ['Daniel Hartley', 'Kate Hartley']],
    // living people are answered like anyone else
    ['Who is Daniel Hartley?', ['is living', 'Peter Hartley', 'Janet Hartley']],
    ['When was Susan Hartley born?', ['1938']],
    ['When did Susan Hartley die?', ['is living']],
    ['Who was Pierre Moreau?', ['Pierre Moreau']],
    // passage search, with a word the sample adds to Stuart's own (weaver is also silk)
    ['Where can I read about the weavers?', ['Moreau']],
];
QUESTIONS.forEach(([q, want]) => {
    const t = plain(A.ask(q, {}));
    const missing = want.filter(w => t.indexOf(w) < 0);
    check(!missing.length, q, 'missing ' + missing.join(', ') + ' in: ' + t.slice(0, 240));
});
// a visitor who has said who they are: "my ancestors", "my family" and "my grandparents" are groups of their own relatives
const ME = { me: 'daniel-hartley', turns: [] };
const MINE = [
    ['Which of my ancestors came from France?', ['your ancestors were born in France', 'Jean-Baptiste Moreau', 'Louise Moreau'], ['Henri Moreau']],
    ['Which of my ancestors sailed to England?', ['arriving in England', 'Henri Moreau'], []],
    ['Who is my earliest known ancestor?', ['earliest-born of your ancestors', 'Thomas Hartley', 'great-great-grandfather'], []],
    ['Where were my grandparents born?', ['Arthur Hartley: born 14 February 1902, Leeds', 'Marguerite Hartley: born 21 July 1905, Soho'], []],
    ['Which of my ancestors lived the longest?', ['among your ancestors', 'Marguerite Hartley'], []],
    ['Which of my relatives were weavers?', ['Jean-Baptiste Moreau', 'Silk weaver'], []],
    ['Who in my family served in the war?', ['no military service for your family'], []],
];
MINE.forEach(([q, want, not]) => {
    const t = plain(A.ask(q, ME));
    const missing = want.filter(w => t.indexOf(w) < 0), extra = not.filter(w => t.indexOf(w) >= 0);
    check(!missing.length && !extra.length, 'as Daniel: ' + q, (missing.length ? 'missing ' + missing.join(', ') : 'should not name ' + extra.join(', ')) + ' in: ' + t.slice(0, 240));
});
check(plain(A.ask('Which of my ancestors came from France?', ME)).indexOf('Daniel') < 0 && plain(A.ask('Who were my grandparents?', ME)).indexOf('Arthur Hartley') >= 0, 'a question about the group itself still lists the group');
// the questions Stuart offers a visitor: from their own relatives, each one answered from the records, none of the obvious ones
const starts = A.startersFor('daniel-hartley', 4);
check(starts.length === 4 && starts[0] === 'Which of my ancestors came from France?' && starts.indexOf('How am I related to Jean-Baptiste Moreau?') >= 0, 'starters for Daniel are built from his own relatives', JSON.stringify(starts));
check(!starts.some(q => /^Who (were|are) my (grand|great-grand)parents\?$/.test(q)), 'no obvious starter like "Who were my grandparents?"');
check(starts.every(q => { const r = A.ask(q, ME); return r.confidence === 'answered'; }), 'every starter is answered from the records');
check(JSON.stringify(A.startersFor('zoe-hartley', 4)) === '[]', 'a visitor with no ancestors on the tree gets none (Stuart then offers the site\'s examples)');
check(!A.startersFor('daniel-hartley', 4).some(q => /South Africa/.test(q)), 'nothing from another family\'s site');

const kin = Kin.create(kb.people);
check(kin.relate('daniel-hartley', 'arthur-hartley').label === 'grandfather', 'Arthur is Daniel\'s grandfather', kin.relate('daniel-hartley', 'arthur-hartley').label);
check(kin.relate('kate-hartley', 'daniel-hartley').label === '1st cousin', 'Kate and Daniel are first cousins', kin.relate('kate-hartley', 'daniel-hartley').label);
check(!kb.people.some(p => p.id === 'auguste-de-moreau'), 'the legend (a hidden region) is not in Stuart\'s index');
check(!/[\u2013\u2014]/.test(JSON.stringify(kb)), 'no em or en dashes in the index');

// ------------------------------------------------------------------ the pages, in a browser
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.pbf': 'application/x-protobuf', '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml' };
function serve(dir) {
    dir = dir || DIST;
    return new Promise(res => {
        const srv = http.createServer((req, rsp) => {
            let p = decodeURIComponent(req.url.split('?')[0].split('#')[0]);
            if (p.endsWith('/')) p += 'index.html';
            const f = path.join(dir, p);
            if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end('not found'); }
            rsp.writeHead(200, { 'content-type': TYPES[path.extname(f).toLowerCase()] || 'application/octet-stream' });
            fs.createReadStream(f).pipe(rsp);
        });
        srv.listen(0, '127.0.0.1', () => res(srv));
    });
}

(async () => {
    let chromium;
    try { ({ chromium } = require('playwright')); } catch (e) { fail('Playwright is not installed: npm install, then npx playwright install chromium'); return finish(); }
    const srv = await serve();
    const URL = 'http://127.0.0.1:' + srv.address().port + '/';
    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    async function open(file, opts) {
        const ctx = await browser.newContext(Object.assign({ viewport: { width: 1440, height: 900 } }, opts || {}));
        await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
        const page = await ctx.newPage();
        page.errors = [];
        page.on('pageerror', e => page.errors.push(e.message));
        await page.goto(URL + file, { waitUntil: 'load' });
        return page;
    }
    const shot = async (page, name) => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, name + '.png') }); } };

    section('Every page: one bar, the right link lit, Stuart\'s button, no errors');
    const PAGES = ['index.html', 'moreau.html', 'family-tree.html', 'map.html', 'ask.html'];
    let firstBar = null;
    for (const f of PAGES) {
        const page = await open(f);
        await page.waitForTimeout(f === 'map.html' ? 2500 : 1200);
        const bar = await page.evaluate(() => {
            const navs = document.querySelectorAll('nav.main-nav');
            const n = navs[0];
            return { count: navs.length, links: [...n.querySelectorAll('.nav-links a')].map(a => a.getAttribute('href')), lit: [...n.querySelectorAll('a[aria-current="page"]')].map(a => a.getAttribute('href')), top: Math.round(n.getBoundingClientRect().top), height: Math.round(n.getBoundingClientRect().height) };
        });
        if (!firstBar) firstBar = bar;
        check(bar.count === 1 && JSON.stringify(bar.links) === JSON.stringify(firstBar.links), f + ': one bar with the same links', JSON.stringify(bar.links));
        check(bar.top === firstBar.top && bar.height === firstBar.height, f + ': the bar sits in the same place', bar.top + '/' + bar.height);
        check(JSON.stringify(bar.lit) === JSON.stringify([f]), f + ': its own link is lit', bar.lit.join(','));
        const button = await page.locator('.st-launch, .st-widget button').count();
        check(f === 'ask.html' ? button === 0 : button > 0, f + (f === 'ask.html' ? ': no Stuart button on Stuart\'s own page' : ': Stuart\'s button is there'));
        check(!page.errors.length, f + ': no page errors', page.errors.join(' | '));
        await shot(page, f.replace('.html', '') + '-1440');
        await page.context().close();
    }

    section('The menu on a phone');
    {
        const page = await open('moreau.html', { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
        const state = () => page.evaluate(() => ({ open: document.querySelector('.nav-links').classList.contains('open'), expanded: document.querySelector('.nav-toggle').getAttribute('aria-expanded') }));
        await page.click('.nav-toggle');
        let s = await state();
        check(s.open && s.expanded === 'true', 'one tap opens the menu', JSON.stringify(s));
        await page.click('.nav-toggle');
        s = await state();
        check(!s.open && s.expanded === 'false', 'a second tap closes it', JSON.stringify(s));
        await page.click('.nav-toggle');
        await page.keyboard.press('Escape');
        s = await state();
        const focus = await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('nav-toggle'));
        check(!s.open && focus, 'Escape closes it and returns to the button');
        await page.context().close();
    }

    section('Family tree');
    {
        const page = await open('family-tree.html');
        await page.waitForSelector('.card[data-id]');
        const t = await page.evaluate(() => {
            const card = id => document.querySelector('.card[data-id="' + id + '"]');
            const box = id => { const c = card(id); return c ? { x: c.offsetLeft, y: c.offsetTop, w: c.offsetWidth } : null; };
            return {
                n: document.querySelectorAll('.card[data-id]').length,
                legend: !!card('auguste-de-moreau'), pierre: !!card('pierre-moreau'),
                pierreUncertain: !!(card('pierre-moreau') && card('pierre-moreau').classList.contains('is-uncertain')),
                maryAnnPhoto: !!(card('mary-ann-briggs') && card('mary-ann-briggs').querySelector('.c-av img')),
                henriPhoto: !!(card('henri-moreau') && card('henri-moreau').querySelector('.c-av img')),
                janetLiving: !!(card('janet-hartley') && card('janet-hartley').querySelector('.c-living')),
                susan: card('susan-hartley') && card('susan-hartley').textContent,
                sides: [...document.querySelectorAll('.tc-side')].map(e => e.textContent.trim()),
                gold: getComputedStyle(document.documentElement).getPropertyValue('--gold').trim(),
                william: box('william-hartley'), alice: box('alice-turner'), arthur: box('arthur-hartley'), margot: box('marguerite-moreau')
            };
        });
        check(t.gold === '#8a6a2f', 'the site\'s theme overrides the engine\'s colours', t.gold);
        check(t.n === 22, '22 people on the tree (everyone but the legend)', t.n);
        check(!(await page.$('.card[data-id="edwin-pratt"]')), 'a business associate is not drawn on the tree');
        check(!t.legend && t.pierre, 'a hidden region is left off, and its suspected relative kept');
        check(t.pierreUncertain, 'the suspected relative is drawn as unproven');
        check(t.maryAnnPhoto && !t.henriPhoto, 'cardPhotos "best": a picture from the media shows when no photo is set');
        check(t.janetLiving && /1938/.test(t.susan || ''), 'living people show as living, with the dates the data has', t.susan);
        check(t.sides.some(s => /Grandpa Arthur's family/.test(s)) && t.sides.some(s => /Grandma Margot's family/.test(s)), 'the two sides are labelled', t.sides.join(' / '));
        const beside = (a, b) => a && b && a.y === b.y && Math.abs(a.x - b.x) <= a.w + 80;
        check(beside(t.william, t.alice), 'coupleBlocks "auto": William and Alice are drawn as one couple');
        check(beside(t.arthur, t.margot), 'the couple at the centre are drawn side by side');
        check(!page.errors.length, 'no page errors', page.errors.join(' | '));
        await page.goto(URL + 'family-tree.html#/person/susan-hartley');
        await page.waitForTimeout(1200);
        const prof = await page.evaluate(() => { const d = document.getElementById('drawer'); return d && !d.hidden ? d.textContent : ''; });
        check(/Susan Hartley/.test(prof) && /Living/.test(prof) && /1938/.test(prof), 'a living person\'s profile opens from the link, with their details', prof.slice(0, 160));
        await page.context().close();
    }

    section('Family tree: confidence badges are off by default, and a site can turn them on');
    {
        const panel = async (page, id) => {
            await page.goto(URL + 'family-tree.html#/person/' + id);
            await page.waitForSelector('#drawer:not([hidden]) .facts');
            return page.evaluate(() => {
                const d = document.getElementById('drawer');
                return {
                    overall: /Overall:/.test(d.textContent),
                    tags: d.querySelectorAll('.conf-tag, td.conf').length,
                    header: [...d.querySelectorAll('.facts thead th')].map(th => th.textContent),
                    cols: Math.max(...[...d.querySelectorAll('.facts tbody tr')].map(r => r.children.length)),
                    notes: d.querySelectorAll('.tline .t-note').length
                };
            });
        };
        let page = await open('family-tree.html');
        let d = await panel(page, 'arthur-hartley');
        check(!d.overall, 'the panel has no "Overall:" badge by default');
        check(d.tags === 0 && !d.header.includes('Confidence') && d.cols === 3, 'no Confidence column in the facts table by default', JSON.stringify(d));
        check(d.notes === 0, 'no confidence notes in the timeline by default');
        check(!page.errors.length, 'no page errors', page.errors.join(' | '));
        await page.context().close();

        // the same page with the site setting on (the setting is read from site-config.js, so add it there)
        const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
        await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
        await ctx.route(/site-config\.js/, async r => {
            const resp = await r.fetch();
            await r.fulfill({ response: resp, body: (await resp.text()) + '\nwindow.FamilySite.tree = Object.assign({}, window.FamilySite.tree, { showConfidence: true });\n' });
        });
        page = await ctx.newPage();
        page.errors = [];
        page.on('pageerror', e => page.errors.push(e.message));
        d = await panel(page, 'arthur-hartley');
        check(d.overall && d.tags > 0 && d.header.includes('Confidence') && d.cols === 4, 'with tree.showConfidence the badge, the column and the header come back', JSON.stringify(d));
        check(!page.errors.length, 'no page errors with it on', page.errors.join(' | '));
        await ctx.close();
    }

    section('Family tree: how two people are related, through a parent link that is not confirmed');
    {
        // Ellen Hartley's link to her parents is "probable": tap her link dot, then her father
        const page = await open('family-tree.html');
        await page.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
        await page.evaluate(() => __tree.centerOn('ellen-hartley', null, false));
        await page.click('.card[data-id="ellen-hartley"] .c-link');
        await page.click('.card[data-id="thomas-hartley"]');
        const shown = await page.waitForSelector('#relPop:not([hidden])', { timeout: 5000 }).then(() => true, () => false);
        const pop = await page.evaluate(() => { const p = document.getElementById('relPop'); return { text: p.textContent, notes: [...p.querySelectorAll('.rp-notes li')].map(li => li.textContent) }; });
        check(shown && /Thomas Hartley is Ellen's father/.test(pop.text), 'the panel opens: Thomas Hartley is Ellen\'s father', pop.text.slice(0, 120));
        check(pop.notes.indexOf("Ellen Hartley's link to Thomas Hartley is probable.") >= 0, 'it notes that the link is probable', JSON.stringify(pop.notes));
        check(!page.errors.length, 'no page errors', page.errors.join(' | '));
        if (process.env.SHOTS) await page.waitForTimeout(400);   // the panel slides in
        await shot(page, 'tree-relation-probable-1440');
        await page.context().close();
    }

    section('Family map');
    {
        const page = await open('map.html');
        // the map lays itself out once its data has loaded; on a slow machine that takes a while
        await page.waitForFunction(() => /Beyond/.test((document.getElementById('beyondBtn') || {}).textContent || ''), null, { timeout: 30000 }).catch(() => {});
        await page.waitForTimeout(500);
        const m = await page.evaluate(() => ({
            beyond: (document.getElementById('beyondBtn') || {}).textContent,
            families: [...document.querySelectorAll('#famSel option')].map(o => o.value),
            then: !!document.querySelector('[data-style="then"]:not([hidden])')
        }));
        check(/Beyond England: 2 places/.test(m.beyond || ''), 'places outside the home region are counted', m.beyond);
        check(['arthur', 'margot', 'both'].every(f => m.families.includes(f)), 'the family filter has the families from the settings', m.families.join(','));
        await page.click('#listOpen');
        await page.waitForTimeout(400);
        const places = await page.$$eval('#listView .lv-place h3', hs => hs.map(h => h.textContent.trim()));
        check(places.length === 7 && !places.some(p => /Paris/.test(p)), 'the list has the 7 places (one the business associate\'s), and not the legend\'s', places.join(' | '));
        const assoc = await page.evaluate(() => {
            const D = window.FM && FM.DATA;
            const ev = D && D.events.filter(e => e.placeId === 'bradford-print-shop');
            const wrap = [...document.querySelectorAll('.mk-wrap')].find(w => /print shop/i.test(w.getAttribute('aria-label') || w.textContent || ''));
            return { n: ev ? ev.length : -1, associate: !!(ev && ev.length && ev.every(e => e.associate && !e.noProvenLink)),
                     onTreeData: !!(D && D.associate['edwin-pratt']), label: wrap ? (wrap.getAttribute('aria-label') || '') : '', cls: wrap ? wrap.className : '' };
        });
        check(assoc.n === 1 && assoc.associate && assoc.onTreeData, 'a business associate (map.associates) is drawn on the map, marked as an associate and not as "no proven link"', JSON.stringify(assoc));
        const names = await page.evaluate(() => {
            const U = FM.data, ev = FM.DATA.events.find(e => e.placeId === 'bradford-print-shop');
            return { pin: U.headline ? String(U.headline(ev, FM.DATA.people, FM.DATA.places)) : '', who: U.whoOf(['edwin-pratt'], FM.DATA.people),
                     fallback: U.callName({ givenNames: 'Mary Ann', surname: 'Briggs' }), blank: U.callName({ givenNames: 'Mary Ann', knownAs: '  ' }) };
        });
        check(names.who === 'Edwin Pratt' && /Edwin Pratt/.test(names.pin) && !/John/.test(names.pin), 'labels use the name a person went by (knownAs), not the first given name', JSON.stringify(names));
        check(names.fallback === 'Mary' && names.blank === 'Mary', 'without knownAs, labels fall back to the first given name', JSON.stringify(names));
        await page.evaluate(() => FM.openPlace ? FM.openPlace('bradford-print-shop') : null);
        await page.waitForTimeout(400);
        const badge = await page.evaluate(() => [...document.querySelectorAll('.badge--assoc')].map(b => b.textContent.trim()));
        check(badge.some(b => /Business associate\. Not family/.test(b)), 'the place panel says "Business associate. Not family"', badge.join(' | '));
        const sv = await page.evaluate(() => {
            const btn = document.querySelector('#panel [data-sv], #panel [data-sv-link]');
            return { has: !!btn, text: btn ? btn.textContent.trim() : '', saysNone: /No Street View/i.test(document.body.textContent) };
        });
        check(sv.has && sv.text === 'Street View' && !sv.saysNone, 'a pin with streetView data offers Street View and does not say there is none', JSON.stringify(sv));
        const susan = await page.$$eval('#listView .lv-people', xs => xs.some(x => /Susan Hartley/.test(x.textContent)));
        check(susan, 'living people are on the map like anyone else');
        const filled = await page.evaluate(() => {
            const shown = id => { const e = document.getElementById(id); return !!e && !e.hidden && e.offsetParent !== null; };
            const note = document.getElementById('emptyNote');
            return {
                note: !!(note && !note.hidden),
                empty: document.getElementById('fm').classList.contains('is-empty'),
                years: shown('yearsBox'), list: shown('listOpen'), modes: shown('modeSwitch'), person: shown('personBox')
            };
        });
        check(!filled.note && !filled.empty && filled.years && filled.list && filled.modes && filled.person,
            'a map with places has no empty note, and keeps the years, list, Timeline and person search', JSON.stringify(filled));
        check(!page.errors.length, 'no page errors', page.errors.join(' | '));
        await page.context().close();
    }

    section('A map with no places yet');
    {
        // a copy of the sample whose places.json has no places, though people.json still names places
        const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'engine-empty-map-'));
        const site = path.join(tmp, 'site'), out = path.join(tmp, '_site');
        fs.cpSync(path.join(ROOT, 'sample'), site, { recursive: true });
        fs.writeFileSync(path.join(site, 'data', 'places.json'), JSON.stringify({ meta: { note: 'No places yet.' }, places: [] }) + '\n');
        cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out], { stdio: 'inherit' });
        const srv2 = await serve(path.resolve(out));
        const base = 'http://127.0.0.1:' + srv2.address().port + '/';
        for (const [w, h] of [[1440, 900], [390, 844]]) {
            const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: w < 800, hasTouch: w < 800 });
            await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
            const page = await ctx.newPage();
            const errors = [];
            page.on('pageerror', e => errors.push(e.message));
            // asking for Timeline in the address must still open Explore on an empty map
            await page.goto(base + 'map.html?mode=timeline&place=leeds&person=arthur-hartley', { waitUntil: 'load' });
            await page.waitForFunction(() => window.FM && window.FM.ready, null, { timeout: 30000 }).catch(() => {});
            await page.waitForTimeout(600);
            const m = await page.evaluate(() => {
                const shown = id => { const e = document.getElementById(id); return !!e && e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden'; };
                const c = window.FM.map ? window.FM.map.getCenter() : null, b = (window.FamilySite.map.home || {}).bounds;
                const note = document.getElementById('emptyNote');
                return {
                    note: shown('emptyNote') ? document.getElementById('emptyText').textContent : null,
                    years: shown('yearsBox'), person: shown('personBox'), list: shown('listOpen'), modes: shown('modeSwitch'),
                    mode: document.getElementById('fm').dataset.mode,
                    framed: !!(c && b && c.lng > b[0][0] && c.lng < b[1][0] && c.lat > b[0][1] && c.lat < b[1][1]),
                    tray: (document.getElementById('trayBtn') || {}).textContent || '',
                    key: shown('key'),
                    dash: note ? /[\u2013\u2014]/.test(note.textContent) : true
                };
            });
            check(m.note === 'No places are on the map yet.', w + 'px: the empty map says so, in the default words', m.note);
            check(!m.dash, w + 'px: the note has no long dash');
            check(!m.years && !m.person && !m.list && !m.modes, w + 'px: no years slider, Timeline, list or person search', JSON.stringify(m));
            check(m.mode === 'explore', w + 'px: a link to Timeline, a place or a person opens Explore', m.mode);
            check(m.framed, w + 'px: the map frames the home region');
            check(m.key, w + 'px: the key stays');
            check(/Not yet on the map: \d+/.test(m.tray), w + 'px: dated facts wait in "Not yet on the map"', m.tray);
            check(!errors.length, w + 'px: no page errors', errors.join(' | '));
            await shot(page, 'map-empty-' + w);
            await ctx.close();
        }
        // the same empty map in German: the note comes from de.json (a site's emptyNote_de would replace it)
        const cfgPath = path.join(site, 'site.config.json');
        const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
        cfg.language = { default: 'de', available: ['de'] };
        fs.writeFileSync(cfgPath, JSON.stringify(cfg));
        cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out], { stdio: 'inherit' });
        {
            const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
            await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
            const page = await ctx.newPage();
            const errors = [];
            page.on('pageerror', e => errors.push(e.message));
            await page.goto(base + 'map.html', { waitUntil: 'load' });
            await page.waitForFunction(() => window.FM && window.FM.ready, null, { timeout: 30000 }).catch(() => {});
            await page.waitForTimeout(400);
            const note = await page.evaluate(() => {
                const e = document.getElementById('emptyNote');
                const shown = e && e.offsetParent !== null && !e.hidden;
                return shown ? document.getElementById('emptyText').textContent : null;
            });
            check(note === 'Auf der Karte sind noch keine Orte.', 'German: the empty map uses the German words', note);
            check(!errors.length, 'German: no page errors', errors.join(' | '));
            await shot(page, 'map-empty-de');
            await ctx.close();
        }
        srv2.close();
        fs.rmSync(tmp, { recursive: true, force: true });
    }

    section('Stuart\'s page and button');
    {
        const page = await open('ask.html');
        await page.waitForFunction(() => window.__ask && window.__ask.archive, null, { timeout: 15000 });
        const n = await page.evaluate(() => Object.keys(window.__ask.archive.byId).length);
        check(n === 22, 'Stuart\'s page loads the index', n);
        await page.context().close();
        const home = await open('index.html');
        await home.waitForTimeout(800);
        await home.click('.st-launch');
        await home.waitForTimeout(800);
        const open1 = await home.evaluate(() => { const p = document.querySelector('.st-panel'); return !!p && p.classList.contains('is-open'); });
        check(open1, 'the button opens Stuart on the home page');
        check(!home.errors.length, 'no page errors', home.errors.join(' | '));
        await home.context().close();
    }

    await browser.close();
    srv.close();
    finish();
})().catch(e => { fail('the checks stopped: ' + (e && e.stack || e)); finish(); });

function finish() {
    console.log('\n' + (failures ? failures + ' check' + (failures === 1 ? '' : 's') + ' failed.' : 'All checks passed.'));
    process.exit(failures ? 1 : 0);
}
