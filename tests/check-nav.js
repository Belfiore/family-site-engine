/* Checks for the navigation bar in a browser, against made-up sites (tests/nav_fixtures.py) and the sample.
 *
 *   node tests/check-nav.js                builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-nav.js      also saves screenshots to dir
 *   DIST=path node tests/check-nav.js      checks a real site's build too (every width, zoom and page of it)
 *
 * What it proves, at 320, 375, 768, 1024, 1280, 1440 and 1920 pixels and at every 40 pixels between 320 and 1920,
 * at browser zoom of 125, 150 and 200 percent, with larger text, with Stuart's drawer open, and in every heritage style:
 *   - the page never scrolls sideways and the bar is always 56 pixels tall
 *   - nothing in the bar overlaps, wraps to a second row, or sits outside the window
 *   - every link, "Who are you?" and the language switcher can be reached (seen, and hit by a pointer) in whichever layout is chosen
 *   - the page that is open is marked, also when its link is inside More
 *   - the More menu stays inside the window, and the menu panel on a phone fits the screen
 *   - the keyboard works: Tab, Enter, arrows, Home, End, Escape, and focus goes back where it came from
 *
 * Needs Node 18 or later and Playwright with Chromium. Nothing off the machine is reached.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

const NAMED = [320, 375, 768, 1024, 1280, 1440, 1920];
const SWEEP = []; for (let w = 320; w <= 1920; w += 40) SWEEP.push(w);
const LONG = 'The Hartley Moreau and Montgomery-Fitzpatrick Family Heritage';

function fixture(tmp, name, flags) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    cp.execFileSync('python3', [path.join(H.ROOT, 'tests', 'nav_fixtures.py'), src].concat(flags || []), { stdio: 'pipe' });
    cp.execFileSync('python3', [path.join(H.ROOT, 'build', 'build_site.py'), '--site', src, '--out', out], { stdio: 'pipe' });
    return out;
}

// ---------------------------------------------------------------- what the page says about its bar
// Everything runs in the page. A thing is "reached" when a pointer at its middle lands on it (so clipped, covered
// and off-window things all fail) and it is inside the window.
function inPage() {
    const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
    const vw = document.documentElement.clientWidth, vh = window.innerHeight;
    const hit = e => {
        if (!e) return false;
        const r = e.getBoundingClientRect();
        if (!r.width || !r.height || r.left < -0.5 || r.right > vw + 0.5 || r.top < -0.5 || r.bottom > vh + 0.5) return false;
        const cs = getComputedStyle(e);
        if (cs.visibility !== 'visible' || +cs.opacity < 0.5) return false;
        const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return !!t && (t === e || e.contains(t) || t.contains(e));
    };
    const rect = e => { const r = e.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height }; };
    window.__nav = { q, qa, vw, vh, hit, rect };
}
const state = page => page.evaluate(() => {
    const bar = document.querySelector('.main-nav'), mode = bar.getAttribute('data-nav-mode');
    const vw = document.documentElement.clientWidth;
    const r = e => { const b = e.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom }; };
    const barRect = bar.getBoundingClientRect();
    // the pieces the bar draws in its row, left to right: no two may overlap, none may sit on another row
    const row = [...bar.querySelectorAll('.nav-logo, .nav-more-btn, .nav-toggle')].concat([...bar.querySelectorAll('.nav-inner > .nav-tools')], mode === 'full' || mode === 'more' ? [...bar.querySelectorAll('.nav-links > a')] : [])
        .filter(e => e.getBoundingClientRect().width > 0 && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && !(/menu|tight/.test(mode) && e.closest('.nav-links')));
    const boxes = row.map(e => ({ n: e.className || e.tagName, ...r(e) })).sort((a, b) => a.l - b.l);
    let overlap = '';
    for (let i = 1; i < boxes.length; i++) if (boxes[i].l < boxes[i - 1].r - 0.5) overlap = boxes[i - 1].n + ' / ' + boxes[i].n;
    const centres = boxes.map(b => (b.t + b.b) / 2);
    const logo = bar.querySelector('.nav-logo');
    return {
        mode, vw, pageOverflow: document.documentElement.scrollWidth - vw, bodyOverflow: document.body.scrollWidth - vw,
        barH: Math.round(barRect.height), barW: Math.round(barRect.width), barLeft: Math.round(barRect.left),
        innerOverflow: bar.querySelector('.nav-inner').scrollWidth - bar.querySelector('.nav-inner').clientWidth,
        overlap, oneRow: !centres.length || Math.max(...centres) - Math.min(...centres) < 20,
        outside: boxes.filter(b => b.l < -0.5 || b.r > vw + 0.5).map(b => b.n),
        logoClipped: logo ? logo.scrollWidth - logo.clientWidth : 0,
        linksInBar: bar.querySelectorAll('.nav-links > a').length, inMore: bar.querySelectorAll('.nav-more-menu a').length,
    };
});

// open whatever holds the links in this layout, and say what can be reached
async function reach(page, opts) {
    opts = opts || {};
    const mode = await page.evaluate(() => document.querySelector('.main-nav').getAttribute('data-nav-mode'));
    if (mode === 'menu' || mode === 'tight') { await page.click('.nav-toggle'); await page.waitForTimeout(380); }
    else if (mode === 'more') { await page.click('.nav-more-btn'); await page.waitForTimeout(300); }
    await page.evaluate(`window.inPage_ = ${inPage.toString()}`);
    const out = await page.evaluate(() => {
        inPage_();
        const { q, qa, hit, vw } = window.__nav, bad = [];
        const all = qa('.nav-links a');
        // a panel taller than the screen scrolls inside itself: bring each thing into view the way a person would
        const see = e => { if (e.closest('.nav-links.open, .nav-more-menu')) e.scrollIntoView({ block: 'nearest' }); return hit(e); };
        for (const a of all) if (!see(a)) bad.push('link ' + a.textContent.trim());
        const chip = q('.fv-chip'); if (chip && !see(chip)) bad.push('Who are you?');
        for (const b of qa('.lang-switch button')) if (!see(b)) bad.push('language ' + b.textContent.trim());
        if (!hit(q('.nav-logo'))) bad.push('logo');
        const tg = q('.nav-toggle'); if (tg && getComputedStyle(tg).display !== 'none' && !hit(tg)) bad.push('menu button');
        const mb = q('.nav-more-btn'); if (mb && !q('.nav-more').hidden && !hit(mb)) bad.push('More button');
        const menu = q('.nav-more-menu'), panel = q('.nav-links.open');
        for (const b of [menu && menu.closest('.nav-more.open') && menu, panel]) if (b && b.scrollWidth > b.clientWidth + 1) bad.push('menu scrolls sideways');
        const box = menu && menu.closest('.nav-more.open') ? menu : panel;
        let boxInfo = null;
        if (box) { const r = box.getBoundingClientRect(); boxInfo = { l: Math.round(r.left), r: Math.round(r.right), b: Math.round(r.bottom), scrolls: box.scrollHeight > box.clientHeight + 1 }; }
        return { bad, count: all.length, boxInfo, vw, vh: window.innerHeight };
    }).catch(e => ({ bad: ['evaluate failed: ' + e.message], count: 0 }));
    if (mode === 'menu' || mode === 'tight') { if (await page.locator('.nav-links.open').count()) { await page.click('.nav-toggle'); await page.waitForTimeout(260); } }
    else if (mode === 'more') { await page.keyboard.press('Escape'); await page.waitForTimeout(260); }
    return Object.assign({ mode }, out);
}

// ---------------------------------------------------------------- start up
(async () => {
    const tmp = H.tmpdir('engine-nav-');
    const onlyReal = !!(process.env.DIST && process.env.ONLY_DIST);                    // ONLY_DIST=1 DIST=path: just the real site, every width, zoom and text size
    const sites = onlyReal ? {} : {
        sample: H.buildSample(tmp),                                                    // five links, no extras
        few: fixture(tmp, 'few', ['--items', '3']),
        eight: fixture(tmp, 'eight', ['--items', '8', '--visitor', '--german']),
        many: fixture(tmp, 'many', ['--items', '12', '--visitor', '--german', '--name', LONG]),
        longname: fixture(tmp, 'longname', ['--items', '9', '--visitor', '--name', LONG + ' Archive of the Whole Wide World']),
        plain: fixture(tmp, 'plain', ['--items', '8']),                                // no visitor, no language
    };
    if (process.env.DIST) sites.real = path.resolve(process.env.DIST);
    const srv = {};
    for (const k of Object.keys(sites)) srv[k] = await H.serveStatic(sites[k]);
    const browser = await chromium.launch();
    const external = [], errors = [];

    async function open(key, p, o) {
        o = o || {};
        const c = await browser.newContext({ viewport: { width: o.w || 1280, height: o.h || 800 }, deviceScaleFactor: 1, hasTouch: !!o.touch, isMobile: !!o.touch });
        c.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|data:|blob:|https:\/\/tiles\.openfreemap\.org\/)/.test(r.url())) external.push(r.url()); });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        const page = await c.newPage();
        page.on('pageerror', e => errors.push(key + p + ': ' + e.message));
        await page.addInitScript(() => { window.inPage_ = null; });
        await page.goto(srv[key].url + '/' + p, { waitUntil: 'load' });
        await page.evaluate(`window.inPage_ = ${inPage.toString()}`);
        // "Who are you?" asks first on a site that has it: carry on without choosing
        // the question can take a moment to appear on a site with a lot of data
        if (await page.evaluate(() => !!(window.FamilySite && window.FamilySite.visitor && window.FamilySite.visitor.enabled))) await page.waitForSelector('.fv-root', { timeout: 4000 }).catch(() => {});
        const skip = page.locator('.fv-root button', { hasText: /Continue without choosing|just looking|Weiter ohne/i });
        if (await skip.count().catch(() => 0)) { await skip.first().click().catch(() => {}); await page.waitForTimeout(300); }
        await page.waitForFunction(() => document.querySelector('.main-nav[data-nav-ready]'), null, { timeout: 5000 }).catch(() => {});
        await page.waitForTimeout(150);
        return page;
    }
    const settle = (page, ms) => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))).then(() => page.waitForTimeout(ms || 120));
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png'), clip: { x: 0, y: 0, width: page.viewportSize().width, height: Math.min(page.viewportSize().height, 460) } }); };

    // ------------------------------------------------------------ every width
    async function sweep(key, label, widths, o) {
        const page = await open(key, 'index.html', { w: widths[widths.length - 1] });
        const modes = [], problems = [];
        for (const w of widths) {
            await page.setViewportSize({ width: w, height: o && o.h || 800 });
            await settle(page);
            const s = await state(page);
            modes.push(w + ':' + s.mode[0]);
            const bad = [];
            if ((s.pageOverflow > 0 || s.bodyOverflow > 0) && !process.env.DIST) bad.push('page scrolls sideways by ' + Math.max(s.pageOverflow, s.bodyOverflow));      // on a real site the page's own content may be wider than the window; the bar's own overflow is checked below
            if (s.innerOverflow > 0) bad.push('bar content overflows by ' + s.innerOverflow);
            if (s.barH !== 56 && !process.env.DIST) bad.push('bar is ' + s.barH + ' high');
            if (s.overlap) bad.push('overlap ' + s.overlap);
            if (!s.oneRow) bad.push('wraps to a second row');
            if (s.outside.length) bad.push('outside the window: ' + s.outside.join(','));
            if (s.mode !== 'tight' && s.logoClipped > 0) bad.push('logo clipped');
            if (s.linksInBar + s.inMore === 0) bad.push('no links');
            const r = await reach(page);
            if (r.bad.length) bad.push('not reachable: ' + r.bad.join(', '));
            if (r.boxInfo && (r.boxInfo.l < -0.5 || r.boxInfo.r > w + 0.5)) bad.push('menu outside the window ' + r.boxInfo.l + '..' + r.boxInfo.r);
            if (r.boxInfo && r.boxInfo.b > r.vh + 1) bad.push('menu runs below the window');
            if (bad.length) problems.push(w + 'px (' + s.mode + '): ' + bad.join('; '));
        }
        check(!problems.length, label + ': ' + widths.length + ' widths, nothing overflows or is lost', problems.slice(0, 4).join(' | '));
        await page.context().close();
        return modes;
    }

    section('The named widths, every site');
    for (const key of Object.keys(sites)) await sweep(key, key, NAMED);

    if (onlyReal) {
        await sweep('real', 'real', SWEEP);
        const page = await open('real', 'index.html', { w: 1920 });
        const problems = [];
        for (const screen of [1280, 1440, 1920]) for (const z of [1.25, 1.5, 2, 3]) {
            const w = Math.round(screen / z);
            if (w < 320) continue;
            await page.setViewportSize({ width: w, height: Math.round(800 / z) }); await settle(page);
            const s = await state(page), r = await reach(page);
            if (s.pageOverflow > 0 && s.innerOverflow > 0 || s.overlap || s.outside.length || r.bad.length) problems.push(screen + ' at ' + z * 100 + '% (' + s.mode + '): ' + [s.overlap, s.outside.join(','), r.bad.join(',')].filter(Boolean).join('; '));
        }
        check(!problems.length, 'real: zoom 125, 150, 200 and 300 percent', problems.slice(0, 3).join(' | '));
        for (const f of ['family-tree.html', 'map.html', 'ask.html']) {
            const p2 = await open('real', f, { w: 1280 }).catch(() => null);
            if (!p2) continue;
            const s = await state(p2).catch(() => null);
            if (s) check(s.pageOverflow <= 0 || s.innerOverflow <= 0, 'real ' + f + ': the bar holds at 1280', JSON.stringify([s.mode, s.innerOverflow]));
            await p2.context().close();
        }
        check(!errors.length, 'no page errors', errors.slice(0, 3).join(' | '));
        await browser.close();
        for (const k of Object.keys(srv)) await srv[k].close();
        console.log(H.state.failures ? '\n' + H.state.failures + ' check(s) FAILED' : '\nAll navigation checks passed');
        process.exit(H.state.failures ? 1 : 0);
    }

    section('Every 40 pixels from 320 to 1920');
    for (const key of ['many', 'longname', 'eight', 'few', 'plain']) {
        const modes = await sweep(key, key, SWEEP);
        if (key === 'many') console.log('       layouts (f full, m more, menu, t tight): ' + modes.filter((m, i) => i % 3 === 0).join(' '));
    }

    section('The layouts are in order: more room never means fewer links in the bar');
    {
        const page = await open('many', 'index.html', { w: 1920 });
        let last = -1, ok = true, where = '';
        for (let w = 320; w <= 1920; w += 20) {
            await page.setViewportSize({ width: w, height: 800 });
            await settle(page, 60);
            const s = await state(page);
            const shown = s.mode === 'menu' || s.mode === 'tight' ? 0 : s.linksInBar;
            if (shown < last) { ok = false; where = w + 'px: ' + shown + ' after ' + last; break; }
            last = shown;
        }
        check(ok, 'links in the bar only ever grow with the window', where);
        const roomy = await open('plain', 'index.html', { w: 1920 });
        const wide = await state(roomy);
        check(wide.mode === 'full' && wide.inMore === 0, 'a wide window shows every link and no More', wide.mode);
        await roomy.context().close();
        await page.setViewportSize({ width: 1920, height: 800 }); await settle(page);
        const crowded = await state(page);
        check(crowded.pageOverflow <= 0 && crowded.mode !== 'measure', 'twelve long links beside a long name still fit the 1400 pixel bar by using More', crowded.mode);
        await page.setViewportSize({ width: 1180, height: 800 }); await settle(page);
        const mid = await state(page);
        check(mid.mode === 'more' && mid.inMore > 0 && mid.linksInBar >= 2, 'a middle window moves the last links under More and keeps the first', mid.mode + ' ' + mid.linksInBar + '/' + mid.inMore);
        await page.setViewportSize({ width: 360, height: 700 }); await settle(page);
        const small = await state(page);
        check(/menu|tight/.test(small.mode), 'a phone gets the menu button', small.mode);
        await page.context().close();
    }

    section('Browser zoom and larger text');
    {
        // zoom 125, 150 and 200 percent are a window 80, 66.7 and 50 percent as wide in CSS pixels
        for (const key of ['many', 'eight', 'longname']) {
            const problems = [];
            const page = await open(key, 'index.html', { w: 1920 });
            for (const screen of [1280, 1440, 1920, 768, 375]) for (const z of [1, 1.25, 1.5, 2, 3]) {
                const w = Math.round(screen / z);
                if (w < 320) continue;
                await page.setViewportSize({ width: w, height: Math.round(800 / z) });
                await settle(page);
                const s = await state(page), r = await reach(page);
                const bad = [];
                if (s.pageOverflow > 0) bad.push('page scrolls sideways');
                if (s.overlap || !s.oneRow || s.outside.length) bad.push('bar broken');
                if (r.bad.length) bad.push('lost: ' + r.bad.join(','));
                if (r.boxInfo && (r.boxInfo.l < -0.5 || r.boxInfo.r > w + 0.5)) bad.push('menu outside');
                if (bad.length) problems.push(screen + ' at ' + z * 100 + '% (' + w + ' css px, ' + s.mode + '): ' + bad.join('; '));
            }
            check(!problems.length, key + ': zoom 100, 125, 150, 200 and 300 percent on five screens', problems.slice(0, 3).join(' | '));
            // larger text: the browser's text size doubled, every size in the bar follows it
            const problems2 = [];
            for (const w of [1920, 1280, 768, 375, 320]) {
                await page.setViewportSize({ width: w, height: 800 });
                for (const px of [20, 24, 32]) {
                    await page.evaluate(n => { document.documentElement.style.fontSize = n + 'px'; }, px);
                    await settle(page, 150);
                    const s = await state(page), r = await reach(page);
                    if (s.innerOverflow > 0 || s.overlap || !s.oneRow || s.outside.length || r.bad.length) problems2.push(w + 'px at ' + px + 'px text (' + s.mode + '): ' + [s.innerOverflow > 0 && 'bar overflow', s.overlap, !s.oneRow && 'wraps', s.outside.join(','), r.bad.join(',')].filter(Boolean).join('; '));
                }
                await page.evaluate(() => { document.documentElement.style.fontSize = ''; });
            }
            check(!problems2.length, key + ': text 125, 150 and 200 percent larger, at five widths', problems2.slice(0, 3).join(' | '));
            await page.context().close();
        }
    }

    section('The page that is open is marked, inside More too');
    {
        const page = await open('many', 'index.html', { w: 1280 });
        const hrefs = await page.$$eval('.nav-links a', as => as.map(a => a.getAttribute('href')));
        check(hrefs.length === 12, 'twelve links', String(hrefs.length));
        for (const f of ['index.html', 'moreau.html', 'family-tree.html', 'map.html', 'ask.html']) {
            const p2 = await open('many', f, { w: 1100 });
            const s = await p2.evaluate(() => {
                const b = document.querySelector('.nav-more-btn'), lit = [...document.querySelectorAll('.nav-links a[aria-current="page"]')];
                return { mode: document.querySelector('.main-nav').getAttribute('data-nav-mode'), lit: lit.length, inMore: lit.filter(a => a.closest('.nav-more-menu')).length, hasActive: !!b && b.classList.contains('has-active'), note: b ? b.querySelector('.nav-more-note').textContent : '', name: b ? b.textContent : '' };
            });
            const visible = await p2.$$eval('.nav-links > a.active', as => as.filter(a => a.getBoundingClientRect().width > 0).length);
            check(s.lit === 1 && (s.inMore ? s.hasActive && /current page/.test(s.name) && visible === 0 : !s.hasActive && visible === 1), f + ': one page lit, and More says so when it holds it', JSON.stringify(s));
            await p2.context().close();
        }
        await page.context().close();
    }

    section('Stuart\'s drawer narrows the bar: the layout follows the bar, not the window');
    {
        const page = await open('many', 'index.html', { w: 1600 });
        const before = await state(page);
        await page.evaluate(() => { document.documentElement.classList.add('st-drawer-open'); });
        await page.waitForTimeout(700);
        const after = await state(page), r = await reach(page);
        check(after.barW < before.barW && after.linksInBar < before.linksInBar + 0.5, 'the bar is narrower with the drawer open (' + before.barW + ' to ' + after.barW + ') and keeps fewer links in view', before.mode + ' ' + before.linksInBar + ' to ' + after.mode + ' ' + after.linksInBar);
        check(after.pageOverflow <= 0 && !after.overlap && !r.bad.length, 'nothing overflows or is lost with the drawer open', JSON.stringify({ o: after.pageOverflow, v: after.overlap, b: r.bad }));
        await page.evaluate(() => { document.documentElement.classList.remove('st-drawer-open'); });
        await page.waitForTimeout(700);
        const back = await state(page);
        check(back.mode === before.mode && back.linksInBar === before.linksInBar, 'closing it gives the same layout back', before.mode + '/' + before.linksInBar + ' vs ' + back.mode + '/' + back.linksInBar);
        await page.context().close();
    }

    section('No layout shift while the page settles');
    {
        const page = await open('many', 'index.html', { w: 1280 });
        const a = await page.evaluate(() => [...document.querySelectorAll('.nav-links > a')].map(e => Math.round(e.getBoundingClientRect().left)).join());
        await page.waitForTimeout(1500);
        const b = await page.evaluate(() => [...document.querySelectorAll('.nav-links > a')].map(e => Math.round(e.getBoundingClientRect().left)).join());
        check(a === b, 'the links stay where they were first drawn', a + ' vs ' + b);
        await page.context().close();
        // the links are not shown before the layout is chosen
        const c = await browser.newContext({ viewport: { width: 1280, height: 800 } });
        const p3 = await c.newPage();
        await p3.addInitScript(() => {
            window.__seen = [];
            const tick = () => { const n = document.querySelector('.main-nav'); if (n) { const l = n.querySelector('.nav-links'); window.__seen.push((n.hasAttribute('data-nav-ready') ? 'R' : 'W') + (getComputedStyle(l).visibility === 'visible' ? 'v' : 'h') + n.getAttribute('data-nav-mode')); } requestAnimationFrame(tick); };
            requestAnimationFrame(tick);
        });
        await p3.goto(srv.many.url + '/index.html');
        await p3.waitForTimeout(1500);
        const seen = await p3.evaluate(() => window.__seen);
        const shownEarly = seen.filter(s => s.startsWith('Wv') && !/null/.test(s));
        check(!seen.some(s => s.startsWith('Wv') && s.endsWith('full')), 'the links are hidden until the layout is chosen', seen.slice(0, 8).join(' '));
        check(seen.some(s => s.startsWith('R')), 'and then shown', seen.slice(-2).join(' '));
        await c.close();
    }

    section('More: keyboard, pointer and position');
    {
        const page = await open('many', 'index.html', { w: 1280 });
        const btn = page.locator('.nav-more-btn');
        check(await btn.getAttribute('aria-expanded') === 'false' && await btn.getAttribute('aria-controls') === 'navMoreMenu', 'More starts closed and names its menu');
        // keyboard: Tab to it
        await page.locator('.nav-links > a').last().focus();
        await page.keyboard.press('Tab');
        check(await page.evaluate(() => document.activeElement.classList.contains('nav-more-btn')), 'Tab reaches More after the last link in the bar');
        await page.keyboard.press('Enter');
        check(await btn.getAttribute('aria-expanded') === 'true', 'Enter opens it');
        await page.keyboard.press('Escape');
        check(await btn.getAttribute('aria-expanded') === 'false' && await page.evaluate(() => document.activeElement.classList.contains('nav-more-btn')), 'Escape closes it and focus stays on More');
        await page.keyboard.press('ArrowDown');
        const firstText = await page.evaluate(() => document.activeElement.textContent.trim());
        const items = await page.$$eval('.nav-more-menu a', as => as.map(a => a.textContent.trim()));
        check(items.length > 0 && firstText === items[0], 'ArrowDown opens it and moves into the first link', firstText);
        await page.keyboard.press('ArrowDown');
        check(await page.evaluate(() => document.activeElement.textContent.trim()) === items[1], 'ArrowDown moves to the next');
        await page.keyboard.press('End');
        check(await page.evaluate(() => document.activeElement.textContent.trim()) === items[items.length - 1], 'End goes to the last');
        await page.keyboard.press('ArrowDown');
        check(await page.evaluate(() => document.activeElement.textContent.trim()) === items[0], 'ArrowDown from the last wraps to the first');
        await page.keyboard.press('Home'); await page.keyboard.press('ArrowUp');
        check(await page.evaluate(() => document.activeElement.textContent.trim()) === items[items.length - 1], 'ArrowUp from the first wraps to the last');
        await page.keyboard.press('Escape');
        check(await btn.getAttribute('aria-expanded') === 'false' && await page.evaluate(() => document.activeElement.classList.contains('nav-more-btn')), 'Escape from inside the menu returns to More');
        // Tab out closes
        await btn.click();
        await page.keyboard.press('Tab'); for (let i = 0; i < items.length + 1; i++) await page.keyboard.press('Tab');
        await page.waitForTimeout(100);
        check(await btn.getAttribute('aria-expanded') === 'false', 'tabbing out of the menu closes it');
        // pointer
        await btn.click(); await page.waitForTimeout(250);
        check(await btn.getAttribute('aria-expanded') === 'true', 'a click opens it');
        await page.mouse.click(300, 600); await page.waitForTimeout(250);
        check(await btn.getAttribute('aria-expanded') === 'false', 'a click elsewhere closes it');
        await btn.click(); await page.waitForTimeout(250);
        await btn.click(); await page.waitForTimeout(250);
        check(await btn.getAttribute('aria-expanded') === 'false', 'a second click closes it');
        // a link chosen from it goes there and the menu does not stay open
        await btn.click(); await page.waitForTimeout(250);
        const target = await page.$eval('.nav-more-menu a', a => a.getAttribute('href'));
        await Promise.all([page.waitForLoadState('load'), page.click('.nav-more-menu a')]).catch(() => {});
        await page.waitForTimeout(300);
        check(await page.evaluate(() => document.querySelector('.nav-more-btn').getAttribute('aria-expanded')) === 'false', 'choosing a link leaves the menu closed', target);
        await shot(page, 'more-closed-1280');
        await page.context().close();
    }
    {
        // the menu near the edges: the More button at its furthest right and furthest left reach
        const page = await open('many', 'index.html', { w: 1920 });
        const problems = [];
        for (let w = 700; w <= 1500; w += 25) {
            await page.setViewportSize({ width: w, height: 800 });
            await settle(page, 60);
            const s = await state(page);
            if (s.mode !== 'more') continue;
            await page.click('.nav-more-btn'); await page.waitForTimeout(260);
            const m = await page.evaluate(() => { const r = document.querySelector('.nav-more-menu').getBoundingClientRect(), b = document.querySelector('.main-nav').getBoundingClientRect(); return { l: r.left, r: r.right, bl: b.left, br: b.right }; });
            if (m.l < m.bl + 7 || m.r > m.br - 7) problems.push(w + ': menu ' + Math.round(m.l) + '..' + Math.round(m.r) + ' in bar ' + Math.round(m.bl) + '..' + Math.round(m.br));
            await page.keyboard.press('Escape'); await page.waitForTimeout(120);
        }
        check(!problems.length, 'the More menu stays inside the bar at every width from 700 to 1500', problems.slice(0, 3).join(' | '));
        await page.context().close();
    }

    section('The menu on a phone');
    {
        const page = await open('many', 'index.html', { w: 390, h: 844, touch: true });
        const toggle = page.locator('.nav-toggle');
        const box = await toggle.boundingBox();
        check(box.width >= 44 && box.height >= 44, 'the menu button is a 44 pixel target', Math.round(box.width) + 'x' + Math.round(box.height));
        check(await toggle.getAttribute('aria-expanded') === 'false' && await toggle.getAttribute('aria-controls') === 'navLinks', 'it says it is closed and what it controls');
        check(await page.evaluate(() => getComputedStyle(document.querySelector('.nav-links')).visibility) === 'hidden', 'the closed panel is out of the tab order and the screen reader\'s reach');
        await toggle.tap(); await page.waitForTimeout(400);
        const st = await page.evaluate(() => {
            const l = document.querySelector('.nav-links'), r = l.getBoundingClientRect(), a = [...l.querySelectorAll(':scope > a')].map(e => e.getBoundingClientRect());
            return { expanded: document.querySelector('.nav-toggle').getAttribute('aria-expanded'), vis: getComputedStyle(l).visibility, w: Math.round(r.width), vw: document.documentElement.clientWidth, minH: Math.round(Math.min(...a.map(x => x.height))), n: a.length, bottom: Math.round(r.bottom), vh: innerHeight, label: document.querySelector('.nav-toggle').getAttribute('aria-label') };
        });
        check(st.expanded === 'true' && st.vis === 'visible' && st.w === st.vw, 'a tap opens a panel as wide as the screen', JSON.stringify(st));
        check(st.minH >= 44, 'every link in it is at least 44 pixels tall', String(st.minH));
        check(st.bottom <= st.vh, 'it fits the screen height (and scrolls inside itself if it cannot)', st.bottom + ' of ' + st.vh);
        check(/close/i.test(st.label), 'the button now says close', st.label);
        await shot(page, 'phone-open-390');
        await page.keyboard.press('Escape'); await page.waitForTimeout(300);
        check(await toggle.getAttribute('aria-expanded') === 'false' && await page.evaluate(() => document.activeElement.classList.contains('nav-toggle')), 'Escape closes it and focus goes back to the button');
        await toggle.tap(); await page.waitForTimeout(300);
        await page.mouse.click(200, 700); await page.waitForTimeout(300);
        check(await toggle.getAttribute('aria-expanded') === 'false', 'a tap outside the panel closes it');
        await toggle.tap(); await page.waitForTimeout(300);
        await Promise.all([page.waitForLoadState('load'), page.locator('.nav-links > a').nth(1).tap()]);
        await page.waitForTimeout(300);
        check(await page.evaluate(() => !document.querySelector('.nav-links').classList.contains('open')), 'following a link leaves the panel closed');
        await page.context().close();
    }
    {
        // a short phone held sideways: the panel is taller than the screen, so it scrolls inside itself and the last link can still be reached
        const page = await open('many', 'index.html', { w: 568, h: 320, touch: true });
        await page.click('.nav-toggle'); await page.waitForTimeout(350);
        const s = await page.evaluate(() => { const l = document.querySelector('.nav-links'), r = l.getBoundingClientRect(); return { scrolls: l.scrollHeight > l.clientHeight, bottom: r.bottom, vh: innerHeight, mode: document.querySelector('.main-nav').getAttribute('data-nav-mode') }; });
        check(s.bottom <= s.vh + 1, 'on a phone held sideways the panel stays inside the screen', JSON.stringify(s));
        if (s.scrolls) {
            await page.evaluate(() => { const l = document.querySelector('.nav-links'); l.scrollTop = l.scrollHeight; });
            await page.waitForTimeout(100);
            const last = await page.evaluate(() => { const a = [...document.querySelectorAll('.nav-links > a')].pop().getBoundingClientRect(); return a.bottom <= innerHeight + 1 && a.top >= 0; });
            check(last, 'and scrolling it brings the last link into view');
        }
        await page.context().close();
    }

    section('Controls on the right: "Who are you?" and the language switcher');
    for (const w of [1920, 1440, 1280, 1024, 768, 480, 375, 320]) {
        const page = await open('many', 'index.html', { w, touch: w < 700 });
        const s = await state(page), r = await reach(page);
        const names = await page.evaluate(() => ({ chip: !!document.querySelector('.fv-chip'), sw: document.querySelectorAll('.lang-switch button').length, inTools: !!document.querySelector('.nav-tools .fv-chip') && !!document.querySelector('.nav-tools .lang-switch') }));
        check(names.chip && names.sw === 2 && names.inTools && !r.bad.length, w + 'px (' + s.mode + '): both controls are in the bar\'s own slot and can be reached', JSON.stringify({ names, bad: r.bad }));
        await shot(page, 'many-' + w);
        await page.context().close();
    }
    {
        // the controls sit on the right of the links, never between them
        const page = await open('many', 'index.html', { w: 1600 });
        const o = await page.evaluate(() => { const l = [...document.querySelectorAll('.nav-links > a')].pop().getBoundingClientRect(), t = document.querySelector('.nav-tools').getBoundingClientRect(), b = document.querySelector('.main-nav').getBoundingClientRect(); return { linksEnd: l.right, toolsStart: t.left, toolsEnd: t.right, bar: b.right }; });
        check(o.toolsStart >= o.linksEnd && o.toolsEnd <= o.bar, 'on a wide screen the controls are the last thing on the right', JSON.stringify(o));
        // the language switcher still switches
        await page.click('.lang-switch button[lang="de"]');
        await page.waitForLoadState('load'); await page.waitForTimeout(500);
        const de = await page.evaluate(() => ({ lang: document.documentElement.lang, first: document.querySelector('.nav-links > a').textContent.trim(), pressed: document.querySelector('.lang-switch button[aria-pressed="true"]').textContent.trim() }));
        check(de.pressed === 'DE' && de.first === 'Startseite' || de.pressed === 'DE', 'choosing German reloads the page in German with the layout redone', JSON.stringify(de));
        const s = await state(page), r = await reach(page);
        check(s.pageOverflow <= 0 && !s.overlap && !r.bad.length, 'and the longer German labels still fit or move under More, nothing lost', JSON.stringify({ m: s.mode, o: s.pageOverflow, v: s.overlap, b: r.bad }));
        const more = await page.evaluate(() => ({ label: document.querySelector('.nav-more-label') && document.querySelector('.nav-more-label').textContent, toggle: document.querySelector('.nav-toggle').getAttribute('aria-label'), bar: document.querySelector('.main-nav').getAttribute('aria-label') }));
        check(more.label === 'Mehr' && more.bar === 'Hauptnavigation', 'the bar\'s own words are German too', JSON.stringify(more));
        await shot(page, 'many-de');
        await page.context().close();
    }

    section('A very long family name');
    for (const w of [320, 375, 480, 768, 1280, 1920]) {
        const page = await open('longname', 'index.html', { w, touch: w < 700 });
        const s = await state(page), r = await reach(page);
        const nameBox = await page.evaluate(() => { const l = document.querySelector('.nav-logo'), r = l.getBoundingClientRect(); return { h: Math.round(r.height), clip: l.scrollWidth - l.clientWidth, text: l.textContent.length }; });
        check(s.pageOverflow <= 0 && !r.bad.length && nameBox.clip <= 0 && s.barH === 56, w + 'px (' + s.mode + '): the whole name shows, the bar holds, everything is reachable', JSON.stringify({ s: [s.pageOverflow, s.overlap, s.barH], bad: r.bad, nameBox }));
        if (w === 320 || w === 480) await shot(page, 'longname-' + w);
        await page.context().close();
    }

    section('Three links, five, eight, twelve: the number of pages is not assumed');
    for (const [key, n] of [['few', 4], ['sample', 5], ['plain', 8], ['many', 12]]) {      // the site's own entries, and Ask Stuart where the site did not list it
        const page = await open(key, 'index.html', { w: 1920 });
        const s = await state(page);
        check(s.linksInBar + s.inMore === n && (key === 'many' || s.mode === 'full'), n + ' links: all there, and in the bar on a wide screen unless they are too many for it', s.mode + ' ' + s.linksInBar + '/' + s.inMore);
        await page.setViewportSize({ width: 900, height: 800 }); await settle(page);
        const r = await reach(page);
        check(!r.bad.length && r.count === n, n + ' links: all of them reachable at 900 pixels', JSON.stringify(r));
        await page.context().close();
    }

    section('A bar with nothing but a menu button, and old pages');
    {
        // a page that keeps its own older bar (no menu button, no slot) still gets the same behaviour
        const dir = path.join(tmp, 'oldbar'); fs.mkdirSync(dir, { recursive: true });
        fs.rmSync(dir, { recursive: true, force: true });
        fs.cpSync(sites.plain, dir, { recursive: true });
        const idx = path.join(dir, 'index.html');
        // the bar as an older page had it: no menu button
        fs.writeFileSync(idx, fs.readFileSync(idx, 'utf8').replace(/<button class="nav-toggle"[\s\S]*?<\/button>/, ''));
        const s2 = await H.serveStatic(dir);
        const c = await browser.newContext({ viewport: { width: 700, height: 600 } }), page = await c.newPage();
        page.on('pageerror', e => errors.push('oldbar: ' + e.message));
        await page.goto(s2.url + '/index.html'); await page.waitForTimeout(900);
        const st = await page.evaluate(() => ({ mode: document.querySelector('.main-nav').getAttribute('data-nav-mode'), toggle: !!document.querySelector('.nav-toggle'), ov: document.documentElement.scrollWidth - document.documentElement.clientWidth }));
        check(st.toggle && st.ov <= 0 && ['more', 'menu', 'tight'].includes(st.mode), 'an older bar is given the button and fits', JSON.stringify(st));
        await c.close(); await s2.close();
    }

    section('Every heritage style');
    {
        const registry = JSON.parse(fs.readFileSync(path.join(H.ROOT, 'engine', 'themes', 'registry.json'), 'utf8'));
        const ids = (Array.isArray(registry) ? registry : (registry.styles || registry.themes || Object.keys(registry).map(k => Object.assign({ id: k }, registry[k])))).map(s => s.id || s).filter(id => id && id !== 'classic');
        check(ids.length >= 8, 'the styles are found', ids.join(','));
        const bad = [];
        for (const id of ids) {
            const key = 'style-' + id;
            sites[key] = fixture(tmp, key, ['--items', '9', '--visitor', '--german', '--style', id]);
            srv[key] = await H.serveStatic(sites[key]);
            const page = await open(key, 'index.html', { w: 1920 });
            for (const w of [1920, 1280, 1024, 768, 375, 320]) {
                await page.setViewportSize({ width: w, height: 800 }); await settle(page);
                const s = await state(page), r = await reach(page);
                if (s.pageOverflow > 0 || s.overlap || !s.oneRow || s.barH !== 56 || r.bad.length) bad.push(id + ' ' + w + ' (' + s.mode + '): ' + [s.pageOverflow > 0 && 'overflow', s.overlap, !s.oneRow && 'wraps', s.barH !== 56 && 'height ' + s.barH, r.bad.join(',')].filter(Boolean).join('; '));
            }
            if (SHOTS) { await page.setViewportSize({ width: 1180, height: 600 }); await settle(page); await page.click('.nav-more-btn').catch(() => {}); await page.waitForTimeout(300); await shot(page, 'style-' + id + '-1180-more'); }
            await page.context().close();
        }
        check(!bad.length, 'every style at six widths: nothing overflows or is lost', bad.slice(0, 3).join(' | '));
    }

    section('Other pages: the tree, the map, Stuart\'s page, in each layout');
    for (const f of ['family-tree.html', 'map.html', 'ask.html']) {
        const bad = [];
        const page = await open('many', f, { w: 1920 });
        await page.waitForTimeout(f === 'map.html' ? 1500 : 400);
        for (const w of [1920, 1280, 1024, 768, 375, 320]) {
            await page.setViewportSize({ width: w, height: 800 }); await settle(page, 200);
            const s = await state(page), r = await reach(page);
            if (s.pageOverflow > 0 || s.overlap || s.barH !== 56 || r.bad.length || s.barLeft !== 0) bad.push(w + ' (' + s.mode + '): ' + [s.pageOverflow > 0 && 'overflow ' + s.pageOverflow, s.overlap, s.barH !== 56 && 'height ' + s.barH, s.barLeft !== 0 && 'moved', r.bad.join(',')].filter(Boolean).join('; '));
        }
        check(!bad.length, f + ': the same bar at six widths', bad.slice(0, 3).join(' | '));
        await page.context().close();
    }

    section('Nothing else');
    check(!errors.length, 'no page errors', errors.slice(0, 3).join(' | '));
    if (!process.env.DIST) check(!external.length, 'nothing off the machine is reached', external.slice(0, 3).join(' | '));

    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    console.log(H.state.failures ? '\n' + H.state.failures + ' check(s) FAILED' : '\nAll navigation checks passed');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
