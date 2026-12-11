/* The Family Map's follow bar (map.followBar): the bar, the family tree overlay, the phone sheet and its family walk.
 *
 *   node tests/check-map-follow-bar.js              builds the made-up sample into a temporary folder, with the bar on
 *   SHOTS=dir node tests/check-map-follow-bar.js    also saves screenshots to dir
 *
 * Covers: a site without the setting is sent nothing new; the desktop bar (search, "/", Esc, the scopes, Play, the x,
 * the URL), the tree overlay (one click follows, someone with no places is not followed, Esc, the focus trap), the
 * simpler timeline (the bar above the player, no options, no key, each place's card as it plays, the camera further
 * out, readable hovers, every picture captioned), the phone (the pill, the sheet, the family walk, Back and a drag close
 * it, no tree, the two-row player), privacy.hideLiving and reduced motion. Needs Node 18 or later and Playwright with Chromium. Everything off the machine is blocked.
 * Only the made-up sample family (sample/) is used.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { ROOT, check, section, state, tmpdir, buildSample, serveStatic } = require('./helpers');
const { chromium } = require('playwright');

// the sample's living people: with privacy.hideLiving on, none of these names may reach the page
const LIVING = ['Susan Hartley', 'Janet Hartley', 'Daniel Hartley', 'Kate Hartley'];

// the sample, copied, with changes to its site.config.json, built into tmp/name
function buildWith(tmp, name, patch) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    fs.cpSync(path.join(ROOT, 'sample'), src, { recursive: true });
    const p = path.join(src, 'site.config.json'), cfg = JSON.parse(fs.readFileSync(p, 'utf8'));
    patch(cfg);
    fs.writeFileSync(p, JSON.stringify(cfg, null, 1));
    cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', src, '--out', out], { stdio: 'pipe' });
    return out;
}
const overlap = (a, b) => !!a && !!b && a.w > 0 && b.w > 0 && a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

(async () => {
    const tmp = tmpdir('engine-follow-bar-');
    const off = buildSample(tmp);
    const on = buildWith(tmp, 'on', c => { c.map = Object.assign({}, c.map, { followBar: true }); });
    const priv = buildWith(tmp, 'private', c => { c.map = Object.assign({}, c.map, { followBar: true }); c.privacy = { hideLiving: true }; });
    const srvOff = await serveStatic(off), srv = await serveStatic(on), srvPriv = await serveStatic(priv);
    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    const errors = [];
    async function open(base, url, opts) {
        const ctx = await browser.newContext(Object.assign({ viewport: { width: 1440, height: 900 } }, opts || {}));
        await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => r.abort());
        const page = await ctx.newPage();
        page.on('pageerror', e => errors.push(url + ': ' + e.message));
        await page.goto(base + url, { waitUntil: 'load' });
        await page.waitForFunction(() => window.FM && FM.DATA && FM.ready, null, { timeout: 30000 });
        await page.waitForTimeout(900);
        return { ctx, page };
    }
    const shot = async (page, name) => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, name + '.png') }); } };
    const rect = (page, sel) => page.evaluate(sel => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; }, sel);
    const st = page => page.evaluate(() => ({ person: FM.state.person, scope: FM.state.scope, mode: FM.state.mode, url: location.search, bar: (document.getElementById('follow') || {}).dataset ? document.getElementById('follow').dataset.state : null, dbg: FM.follow ? FM.follow.debug() : null }));

    section('A site without map.followBar is sent nothing new');
    const offHtml = fs.readFileSync(path.join(off, 'map.html'), 'utf8');
    check(!/map-follow/.test(offHtml) && !/\.fb-card/.test(offHtml), 'map.html does not load the follow bar\'s files or avoid its parts');
    check(!fs.existsSync(path.join(off, 'engine', 'map-follow.js')) && !fs.existsSync(path.join(off, 'engine', 'map-follow.css')) && !fs.readdirSync(off).some(f => /map-follow/.test(f)), 'the follow bar\'s files are not in the build');
    let { ctx, page } = await open(srvOff.url, '/map.html');
    check(await page.evaluate(() => !document.getElementById('follow') && !FM.follow && !!document.getElementById('personBox').closest('#key')), 'the search stays in the key, as before');
    await ctx.close();

    section('Desktop: the bar');
    ({ ctx, page } = await open(srv.url, '/map.html'));
    const onHtml = fs.readFileSync(path.join(on, 'map.html'), 'utf8');
    check(/map-follow\.css/.test(onHtml) && /map-follow\.js/.test(onHtml) && /\.fb-card['"]/.test(onHtml) && !/fb-dock/.test(onHtml), 'with the setting on, the files are sent and Stuart keeps clear of the bar');
    let s = await st(page);
    check(s.bar === 'idle', 'the bar starts idle', s.bar);
    check(await page.evaluate(() => !!document.getElementById('personBox').closest('#fbRow') && !!document.getElementById('scopes').closest('#fbScopes') && !!document.getElementById('personClear').closest('#fbRow')), 'the page\'s own search, scopes and x moved into the bar');
    const bar = await rect(page, '#fbCard'), key = await rect(page, '#key');
    check(bar && bar.y + bar.h <= 900 && bar.y > 600, 'the bar floats at the bottom of the map', JSON.stringify(bar));
    check(!overlap(bar, key), 'the bar does not cover the key', JSON.stringify({ bar, key }));
    const listHidden = await page.evaluate(() => {
        const b = document.getElementById('listOpen');
        const r = b.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return { w: r.width, pe: getComputedStyle(b).pointerEvents, covered: hit !== b, tray: document.getElementById('trayBtn').getBoundingClientRect().top };
    });
    await page.locator('#listOpen').focus();
    const listShown = await page.evaluate(() => {
        const b = document.getElementById('listOpen');
        const r = b.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return { w: r.width, hit: hit === b, tray: document.getElementById('trayBtn').getBoundingClientRect().top };
    });
    check(listHidden.w <= 1 && listHidden.pe === 'none' && listHidden.covered && listShown.w > 20 && listShown.hit && Math.abs(listHidden.tray - listShown.tray) < 1,
        '"View as list" is not a pointer target until it has focus, and showing it does not move the map', JSON.stringify({ listHidden, listShown }));
    await page.keyboard.press('Enter');
    await page.waitForTimeout(200);
    check(await page.evaluate(() => !document.getElementById('listView').hidden), 'Enter opens the list of places');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(150);
    await shot(page, 'bar-idle');

    await page.click('#map', { position: { x: 700, y: 300 } }).catch(() => {});
    await page.keyboard.press('/');
    check(await page.evaluate(() => document.activeElement.id === 'personInput'), '"/" puts the cursor in the search');
    await page.keyboard.type('marg'); await page.waitForTimeout(250);
    const first = await page.evaluate(() => { const o = document.querySelector('#personList .lb-opt'); return o && { id: o.id, mark: !!o.querySelector('mark') }; });
    check(first && first.id === 'opt-marguerite-moreau' && first.mark, 'a name that starts with what was typed comes first, with the letters marked', JSON.stringify(first));
    await shot(page, 'bar-search');
    await page.keyboard.press('Escape'); await page.waitForTimeout(150);
    check(await page.evaluate(() => document.getElementById('personList').hidden), 'Esc closes the list');
    await page.click('#personInput'); await page.keyboard.press('Enter'); await page.waitForTimeout(1600);
    s = await st(page);
    check(s.person === 'marguerite-moreau' && /person=marguerite-moreau/.test(s.url) && s.bar === 'following', 'Enter follows her, and the URL says so', JSON.stringify(s));
    check(await page.evaluate(() => /Marguerite/.test(document.getElementById('fbWho').textContent)), 'the bar says who is followed');
    check(!overlap(await rect(page, '#fbCard'), await rect(page, '#panel')), 'the bar keeps clear of her panel');
    await shot(page, 'bar-following');

    const scope = await page.evaluate(() => document.querySelectorAll('#scopes [data-scope]')[2].dataset.scope);
    await page.click('#scopes [data-scope="' + scope + '"]'); await page.waitForTimeout(900);
    s = await st(page);
    check(s.scope === scope && new RegExp('scope=' + scope).test(s.url), 'a scope chip in the bar changes who is shown, and the URL', JSON.stringify(s));
    await page.click('#panelClose'); await page.waitForTimeout(700);
    s = await st(page);
    check(s.person === 'marguerite-moreau' && s.bar === 'following', 'closing her panel keeps her followed: the bar holds that', JSON.stringify(s));

    // a filter, then "Clear filters" in the key, which keeps the person
    await page.click('#types li:first-child button, #types li:first-child').catch(() => {});
    await page.waitForTimeout(400);
    if (await page.evaluate(() => !document.getElementById('keyClear').hidden)) {
        await page.click('#keyClear'); await page.waitForTimeout(600);
        check(await page.evaluate(() => document.getElementById('keyClear').hidden && FM.state.person === 'marguerite-moreau'), '"Clear filters" clears the filters and keeps the person');
    } else check(false, 'turning a kind of place off shows "Clear filters"');

    await page.click('#personClear'); await page.waitForTimeout(1200);
    s = await st(page);
    check(!s.person && !/person=/.test(s.url) && s.bar === 'idle', 'the x stops following', JSON.stringify(s));
    check(await page.evaluate(() => document.getElementById('personList').hidden && document.activeElement.id === 'personInput'), 'and closes the list, with the cursor back in the search');
    // the way a site's own check does it: follow from the search, then the x from a script while the search still has focus
    await page.fill('#personInput', 'Arthur'); await page.keyboard.press('Enter'); await page.waitForTimeout(1200);
    await page.focus('#personInput'); await page.keyboard.press('Escape');
    await page.evaluate(() => document.getElementById('personClear').click()); await page.waitForTimeout(400);
    check(await page.evaluate(() => !FM.state.person && document.getElementById('personList').hidden), 'the x never leaves the list open over the map', JSON.stringify(await st(page)));
    await page.click('#personInput'); await page.waitForTimeout(250);
    check(await page.evaluate(() => { const g = document.querySelector('#personList .lb-group--recent'); return !!g && !!document.getElementById('opt-r-marguerite-moreau'); }), 'with nothing typed, the list starts with "Recently followed"');
    await page.keyboard.press('Escape'); await page.keyboard.press('Escape');

    section('Desktop: the family tree overlay');
    await page.click('#fbTree'); await page.waitForTimeout(1300);
    s = await st(page);
    check(s.dbg.tree && await page.evaluate(() => document.getElementById('ftree').getAttribute('aria-modal') === 'true'), 'Find in family tree opens the overlay', JSON.stringify(s.dbg));
    const vw = await rect(page, '#ftree .ft-panel');
    check(vw && vw.w >= 1440 * 0.85, 'it takes most of the screen', JSON.stringify(vw));
    check(s.dbg.nodes === await page.evaluate(() => document.querySelectorAll('#ftree .ft-card').length) && s.dbg.nodes > 15, 'everyone in the tree has a card', s.dbg.nodes);
    for (let i = 0; i < 25; i++) await page.keyboard.press('Tab');
    check(await page.evaluate(() => !!document.activeElement.closest('#ftree')), 'Tab stays inside the overlay');
    await shot(page, 'tree-overlay');
    await page.evaluate(() => document.querySelector('.ft-card[data-ft="janet-hartley"]').scrollIntoView());
    await page.click('.ft-card[data-ft="janet-hartley"]', { force: true }); await page.waitForTimeout(500);
    s = await st(page);
    check(!s.person && s.dbg.tree && await page.evaluate(() => !document.getElementById('ftTip').hidden), 'someone with no places is not followed: a note says why', JSON.stringify(s));
    await page.fill('#ftSearch', 'claire'); await page.keyboard.press('Enter'); await page.waitForTimeout(900);
    const cl = await rect(page, '.ft-card[data-ft="claire-moreau"]'), view = await rect(page, '#ftView');
    check(cl && view && cl.x > view.x && cl.x + cl.w < view.x + view.w && cl.y > view.y && cl.y + cl.h < view.y + view.h, 'the tree\'s search flies to the person', JSON.stringify({ cl, view }));
    await page.click('.ft-card[data-ft="peter-hartley"]', { force: true }); await page.waitForTimeout(1500);
    s = await st(page);
    check(s.person === 'peter-hartley' && !s.dbg.tree, 'one click on a card follows them and closes the overlay', JSON.stringify(s));
    await page.click('#fbTree'); await page.waitForTimeout(900);
    await page.keyboard.press('Escape'); await page.waitForTimeout(400);
    check(!(await st(page)).dbg.tree && (await st(page)).person === 'peter-hartley', 'Esc closes the overlay and changes nothing');

    section('Desktop: Play and the timeline');
    await page.click('#fbPlay'); await page.waitForTimeout(1800);
    s = await st(page);
    check(s.mode === 'timeline' && /mode=timeline/.test(s.url), 'Play their life starts the timeline', JSON.stringify(s));
    await page.waitForFunction(() => { const f = document.getElementById('fbCard').getBoundingClientRect(), t = document.getElementById('timeline').getBoundingClientRect(); return t.height > 0 && f.bottom <= t.top + 1; }, null, { timeout: 5000 }).catch(() => {});
    let fb = await rect(page, '#fbCard'), tl = await rect(page, '#timeline');
    check(fb && fb.h > 0 && /Peter/.test(await page.evaluate(() => document.getElementById('fbWho').textContent)) && fb.y + fb.h <= tl.y + 1, 'the follow bar floats just above the player and says who is followed',
        JSON.stringify({ fb, tl, bar: await page.evaluate(() => { const b = document.getElementById('follow'), c = getComputedStyle(b); return { fbb: b.style.getPropertyValue('--fb-b'), fbl: b.style.getPropertyValue('--fb-l'), bottom: c.bottom, left: c.left, tr: c.transitionDuration, cls: b.className, mode: FM.state.mode, bars: document.querySelectorAll('#follow').length, anims: (b.getAnimations ? b.getAnimations() : []).map(a => a.playState) }; }) }));
    check(await page.evaluate(() => !document.getElementById('fbDock') && getComputedStyle(document.getElementById('fbPlay')).display === 'none'), 'no second chip in the player, and no Play their life while it plays');
    check(tl.h < 100, 'the player is one short row', JSON.stringify(tl));
    check(await page.evaluate(() => ['tlOpts', 'tlMore', 'tlCamera', 'tlReal', 'tlTrails', 'tlAll', 'tlPeriod'].every(id => { const e = document.getElementById(id); return !e || !e.offsetParent; })), 'no options, camera or switches');
    check(await page.evaluate(() => getComputedStyle(document.getElementById('key')).display === 'none'), 'the key steps aside');
    check(await page.evaluate(() => { const b = document.getElementById('listOpen'); return b.getBoundingClientRect().width <= 1; }), '"View as list" is not shown');
    const stageTop = await page.evaluate(() => document.getElementById('stage').getBoundingClientRect().top);
    await page.evaluate(() => document.getElementById('listOpen').focus());
    check(await page.evaluate(() => document.getElementById('listOpen').getBoundingClientRect().width > 20), 'but the keyboard still reaches it');
    // it floats while focused: were it to take room, a click elsewhere would move its target out from under the pointer
    check(await page.evaluate((t) => Math.abs(document.getElementById('stage').getBoundingClientRect().top - t) < 1, stageTop), 'and showing it moves nothing on the page');
    await page.evaluate(() => document.activeElement.blur());
    check(/^Event \d+ of \d+$/.test(await page.evaluate(() => document.getElementById('tlCount').textContent)), 'the player says where in the story it is', await page.evaluate(() => document.getElementById('tlCount').textContent));
    await page.evaluate(() => FM.player.pause());
    await page.evaluate(() => FM.player.goTo(1));
    await page.waitForFunction(() => !document.getElementById('peek').hidden && document.getElementById('peek').classList.contains('is-auto'), null, { timeout: 12000 }).catch(() => {});
    await page.waitForTimeout(300);
    s = await page.evaluate(() => ({ peek: !document.getElementById('peek').hidden && document.getElementById('peek').classList.contains('is-auto'), zoom: FM.map.getZoom(), cam: FM.timeline.camera, period: FM.timeline.period, old: FM.util.oldMaps() }));
    check(s.peek, 'when the camera arrives, the place\'s card opens by itself', JSON.stringify(s));
    check(s.zoom <= 14.25 && s.cam === 'follow' && s.period === s.old, 'the camera stands a little further back; the old map follows the year wherever there is one', JSON.stringify(s));
    await (await page.$$('#rail .tk'))[1].hover(); await page.waitForTimeout(150);
    s = await page.evaluate(() => { const t = document.getElementById('tlTip'), c = getComputedStyle(t); const lum = v => { const m = v.match(/\d+(\.\d+)?/g).map(Number); return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255; }; return { shown: !t.hidden, bg: lum(c.backgroundColor), fg: lum(c.color), size: parseFloat(c.fontSize) }; });
    check(s.shown && s.bg > 0.85 && s.fg < 0.3 && s.size >= 15, 'a tick\'s hover is dark words on paper, big enough to read', JSON.stringify(s));
    await page.mouse.move(700, 300);
    // the current event's tick lies over the playhead's handle: pulling it drags the playhead
    s = await page.evaluate(() => { const ph = document.getElementById('playhead').getBoundingClientRect(), r = document.getElementById('rail').getBoundingClientRect(); return { x: ph.left + ph.width / 2, y: ph.top + ph.height / 2, to: r.left + r.width * 0.75, t: FM.timeline.time }; });
    await page.mouse.move(s.x, s.y); await page.mouse.down(); await page.mouse.move(s.to, s.y, { steps: 10 }); await page.waitForTimeout(200);
    const dragged = await page.evaluate(() => ({ t: FM.timeline.time, scrubbing: FM.timeline.scrubbing, i: FM.timeline.index, lo: FM.timeline.scale.lo, hi: FM.timeline.scale.hi }));
    await page.mouse.up(); await page.waitForTimeout(300);
    check(dragged.scrubbing && Math.abs(dragged.t - s.t) > 3 && Math.abs((dragged.t - dragged.lo) / (dragged.hi - dragged.lo) - 0.75) < 0.05, 'pulling the playhead from the current event\'s tick scrubs the years', JSON.stringify({ s, dragged }));
    await page.mouse.move(700, 300);
    s = await page.evaluate(() => { const box = document.createElement('div'); box.innerHTML = FM.eventCard(FM.DATA.byId['pe-soton-sailed-henri']); const img = box.querySelector('.ec-media img'), cap = box.querySelector('.ec-media figcaption'); return { cap: cap ? cap.textContent : '', item: img ? JSON.parse(img.getAttribute('data-mv-item') || '{}') : {}, alt: img ? img.alt : '' }; });
    check(s.cap.length > 12 && s.item.title && s.item.description && s.alt.indexOf(s.item.title) === 0, 'a record\'s picture says what it is, under it and in the viewer', JSON.stringify(s));
    await page.goto(srv.url + '/map.html?mode=timeline&person=peter-hartley&camera=overview&pace=real'); await page.waitForFunction(() => window.FM && FM.ready); await page.waitForTimeout(1200);
    s = await page.evaluate(() => ({ cam: FM.timeline.camera, real: FM.timeline.real, url: location.search }));
    check(s.cam === 'follow' && !s.real && !/camera=|pace=/.test(s.url), 'an old link that asked for a camera or the real pace plays as everyone else\'s', JSON.stringify(s));
    await page.click('[data-mode="explore"]'); await page.waitForTimeout(900);
    check(await page.evaluate(() => getComputedStyle(document.getElementById('key')).display !== 'none' && document.getElementById('peek').hidden), 'back in Explore, the key returns and the card closes');
    await shot(page, 'timeline');
    await ctx.close();

    section('Desktop: the URL');
    ({ ctx, page } = await open(srv.url, '/map.html?person=arthur-hartley&scope=' + scope));
    s = await st(page);
    check(s.person === 'arthur-hartley' && s.scope === scope && s.bar === 'following', 'a link with a person and a scope opens following them', JSON.stringify(s));
    check(await page.evaluate(sc => document.querySelector('#scopes [data-scope="' + sc + '"]').getAttribute('aria-pressed') === 'true', scope), 'the scope chip is pressed');
    await page.goBack().catch(() => {});
    await ctx.close();

    section('Phone (375 x 812)');
    const PHONE = { viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 };
    ({ ctx, page } = await open(srv.url, '/map.html', PHONE));
    await page.waitForTimeout(800);
    s = await st(page);
    check(await page.evaluate(() => document.getElementById('fbPill').offsetWidth > 0), 'a pill invites you to follow someone');
    check(!s.dbg.built && !(await page.evaluate(() => !!document.getElementById('ftree'))), 'there is no tree overlay on a phone: it is never laid out');
    const pill = await rect(page, '#fbPill'), kp = await rect(page, '#keyPill'), stu = await rect(page, '.st-launch');
    check(!overlap(pill, kp) && !overlap(pill, stu), 'the pill keeps clear of the key and Stuart', JSON.stringify({ pill, kp, stu }));
    check(pill && pill.y + pill.h <= 812, 'the pill is on the screen');
    await shot(page, 'phone-rest');
    await page.tap('#fbPill'); await page.waitForTimeout(700);
    s = await st(page);
    check(s.dbg.sheet && await page.evaluate(() => document.documentElement.classList.contains('fb-sheet-open')), 'the pill opens the sheet');
    check(await page.evaluate(() => { const l = document.querySelector('.st-launch'); return !l || getComputedStyle(l).opacity === '0'; }), 'Stuart\'s button steps aside while the sheet is open');
    const start = await page.evaluate(() => [...document.querySelectorAll('#fbBody .fw-row')].map(b => b.dataset.fbFollow || b.dataset.fbWalk));
    check(start.length >= 4 && start[0] === 'daniel-hartley', '"Start with" begins at the tree\'s own person and their parents and grandparents', start.join(','));
    await shot(page, 'phone-sheet');
    await page.tap('.fw-fam[data-fb-walk="arthur-hartley"]'); await page.waitForTimeout(600);
    check((await st(page)).dbg.walk === 'arthur-hartley' && await page.evaluate(() => !!document.querySelector('#fbBody [data-fb-walk="william-hartley"]')), 'the family walk shows his parents, partner and children');
    await page.tap('#fbBody .fw-row[data-fb-walk="william-hartley"]'); await page.waitForTimeout(600);
    check((await st(page)).dbg.walk === 'william-hartley', 'a parent opens their family in turn');
    await page.tap('#fbBody [data-fb-back]'); await page.waitForTimeout(600);
    check((await st(page)).dbg.walk === 'arthur-hartley', 'the back arrow returns');
    await page.tap('#fbBody .fw-row[data-fb-walk="william-hartley"]'); await page.waitForTimeout(600);
    await shot(page, 'phone-walk');
    await page.tap('#fbBody .fb-cta[data-fb-follow="william-hartley"]'); await page.waitForTimeout(1600);
    s = await st(page);
    check(s.person === 'william-hartley' && !s.dbg.sheet && /person=william-hartley/.test(s.url), 'Follow William follows him and closes the sheet', JSON.stringify(s));
    await page.click('#panelClose'); await page.waitForTimeout(700);
    const url = (await st(page)).url;
    await page.tap('#fbWho'); await page.waitForTimeout(700);
    check((await st(page)).dbg.sheet, 'the pill, now showing William, opens the sheet again');
    await page.goBack(); await page.waitForTimeout(700);
    s = await st(page);
    check(!s.dbg.sheet && s.url === url && s.person === 'william-hartley', 'the Back button closes the sheet and leaves the page as it was', JSON.stringify(s));
    await page.tap('#fbWho'); await page.waitForTimeout(700);
    const g = await rect(page, '#fbGrip');
    await page.mouse.move(g.x + g.w / 2, g.y + 10); await page.mouse.down();
    for (let i = 1; i <= 8; i++) { await page.mouse.move(g.x + g.w / 2, g.y + 10 + i * 30); await page.waitForTimeout(16); }
    await page.mouse.up(); await page.waitForTimeout(700);
    check(!(await st(page)).dbg.sheet && (await st(page)).person === 'william-hartley', 'dragging the sheet down closes it');
    await page.tap('#fbWho'); await page.waitForTimeout(700);
    await page.fill('#personInput', 'claire'); await page.waitForTimeout(300);
    check(await page.evaluate(() => document.getElementById('follow').classList.contains('fb-q') && !document.getElementById('personList').hidden), 'typing in the sheet shows the matches in place of the walk');
    await page.keyboard.press('Enter'); await page.waitForTimeout(1500);
    s = await st(page);
    check(s.person === 'claire-moreau' && !s.dbg.sheet, 'and Enter follows the first', JSON.stringify(s));
    await page.click('#panelClose'); await page.waitForTimeout(600);
    await page.click('[data-mode="timeline"]'); await page.waitForTimeout(1500);
    await page.waitForFunction(() => { const f = document.getElementById('fbCard').getBoundingClientRect(), p = document.getElementById('tlPanel').getBoundingClientRect(); return p.height > 0 && f.bottom <= p.top + 1; }, null, { timeout: 5000 }).catch(() => {});
    const pcard = await rect(page, '#fbCard'), ptl = await rect(page, '#timeline'), ppan = await rect(page, '#tlPanel');
    check(pcard && pcard.h > 0 && pcard.y + pcard.h <= ppan.y + 1 && /Following/i.test(await page.evaluate(() => getComputedStyle(document.querySelector('.fb-who-k')).display !== 'none' ? document.querySelector('.fb-who-k').textContent : '')), 'in the timeline the bar floats above the card under the map and says "Following"', JSON.stringify({ pcard, ppan }));
    check(ptl.h < 135 && await page.evaluate(() => !document.getElementById('tlRestart').offsetParent && !document.getElementById('tlSpeed').offsetParent && !document.querySelector('.fm-tools').offsetParent), 'the player is two short rows, and the map styles step aside', JSON.stringify(ptl));
    await page.evaluate(() => FM.player.next()); await page.waitForTimeout(3500);
    check(await page.evaluate(() => document.getElementById('peek').hidden && /\S/.test(document.getElementById('tlNow').textContent)), 'on a phone the card under the map says what is happening; no card covers the map');
    await shot(page, 'phone-timeline');
    await ctx.close();

    section('privacy.hideLiving');
    ({ ctx, page } = await open(srvPriv.url, '/map.html'));
    await page.click('#personInput'); await page.waitForTimeout(300);
    let text = await page.evaluate(() => document.getElementById('personList').textContent);
    check(LIVING.every(n => text.indexOf(n) < 0), 'the list shows living people by relationship only');
    await page.keyboard.press('Escape'); await page.keyboard.press('Escape');
    await page.click('#fbTree'); await page.waitForTimeout(1200);
    text = await page.evaluate(() => document.getElementById('ftree').textContent + [...document.querySelectorAll('#ftree [aria-label], #ftree [title]')].map(e => e.getAttribute('aria-label') + ' ' + e.getAttribute('title')).join(' '));
    check(LIVING.every(n => text.indexOf(n) < 0), 'so does the family tree overlay');
    check(await page.evaluate(() => [...document.querySelectorAll('#ftree .ft-card')].filter(c => /^living-\d+$/.test(c.dataset.ft)).length) === 4, 'the living are there, as relationships');
    await ctx.close();
    ({ ctx, page } = await open(srvPriv.url, '/map.html', PHONE));
    await page.tap('#fbPill'); await page.waitForTimeout(700);
    text = await page.evaluate(() => document.getElementById('follow').textContent);
    check(LIVING.every(n => text.indexOf(n) < 0), 'and the phone sheet', text.slice(0, 200));
    await ctx.close();

    section('Reduced motion');
    ({ ctx, page } = await open(srv.url, '/map.html?person=arthur-hartley', { reducedMotion: 'reduce' }));
    await page.click('#fbTree'); await page.waitForTimeout(120);
    const me = await rect(page, '.ft-card[data-ft="arthur-hartley"]'), v2 = await rect(page, '#ftView');
    check(me && v2 && Math.abs(me.x + me.w / 2 - (v2.x + v2.w / 2)) < 40 && Math.abs(me.y + me.h / 2 - (v2.y + v2.h / 2)) < 40, 'the tree opens on the followed person at once, with no glide', JSON.stringify({ me, v2 }));
    const moving = await page.evaluate(() => document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest('#follow, #ftree')).length);
    check(moving === 0, 'nothing in the bar or the overlay is moving', moving);
    await ctx.close();

    check(!errors.length, 'no page errors', errors.join(' | '));
    await browser.close(); await srvOff.close(); await srv.close(); await srvPriv.close();
    console.log(state.failures ? '\n' + state.failures + ' check(s) FAILED' : '\nAll follow bar checks passed');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
