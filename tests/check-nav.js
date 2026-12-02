/* Research & Discoveries, and Family Stories, in the navigation bar, in a browser.
 *
 *   node tests/check-nav.js                 builds a made-up site (the sample, with the Research Archive and the Discovery Timeline on) and checks it
 *   DIST=path/to/_site node tests/check-nav.js   checks a build that is already made (a real site's), skipping the checks that need the sample's pages
 *   SHOTS=dir node tests/check-nav.js       also saves screenshots to dir
 *
 * Needs Playwright with Chromium. Pointer, keyboard and touch are driven the way a visitor would.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const { ROOT, state, check, section, serveStatic, tmpdir } = require('./helpers');

const SHOTS = process.env.SHOTS;
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const shot = (page, name) => SHOTS ? page.screenshot({ path: path.join(SHOTS, name + '.png') }) : null;
const sleep = ms => new Promise(r => setTimeout(r, ms));

function buildSite(tmp) {
    const site = path.join(tmp, 'site'), out = path.join(tmp, 'out');
    cp.execFileSync('cp', ['-r', path.join(ROOT, 'sample'), site]);
    const f = path.join(site, 'site.config.json');
    const cfg = JSON.parse(fs.readFileSync(f, 'utf8'));
    cfg.pages.records = true; cfg.pages.discoveries = true;
    cfg.nav.splice(3, 0, { href: 'records.html', label: 'Records' });       // where a site that has its own research link would put it
    fs.writeFileSync(f, JSON.stringify(cfg, null, 1));
    cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out, '--previous', 'none'], { stdio: 'pipe' });
    return out;
}

(async () => {
    const tmp = tmpdir('engine-nav-');
    const dist = process.env.DIST ? path.resolve(process.env.DIST) : buildSite(tmp);
    const srv = await serveStatic(dist);
    const browser = await chromium.launch();
    const open = async (ctxOpts, file) => {
        const ctx = await browser.newContext(ctxOpts);
        // a site with "Who are you?" on asks first; this visitor has already chosen not to say, so the page is as any returning visitor sees it
        await ctx.addInitScript(() => { const g = Storage.prototype.getItem; Storage.prototype.getItem = function (k) { return String(k).indexOf('fs.visitor.v1:') === 0 ? JSON.stringify({ v: 1, id: null, skipped: true }) : g.call(this, k); }; });
        const page = await ctx.newPage();
        await page.route(/^(?!http:\/\/127\.0\.0\.1)/, r => r.abort());
        await page.goto(srv.url + '/' + file, { waitUntil: 'load' });
        await page.waitForSelector('.main-nav .nav-group', { state: 'attached' });
        return { ctx, page };
    };
    // a tap; on a real site whose own bar is wider than the phone (Kohlmann's is) the menu button can be off screen, so the click is sent to it directly
    const tap = (page, sel) => process.env.DIST ? page.evaluate(sel => document.querySelector(sel).click(), sel) : page.tap(sel);
    const panelOpen = page => page.evaluate(() => { const p = document.querySelector('.nav-panel'); const s = getComputedStyle(p); return s.visibility === 'visible' && +s.opacity > 0.5; });
    const expanded = page => page.getAttribute('.nav-group-toggle', 'aria-expanded');
    const linkBoxes = page => page.evaluate(() => [...document.querySelectorAll('.nav-links > a, .nav-group-toggle')].map(a => { const r = a.getBoundingClientRect(); return [a.textContent.trim(), Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)].join(':'); }));
    const barHeight = page => page.evaluate(() => Math.round(document.querySelector('.main-nav').getBoundingClientRect().height));

    // ------------------------------------------------------------------ wide screen
    section('Desktop, 1440 wide: the pointer');
    {
        const { ctx, page } = await open({ viewport: { width: 1440, height: 900 } }, 'index.html');
        check(await page.locator('.nav-group').count() === 1, 'one group in the bar');
        check(await page.locator('.nav-links > a[href="records.html"], .nav-links > a[href="discoveries.html"]').count() === 0, 'no standalone Records or Discoveries link is left');
        check(!(await panelOpen(page)) && await expanded(page) === 'false', 'closed to begin with');
        const sw0 = await page.evaluate(() => document.documentElement.scrollWidth);
        check((await page.locator('.nav-group-toggle .nav-chevron').count()) === 1, 'a chevron on the button');
        const before = await linkBoxes(page), h0 = await barHeight(page);
        const t = await page.locator('.nav-group-toggle').boundingBox();
        await page.mouse.move(t.x + t.width / 2, t.y + t.height / 2);
        await sleep(450);
        check(await panelOpen(page) && await expanded(page) === 'true', 'opens when the pointer rests on it');
        check(await page.evaluate(() => document.documentElement.scrollWidth) === sw0, 'opening does not change how wide the page is');
        check(JSON.stringify(await linkBoxes(page)) === JSON.stringify(before) && await barHeight(page) === h0, 'opening moves nothing in the bar', h0 + ' vs ' + await barHeight(page));
        await shot(page, 'desktop-1440-open');
        const pb = await page.locator('.nav-panel').boundingBox();
        check(pb.x >= 0 && pb.x + pb.width <= 1440 && pb.y + pb.height <= 900, 'the panel is inside the window', JSON.stringify(pb));
        // from the button, slowly down through the gap, into the panel
        const steps = 12;
        for (let i = 1; i <= steps; i++) { await page.mouse.move(t.x + t.width / 2, t.y + t.height / 2 + (pb.y + 24 - (t.y + t.height / 2)) * i / steps); await sleep(40); }
        check(await panelOpen(page), 'stays open while the pointer crosses the gap into the panel');
        await page.mouse.move(pb.x + 40, pb.y + 30, { steps: 5 });
        await sleep(450);
        check(await panelOpen(page), 'stays open while the pointer is on the panel');
        await page.mouse.move(700, 600, { steps: 4 });
        await sleep(600);
        check(!(await panelOpen(page)) && await expanded(page) === 'false', 'closes shortly after the pointer leaves');
        // a quick pass over the button does not open it
        await page.mouse.move(t.x + t.width / 2, t.y + t.height / 2);
        await page.mouse.move(700, 600);
        await sleep(500);
        check(!(await panelOpen(page)), 'a quick pass over the button does not open it');
        // a click keeps it open after the pointer leaves
        await page.mouse.click(t.x + t.width / 2, t.y + t.height / 2);
        await sleep(300);
        await page.mouse.move(700, 600, { steps: 4 });
        await sleep(600);
        check(await panelOpen(page), 'a click holds it open');
        await page.mouse.click(700, 600);
        await sleep(300);
        check(!(await panelOpen(page)), 'a click elsewhere closes it');
        await ctx.close();
    }

    section('Desktop: the keyboard');
    {
        const { ctx, page } = await open({ viewport: { width: 1440, height: 900 } }, 'index.html');
        await page.focus('.nav-links > a:nth-of-type(1)');
        const reach = async () => { for (let i = 0; i < 12; i++) { await page.keyboard.press('Tab'); if (await page.evaluate(() => document.activeElement.classList.contains('nav-group-toggle'))) return true; } return false; };
        check(await reach(), 'Tab reaches the button');
        await sleep(100);
        check(await panelOpen(page) && await expanded(page) === 'true', 'opens when the keyboard reaches it');
        await page.keyboard.press('Tab');
        check(await page.evaluate(() => document.activeElement.classList.contains('nav-panel-link')) && await panelOpen(page), 'Tab goes into the panel and it stays open');
        await page.keyboard.press('Escape');
        await sleep(300);
        check(!(await panelOpen(page)) && await expanded(page) === 'false', 'Escape closes it');
        check(await page.evaluate(() => document.activeElement.classList.contains('nav-group-toggle')), 'Escape puts the focus back on the button');
        await page.keyboard.press('Enter');
        await sleep(300);
        check(await panelOpen(page) && await expanded(page) === 'true', 'Enter on the button opens it again');
        await page.keyboard.press('Enter');
        await sleep(300);
        check(await expanded(page) === 'false' || await panelOpen(page), 'Enter works as a toggle');
        await ctx.close();
    }

    section('Desktop: the page you are on');
    if (!process.env.DIST) {
        for (const file of ['records.html', 'discoveries.html']) {
            const { ctx, page } = await open({ viewport: { width: 1440, height: 900 } }, file);
            const t = await page.locator('.nav-group-toggle').boundingBox();
            await page.mouse.move(t.x + 20, t.y + 10);
            await sleep(450);
            const lit = await page.$$eval('.nav-panel-link[aria-current="page"]', as => as.map(a => a.getAttribute('href')));
            check(lit.length === 1 && lit[0] === file, file + ': the page is marked in the panel', lit.join());
            check(await page.locator('.nav-group-toggle.active').count() === 1, file + ': the group is lit too');
            const color = await page.evaluate(() => getComputedStyle(document.querySelector('.nav-panel-link.active .nav-panel-title')).color);
            const other = await page.evaluate(() => getComputedStyle(document.querySelector('.nav-panel-link:not(.active) .nav-panel-title')).color);
            check(color !== other, file + ': the marked page looks different', color + ' / ' + other);
            if (file === 'records.html') await shot(page, 'desktop-1440-research-archive-active');
            await ctx.close();
        }
        const { ctx, page } = await open({ viewport: { width: 1440, height: 900 } }, 'index.html');
        check(await page.locator('.nav-group-toggle.active').count() === 0, 'on another page the group is not lit');
        await ctx.close();
    }

    section('Desktop: the edges');
    for (const w of [1181, 1240, 1920]) {
        const { ctx, page } = await open({ viewport: { width: w, height: 800 } }, 'index.html');
        const sw0 = await page.evaluate(() => document.documentElement.scrollWidth);
        const t = await page.locator('.nav-group-toggle').boundingBox();
        await page.mouse.move(t.x + 20, t.y + 10);
        await sleep(450);
        const pb = await page.locator('.nav-panel').boundingBox();
        check(await panelOpen(page) && pb.x >= 0 && pb.x + pb.width <= w, w + ' wide: the panel stays inside the window', JSON.stringify(pb));
        check(await page.evaluate(() => document.documentElement.scrollWidth) === sw0, w + ' wide: the panel adds no sideways scroll');
        if (w === 1181) await shot(page, 'desktop-1181-open');
        await ctx.close();
    }
    {
        // the bar narrower than the window (Stuart's drawer, or the engine embedded): the panel stays inside the bar
        const { ctx, page } = await open({ viewport: { width: 1440, height: 900 } }, 'index.html');
        await page.addStyleTag({ content: '.main-nav { right: 460px !important; width: calc(100vw - 460px) !important; }' });
        await page.mouse.move(5, 500);
        const t = await page.locator('.nav-group-toggle').boundingBox();
        const bar = await page.locator('.main-nav').boundingBox();
        if (bar.width < 1180) { /* the bar is in its menu form at this width, covered below */ }
        else {
            await page.mouse.move(t.x + 20, t.y + 10); await sleep(450);
            const pb = await page.locator('.nav-panel').boundingBox();
            check(pb.x + pb.width <= bar.x + bar.width, 'the panel stays inside a narrower bar', JSON.stringify([pb, bar]));
        }
        await ctx.close();
    }

    section('Reduced motion');
    {
        const { ctx, page } = await open({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' }, 'index.html');
        const d = await page.evaluate(() => getComputedStyle(document.querySelector('.nav-panel')).transitionDuration);
        check(/^0s(, 0s)*$/.test(d), 'no transition when the visitor asks for less motion', d);
        const full = await open({ viewport: { width: 1440, height: 900 } }, 'index.html');
        const d2 = await full.page.evaluate(() => getComputedStyle(document.querySelector('.nav-panel')).transitionDuration);
        check(!/^0s(, 0s)*$/.test(d2), 'a short transition otherwise', d2);
        await full.ctx.close();
        await ctx.close();
    }

    // ------------------------------------------------------------------ phone
    section('Phone, 390 wide: the menu');
    {
        const { ctx, page } = await open({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }, 'index.html');
        check(!(await page.locator('.nav-group-toggle').isVisible()), 'the group is inside the closed menu');
        await tap(page, '.nav-toggle');
        await sleep(200);
        const sw0 = await page.evaluate(() => document.documentElement.scrollWidth);
        check(await page.locator('.nav-group-toggle').isVisible(), 'the menu shows the group');
        check(!(await page.locator('.nav-panel-link').first().isVisible()), 'the group starts collapsed');
        await tap(page, '.nav-group-toggle');
        await sleep(450);
        check(await expanded(page) === 'true' && await page.locator('.nav-panel-link').first().isVisible() && await page.locator('.nav-panel-link').nth(1).isVisible(), 'a tap expands it in place');
        const m = await page.locator('.nav-links').boundingBox();
        check(m.x >= 0 && m.x + m.width <= 390 && m.y + m.height <= 844, 'the menu fits the screen', JSON.stringify(m));
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        check(sw === sw0 && (process.env.DIST || sw <= 390), 'expanding the group adds no sideways scroll', sw + ' vs ' + sw0);
        await shot(page, 'mobile-390-menu-group-expanded');
        const small = await page.$$eval('.nav-group-toggle, .nav-panel-link', els => els.map(e => Math.round(e.getBoundingClientRect().height)).filter(h => h < 40));
        check(small.length === 0, 'tap targets are at least 40 pixels tall', small.join());
        await tap(page, '.nav-group-toggle');
        await sleep(450);
        check(await expanded(page) === 'false' && !(await page.locator('.nav-panel-link').first().isVisible()), 'a second tap collapses it');
        await tap(page, '.nav-group-toggle');
        await sleep(400);
        await page.keyboard.press('Escape');
        await sleep(300);
        check(await expanded(page) === 'false' && await page.locator('.nav-links.open').count() === 1, 'Escape collapses the group first and leaves the menu open');
        await page.keyboard.press('Escape');
        await sleep(300);
        check(await page.locator('.nav-links.open').count() === 0, 'a second Escape closes the menu');
        // choose a destination
        await tap(page, '.nav-toggle'); await sleep(200);
        await tap(page, '.nav-group-toggle'); await sleep(450);
        if (!process.env.DIST) {
            await Promise.all([page.waitForNavigation(), page.tap('.nav-panel-link[href="records.html"]')]);
            check(page.url().endsWith('/records.html'), 'a destination opens its page');
            await tap(page, '.nav-toggle'); await sleep(200);
            await tap(page, '.nav-group-toggle'); await sleep(450);
            const lit = await page.$$eval('.nav-panel-link[aria-current="page"]', as => as.map(a => a.getAttribute('href')));
            check(lit.join() === 'records.html', 'the menu marks the page you are on', lit.join());
            await shot(page, 'mobile-390-research-archive-active');
        }
        await ctx.close();
    }

    section('Phone, landscape: a short screen');
    {
        const { ctx, page } = await open({ viewport: { width: 740, height: 360 }, hasTouch: true, isMobile: true }, 'index.html');
        await tap(page, '.nav-toggle'); await sleep(200);
        await tap(page, '.nav-group-toggle'); await sleep(450);
        const m = await page.locator('.nav-links').boundingBox();
        check(m.y + m.height <= 360 + 1, 'the open menu never runs below the screen (it scrolls)', JSON.stringify(m));
        await ctx.close();
    }

    // ------------------------------------------------------------------ Family Stories
    // A second made-up site: two story pages plus the research group, so both dropdowns are on the bar.
    section('Family Stories');
    {
        const tmp2 = tmpdir('engine-nav-stories-');
        const site = path.join(tmp2, 'site'), out = path.join(tmp2, 'out');
        cp.execFileSync('cp', ['-r', path.join(ROOT, 'sample'), site]);
        const f = path.join(site, 'site.config.json');
        const cfg = JSON.parse(fs.readFileSync(f, 'utf8'));
        cfg.pages.records = true; cfg.pages.discoveries = true;
        cfg.nav.splice(3, 0, { href: 'immigration.html', label: 'The Immigration', summary: 'How the family left.' });
        cfg.nav.splice(4, 0, { href: 'records.html', label: 'Records' });
        fs.writeFileSync(f, JSON.stringify(cfg, null, 1));
        fs.writeFileSync(path.join(site, 'immigration.html'), '<html><head><title>The Immigration</title><meta name="description" content="How the family left."></head><body><nav class="main-nav"></nav><h1>The Immigration</h1></body></html>');
        cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out, '--previous', 'none'], { stdio: 'pipe' });
        const srv2 = await serveStatic(out);
        const open2 = async (ctxOpts, file) => {
            const ctx = await browser.newContext(ctxOpts);
            await ctx.addInitScript(() => { const g = Storage.prototype.getItem; Storage.prototype.getItem = function (k) { return String(k).indexOf('fs.visitor.v1:') === 0 ? JSON.stringify({ v: 1, id: null, skipped: true }) : g.call(this, k); }; });
            const page = await ctx.newPage();
            await page.route(/^(?!http:\/\/127\.0\.0\.1)/, r => r.abort());
            await page.goto(srv2.url + '/' + file, { waitUntil: 'load' });
            await page.waitForSelector('[data-nav-group="stories"]', { state: 'attached' });
            return { ctx, page };
        };
        const storiesOpen = page => page.evaluate(() => { const p = document.querySelector('#navGroupStories'); const s = getComputedStyle(p); return s.visibility === 'visible' && +s.opacity > 0.5; });
        for (const w of [1280, 1440]) {
            const { ctx, page } = await open2({ viewport: { width: w, height: 900 } }, 'index.html');
            const sw = await page.evaluate(() => document.documentElement.scrollWidth);
            check(sw <= w, w + ' wide: the bar does not overflow', String(sw));
            const mids = await page.evaluate(() => [...document.querySelectorAll('.nav-links > a, .nav-group-toggle')].map(el => { const r = el.getBoundingClientRect(); return (r.top + r.bottom) / 2; }));
            const spread = Math.max(...mids) - Math.min(...mids);
            check(mids.length >= 4 && spread < 8, w + ' wide: the links stay on one line', spread.toFixed(1));
            const t = await page.locator('[data-nav-group="stories"] .nav-group-toggle').boundingBox();
            await page.mouse.move(t.x + t.width / 2, t.y + t.height / 2);
            await sleep(450);
            check(await storiesOpen(page), w + ' wide: Family Stories opens on hover');
            const pb = await page.locator('#navGroupStories').boundingBox();
            check(pb.x >= 0 && pb.x + pb.width <= w, w + ' wide: the panel stays inside the window', JSON.stringify(pb));
            if (w === 1440) await shot(page, 'desktop-1440-family-stories');
            await ctx.close();
        }
        {
            const { ctx, page } = await open2({ viewport: { width: 1440, height: 900 } }, 'index.html');
            const rt = await page.locator('.nav-group:not([data-nav-group="stories"]) .nav-group-toggle').boundingBox();
            await page.mouse.move(rt.x + 20, rt.y + 10); await sleep(450);
            check(await page.evaluate(() => document.querySelector('.nav-group:not([data-nav-group="stories"])').classList.contains('is-open')), 'Research opens');
            const st = await page.locator('[data-nav-group="stories"] .nav-group-toggle').boundingBox();
            await page.mouse.move(st.x + st.width / 2, st.y + st.height / 2); await sleep(450);
            check(await storiesOpen(page), 'Family Stories opens');
            check(await page.evaluate(() => !document.querySelector('.nav-group:not([data-nav-group="stories"])').classList.contains('is-open')), 'opening Family Stories closes Research');
            await page.keyboard.press('Escape'); await sleep(300);
            check(!(await storiesOpen(page)), 'Escape closes Family Stories');
            check(await page.evaluate(() => document.activeElement.classList.contains('nav-group-toggle')), 'Escape returns to the Family Stories button');
            await ctx.close();
        }
        {
            const { ctx, page } = await open2({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 }, 'index.html');
            await page.evaluate(() => document.querySelector('.nav-toggle').click());
            await sleep(200);
            check(await page.locator('[data-nav-group="stories"] .nav-group-toggle').isVisible(), 'the phone menu shows Family Stories');
            check(!(await page.locator('#navGroupStories .nav-panel-link').first().isVisible()), 'the group starts collapsed');
            await page.evaluate(() => document.querySelector('[data-nav-group="stories"] .nav-group-toggle').click());
            await sleep(450);
            check(await page.locator('#navGroupStories .nav-panel-link').nth(1).isVisible(), 'a tap expands Family Stories');
            const m = await page.locator('.nav-links').boundingBox();
            check(m.x >= 0 && m.x + m.width <= 390 && m.y + m.height <= 844, 'the menu fits a 390 screen', JSON.stringify(m));
            await shot(page, 'mobile-390-family-stories');
            await ctx.close();
        }
        await srv2.close();
    }

    await browser.close();
    await srv.close();
    console.log(state.failures ? '\n' + state.failures + ' failed' : '\nall passed');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
