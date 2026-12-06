/* "Show side" in a browser: the family tree, the family map and the Discovery Timeline with one side of the family showing.
 *
 *   node tests/check-sides.js                 builds the made-up sites of tests/sides_fixtures.py into a temporary folder
 *   SHOTS=dir node tests/check-sides.js       also saves screenshots (desktop and phone) to dir
 *
 * Needs Node 18 or later and Playwright with Chromium. Everything off the machine is blocked.
 * Only the made-up sample family is used. Who is on a side is checked in tests/test_sides.py; here the pages are.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { ROOT, check, section, state, tmpdir, serveStatic } = require('./helpers');
const { chromium } = require('playwright');

const NOW = new Date('2026-11-26T18:00:00Z');
const VISITOR = 'fs.visitor.v1:/', SIDE = 'fse-side.v1:/', VIEWPOINT = 'tc_viewpoint';
const PHONE = { width: 390, height: 844 }, DESK = { width: 1440, height: 900 };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const num = t => { const m = /(\d+)/.exec(t || ''); return m ? +m[1] : 0; };

function py(args) { return cp.execFileSync('python3', args, { cwd: ROOT, stdio: 'pipe' }).toString(); }
function buildOne(tmp, name, flags) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    py([path.join('tests', 'sides_fixtures.py'), src].concat(flags || []));
    py([path.join('build', 'build_site.py'), '--site', src, '--out', out, '--previous', 'none', '--now', '2026-11-26T10:00:00Z']);
    return out;
}
function buildTimeline(tmp) {
    const src = path.join(tmp, 'tl-src');
    const made = JSON.parse(py([path.join('tests', 'sides_fixtures.py'), src, '--timeline']));
    let prev = 'none';
    for (const [name, folder, now] of made) {
        const out = path.join(tmp, 'tl', name);
        py([path.join('build', 'build_site.py'), '--site', folder, '--out', out, '--previous', prev, '--now', now]);
        prev = out;
    }
    return prev;
}

(async () => {
    const tmp = tmpdir('engine-sides-');
    const plain = await serveStatic(buildOne(tmp, 'plain'));                         // sides from map.families, "Who are you?" on
    const own = await serveStatic(buildOne(tmp, 'own', ['--own-list']));             // the site's own sides.list
    const bare = await serveStatic(buildOne(tmp, 'bare', ['--no-visitor']));         // no "Who are you?"
    const off = await serveStatic(buildOne(tmp, 'off', ['--off', '--no-visitor']));  // the block is there, not turned on
    const tlDist = buildTimeline(tmp);
    const tl = await serveStatic(tlDist);
    const HISTORY = JSON.parse(fs.readFileSync(path.join(tlDist, 'discoveries', 'history.json'))).entries;
    const TL_PAGE = JSON.parse(fs.readFileSync(path.join(tlDist, 'engine-build.json'))).timeline.file;

    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    const errors = [];
    // a fresh browser for each visit, with what that browser already remembers: who the visitor is, a saved viewpoint, a saved side
    async function visit(srv, url, o) {
        o = o || {};
        const ctx = await browser.newContext({ viewport: o.viewport || DESK, isMobile: !!o.phone, hasTouch: !!o.phone });
        await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
        const store = {};
        store[VISITOR] = JSON.stringify(o.visitor ? { v: 1, id: o.visitor, skipped: false, at: '2026-11-01' } : { v: 1, id: null, skipped: true, at: '2026-11-01' });
        if (o.viewpoint) store[VIEWPOINT] = o.viewpoint;
        if (o.side) store[SIDE] = o.side;
        Object.assign(store, o.store || {});
        await ctx.addInitScript(([store, blocked]) => {
            if (blocked) { Storage.prototype.setItem = function () { throw new Error('storage is blocked'); }; return; }
            if (sessionStorage.getItem('__seeded')) return;       // only the first page of the visit: a reload keeps what the page wrote
            sessionStorage.setItem('__seeded', '1');
            Object.keys(store).forEach(k => localStorage.setItem(k, store[k]));
        }, [store, !!o.blocked]);
        const page = await ctx.newPage();
        if (o.clock) await page.clock.install({ time: NOW });
        page.on('pageerror', e => errors.push(url + ': ' + e.message));
        await page.goto(srv.url + '/' + url, { waitUntil: 'load' });
        return page;
    }
    const shot = async (page, name) => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, name + '.png') }); } };
    const settle = (page, ms) => page.waitForTimeout(ms || 700);

    // ---- the tree
    async function tree(srv, url, o) {
        const page = await visit(srv, 'family-tree.html' + (url || ''), o);
        await page.waitForFunction(() => window.__tree && document.querySelectorAll('.card').length > 0, null, { timeout: 30000 });
        await settle(page);
        return page;
    }
    const cards = page => page.evaluate(() => [].map.call(document.querySelectorAll('.card'), c => c.getAttribute('data-id')).sort());
    const options = page => page.evaluate(() => [].map.call(document.querySelectorAll('#sideSel option'), o => [o.value, o.textContent]));
    const chip = page => page.evaluate(() => { const c = document.getElementById('sideChip'); return c && !c.hidden ? { text: c.querySelector('.fs-chip-t').textContent, notice: c.classList.contains('is-notice'), aria: c.getAttribute('aria-label') } : null; });
    const sideNow = page => page.evaluate(() => ({ active: FamilySides.current.active(), url: new URLSearchParams(location.search).get('side'), stored: localStorage.getItem('fse-side.v1:/'), select: (document.getElementById('sideSel') || {}).value }));
    const box = (page, sel) => page.evaluate(sel => { const e = typeof sel === 'string' ? document.querySelector(sel) : null; if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height, r: r.right, b: r.bottom }; }, sel);
    const apart = (a, b) => !a || !b || a.r <= b.x || b.r <= a.x || a.b <= b.y || b.b <= a.y;

    section('Which sides are offered');
    let page = await tree(plain);
    const everyone = await cards(page);
    const fullLayout = await page.evaluate(() => ({ pos: __tree.L.pos, width: __tree.L.width, paths: document.querySelectorAll('.tc-links path, #links path').length }));
    check(everyone.length === 22, 'with All, the whole tree is drawn: 22 people', everyone.length);
    check(same(await options(page), [['', 'All'], ['arthur', "Arthur's family (Hartley) (15)"], ['margot', "Margot's family (Moreau) (12)"]]),
        'nobody chosen: All, then the site\'s sides with their own labels and how many people each holds', JSON.stringify(await options(page)));
    check(await chip(page) === null && (await sideNow(page)).url === null, 'All is the default: no chip, nothing in the address');
    check(await page.evaluate(() => document.querySelector('label[for="sideSel"]').textContent) === 'Show side', 'the choice is labelled "Show side"');
    check(await page.evaluate(() => !!document.querySelector('.tc-tools #sideSel')), 'it sits in the tree\'s header, with the search');
    await shot(page, 'tree-all-desktop');
    await page.context().close();

    page = await tree(plain, '', { visitor: 'susan-hartley' });
    check(same(await options(page), [['', 'All'], ['arthur', "My father's side (15)"], ['margot', "My mother's side (12)"]]),
        'a visitor whose parents are the side roots: "My father\'s side" and "My mother\'s side", under the site\'s ids', JSON.stringify(await options(page)));
    await page.context().close();
    page = await tree(plain, '', { visitor: 'arthur-hartley' });
    check(same((await options(page)).map(o => o[1]), ['All', "Arthur's family (Hartley) (15)", "Margot's family (Moreau) (12)"]), 'a visitor who is a side root: the site\'s own labels', JSON.stringify(await options(page)));
    await page.context().close();
    page = await tree(plain, '', { visitor: 'kate-hartley' });
    let opts = await options(page);
    check(opts[1][0] === 'my-mother' && /^My mother's side \(\d+\)$/.test(opts[1][1]) && !opts.some(o => /father/i.test(o[1])), 'one parent missing from the data: no side is offered for that parent', JSON.stringify(opts));
    check(opts.length === 4 && opts[2][0] === 'arthur' && opts[3][0] === 'margot', 'and the site\'s sides follow, by their labels', JSON.stringify(opts));
    await page.context().close();
    page = await tree(plain, '', { viewpoint: 'peter-hartley' });
    check(same((await options(page)).map(o => o[1]), ['All', "Peter's father's side (15)", "Peter's mother's side (12)"]), 'a person chosen under "Relationships to": the sides are named after them', JSON.stringify(await options(page)));
    await page.context().close();
    page = await tree(own, '', { visitor: 'arthur-hartley' });
    opts = await options(page);
    check(same(opts.map(o => o[0]), ['', 'hartley', 'my-mother', 'moreau', 'sitter']) && opts[1][1] === "My father's side (13)" && opts[3][1] === "Margot's family (12)",
        'a visitor from one side: their own parents\' sides first, the other side roots by label (the site\'s own sides.list)', JSON.stringify(opts));
    await page.context().close();

    section('Family tree: one side showing');
    page = await tree(plain, '?side=arthur');
    let shown = await cards(page);
    const ARTHUR = await page.evaluate(() => Object.keys(FamilySides.current.ids()).sort());
    check(shown.length === 15 && same(shown, ARTHUR), 'only the 15 people on Arthur\'s side have a card', shown.length);
    check(!shown.includes('claire-moreau') && !shown.includes('pierre-moreau') && !shown.includes('unknown-sitter'), 'the others are taken away, not dimmed: they have no card at all');
    check(shown.includes('janet-hartley') && shown.includes('marguerite-moreau'), 'the people who married in are there');
    let c = await chip(page);
    check(c && c.text === "Showing: Arthur's family (15 of 22)" && !c.notice, 'the chip says what is showing and how many', JSON.stringify(c));
    check(c && /Show all/.test(c.aria), 'and its name for a screen reader says a click shows all', c && c.aria);
    let lay = await page.evaluate(() => ({ width: __tree.L.width, pos: __tree.L.pos, bad: [].filter.call(document.querySelectorAll('svg path'), p => /NaN|undefined/.test(p.getAttribute('d') || '')).length,
        gone: Object.keys(__tree.L.pos).filter(id => !document.querySelector('.card[data-id="' + id + '"]')).length }));
    check(lay.width < fullLayout.width, 'the tree is laid out again for the people who are left: it is narrower, with no gap where the others were', lay.width + ' < ' + fullLayout.width);
    check(lay.bad === 0 && lay.gone === 0 && Object.keys(lay.pos).length === 15, 'every place in the layout has a card, and no connector is broken');
    check(await page.evaluate(() => { const r = [].map.call(document.querySelectorAll('.card'), c => c.getBoundingClientRect()); return r.every((a, i) => r.every((b, j) => i === j || a.right <= b.left + 1 || b.right <= a.left + 1 || a.bottom <= b.top + 1 || b.bottom <= a.top + 1)); }), 'no two cards overlap');
    let st = await sideNow(page);
    check(st.url === 'arthur' && st.stored === 'arthur' && st.select === 'arthur', 'the side is in the address, in the browser\'s memory and in the choice', JSON.stringify(st));
    check(await page.evaluate(() => !!__tree.relInfo('daniel-hartley', 'thomas-hartley')) && await page.evaluate(() => !!__tree.relInfo('daniel-hartley', 'claire-moreau')), '"how are we related" still knows everyone, on the side or not');
    await shot(page, 'tree-side-desktop');

    await page.click('.card[data-id="peter-hartley"]');
    await settle(page);
    check(await page.evaluate(() => __tree.S.sel === 'peter-hartley' && !document.getElementById('drawer').hidden && /Peter Hartley/.test(document.getElementById('drawer').textContent)), 'a card still opens its profile');
    await page.keyboard.press('Escape');

    await page.click('#sideChip');
    await settle(page);
    shown = await cards(page);
    st = await sideNow(page);
    check(shown.length === 22 && st.active === null && st.url === null && st.stored === null && st.select === '', 'one click on the chip goes back to All', JSON.stringify(st));
    check(await chip(page) === null, 'and the chip is gone');
    check(same(await page.evaluate(() => __tree.L.pos), fullLayout.pos), 'the full layout is back exactly as it was');
    check(/everyone/i.test(await page.evaluate(() => document.querySelector('.fs-live').textContent)), 'the change is said to screen readers', await page.evaluate(() => document.querySelector('.fs-live').textContent));

    await page.selectOption('#sideSel', 'margot');
    await settle(page);
    st = await sideNow(page);
    check((await cards(page)).length === 12 && st.url === 'margot' && st.stored === 'margot', 'choosing a side from the list shows it and remembers it', JSON.stringify(st));
    check(/Margot's family: 12 of 22/.test(await page.evaluate(() => document.querySelector('.fs-live').textContent)), 'and says so to screen readers');
    await page.goto(plain.url + '/family-tree.html', { waitUntil: 'load' });
    await page.waitForFunction(() => window.__tree && document.querySelectorAll('.card').length > 0);
    await settle(page);
    st = await sideNow(page);
    check((await cards(page)).length === 12 && st.active === 'margot' && st.url === 'margot', 'the next visit opens on the remembered side, and the address says so', JSON.stringify(st));
    await page.context().close();

    section('Family tree: the address, the memory and a side that is not there');
    page = await tree(plain, '?side=arthur', { side: 'margot' });
    st = await sideNow(page);
    check(st.active === 'arthur' && st.stored === 'arthur' && (await cards(page)).length === 15, 'the address wins over what the browser remembers, and is then remembered', JSON.stringify(st));
    await page.context().close();
    page = await tree(plain, '?side=nonsense');
    st = await sideNow(page);
    check(st.active === null && st.url === null && (await cards(page)).length === 22 && await chip(page) === null, 'a side that is not offered means All, quietly: no chip, no message, nothing left in the address', JSON.stringify(st));
    await page.context().close();
    page = await tree(plain, '', { side: 'my-father' });
    st = await sideNow(page);
    check(st.active === null && st.stored === null && (await cards(page)).length === 22, 'a remembered side that is no longer offered is dropped the same way', JSON.stringify(st));
    await page.context().close();
    page = await tree(plain, '?side=arthur');
    await page.evaluate(() => history.pushState(null, '', location.pathname));      // an entry in the history with no side in its address
    await page.evaluate(() => history.back());
    await settle(page);
    check((await cards(page)).length === 15 && (await sideNow(page)).url === 'arthur', 'Back to an address with the side keeps the side');
    await page.evaluate(() => history.forward());
    await settle(page);
    st = await sideNow(page);
    check((await cards(page)).length === 22 && st.active === null && st.stored === null && st.url === null, 'Forward to an address without one shows everyone: the address decides', JSON.stringify(st));
    await page.context().close();
    page = await tree(bare, '', { blocked: true });
    await page.selectOption('#sideSel', 'margot');
    await settle(page);
    st = await sideNow(page);
    check((await cards(page)).length === 12 && st.url === 'margot' && st.stored === null, 'with storage blocked the choice still works and travels in the address', JSON.stringify(st));
    await page.context().close();

    section('Family tree: someone the side is hiding');
    page = await tree(plain, '?side=arthur#/person/pierre-moreau');
    c = await chip(page);
    check((await cards(page)).length === 22 && (await sideNow(page)).active === null, 'a link to a person the side hides shows everyone');
    check(c && c.notice && c.text === 'Showing everyone, so Pierre Moreau can be seen.', 'and the chip says so', JSON.stringify(c));
    check(await page.evaluate(() => __tree.S.sel === 'pierre-moreau' && !document.getElementById('drawer').hidden), 'the person the link names is open');
    await page.click('#sideChip');
    check(await chip(page) === null, 'a click puts the message away');
    await page.context().close();
    page = await tree(plain, '?side=arthur#/person/peter-hartley');
    check((await cards(page)).length === 15 && await page.evaluate(() => __tree.S.sel === 'peter-hartley'), 'a link to a person on the side leaves the side as it is');
    await page.evaluate(() => __tree.select('claire-moreau', { open: true }));
    await settle(page);
    c = await chip(page);
    check((await cards(page)).length === 22 && c && c.notice && /Claire Moreau/.test(c.text), 'a name in a profile that leads off the side shows everyone, and says so', JSON.stringify(c));
    await page.context().close();

    page = await tree(plain, '?side=arthur');
    await page.fill('#search', 'Claire');
    await settle(page, 300);
    let res = await page.evaluate(() => [].map.call(document.querySelectorAll('#searchResults li'), li => ({ name: (li.querySelector('.r-name') || {}).textContent, side: (li.querySelector('.r-side') || {}).textContent || null })));
    check(res.length === 1 && res[0].name === 'Claire Moreau' && res[0].side === "On Margot's family, which is not showing", 'search still finds someone on another side, with a line saying where they are', JSON.stringify(res));
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    await settle(page, 300);
    let offer = await page.evaluate(() => { const li = document.querySelector('#searchResults li[data-offer]'); return li && !document.getElementById('searchResults').hidden ? li.textContent : null; });
    check(offer && /Show all sides to see this person/.test(offer), 'picking them offers "Show all sides to see this person"', offer);
    check((await cards(page)).length === 15 && (await sideNow(page)).active === 'arthur', 'and does not change the side unasked');
    await shot(page, 'tree-search-offer-desktop');
    await page.keyboard.press('Enter');
    await settle(page);
    check((await cards(page)).length === 22 && await page.evaluate(() => __tree.S.sel === 'claire-moreau' && !document.getElementById('drawer').hidden) && (await sideNow(page)).active === null, 'one more Enter shows everyone and opens the person');
    await page.keyboard.press('Escape');
    await page.selectOption('#sideSel', 'arthur');
    await settle(page);
    await page.fill('#search', 'Pierre');
    await settle(page, 300);
    res = await page.evaluate(() => (document.querySelector('#searchResults .r-side') || {}).textContent || null);
    check(res === 'Not on the side showing', 'someone on no side is found too, and the line says so', res);
    await page.fill('#search', 'Peter');
    await settle(page, 300);
    check(await page.evaluate(() => !document.querySelector('#searchResults .r-side')), 'someone on the side has no such line');
    await page.fill('#search', 'Peter Hartley');
    await settle(page, 300);
    await page.keyboard.press('Enter');
    await settle(page);
    check((await cards(page)).length === 15 && await page.evaluate(() => __tree.S.sel === 'peter-hartley' && !document.getElementById('drawer').hidden), 'and is opened straight away, with the side still on', await page.evaluate(() => __tree.S.sel));
    await page.context().close();

    section('Family tree: the visitor changes');
    page = await tree(plain, '?side=my-mother', { visitor: 'daniel-hartley' });
    c = await chip(page);
    check((await cards(page)).length === 3 && c && c.text === "Showing: My mother's side (3 of 22)", 'a visitor\'s own side: Daniel\'s mother, his father who married in, and Daniel', JSON.stringify(c));
    check(!/daniel/.test(await page.evaluate(() => location.search)), 'the address holds the side, never who the visitor is', await page.evaluate(() => location.search));
    await page.evaluate(() => FamilyVisitor.clear());
    await settle(page);
    c = await chip(page);
    st = await sideNow(page);
    check((await cards(page)).length === 22 && st.active === null && st.url === null, 'the visitor forgets who they are: that side is no longer offered, so everyone is shown', JSON.stringify(st));
    check(c && c.notice && c.text === 'That side is no longer offered. Showing everyone.', 'and the chip says so', JSON.stringify(c));
    await page.context().close();
    page = await tree(plain, '?side=arthur');
    await page.evaluate(() => FamilyVisitor.set('susan-hartley'));
    await settle(page);
    c = await chip(page);
    check((await cards(page)).length === 15 && c && c.text === "Showing: My father's side (15 of 22)", 'a visitor says who they are while a side is on: same people, now in their words', JSON.stringify(c));
    await page.context().close();

    section('Family tree on a phone');
    page = await tree(plain, '?side=arthur', { viewport: PHONE, phone: true });
    let sel = await box(page, '.tc-showside'), chipBox = await box(page, '#sideChip'), stuart = await box(page, '.st-widget button');
    check(sel && sel.h >= 40 && sel.w > 100, 'the choice is in the header and at least 40px tall', JSON.stringify(sel));
    check(chipBox && chipBox.h >= 40 && chipBox.x >= 0 && chipBox.r <= PHONE.width + 1, 'the chip is on screen and at least 40px tall', JSON.stringify(chipBox));
    check(apart(chipBox, stuart) && apart(sel, stuart), 'neither covers the Ask Stuart button', JSON.stringify({ chipBox, stuart }));
    check(await page.evaluate(() => { const h = document.querySelector('.tc-head').getBoundingClientRect(), c = document.querySelector('.card[data-id="arthur-hartley"]').getBoundingClientRect(); return c.top >= h.bottom - 2 || c.bottom < 0 || c.top > innerHeight; }), 'the header does not sit on the card the view opens on');
    await shot(page, 'tree-side-phone');
    await page.selectOption('#sideSel', 'margot');
    await settle(page);
    check((await cards(page)).length === 12, 'the choice works on a phone');
    await page.context().close();

    // ---- the map
    async function map(srv, url, o) {
        const page = await visit(srv, 'map.html' + (url || ''), o);
        await page.waitForFunction(() => window.FM && FM.ready && FM.shownPlaceIds, null, { timeout: 30000 });
        await settle(page, 1300);
        return page;
    }
    const drawn = page => page.evaluate(() => FM.shownPlaceIds().sort());
    // the places with a spot on the map and an event of someone in the set (an associate goes with their family member)
    const placesOf = (page, fam) => page.evaluate(fam => {
        const side = FamilySides.current.ids(), A = FM.DATA.associateOf, on = (set, id) => !set || set[id] || (A[id] && set[A[id]]);
        const out = new Set();
        FM.DATA.events.forEach(e => { if (e.placeId && FM.DATA.places[e.placeId].lat != null && e.personIds.some(i => on(side, i)) && (!fam || e.personIds.some(i => fam.includes(i) || fam.includes(A[i])))) out.add(e.placeId); });
        return [...out].sort();
    }, fam || null);
    const keyTotal = page => page.evaluate(() => [].reduce.call(document.querySelectorAll('#types .kt-n'), (t, n) => t + (+n.textContent), 0));
    const mapChips = page => page.evaluate(() => ({ beyond: document.getElementById('beyondBtn').hidden ? 0 : (document.getElementById('beyondBtn')._places || []).length, tray: document.getElementById('trayBtn').hidden ? 0 : +(/(\d+)/.exec(document.getElementById('trayBtn').textContent) || [0, 0])[1] }));

    section('Family map: one side showing');
    page = await map(plain);
    const allPlaces = await drawn(page), allKey = await keyTotal(page), allChips = await mapChips(page);
    check(allPlaces.length >= 6 && await chip(page) === null, 'with All, the whole family is on the map: ' + allPlaces.length + ' places, no chip');
    check(await page.evaluate(() => { const s = document.querySelector('#keyBody .fm-side'), f = document.getElementById('familyBox'); return !!s && s.nextElementSibling === f && !!s.querySelector('#sideSel'); }), '"Show side" is in the key, next to the Family box');
    await page.selectOption('#sideSel', 'margot');
    await settle(page, 1300);
    let places = await drawn(page);
    check(same(places, await placesOf(page)) && places.length > 0 && places.length < allPlaces.length, 'the map draws exactly the places of people on Margot\'s side: ' + places.length + ' of ' + allPlaces.length, JSON.stringify(places));
    let want = await page.evaluate(() => { const s = FamilySides.current.ids(), A = FM.DATA.associateOf; return FM.DATA.events.filter(e => e.personIds.some(i => s[i] || (A[i] && s[A[i]]))).length; });
    check(await keyTotal(page) === want && want < allKey, 'the counts in the key follow: ' + want + ' events, down from ' + allKey, await keyTotal(page));
    c = await chip(page);
    check(c && c.text === "Showing: Margot's family (12 of 22)" && await page.evaluate(() => document.getElementById('chips').firstElementChild.id === 'sideChip'), 'the chip leads the map\'s chips', JSON.stringify(c));
    let mc = await mapChips(page);
    check(mc.beyond <= allChips.beyond && mc.tray <= allChips.tray, '"Beyond" and "Not yet on the map" count only that side', JSON.stringify({ mc, allChips }));
    check(await page.evaluate(() => new URLSearchParams(location.search).get('side')) === 'margot', 'the side is in the map\'s address');
    await shot(page, 'map-side-desktop');
    await page.click('#listOpen');
    await settle(page, 300);
    let listed = await page.evaluate(() => [].map.call(document.querySelectorAll('#listBody [data-open-place]'), b => b.getAttribute('data-open-place')).sort());
    check(listed.length > 0 && listed.length < await page.evaluate(() => Object.keys(FM.DATA.placeEvents).length) && places.every(p => listed.includes(p)), '"View as list" lists only that side\'s places', listed.length);
    await page.keyboard.press('Escape');
    await page.evaluate(() => { const l = document.getElementById('listView'); if (!l.hidden) l.querySelector('.fm-x').click(); });

    await page.selectOption('#famSel', 'arthur');
    await settle(page, 1300);
    const famIds = await page.evaluate(() => { const out = {}; FM.DATA.events.forEach(e => { if (FM.filters.eventPasses(e, { ignoreYears: true })) e.personIds.forEach(i => { out[i] = 1; }); }); return Object.keys(out); });
    places = await drawn(page);
    let q = await page.evaluate(() => Object.fromEntries(new URLSearchParams(location.search)));
    check(places.length > 0 && places.length <= (await placesOf(page)).length && q.family === 'arthur' && q.side === 'margot', 'the Family filter works on top of the side, and both are in the address', JSON.stringify(q));
    check(await page.evaluate(() => { const s = FamilySides.current.ids(), A = FM.DATA.associateOf; return FM.DATA.events.filter(e => FM.filters.eventPasses(e, { ignoreYears: true })).every(e => e.personIds.some(i => s[i] || (A[i] && s[A[i]]))); }) && famIds.length > 0, 'every event still showing has someone on the side');
    await page.selectOption('#famSel', '');
    await settle(page, 900);

    await page.evaluate(() => FM.openPerson('marguerite-moreau', { push: false }));
    await settle(page, 1300);
    q = await page.evaluate(() => Object.fromEntries(new URLSearchParams(location.search)));
    check(q.person === 'marguerite-moreau' && q.side === 'margot' && (await sideNow(page)).active === 'margot', '"Follow a person" works with a side on, for someone on it', JSON.stringify(q));
    await page.evaluate(() => FM.openPerson('thomas-hartley', { push: false }));
    await settle(page, 1300);
    c = await chip(page);
    check((await sideNow(page)).active === null && c && c.notice && /Thomas Hartley/.test(c.text), 'following someone the side hides shows everyone, and the chip says so', JSON.stringify(c));
    await page.context().close();

    page = await map(plain, '?side=arthur&person=claire-moreau');
    c = await chip(page);
    check((await sideNow(page)).active === null && c && c.notice && /Claire Moreau/.test(c.text) && await page.evaluate(() => FM.filters.state.person === 'claire-moreau'), 'a link to a person the side hides shows everyone, opens them, and says so', JSON.stringify(c));
    await page.context().close();

    page = await map(plain, '?side=arthur');
    await page.click('#personInput');
    await page.fill('#personInput', 'Claire');
    await settle(page, 300);
    res = await page.evaluate(() => [].map.call(document.querySelectorAll('#personList .lb-opt'), li => ({ name: li.querySelector('.lb-n').textContent, side: (li.querySelector('.fm-opt-side') || {}).textContent || null })));
    check(res.length === 1 && res[0].name === 'Claire Moreau' && res[0].side === "On Margot's family, which is not showing", 'the map\'s search still finds someone on another side, with the line saying where', JSON.stringify(res));
    await page.click('#personList .lb-opt');
    await settle(page, 300);
    offer = await page.evaluate(() => { const li = document.querySelector('#personList [data-offer]'); return li && !document.getElementById('personList').hidden ? li.textContent : null; });
    check(offer && /Show all sides to see this person/.test(offer) && (await sideNow(page)).active === 'arthur', 'picking them offers "Show all sides to see this person" and leaves the side alone', offer);
    await shot(page, 'map-search-offer-desktop');
    await page.click('#personList [data-offer]');
    await settle(page, 1300);
    check((await sideNow(page)).active === null && await page.evaluate(() => FM.filters.state.person === 'claire-moreau') && same(await drawn(page), await page.evaluate(() => FM.shownPlaceIds().sort())), 'one click on that shows everyone and follows the person');
    await page.context().close();

    page = await map(plain, '?mode=timeline&side=margot');
    await settle(page, 1200);
    const beatsSide = await page.evaluate(() => FM.timelineDebug.beats().length);
    await page.click('#sideChip');
    await settle(page, 1200);
    const beatsAll = await page.evaluate(() => FM.timelineDebug.beats().length);
    check(beatsSide > 0 && beatsSide < beatsAll, 'the map\'s timeline follows the side: ' + beatsSide + ' moments, ' + beatsAll + ' with All');
    await page.context().close();

    section('Family map: the site\'s own sides, an associate, and a side that shares nothing with a family');
    page = await map(own, '?side=hartley');
    const edwin = await page.evaluate(() => (FM.DATA.personEvents['edwin-pratt'] || []).map(e => FM.filters.eventPasses(e, { ignoreYears: true })));
    check(edwin.length > 0 && edwin.every(Boolean), 'a business associate goes with the family member they are filed under: shown while that person\'s side is', JSON.stringify(edwin));
    await page.selectOption('#sideSel', 'sitter');
    await settle(page, 1200);
    check(await page.evaluate(() => (FM.DATA.personEvents['edwin-pratt'] || []).every(e => !FM.filters.eventPasses(e, { ignoreYears: true }))), 'and not shown under a side that person is not on');
    await page.selectOption('#famSel', 'arthur');
    await settle(page, 1200);
    c = await chip(page);
    check(c && /Nothing for this family on this side\.$/.test(c.text) && (await drawn(page)).length === 0, 'a family and a side that share nothing: the chip says so, so the empty map is not a puzzle', JSON.stringify(c));
    await page.selectOption('#famSel', '');
    await settle(page, 900);
    c = await chip(page);
    check(c && c.text === 'Showing: The studio portrait (1 of 22)', 'and stops saying so once the family filter is off', JSON.stringify(c));
    await page.context().close();

    section('Family map on a phone');
    page = await map(plain, '?side=margot', { viewport: PHONE, phone: true });
    chipBox = await box(page, '#sideChip'); stuart = await box(page, '.st-widget button');
    check(chipBox && chipBox.h >= 40 && chipBox.x >= 0 && chipBox.r <= PHONE.width + 1 && chipBox.y >= 0 && chipBox.b <= PHONE.height, 'the chip is on screen and at least 40px tall', JSON.stringify(chipBox));
    check(apart(chipBox, stuart), 'it does not cover the Ask Stuart button', JSON.stringify({ chipBox, stuart }));
    await shot(page, 'map-side-phone');
    if (await page.evaluate(() => document.getElementById('keyPill').getAttribute('aria-expanded') !== 'true')) await page.click('#keyPill');
    await settle(page, 500);
    sel = await box(page, '#sideSel');
    check(sel && sel.h >= 40 && sel.w > 150, 'the choice is in the key and at least 40px tall', JSON.stringify(sel));
    await shot(page, 'map-key-phone');
    await page.selectOption('#sideSel', '');
    await settle(page, 1200);
    check((await drawn(page)).length === allPlaces.length, 'All brings every place back');
    await page.context().close();

    // ---- the Discovery Timeline
    async function timeline(url, o) {
        const page = await visit(tl, TL_PAGE + (url || ''), Object.assign({ clock: true }, o || {}));
        await page.waitForFunction(() => window.FamilySides && FamilySides.current && document.getElementById('sideChip'), null, { timeout: 30000 });
        await settle(page, 400);
        return page;
    }
    const UNIT = '.tl-finding, .tl-card:not(.tl-group)';
    const visible = page => page.evaluate(sel => [].filter.call(document.querySelectorAll(sel), u => !u.hidden && !(u.closest('.tl-card') || u).hidden && !u.closest('.tl-day').hidden).map(u => u.id.replace(/^find-/, '')).sort(), UNIT);
    // a finding is shown when one of its people is on the side, or it is about no one; one that repeats another is shown as that one
    const wanted = (page, line) => page.evaluate(([H, line]) => {
        const s = FamilySides.current.ids(), pass = e => !s || !(e.personIds || []).length || e.personIds.some(i => s[i]);
        const shownAs = e => e.duplicateOf || e.id, out = new Set();
        H.forEach(e => { if (pass(e) && document.getElementById('find-' + shownAs(e))) out.add(shownAs(e)); });
        return [...out].filter(id => { const el = document.getElementById('find-' + id); return el && el.matches('.tl-finding, .tl-card:not(.tl-group)') && (!line || (el.getAttribute('data-lines') || '').split(' ').includes(line)); }).sort();
    }, [HISTORY, line || null]);

    section('Discovery Timeline: one side showing');
    page = await timeline();
    const allFindings = await visible(page);
    check(allFindings.length > 8 && same(allFindings, await wanted(page)), 'with All, every finding is listed: ' + allFindings.length);
    check(same(await page.evaluate(() => [].map.call(document.querySelectorAll('#tlFilters .fs-side [data-side]'), b => [b.getAttribute('data-side'), b.textContent, b.getAttribute('aria-pressed')])),
        [['', 'All', 'true'], ['arthur', "Arthur's family (Hartley)", 'false'], ['margot', "Margot's family (Moreau)", 'false']]), '"Show side" is with the filters: All and the sides');
    check(await page.evaluate(() => { const line = document.querySelector('#tlFilters .tl-chips[data-filter="line"]'), side = document.querySelector('#tlFilters .fs-side'); return !!line && line.closest('.tl-fset').nextElementSibling === side && side.querySelector('legend').textContent === 'Show side'; }), 'right after the "Family line" chips');
    await page.click('#tlFilters > summary');
    await page.click('#tlFilters [data-side="margot"]');
    await settle(page, 300);
    let vis = await visible(page);
    check(same(vis, await wanted(page)) && vis.length > 0 && vis.length < allFindings.length, 'only the findings about someone on Margot\'s side, or about no one: ' + vis.length + ' of ' + allFindings.length, JSON.stringify(vis));
    const nobody = HISTORY.filter(e => !(e.personIds || []).length && !e.duplicateOf).map(e => e.id);
    check(nobody.length > 0 && nobody.every(id => vis.includes(id)), 'a finding about no one is shown under any side', JSON.stringify(nobody));
    c = await chip(page);
    check(c && /^Showing: Margot's family \(\d+ of \d+\)$/.test(c.text), 'the chip says what is showing', JSON.stringify(c));
    check(await page.evaluate(() => document.getElementById('tlFilters').hasAttribute('data-active') && document.querySelector('#tlFilters [data-side="margot"]').getAttribute('aria-pressed') === 'true'), 'the filter bar shows that something is on');
    check(await page.evaluate(() => new URLSearchParams(location.search).get('side')) === 'margot' && await page.evaluate(k => localStorage.getItem(k), SIDE) === 'margot', 'the side is in the address and remembered');
    let sums = await page.evaluate(sel => [].filter.call(document.querySelectorAll('.tl-day'), d => !d.hidden).map(d => {
        const date = d.getAttribute('data-date'), us = [].filter.call(d.querySelectorAll(sel), u => !u.hidden && !(u.closest('.tl-card') || u).hidden), today = us.filter(u => u.getAttribute('data-day') === date);
        return { text: d.querySelector('.tl-summary').textContent, n: (today.length ? today : us).length };
    }), UNIT);
    check(sums.length > 0 && sums.every(s => num(s.text) === s.n), 'each day\'s sentence counts what is showing that day', JSON.stringify(sums));
    await shot(page, 'timeline-side-desktop');

    const line = await page.evaluate(() => { const b = document.querySelectorAll('#tlFilters .tl-chips[data-filter="line"] .tl-chip')[1]; return b ? b.getAttribute('data-value') : null; });
    if (line) {
        await page.click('#tlFilters .tl-chips[data-filter="line"] .tl-chip[data-value="' + line + '"]');
        await settle(page, 300);
        const both = await visible(page);
        check(same(both, await wanted(page, line)) && both.length <= vis.length, 'a "Family line" chip still works on top of the side: ' + both.length + ' findings', JSON.stringify(both));
        check(await page.evaluate(() => document.querySelector('#tlFilters [data-side="margot"]').getAttribute('aria-pressed') === 'true'), 'and the side stays chosen');
        await page.click('#tlFilters .tl-chips[data-filter="line"] .tl-chip');
        await settle(page, 300);
    } else check(false, 'the made-up timeline has family lines to filter by');
    await page.click('#tlFilters > summary');
    check(await page.evaluate(() => { const c = document.getElementById('sideChip'), r = c.getBoundingClientRect(); return !document.getElementById('tlFilters').open && r.height >= 40 && r.width > 0; }), 'with the filters folded away the chip is still in view');
    await page.click('#sideChip');
    await settle(page, 300);
    check(same(await visible(page), allFindings) && await chip(page) === null && await page.evaluate(() => !document.getElementById('tlFilters').hasAttribute('data-active')), 'one click on the chip brings every finding back');
    await page.context().close();

    section('Discovery Timeline: new since the last visit, and a link to a finding');
    const since = '2026-11-21T00:00:00Z';
    const store = {}; store['fse-timeline-visit:/' + TL_PAGE] = since;
    page = await timeline('?side=margot', { store });
    const fresh = await page.evaluate(([H, since]) => { const s = FamilySides.current.ids(); return H.filter(e => !e.duplicateOf && Date.parse(e.published) > Date.parse(since)).map(e => ({ id: e.id, on: !(e.personIds || []).length || e.personIds.some(i => s[i]) })); }, [HISTORY, since]);
    const freshOn = fresh.filter(f => f.on).length;
    let banner = await page.evaluate(() => { const b = document.getElementById('tlBanner'); return b.hidden ? null : document.getElementById('tlBannerText').textContent; });
    check(freshOn > 0 && freshOn < fresh.length && banner && num(banner) === freshOn, '"new since your last visit" counts the new findings of that side: ' + freshOn + ' of ' + fresh.length, banner);
    await page.click('#sideChip');
    await settle(page, 300);
    banner = await page.evaluate(() => document.getElementById('tlBannerText').textContent);
    check(num(banner) === fresh.length, 'and all of them with All', banner);
    await page.context().close();

    const hiddenOne = await (async () => { const p = await timeline('?side=margot'); const v = await visible(p); await p.context().close(); return allFindings.filter(id => !v.includes(id))[0]; })();
    page = await timeline('?side=margot#find-' + hiddenOne);
    await settle(page, 500);
    check((await sideNow(page)).active === null && (await visible(page)).includes(hiddenOne), 'a link to a finding the side hides shows everyone, so the finding can be read', hiddenOne);
    await page.context().close();

    section('Discovery Timeline on a phone');
    page = await timeline('?side=arthur', { viewport: PHONE, phone: true });
    chipBox = await box(page, '#sideChip'); stuart = await box(page, '.st-widget button');
    check(chipBox && chipBox.h >= 40 && chipBox.x >= 0 && chipBox.r <= PHONE.width + 1, 'the chip is on screen and at least 40px tall', JSON.stringify(chipBox));
    check(apart(chipBox, stuart), 'it does not cover the Ask Stuart button');
    await shot(page, 'timeline-side-phone');
    await page.click('#tlFilters > summary');
    const tall = await page.evaluate(() => [].map.call(document.querySelectorAll('#tlFilters .fs-side [data-side]'), b => b.getBoundingClientRect().height));
    check(tall.length === 3 && tall.every(h => h >= 40), 'each choice is at least 40px tall', JSON.stringify(tall));
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'nothing makes the page scroll sideways');
    await shot(page, 'timeline-filters-phone');
    await page.context().close();

    section('One choice for the whole site');
    page = await tree(plain, '?side=margot');
    await page.goto(plain.url + '/map.html', { waitUntil: 'load' });
    await page.waitForFunction(() => window.FM && FM.ready && FamilySides.current, null, { timeout: 30000 });
    await settle(page, 1300);
    st = await sideNow(page);
    check(st.active === 'margot' && st.url === 'margot', 'a side chosen on the tree is on when the map is opened', JSON.stringify(st));
    await page.context().close();

    section('Off means unchanged');
    for (const srv of [off]) {
        page = await visit(srv, 'family-tree.html');
        await page.waitForFunction(() => window.__tree && document.querySelectorAll('.card').length > 0);
        check(await page.evaluate(() => !window.FamilySides && !document.getElementById('sideSel') && !document.getElementById('sideChip') && document.querySelectorAll('.card').length === 22), 'a site that has not turned it on has no choice, no chip and no script on the tree');
        await page.goto(srv.url + '/family-tree.html?side=arthur', { waitUntil: 'load' });
        await page.waitForFunction(() => window.__tree && document.querySelectorAll('.card').length > 0);
        check(await page.evaluate(() => document.querySelectorAll('.card').length === 22), 'and ?side= in the address does nothing there');
        await page.goto(srv.url + '/map.html', { waitUntil: 'load' });
        await page.waitForFunction(() => window.FM && FM.ready, null, { timeout: 30000 });
        check(await page.evaluate(() => !window.FamilySides && !document.getElementById('sideSel')), 'nor on the map');
        await page.context().close();
    }

    section('No errors on any page');
    check(errors.length === 0, 'no page reported an error', errors.slice(0, 5).join(' | '));

    await browser.close();
    for (const s of [plain, own, bare, off, tl]) await s.close();
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log('\n' + (state.failures ? state.failures + ' check' + (state.failures === 1 ? '' : 's') + ' failed' : 'All checks passed'));
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
