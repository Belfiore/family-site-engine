/* The Family Map: "Follow a person" shows only the people in the chosen scope.
 *
 *   node tests/check-map-follow.js              builds the made-up sample into a temporary folder
 *   SHOTS=dir node tests/check-map-follow.js    also saves screenshots to dir
 *
 * Needs Node 18 or later and Playwright with Chromium. Everything off the machine is blocked.
 * Only the made-up sample family (sample/) is used.
 */
const fs = require('fs'), path = require('path');
const { check, section, state, tmpdir, buildSample, serveStatic } = require('./helpers');
const { chromium } = require('playwright');

const PERSON = 'arthur-hartley';
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const num = t => { const m = /(\d+)/.exec(t || ''); return m ? +m[1] : 0; };

(async () => {
    const tmp = tmpdir('engine-map-follow-');
    const srv = await serveStatic(buildSample(tmp));
    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(srv.url + '/map.html', { waitUntil: 'load' });
    await page.waitForFunction(() => window.FM && FM.DATA && FM.rel && FM.shownPlaceIds, null, { timeout: 30000 });
    await page.waitForTimeout(1200);
    const shot = async name => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, name + '.png') }); } };

    // the places the map is drawing, sorted
    const drawn = () => page.evaluate(() => FM.shownPlaceIds().sort());
    // the places that have an event (with a spot on the map) for any of these people: what the map must show
    const placesOf = ids => page.evaluate(ids => {
        const set = new Set();
        FM.DATA.events.forEach(e => { if (e.placeId && FM.DATA.places[e.placeId].lat != null && e.personIds.some(i => ids.includes(i))) set.add(e.placeId); });
        return [...set].sort();
    }, ids);
    const scopeIds = () => page.evaluate(() => Object.keys(FM.filters.scopeIds() || {}));
    const chips = () => page.evaluate(() => ({
        beyond: document.getElementById('beyondBtn').textContent, beyondHidden: document.getElementById('beyondBtn').hidden, beyondPlaces: (document.getElementById('beyondBtn')._places || []).slice().sort(),
        tray: document.getElementById('trayBtn').textContent, trayHidden: document.getElementById('trayBtn').hidden,
        faded: document.querySelectorAll('.mk-wrap.is-faded').length, markers: document.querySelectorAll('.mk-wrap').length
    }));
    const follow = async scope => { await page.evaluate(([id, scope]) => FM.openPerson(id, { push: false, scope }), [PERSON, scope]); await page.waitForTimeout(1500); };
    const pick = async scope => { await page.click('#scopes [data-scope="' + scope + '"]'); await page.waitForTimeout(1500); };

    section('Before following anyone');
    const allIds = await page.evaluate(() => Object.keys(FM.DATA.people));
    const allPlaces = await drawn();
    const all = await chips();
    check(same(allPlaces, await placesOf(allIds)) && allPlaces.length >= 6, 'the whole family is on the map: ' + allPlaces.length + ' places', allPlaces.join(','));
    check(all.beyondPlaces.length > 0 && !all.trayHidden, 'the sample has places beyond home and an unplaced event, so the chip checks mean something', JSON.stringify(all));

    section('"Just them": only the followed person\'s pins');
    const self = await placesOf([PERSON]);
    check(self.length > 0 && self.length < allPlaces.length, 'the sample person has some places, but not all of them', self.length + ' of ' + allPlaces.length);
    await follow('self');
    check(same(await drawn(), self), 'the map draws exactly their places', JSON.stringify({ drawn: await drawn(), want: self }));
    let c = await chips();
    check(c.faded === 0, 'no pin is drawn faded (other people\'s pins are gone, not dimmed)', 'faded ' + c.faded);
    check(c.markers > 0 && c.markers <= self.length, 'the markers on screen are only theirs', c.markers + ' markers for ' + self.length + ' places');
    await shot('follow-just-them');

    section('The chips, list and tray count the same set');
    const beyondWant = all.beyondPlaces.filter(p => self.includes(p));
    check(same(c.beyondPlaces, beyondWant), 'the "Beyond" chip lists only their places beyond home', JSON.stringify({ got: c.beyondPlaces, want: beyondWant }));
    check(c.beyondHidden ? beyondWant.length === 0 : num(c.beyond) === beyondWant.length, 'and its number matches', c.beyond);
    const trayWant = await page.evaluate(ids => FM.DATA.unplaced.filter(u => FM.filters.eventPasses(u) && u.personIds.some(i => ids.includes(i))).length, [PERSON]);
    check(c.trayHidden ? trayWant === 0 : num(c.tray) === trayWant, '"Not yet on the map" counts only their unplaced events', JSON.stringify({ chip: c.tray, hidden: c.trayHidden, want: trayWant }));
    await page.click('#listOpen'); await page.waitForTimeout(400);
    const listed = await page.$$eval('#listView .lv-place h3', hs => hs.map(h => h.textContent.trim()).length);
    check(listed === self.length, 'the list view has only their places', listed + ' vs ' + self.length);
    await page.click('#listView .fm-x'); await page.waitForTimeout(200);

    section('Wider scopes');
    for (const scope of ['spouse', 'family', 'ancestors', 'descendants']) {
        await pick(scope);
        const ids = await scopeIds(), want = await placesOf(ids), got = await drawn();
        check(ids.includes(PERSON) && ids.length > 1, '"' + scope + '" follows ' + ids.length + ' people');
        check(same(got, want), '"' + scope + '" draws exactly those people\'s places (' + want.length + ')', JSON.stringify({ got, want }));
        check((await chips()).faded === 0, '"' + scope + '": nothing drawn faded');
    }
    await pick('spouse');
    const spouseIds = await scopeIds();
    const spouses = await page.evaluate(id => (FM.DATA.people[id].spouses || []).map(s => s.id), PERSON);
    check(same(spouseIds.sort(), [PERSON].concat(spouses).sort()), '"With spouse" is the person and their spouse(s)', spouseIds.join(','));
    await pick('self');
    check(same(await drawn(), self), 'going back to "Just them" narrows the map again');

    section('Other filters combine with it');
    await pick('family');
    const famIds = await scopeIds();
    const group = await page.evaluate(ids => { const g = {}; FM.DATA.events.forEach(e => { if (e.placeId && e.personIds.some(i => ids.includes(i))) g[e.group] = 1; }); return Object.keys(g)[0]; }, famIds);
    await page.click('#types [data-group="' + group + '"]'); await page.waitForTimeout(800);
    const wantNoGroup = await page.evaluate(([ids, g]) => {
        const set = new Set();
        FM.DATA.events.forEach(e => { if (e.placeId && e.group !== g && FM.DATA.places[e.placeId].lat != null && e.personIds.some(i => ids.includes(i))) set.add(e.placeId); });
        return [...set].sort();
    }, [famIds, group]);
    check(same(await drawn(), wantNoGroup), 'hiding a kind of event (Key rows) and following people narrow the map together', JSON.stringify({ got: await drawn(), want: wantNoGroup }));
    await page.click('#types [data-group="' + group + '"]'); await page.waitForTimeout(500);

    section('The x restores the whole map');
    await page.click('#personClear'); await page.waitForTimeout(1500);
    c = await chips();
    check(same(await drawn(), allPlaces), 'every place is back', JSON.stringify(await drawn()));
    check(same(c.beyondPlaces, all.beyondPlaces) && c.tray === all.tray, 'the chips are back to the whole-family counts', JSON.stringify({ beyond: c.beyond, tray: c.tray }));
    check((await page.$$('#scopes [data-scope]')).length === 0, 'the scope buttons are gone');
    await shot('follow-cleared');

    section('Timeline mode');
    await follow('self');
    await page.click('[data-mode="timeline"]'); await page.waitForTimeout(1500);
    const tl = await drawn();
    check(tl.every(p => self.includes(p)), 'Timeline with a person followed draws none of the other people\'s places', JSON.stringify(tl));
    await page.click('[data-mode="explore"]'); await page.waitForTimeout(800);

    check(!errors.length, 'no page errors', errors.join(' | '));
    await browser.close(); await srv.close();
    console.log(state.failures ? '\n' + state.failures + ' check(s) FAILED' : '\nAll map follow checks passed');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
