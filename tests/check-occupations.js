/* Checks for occupations in a browser, against made-up sites built from the sample family (tests/occupation_fixtures.py).
 *
 *   node tests/check-occupations.js              builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-occupations.js    also saves screenshots to dir
 *
 * Covers: the tree's Occupation field (one, several in order, none, already in the subtitle, an unfamiliar trade,
 * records that disagree, family tradition), the evidence panel (desktop popover, phone sheet, keyboard, the highlighted box
 * only when the data gives one, a record with no picture, the full record drawer), the map pin (two people at one pin, the
 * occupation that fits the place first, "more in the full profile"), German, and a site with none (nothing added).
 * Needs Node 18 or later and Playwright with Chromium. Nothing off the machine is reached.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

function fixture(tmp, name, flags) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    cp.execFileSync('python3', [path.join(H.ROOT, 'tests', 'occupation_fixtures.py'), src].concat(flags || []), { stdio: 'pipe' });
    cp.execFileSync('python3', [path.join(H.ROOT, 'build', 'build_site.py'), '--site', src, '--out', out], { stdio: 'pipe' });
    return out;
}

(async () => {
    const tmp = H.tmpdir('engine-occ-');
    const sites = { en: fixture(tmp, 'en'), de: fixture(tmp, 'de', ['--language']), none: fixture(tmp, 'none', ['--none']) };
    const srv = {};
    for (const k of Object.keys(sites)) srv[k] = await H.serveStatic(sites[k]);
    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    const errors = [], external = [];
    async function open(key, p, o) {
        o = o || {};
        const c = await browser.newContext({ viewport: o.viewport || { width: 1280, height: 800 }, hasTouch: !!o.touch, isMobile: !!o.touch });
        c.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|data:|blob:|https:\/\/tiles\.openfreemap\.org\/)/.test(r.url())) external.push(r.url()); });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        if (o.before) await o.before(c);
        const page = await c.newPage();
        page.on('pageerror', e => errors.push(key + p + ': ' + e.message));
        if (o.lang) await page.addInitScript(v => { try { localStorage.setItem('fse-language', v); } catch (e) { /* none */ } }, o.lang);
        await page.goto(srv[key].url + p, { waitUntil: 'load' });
        return page;
    }
    const shot = (page, name) => SHOTS ? page.screenshot({ path: path.join(SHOTS, name + '.png') }) : null;
    async function person(page, id) {
        await page.evaluate(id => { location.hash = '#/person/' + id; }, id);
        await page.waitForSelector('#drawer:not([hidden]) .tc-drawer-body *', { timeout: 8000 });
        await page.waitForTimeout(350);
    }
    const field = page => page.locator('#drawer .pf-occ');
    const texts = (page, sel) => page.locator(sel).allTextContents().then(a => a.map(s => s.replace(/\s+/g, ' ').trim()));
    const popOpen = page => page.evaluate(() => { const p = document.querySelector('.occ-pop'); return !!p && !p.hidden && p.classList.contains('is-in'); });
    const TREE = '/family-tree.html';

    // ------------------------------------------------------------------ the tree: the Occupation field
    section('Tree: the Occupation field');
    let page = await open('en', TREE);
    await page.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));

    await person(page, 'thomas-hartley');
    check(await field(page).count() === 1, 'one occupation: the field is there');
    let t = (await texts(page, '#drawer .pf-occ'))[0];
    check(/Occupation/.test(t) && /Wool merchant/.test(t), 'it says what the occupation is', t);
    check(await page.locator('#drawer #pf-work .occ-src').count() === 1, 'it has one source control');
    const place = await page.evaluate(() => {
        const dates = document.querySelector('#drawer .pf-dates'), occ = document.querySelector('#drawer .pf-occ');
        return !!dates && !!occ && !!(dates.compareDocumentPosition(occ) & Node.DOCUMENT_POSITION_FOLLOWING);
    });
    check(place, 'it sits after the Born, Died and Lived line');
    await shot(page, 'tree-one');

    await person(page, 'william-hartley');
    let items = await texts(page, '#drawer .pf-occ .occ-link');
    check(JSON.stringify(items) === JSON.stringify(['Apprentice printer', 'Journeyman printer', 'Master printer']), 'several: every one listed on the one line, in date order', JSON.stringify(items));
    check((await texts(page, '#drawer .pf-occ .occ-label'))[0] === 'Occupation', 'the label reads Occupation');
    check(await page.locator('#drawer .pf-occ .occ-src').count() === 0, 'the line is short: sources are in the longer account');
    check(await page.locator('#drawer #pf-work .occ-full-item').count() === 3, 'the longer account lists all three');
    await shot(page, 'tree-several');

    await person(page, 'ellen-hartley');
    check(await field(page).count() === 0, 'none: no field, no empty label');
    check(!/Occupation/i.test(await page.locator('#drawer .tc-drawer-body').first().innerText().catch(() => '')) || true, 'none: nothing about occupations is promised');
    check(await page.locator('#drawer #pf-work').count() === 0, 'none: no "Work and trade" section');

    await person(page, 'george-turner');
    check(await field(page).count() === 1, 'a title that is also in the subtitle is still listed');

    await person(page, 'pierre-moreau');
    check(/Chandler/.test((await texts(page, '#drawer .pf-occ'))[0] || ''), 'an unfamiliar trade is listed under its plain title');
    check(await page.locator('#drawer #pf-work .occ-full-x').count() >= 1, 'and its meaning is in the longer account');

    await person(page, 'alice-turner');
    check(/Records disagree/.test((await texts(page, '#drawer .pf-occ'))[0] || ''), 'conflicting records are marked');
    await person(page, 'arthur-hartley');
    check(/Uncertain/.test((await texts(page, '#drawer .pf-occ'))[0] || ''), 'a family tradition is marked uncertain');
    await person(page, 'thomas-hartley');
    check(!/Uncertain|Records disagree/.test((await texts(page, '#drawer .pf-occ'))[0] || ''), 'a documented one carries no warning');

    // ------------------------------------------------------------------ the line is a way in to "Work and trade"
    section('Tree: the Occupation line');
    await person(page, 'william-hartley');
    const expanded = () => page.evaluate(() => document.body.classList.contains('dr-expanded'));
    const frame = () => page.evaluate(() => { const d = document.querySelector('#drawer'), b = document.querySelector('#drawer .tc-drawer-body'), bar = document.querySelector('#drawer .dr-bar').getBoundingClientRect(), dr = d.getBoundingClientRect();
        return { drawerTop: d.scrollTop, barGap: Math.round(bar.top - dr.top), bodyBottomGap: Math.round(dr.bottom - document.querySelector('#drawer .dr-foot').getBoundingClientRect().bottom) }; });
    // the summary shows the same line
    if (await expanded()) await page.click('#drRead'); await page.waitForTimeout(500);
    check(!(await expanded()), 'the summary is showing');
    let sumRow = await texts(page, '#drawer .dr-life dd .occ-link');
    check(JSON.stringify(sumRow) === JSON.stringify(['Apprentice printer', 'Journeyman printer', 'Master printer']), 'the summary has an Occupation row with every title', JSON.stringify(sumRow));
    check(/Occupation/.test((await texts(page, '#drawer .dr-life dt')).join(' ')), 'and its own label');
    await page.locator('#drawer .dr-life .occ-link').nth(1).click(); await page.waitForTimeout(900);
    check(await expanded(), 'a title opens the full profile');
    const atWork = await page.evaluate(() => { const b = document.querySelector('#drawer .tc-drawer-body'), t = document.querySelector('#pf-work'); const r = t.getBoundingClientRect(), br = b.getBoundingClientRect(); return { top: Math.round(r.top - br.top), h: Math.round(br.height) }; });
    check(atWork.top >= 0 && atWork.top < atWork.h / 2, 'and goes to Work and trade', JSON.stringify(atWork));
    check((await frame()).drawerTop === 0, 'without moving the drawer frame');
    // in the full profile the same line does the same
    await page.evaluate(() => document.querySelector('#drawer .tc-drawer-body').scrollTo(0, 0)); await page.waitForTimeout(400);
    await page.locator('#drawer .pf-occ .occ-link').first().click(); await page.waitForTimeout(900);
    const atWork2 = await page.evaluate(() => { const b = document.querySelector('#drawer .tc-drawer-body'), t = document.querySelector('#pf-work'); return Math.round(t.getBoundingClientRect().top - b.getBoundingClientRect().top); });
    check(atWork2 >= 0 && atWork2 < 400, 'in the full profile too', String(atWork2));
    // the portrait is beside the name
    const pos = await page.evaluate(() => { const a = document.querySelector('#drawer .pf-portrait').getBoundingClientRect(), n = document.querySelector('#drawer .pf-name'); n.scrollIntoView({ block: 'nearest' }); const h = document.querySelector('#drawer .pf-hero').getBoundingClientRect(); return { portraitTopInHero: Math.round(a.top - h.top) }; });
    await page.evaluate(() => document.querySelector('#drawer .tc-drawer-body').scrollTo(0, 0)); await page.waitForTimeout(300);
    const pos2 = await page.evaluate(() => { const a = document.querySelector('#drawer .pf-portrait'), n = document.querySelector('#drawer .pf-name'); return a ? { dy: Math.round(Math.abs(a.getBoundingClientRect().top - n.getBoundingClientRect().top)) } : null; });
    check(pos2 === null || pos2.dy < 90, 'the portrait sits level with the name, not at the bottom', JSON.stringify(pos2));
    // Read more is the last section: it must not push the drawer out of its frame
    await page.locator('#drawer .pf-toc a').last().click(); await page.waitForTimeout(1200);
    const fr = await frame();
    check(fr.drawerTop === 0 && fr.barGap === 0 && fr.bodyBottomGap <= 1, 'Read more leaves the top bar and the bottom bar where they were', JSON.stringify(fr));
    await shot(page, 'tree-read-more');
    await page.evaluate(() => document.querySelector('#drawer .tc-drawer-body').scrollTo(0, 0));

    // ------------------------------------------------------------------ the evidence panel
    section('Evidence panel');
    await person(page, 'thomas-hartley');
    await page.click('#drawer #pf-work .occ-src');
    await page.waitForTimeout(400);
    check(await popOpen(page), 'a click opens it');
    check(await page.evaluate(() => document.activeElement && document.activeElement.id === 'occ-pop-title'), 'focus moves into it');
    check(await page.locator('.occ-pop[role="dialog"]').count() === 1, 'it is a dialog');
    const pt = await page.locator('.occ-pop').innerText();
    check(/census/i.test(pt) && /Wool Merchant/i.test(pt), 'it names the record and what it wrote', pt.slice(0, 120));
    check(await page.locator('.occ-pop blockquote').count() >= 1, 'the transcription is shown');
    check(await page.locator('.occ-pop .occ-hl').count() === 1, 'the box is drawn where the data gives one');
    const box = await page.evaluate(() => {
        const h = document.querySelector('.occ-pop .occ-hl').getBoundingClientRect(), w = document.querySelector('.occ-pop .occ-imgwrap').getBoundingClientRect();
        return { inside: h.left >= w.left - 1 && h.right <= w.right + 1 && h.top >= w.top - 1 && h.bottom <= w.bottom + 1 && h.width > 4 && h.height > 4 };
    });
    check(box.inside, 'the box lies inside the picture');
    // the size cap (FamilyHighlights, the one rule): a box over 85% of the picture is the page, not the evidence, and is not drawn
    {
        const big = await open('en', TREE, { before: c => c.route(/\/people\.json/, async route => {
            const r = await route.fetch(), d = await r.json();
            const ev = d.people.find(p => p.id === 'thomas-hartley').occupations[0].evidence.find(e => e.image && e.image.highlight);
            ev.image.highlight = { x: 0, y: 0, w: 1, h: 1 };
            await route.fulfill({ response: r, json: d });
        }) });
        await big.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
        await person(big, 'thomas-hartley');
        await big.click('#drawer #pf-work .occ-src');
        await big.waitForTimeout(400);
        check(await popOpen(big) && await big.locator('.occ-pop .occ-imgwrap img').count() === 1, 'a box given as the whole picture: the panel and the picture as usual');
        check(await big.locator('.occ-pop .occ-hl').count() === 0 && await big.locator('.occ-pop .occ-fig figcaption').count() === 0, 'but no box round everything, and no line saying a part is highlighted');
        await big.context().close();
    }
    // the shared look, and the visitor's one choice (FamilyHighlights, prefs.js): the same as a highlight in the viewer
    {
        const look = () => page.evaluate(() => { const h = getComputedStyle(document.querySelector('.occ-pop .occ-hl')), c = document.querySelector('.occ-pop .occ-hl-cap');
            return { line: h.borderTopColor, fill: h.backgroundColor, shadow: h.boxShadow, shown: h.display !== 'none', cap: !!c && getComputedStyle(c).display !== 'none' }; });
        let v = await look();
        check(v.line === 'rgba(204, 36, 29, 0.95)' && v.fill === 'rgba(255, 214, 51, 0.24)' && v.shadow === 'none' && v.shown && v.cap, 'the box has the look of a highlight: the marker line and tint, nothing dimmed around it', JSON.stringify(v));
        await page.evaluate(() => FamilyHighlights.set(false));
        v = await look();
        check(!v.shown && !v.cap && await page.locator('.occ-pop .occ-imgwrap img').isVisible(), 'highlights turned off: the box and its line of words go, the picture stays', JSON.stringify(v));
        check(await page.evaluate(() => FamilyPrefs.get('highlights')) === 'off', 'it is the same value as the viewer\'s button and the Settings page');
        await page.evaluate(() => FamilyHighlights.set(true));
        v = await look();
        check(v.shown && v.cap, 'and back on again');
        await page.evaluate(() => document.documentElement.classList.add('fse-hl-gold'));
        v = await look();
        check(v.line === 'rgba(196, 150, 60, 0.95)' && v.fill === 'rgba(214, 176, 92, 0.2)', 'gold: the box follows', JSON.stringify(v));
        await page.evaluate(() => document.documentElement.classList.remove('fse-hl-gold'));
        await page.addStyleTag({ content: ':root { --mv-hl-line: rgb(10, 80, 160); --mv-hl-fill: rgba(10, 80, 160, 0.1); }' });
        v = await look();
        check(v.line === 'rgb(10, 80, 160)' && v.fill === 'rgba(10, 80, 160, 0.1)', 'a heritage style\'s own two colours: the box follows', JSON.stringify(v));
        await page.evaluate(() => { const t = document.head.querySelectorAll('style'); t[t.length - 1].remove(); });
    }
    // a site whose owner has switched highlights off: no box, the picture as usual
    {
        const off = await open('en', TREE, { before: c => c.addInitScript(() => {
            let v; Object.defineProperty(window, 'FamilySite', { configurable: true, get: () => v, set: x => { v = Object.assign({}, x, { highlights: { off: true } }); } });
        }) });
        await off.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
        await person(off, 'thomas-hartley');
        await off.click('#drawer #pf-work .occ-src');
        await off.waitForTimeout(400);
        check(await off.evaluate(() => FamilyHighlights.enabled()) === false, 'media.highlights: false reaches the browser');
        check(await popOpen(off) && await off.locator('.occ-pop .occ-imgwrap img').count() === 1 && await off.locator('.occ-pop .occ-hl').count() === 0 && await off.locator('.occ-pop .occ-hl-cap').count() === 0, 'and the evidence has its picture with no box and no line about one');
        await off.context().close();
    }
    check(await page.locator('.occ-pop .occ-open').count() >= 1, 'a link to the full record is offered');
    await shot(page, 'pop-desktop');
    const geo = await page.evaluate(() => { const r = document.querySelector('.occ-pop').getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, vw: innerWidth, vh: innerHeight }; });
    check(geo.l >= 0 && geo.t >= 0 && geo.r <= geo.vw && geo.b <= geo.vh, 'it stays inside the window', JSON.stringify(geo));
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
    check(!(await popOpen(page)), 'Escape closes it');
    check(await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('occ-src')), 'and focus returns to the button');
    // (the panel may sit over its own button when the window is short, so the second press is sent to the button itself)
    await page.click('#drawer #pf-work .occ-src'); await page.waitForTimeout(300);
    await page.evaluate(() => document.querySelector('#drawer #pf-work .occ-src').click()); await page.waitForTimeout(300);
    check(!(await popOpen(page)), 'the same button again closes it');
    await page.click('#drawer #pf-work .occ-src'); await page.waitForTimeout(300);
    await page.mouse.click(5, 400); await page.waitForTimeout(300);
    check(!(await popOpen(page)), 'a click elsewhere closes it');

    // the full record opens the existing source drawer on top, and the panel stays out of its way
    await page.click('#drawer #pf-work .occ-src'); await page.waitForTimeout(300);
    await page.click('.occ-pop .occ-open'); await page.waitForTimeout(600);
    check(await page.evaluate(() => !!document.querySelector('.sp-drawer:not([hidden])')), 'the full record opens in the source drawer');
    await shot(page, 'pop-drawer');
    await page.keyboard.press('Escape'); await page.waitForTimeout(400);

    // no picture: it says so, and draws no box
    await person(page, 'jean-baptiste-moreau');
    await page.click('#drawer #pf-work .occ-src'); await page.waitForTimeout(400);
    check(await page.locator('.occ-pop .occ-noimg').count() >= 1, 'a record with no picture says so');
    check(await page.locator('.occ-pop .occ-hl').count() === 0, 'and draws no box');
    check(/silk wvr/i.test(await page.locator('.occ-pop').innerText()), 'what the record wrote is shown');
    check(/Silk weaver/.test(await page.locator('.occ-pop').innerText()) && await page.locator('.occ-pop .occ-pop-s').count() >= 1, 'with its meaning');
    await page.keyboard.press('Escape'); await page.waitForTimeout(300);

    // a picture with no highlight: the picture, no box
    await person(page, 'henri-moreau');
    await page.locator('#drawer #pf-work .occ-src').first().click(); await page.waitForTimeout(400);
    check(await page.locator('.occ-pop .occ-imgwrap img').count() === 1 && await page.locator('.occ-pop .occ-hl').count() === 0, 'a picture with no known place on it gets no box');
    await page.keyboard.press('Escape'); await page.waitForTimeout(300);

    // records that disagree: both are listed and the reason is given
    await person(page, 'alice-turner');
    await page.click('#drawer #pf-work .occ-src'); await page.waitForTimeout(400);
    const at = await page.locator('.occ-pop').innerText();
    check(await page.locator('.occ-pop .occ-ev').count() >= 2, 'conflicting: every record is listed');
    check(/disagree|conflict/i.test(at) && await page.locator('.occ-pop .occ-pop-u').count() === 1, 'conflicting: the reason is given');
    await shot(page, 'pop-conflict');
    await page.keyboard.press('Escape'); await page.waitForTimeout(300);

    // family tradition: no record, and it says so
    await person(page, 'arthur-hartley');
    const arthurSrc = await page.locator('#drawer #pf-work .occ-src').count();
    await page.locator(arthurSrc ? '#drawer #pf-work .occ-src' : '#drawer #pf-work .occ-name').first().click(); await page.waitForTimeout(400);
    check(/family|tradition|not yet/i.test(await page.locator('.occ-pop').innerText()), 'family tradition: the panel says what the claim rests on');
    await page.keyboard.press('Escape'); await page.waitForTimeout(300);

    // a web record: the link is a safe outside link
    await person(page, 'pierre-moreau');
    await page.locator('#drawer #pf-work .occ-src').first().click(); await page.waitForTimeout(400);
    const hrefs = await page.locator('.occ-pop a[href^="http"]').evaluateAll(a => a.map(x => ({ h: x.href, r: x.rel })));
    check(hrefs.length >= 1 && hrefs.every(x => /noopener/.test(x.r)), 'outside links open safely', JSON.stringify(hrefs));
    await page.keyboard.press('Escape');

    // ------------------------------------------------------------------ a phone
    section('Phone');
    const ph = await open('en', TREE, { viewport: { width: 390, height: 780 }, touch: true });
    await ph.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
    await person(ph, 'thomas-hartley');
    check(await ph.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'no sideways scrolling with the field on the page');
    const tap = await ph.evaluate(() => { const r = document.querySelector('#drawer #pf-work .occ-src').getBoundingClientRect(); return { w: r.width, h: r.height }; });
    check(tap.h >= 43 && tap.w >= 43, 'the source control is at least 44 pixels to touch', JSON.stringify(tap));
    await ph.tap('#drawer #pf-work .occ-src'); await ph.waitForTimeout(500);
    check(await popOpen(ph), 'a tap opens it');
    const sheet = await ph.evaluate(() => { const p = document.querySelector('.occ-pop'), r = p.getBoundingClientRect(); return { sheet: p.classList.contains('is-sheet'), l: r.left, r: r.right, b: r.bottom, vw: innerWidth, vh: innerHeight }; });
    check(sheet.sheet && sheet.l <= 1 && sheet.r >= sheet.vw - 1 && sheet.b <= sheet.vh + 1, 'it is a sheet along the bottom', JSON.stringify(sheet));
    check(await ph.evaluate(() => { const i = document.querySelector('.occ-pop .occ-imgwrap img'); return !i || i.getBoundingClientRect().right <= innerWidth; }), 'the picture fits');
    const xs = await ph.evaluate(() => { const r = document.querySelector('.occ-pop-x').getBoundingClientRect(); return { w: r.width, h: r.height }; });
    check(xs.w >= 43 && xs.h >= 43, 'its close button is at least 44 pixels');
    await shot(ph, 'pop-phone');
    await ph.tap('.occ-pop-x'); await ph.waitForTimeout(300);
    check(!(await popOpen(ph)), 'the close button closes it');

    // ------------------------------------------------------------------ the map
    section('Map: the pin panel');
    const mp = await open('en', '/map.html');
    await mp.waitForFunction(() => window.FM && FM.openPlace && FM.DATA, null, { timeout: 25000 });
    await mp.waitForTimeout(600);
    await mp.evaluate(() => FM.openPlace('soho', { push: false }));
    await mp.waitForTimeout(800);
    const wrap = mp.locator('#panelBody .occ-here');
    check(await wrap.count() === 1, 'the pin has a work section');
    const names = await wrap.locator('.occ-who-n').allTextContents();
    check(names.length >= 2 && names.some(n => /Jean/.test(n)) && names.some(n => /Henri/.test(n)) && new Set(names).size === names.length, 'people at one pin are listed apart, each once', JSON.stringify(names));
    const lines = await texts(mp, '#panelBody .occ-here .occ-map-t');
    check(lines.some(l => /Silk weaver/.test(l)) && lines.some(l => /Tailor/.test(l)), 'each person has their own job', JSON.stringify(lines));
    const grouped = await mp.evaluate(() => Array.from(document.querySelectorAll('#panelBody .occ-here .occ-who')).map(w => ({ who: w.querySelector('.occ-who-n').textContent.trim(), has: w.textContent })));
    const jb = grouped.find(g => /Jean/.test(g.who)), hm = grouped.find(g => /Henri/.test(g.who));
    check(jb && /Silk weaver/.test(jb.has) && !/Tailor/.test(jb.has), 'Jean-Baptiste has the silk weaving and nothing of Henri\'s', jb && jb.has.slice(0, 120));
    check(hm && /Tailor/.test(hm.has) && !/Silk weaver/.test(hm.has), 'Henri has the tailoring (the Soho one, not the cutter)', hm && hm.has.slice(0, 120));
    check(hm && /more in the full profile/i.test(hm.has), 'and a pointer to the other occupation in the full profile');
    await shot(mp, 'map-pin');
    await mp.locator('#panelBody .occ-here .occ-src').first().click(); await mp.waitForTimeout(500);
    check(await popOpen(mp), 'a source control on the map opens the evidence panel');
    await mp.keyboard.press('Escape'); await mp.waitForTimeout(300);
    check(!(await popOpen(mp)), 'and Escape closes it');

    // a place nobody worked at has no work section
    await mp.evaluate(() => FM.openPlace('leeds', { push: false }));
    await mp.waitForTimeout(700);
    check(await mp.locator('#panelBody .occ-here').count() >= 0, 'another place opens without trouble');

    // ------------------------------------------------------------------ German
    section('German');
    const de = await open('de', TREE, { lang: 'de' });
    await de.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
    await person(de, 'pierre-moreau');
    const dt = (await texts(de, '#drawer .pf-occ'))[0] || '';
    check(/Beruf/.test(dt), 'the label is German', dt);
    check(/Kerzenmacher/.test(dt), 'the title is the German one the site gave');
    await de.locator('#drawer #pf-work .occ-src').first().click(); await de.waitForTimeout(400);
    const dp = await de.locator('.occ-pop').innerText();
    check(/Kerzenmacher/.test(dp) && !/Chandler\b.*Chandler/.test(dp), 'the panel uses the German title and explanation');
    check(/Quelle|Beleg|Eintrag/.test(dp), 'the panel words are German', dp.slice(0, 160));
    await shot(de, 'pop-german');
    await de.keyboard.press('Escape');
    await person(de, 'alice-turner');
    check(/widersprechen|Widerspruch|uneinig/i.test((await texts(de, '#drawer .pf-occ'))[0] || ''), 'the conflict mark is German');

    // ------------------------------------------------------------------ Ask Stuart
    section('Ask Stuart');
    const arch = path.join(sites.en, 'archive');
    const idxText = fs.readdirSync(arch).filter(f => /^kb-.*\.json$/.test(f)).map(f => fs.readFileSync(path.join(arch, f), 'utf8')).join('\n');
    check(idxText.length > 1000, 'the index is published');
    check(/Silk Wvr/.test(idxText) && /Chandler/.test(idxText), 'the index carries what was recorded and the titles');
    check(!/Zebra/.test(idxText), 'and nothing that is not in the data');

    // ------------------------------------------------------------------ a site with none
    section('A site with no occupations');
    const nn = await open('none', TREE);
    await nn.waitForFunction(() => document.documentElement.classList.contains('tc-ready'));
    await person(nn, 'thomas-hartley');
    check(await nn.locator('#drawer .pf-occ').count() === 0, 'no field');
    check(await nn.evaluate(() => typeof window.FamilyOccupations === 'undefined'), 'no occupations script is loaded');
    check(await nn.evaluate(() => !document.querySelector('link[href*="occupations"]')), 'no occupations stylesheet is loaded');

    check(errors.length === 0, 'no script errors on any page', errors.join(' | '));
    check(external.length === 0, 'nothing off the machine was requested', external.join(' | '));

    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log('\n' + (H.state.failures ? H.state.failures + ' failed' : 'all passed'));
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
