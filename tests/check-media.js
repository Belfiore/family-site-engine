/* The archival media viewer in a browser, against a made-up site built from the sample family (tests/media_fixtures.py).
 *
 *   node tests/check-media.js                builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-media.js      also saves screenshots
 *
 * Opens the viewer from the tree, the map, the timeline, a Markdown story and a page of the site's own, and checks the
 * highlights (only verified ones, the toggle, that a box stays on its words at every zoom and after a pan), zoom at the
 * pointer, that panning cannot lose the picture, previous and next, the count, the keys, a swipe, the panel, Escape,
 * a phone, less motion, German, and that a living person is shown by name only. Nothing off the machine is reached.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const PAGE = '/archive.html', LARGE = 'images/records/census-1881-leeds-large.png';

function run(args) { cp.execFileSync('python3', args, { stdio: 'pipe' }); }
function site(tmp, name, flags, previous) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    run([path.join(H.ROOT, 'tests', 'media_fixtures.py'), src].concat(flags));
    const cfgPath = path.join(src, 'site.config.json'), cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    cfg.pages.discoveries = true;
    cfg.language = { default: 'en', available: ['en', 'de'] };
    fs.writeFileSync(cfgPath, JSON.stringify(cfg, null, 1));
    run([path.join(H.ROOT, 'build', 'build_site.py'), '--site', src, '--out', out, '--previous', previous || 'none', '--now', '2026-12-01T00:00:00Z']);
    return out;
}

(async () => {
    const tmp = H.tmpdir('engine-media-');
    // a first publication of the plain sample, so the second one has new finds with pictures on its timeline
    const beforeSrc = path.join(tmp, 'before-src');
    fs.cpSync(path.join(H.ROOT, 'sample'), beforeSrc, { recursive: true });
    const bc = JSON.parse(fs.readFileSync(path.join(beforeSrc, 'site.config.json'), 'utf8')); bc.pages.discoveries = true;
    fs.writeFileSync(path.join(beforeSrc, 'site.config.json'), JSON.stringify(bc));
    run([path.join(H.ROOT, 'build', 'build_site.py'), '--site', beforeSrc, '--out', path.join(tmp, 'before'), '--previous', 'none', '--now', '2026-11-01T00:00:00Z']);
    const sites = { on: site(tmp, 'on', [], path.join(tmp, 'before')), off: site(tmp, 'off', ['--off'], path.join(tmp, 'before')) };
    const srv = {};
    for (const k of Object.keys(sites)) srv[k] = await H.serveStatic(sites[k]);
    const browser = await chromium.launch();
    const external = [], errors = [];
    async function open(key, p, opts) {
        opts = opts || {};
        const c = await browser.newContext({ viewport: opts.viewport || { width: 1440, height: 900 }, reducedMotion: opts.reduced ? 'reduce' : 'no-preference', hasTouch: !!opts.touch });
        // the map's tile style and a ctrl-click to the outside archive are asked for (and refused here); nothing else may be
        c.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|data:|blob:|https:\/\/tiles\.openfreemap\.org\/|https:\/\/example\.org\/archive\/)/.test(r.url())) external.push(r.url()); });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        if (opts.lang) await c.addInitScript(v => { try { localStorage.setItem('fse-language', v); } catch (e) { /* none */ } }, opts.lang);
        if (opts.before) await opts.before(c);
        const page = await c.newPage();
        page.on('pageerror', e => errors.push(key + p + ': ' + e.message));
        await page.goto(srv[key].url + p, { waitUntil: 'load' });
        await page.waitForTimeout(500);
        return page;
    }
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png') }); };
    const isOpen = page => page.evaluate(() => !!window.FamilyMediaViewer && FamilyMediaViewer.isOpen());
    const waitImg = page => page.waitForFunction(() => { const i = document.getElementById('lbImg'); return i && i.complete && i.naturalWidth > 0 && !document.querySelector('.mv-stage.is-loading'); }, null, { timeout: 8000 });
    // where a highlight box is drawn, and where the data says it should be, both in screen pixels
    const boxCheck = page => page.evaluate(() => {
        const img = document.getElementById('lbImg').getBoundingClientRect();
        const g = document.querySelector('.mv-box[data-hl="h-thomas"] rect').getBoundingClientRect();
        const want = { x: img.left + 0.085 * img.width, y: img.top + (140 + 4 * 38 - 30) / 1300 * img.height, w: 1330 / 2000 * img.width, h: 34 / 1300 * img.height };
        return { drawn: { x: g.left, y: g.top, w: g.width, h: g.height }, want, off: Math.max(Math.abs(g.left - want.x), Math.abs(g.top - want.y), Math.abs(g.width - want.w), Math.abs(g.height - want.h)) };
    });

    // ---------------------------------------------------------------------------------------------
    section('A page of the site\'s own: which pictures are archival');
    {
        const page = await open('on', PAGE);
        const marks = await page.$$eval('img', a => Object.fromEntries(a.map(i => [i.getAttribute('src').split('/').pop(), (i.getAttribute('data-mv') || '') + (i.getAttribute('data-mv-needs') ? '+needs' : '')])));
        check(marks['census-1881-leeds-large.png'] === '1' && marks['passenger-list-1899.png'] === '1' && marks['marriage-1874.png'] === '1', 'figure.record, .document-image and a.record-link open in the viewer', JSON.stringify(marks));
        check(marks['census-1881-leeds.png'] === '1', 'a picture in no pattern opens when its file is in the data');
        check(marks['edith-clarke-unknown.png'] === '1+needs', 'a picture the data does not know still opens, marked as needing data');
        check(marks['thomas-hartley.png'] === '0' && marks['icon.png'] === '0' && marks['arthur-hartley.png'] === '0', 'data-archival="false", an icon and a link to another page are left alone');
        // no change of layout: every picture sits where it sits with the viewer off
        const boxes = p => p.$$eval('main img', a => a.map(i => { const r = i.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y + scrollY), Math.round(r.width), Math.round(r.height)].join(','); }));
        const off = await open('off', PAGE);
        const a = await boxes(page), b = await boxes(off);
        check(JSON.stringify(a) === JSON.stringify(b), 'the pictures are where they were with the viewer off (no change of layout)', JSON.stringify([a.slice(0, 3), b.slice(0, 3)]));
        await off.context().close();
        await page.hover('img[src$="census-1881-leeds-large.png"]'); await page.waitForTimeout(400);
        check(await page.locator('.mv-tip.is-on .mv-mag').isVisible(), 'hovering shows the magnifier');
        check(/1881 census, Leeds \(made up\)/.test(await page.locator('.mv-tip-text').innerText()) && /Park Row/.test(await page.locator('.mv-tip-text').innerText()), 'and the caption and the source');
        check(await page.locator('main svg.mv-inline, .mv-inline-layer svg').count() === 1, 'verified highlights show on the picture in the page too');
        await shot(page, 'page-hover');
        // a plain click opens the viewer, not the outside archive
        const before = page.url();
        await page.click('img[src$="census-1881-leeds-large.png"]');
        await page.waitForTimeout(300);
        check(await isOpen(page) && page.url() === before, 'a plain click on a picture that links to an outside archive opens the viewer and stays');
        await waitImg(page);
        check(await page.locator('#lbOpen').getAttribute('href') === 'https://example.org/archive/census-1881' && /Open the original record/.test(await page.locator('#lbOpen').innerText()), 'the outside archive is "Open the original record"');
        await page.keyboard.press('Escape');
        await page.click('img[src$="census-1881-leeds-large.png"]', { modifiers: ['Control'] });
        await page.waitForTimeout(300);
        check(!(await isOpen(page)), 'a ctrl-click keeps its normal meaning');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Highlights, zoom and pan');
    {
        const page = await open('on', PAGE);
        await page.evaluate(() => window.scrollTo(0, 120));
        const y0 = await page.evaluate(() => scrollY);
        await page.click('img[src$="census-1881-leeds-large.png"]');
        await waitImg(page); await page.waitForTimeout(300);
        check(await page.locator('.mv-box').count() === 2, 'two verified highlights are drawn; unchecked, disputed and the living person\'s are not', String(await page.locator('.mv-box').count()));
        check(await page.locator('.mv-count').innerText() === '1 of 3', 'the count says 1 of 3 (the pictures of that section)', await page.locator('.mv-count').innerText());
        let b = await boxCheck(page);
        check(b.off < 1.5, 'a box sits on its words at fit', JSON.stringify(b));
        await shot(page, 'viewer-highlights-on');
        // zoom at the pointer: the point under the pointer stays under it
        const st = await page.locator('.mv-stage').boundingBox();
        const px = st.x + st.width * 0.3, py = st.y + st.height * 0.4;
        const at = await page.evaluate(([x, y]) => { const r = document.getElementById('lbImg').getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; }, [px, py]);
        await page.mouse.move(px, py);
        for (let i = 0; i < 4; i++) { await page.mouse.wheel(0, -120); await page.waitForTimeout(60); }
        const at2 = await page.evaluate(([x, y]) => { const r = document.getElementById('lbImg').getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; }, [px, py]);
        check(Math.abs(at[0] - at2[0]) < 0.01 && Math.abs(at[1] - at2[1]) < 0.01, 'the wheel zooms toward the pointer', JSON.stringify([at, at2]));
        for (const k of [2, 4]) {
            await page.evaluate(k => { const s = FamilyMediaViewer._state(); const z = document.querySelector('.mv-fit'); z.click(); }, k);
            await page.waitForTimeout(400);
            const target = await page.evaluate(k => FamilyMediaViewer._state().fit * k, k);
            while ((await page.evaluate(() => FamilyMediaViewer._state().s)) < target * 0.98) { await page.click('#lbIn'); await page.waitForTimeout(380); }
            b = await boxCheck(page);
            check(b.off < 1.5, 'and stays on its words at ' + k + ' times', JSON.stringify(b));
        }
        // a pan: drag, and the box goes with the picture
        await page.mouse.move(st.x + st.width / 2, st.y + st.height / 2); await page.mouse.down();
        await page.mouse.move(st.x + st.width / 2 - 180, st.y + st.height / 2 - 90, { steps: 6 }); await page.mouse.up();
        await page.waitForTimeout(100);
        b = await boxCheck(page);
        check(b.off < 1.5, 'and after a pan', JSON.stringify(b));
        // the picture cannot be lost
        await page.mouse.move(st.x + 100, st.y + 100); await page.mouse.down();
        await page.mouse.move(st.x + st.width + 2000, st.y + st.height + 2000, { steps: 8 }); await page.mouse.up();
        const vis = await page.evaluate(() => { const i = document.getElementById('lbImg').getBoundingClientRect(), s = document.querySelector('.mv-stage').getBoundingClientRect(); return Math.min(i.right, s.right) - Math.max(i.left, s.left) > 40 && Math.min(i.bottom, s.bottom) - Math.max(i.top, s.top) > 40; });
        check(vis, 'dragging far away cannot pull the picture out of view');
        // the toggle, remembered for the session
        await page.click('.mv-hl-toggle');
        check(await page.locator('.mv-hl').isHidden() && await page.locator('.mv-hl-toggle').getAttribute('aria-pressed') === 'false', 'the Highlights toggle hides them at once');
        await shot(page, 'viewer-highlights-off');
        await page.keyboard.press('Escape');
        check(await page.evaluate(() => document.activeElement && document.activeElement.getAttribute('src') === 'images/records/census-1881-leeds-large.png' || document.activeElement.closest('a') !== null) , 'Escape returns the focus to the picture');
        check(await page.evaluate(() => scrollY) === y0, 'and the page is where it was', String(await page.evaluate(() => scrollY)));
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page);
        check(await page.locator('.mv-hl-toggle').getAttribute('aria-pressed') === 'false', 'the toggle is remembered');
        await page.click('.mv-hl-toggle');
        // a finding in the panel brings its region to the middle
        await page.click('[data-finding="h-mary"]'); await page.waitForTimeout(450);
        const seen = await page.evaluate(() => { const g = document.querySelector('.mv-box[data-hl="h-mary"] polygon').getBoundingClientRect(), s = document.querySelector('.mv-stage').getBoundingClientRect(); return { inside: g.left >= s.left && g.right <= s.right && g.top >= s.top && g.bottom <= s.bottom, mid: Math.abs(g.left + g.width / 2 - (s.left + s.width / 2)), wide: g.width / s.width, sel: !!document.querySelector('.mv-box.is-selected[data-hl="h-mary"]') }; });
        check(seen.inside && seen.mid < 30 && seen.wide > 0.6 && seen.sel, 'choosing a finding brings it into view, large and marked (as near the middle as the edge of the page allows)', JSON.stringify(seen));
        check(/Mary Ann Hartley, wife, 28/.test(await page.locator('.mv-finding-text').innerText()), 'and shows what it says');
        await shot(page, 'viewer-finding');
        // previous, next, the keys, the ends
        await page.click('.mv-next'); await waitImg(page);
        check(await page.locator('.mv-count').innerText() === '2 of 3', 'Next goes to 2 of 3');
        await page.keyboard.press('ArrowRight'); await waitImg(page);
        check(await page.locator('.mv-count').innerText() === '3 of 3' && await page.locator('.mv-next').isDisabled(), 'the right arrow goes to 3 of 3, and Next stops at the end');
        await page.keyboard.press('ArrowRight'); await page.waitForTimeout(150);
        check(await page.locator('.mv-count').innerText() === '3 of 3', 'it does not wrap round');
        await page.keyboard.press('ArrowLeft'); await page.waitForTimeout(150);
        check(await page.locator('.mv-count').innerText() === '2 of 3', 'the left arrow goes back');
        // a swipe when not zoomed in
        await page.click('#lbReset'); await page.waitForTimeout(350);
        await page.mouse.move(st.x + st.width * 0.7, st.y + st.height / 2); await page.mouse.down();
        await page.mouse.move(st.x + st.width * 0.3, st.y + st.height / 2, { steps: 5 }); await page.mouse.up();
        await page.waitForTimeout(200);
        check(await page.locator('.mv-count').innerText() === '3 of 3', 'a swipe moves to the next');
        // the panel
        await page.click('.mv-panel-toggle');
        check(await page.locator('.mv-side').isHidden() && await page.locator('.mv-panel-toggle').getAttribute('aria-expanded') === 'false', 'the panel folds away');
        await page.keyboard.press('Escape');
        await page.click('img[src$="passenger-list-1899.png"]'); await waitImg(page);
        check(await page.locator('.mv-side').isHidden(), 'and stays folded the next time');
        await page.click('.mv-panel-toggle');
        await page.keyboard.press('Escape');
        // a baked image: the toggle cannot turn its boxes off
        await page.click('img[src$="census-1881-leeds-large-highlighted.png"]'); await waitImg(page);
        check(await page.locator('.mv-hl-toggle').isDisabled() && await page.locator('.mv-note').isVisible() && await page.locator('.mv-box').count() === 0, 'a picture with boxes in its pixels: the toggle is off with a note, and nothing is drawn over it');
        await page.keyboard.press('Escape');
        // a picture with no data: what the page knows, nothing more
        await page.click('img[src$="edith-clarke-unknown.png"]'); await waitImg(page);
        check(await page.locator('.mv-side .mv-row').count() === 0 && /A picture the data does not know/.test(await page.locator('.lb-title').innerText()), 'a picture with no data shows only its own words, no empty rows');
        await page.keyboard.press('Escape');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The family tree');
    for (const key of ['on', 'off']) {
        const page = await open(key, '/family-tree.html#/person/thomas-hartley');
        await page.waitForFunction(() => window.__tree && __tree.S && __tree.S.sel === 'thomas-hartley', null, { timeout: 15000 });
        await page.waitForTimeout(600);
        const before = await page.evaluate(() => ({ sel: __tree.S.sel, tx: Math.round(__tree.S.tx), ty: Math.round(__tree.S.ty), s: __tree.S.s }));
        const btn = page.locator('[data-media]').first();
        await btn.click(); await waitImg(page);
        const st = await page.evaluate(() => ({ open: !document.getElementById('lightbox').hidden, alt: document.getElementById('lbImg').alt, text: (document.querySelector('.lb-text') || {}).textContent || '' }));
        check(st.open && st.alt && /Thomas Hartley, head/.test(st.text), key + ': a document opens from the profile with its alt text and transcription (#lightbox, #lbImg, .lb-text)', JSON.stringify(st));
        const people = await page.$$eval('.mv-people li', l => l.map(x => x.textContent));
        check(people.some(t => /^Susan Hartley$/.test(t.trim())), key + ': a living person is named, with nothing more', JSON.stringify(people));
        check(people.some(t => /Thomas Hartley \d{4}/.test(t)), key + ': a person who is not living has their years');
        check(await page.locator('.mv-box').count() === (key === 'on' ? 2 : 0), key + ': verified highlights only where the site has the viewer on');
        await shot(page, 'tree-' + key);
        await page.keyboard.press('Escape');
        const after = await page.evaluate(() => ({ sel: __tree.S.sel, tx: Math.round(__tree.S.tx), ty: Math.round(__tree.S.ty), s: __tree.S.s }));
        check(JSON.stringify(before) === JSON.stringify(after), key + ': closing leaves the tree as it was (selection, pan, zoom)', JSON.stringify([before, after]));
        check(await page.evaluate(() => document.activeElement && document.activeElement.hasAttribute('data-media')), key + ': and the focus back on the document\'s button');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The map, the timeline and a story');
    {
        const page = await open('on', '/map.html');
        await page.waitForFunction(() => window.FM && FM.openPlace && FM.DATA && FM.map, null, { timeout: 25000 });
        await page.waitForTimeout(800);
        const place = await page.evaluate(() => { for (const p of Object.values(FM.DATA.places || {})) { FM.openPlace(p.id, { push: false }); if (document.querySelector('a.record-link img')) return p.id; } return null; });
        if (!place) check(false, 'a map panel with a record to open');
        else {
            await page.waitForTimeout(600);
            await page.waitForFunction(() => !FM.map.isMoving(), null, { timeout: 10000 }).catch(() => null);
            await page.waitForTimeout(300);
            const c0 = await page.evaluate(() => { const c = FM.map.getCenter(); return [c.lng.toFixed(5), c.lat.toFixed(5), FM.map.getZoom().toFixed(3)]; });
            await page.locator('a.record-link img').first().click(); await waitImg(page);
            check(await isOpen(page) && await page.locator('.record-lightbox').count() === 0, 'a record on the map opens in the viewer');
            await page.keyboard.press('Escape');
            const c1 = await page.evaluate(() => { const c = FM.map.getCenter(); return [c.lng.toFixed(5), c.lat.toFixed(5), FM.map.getZoom().toFixed(3)]; });
            check(JSON.stringify(c0) === JSON.stringify(c1), 'and closing leaves the map where it was', JSON.stringify([c0, c1]));
        }
        await page.context().close();
        const tl = await open('on', '/discoveries.html');
        const link = tl.locator('a.tl-thumb-link').first();
        if (!(await link.count())) check(false, 'a find with a picture on the timeline');
        else {
            await link.scrollIntoViewIfNeeded(); await link.click(); await waitImg(tl);
            check(await isOpen(tl) && await tl.locator('.record-lightbox').count() === 0, 'a picture on the timeline opens in the viewer');
            check(await tl.locator('[role=dialog][aria-modal=true]#lightbox').count() === 1, 'which is a modal dialog');
            await tl.keyboard.press('Escape');
            check(!(await isOpen(tl)), 'Escape closes it');
        }
        await tl.context().close();
        const story = await open('on', '/story-the-census.html');
        await story.locator('.cp-text img').first().click(); await waitImg(story);
        check(await isOpen(story) && await story.locator('.mv-count').innerText() === '1 of 2', 'a picture in a Markdown story opens with the story\'s other picture beside it');
        await story.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('A phone, less motion, German');
    {
        const page = await open('on', PAGE, { viewport: { width: 390, height: 844 }, touch: true });
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'phone: the page does not scroll sideways');
        await page.tap('img[src$="census-1881-leeds-large.png"]'); await waitImg(page);
        const g = await page.evaluate(() => { const s = document.querySelector('.mv-side').getBoundingClientRect(), st = document.querySelector('.mv-stage').getBoundingClientRect(); return { sheet: s.top >= st.bottom - 1, fits: document.documentElement.scrollWidth <= innerWidth, w: s.width }; });
        check(g.sheet && g.fits, 'phone: the details are a sheet under the picture, and nothing runs off the side', JSON.stringify(g));
        const small = await page.$$eval('.mv-root button:not([hidden]), .mv-root a.lb-btn', b => b.filter(x => x.offsetParent && (x.getBoundingClientRect().height < 43.5 || x.getBoundingClientRect().width < 43.5) && !x.closest('.mv-strip') && !x.closest('.lb-tabs')).map(x => x.className));
        check(!small.length, 'phone: every control is at least 44 pixels', JSON.stringify(small));
        await shot(page, 'phone-sheet');
        await page.context().close();
        const r = await open('on', PAGE, { reduced: true });
        await r.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(r);
        check(!(await r.locator('.mv-root.is-entering').count()), 'less motion: no fade in');
        await r.click('[data-finding="h-thomas"]');
        check(!(await r.locator('.mv-layer.is-animating').count()), 'less motion: a finding is shown at once, with no glide');
        await r.context().close();
        const de = await open('on', PAGE, { lang: 'de' });
        await de.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(de);
        const words = { hl: await de.locator('.mv-hl-toggle').innerText(), side: (await de.locator('.mv-side').innerText()).slice(0, 40), count: await de.locator('.mv-count').innerText() };
        check(/Markierungen/.test(words.hl) && /ZU DIESEM OBJEKT|Zu diesem Objekt/i.test(words.side) && /1 von 3/.test(words.count), 'German: the viewer speaks German', JSON.stringify(words));
        check(/Volkszählung 1881/.test(await de.locator('.lb-title').innerText()), 'German: the asset\'s own German title');
        await de.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The size cap: a region that covers the page is never drawn');
    {
        // the build never passes such a region on (tests/test_media.py). The browser keeps the same rule for itself, so
        // the table is changed on its way here: a region over 85% of the picture, and one with no place at all
        const before = c => c.route(/media-assets\.json/, async route => {
            const r = await route.fetch(), d = await r.json();
            d.assets[LARGE].highlights.push({ id: 'h-page', label: 'The whole page', region: { type: 'rect', x: 0.02, y: 0.02, w: 0.96, h: 0.96 } },
                { id: 'h-nowhere', label: 'No place given' }, { id: 'h-broken', label: 'Half a place', region: { type: 'rect', x: 0.1, y: 0.1 } });
            await route.fulfill({ response: r, json: d });
        });
        const page = await open('on', PAGE, { before });
        const rule = await page.evaluate(() => { const F = window.FamilyHighlights, rect = (w, h) => ({ type: 'rect', x: 0, y: 0, w: w, h: h }); return {
            limit: F.maxArea(), under: F.tooBig(rect(0.9, 0.9)), at: F.tooBig(rect(1, 0.85)), whole: F.tooBig(rect(1, 1)), poly: F.tooBig({ type: 'polygon', points: [[0, 0], [1, 0], [1, 1]] }),
            none: [F.drawable(null), F.drawable({}), F.drawable({ type: 'rect', x: 0, y: 0 }), F.drawable({ type: 'rect', x: 0.5, y: 0, w: 0.9, h: 0.1 }), F.drawable(rect(1, 1))], ok: F.drawable(rect(0.5, 0.1)) }; });
        check(rule.limit === 0.85 && !rule.under && rule.at && rule.whole && rule.poly, 'the rule: 85% of the picture or more is too large, measured by the box around the region', JSON.stringify(rule));
        check(rule.ok && rule.none.every(x => x === false), 'a region that is missing, half given, off the picture or too large is not drawable', JSON.stringify(rule.none));
        check(await page.$$eval('.mv-inline-layer svg.mv-inline > *', a => a.length) === 2, 'on the page: the two real regions, no box round the whole picture');
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        check(await page.locator('.mv-box').count() === 2 && await page.locator('.mv-box[data-hl="h-page"]').count() === 0, 'in the viewer: the same two, never the page');
        check(await page.locator('[data-finding]').count() === 2, 'and the findings list has the same two');
        await page.keyboard.press('Escape');
        // "Show the passage" for a region that is not drawn: the picture fitted, no box, no zoom forced on the visitor
        await page.evaluate(f => FamilyMediaViewer.open([{ file: f }], 0, { highlight: 'h-page' }), LARGE);
        await waitImg(page); await page.waitForTimeout(500);
        const st = await page.evaluate(() => { const s = FamilyMediaViewer._state(); return { fitted: Math.abs(s.s - s.fit) < 1e-6, sel: document.querySelectorAll('.mv-box.is-selected').length, boxes: document.querySelectorAll('.mv-box').length }; });
        check(st.fitted && st.sel === 0 && st.boxes === 2, 'asked to show a region that is too large: the picture fitted, nothing selected, no zoom', JSON.stringify(st));
        await page.keyboard.press('Escape');
        await page.evaluate(f => FamilyMediaViewer.open([{ file: f }], 0, { highlight: 'h-nowhere' }), LARGE);
        await waitImg(page); await page.waitForTimeout(500);
        check(await page.evaluate(() => { const s = FamilyMediaViewer._state(); return Math.abs(s.s - s.fit) < 1e-6 && !document.querySelector('.mv-box.is-selected'); }), 'and the same for a region with no place: never a box round everything');
        await page.context().close();
    }

    check(external.length === 0, 'nothing off the machine was requested', external.slice(0, 3).join(' '));
    check(errors.length === 0, 'no script errors', errors.slice(0, 3).join(' | '));
    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    console.log(H.state.failures ? '\n' + H.state.failures + ' failed' : '\nall passed');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
