/* The archival media viewer in a browser, against a made-up site built from the sample family (tests/media_fixtures.py).
 *
 *   node tests/check-media.js                builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-media.js      also saves screenshots
 *
 * Opens the viewer from the tree, the map, the timeline, a Markdown story and a page of the site's own, and checks the
 * highlights (only verified ones, the toggle, that a box stays on its words at every zoom and after a pan), zoom at the
 * pointer, that panning cannot lose the picture, previous and next, the count, the keys, a swipe, the panel, Escape,
 * a phone, less motion, German, and that a living person is shown by name only. Then the Highlights choice itself:
 * saved with the site's visitor settings, kept across next and previous, a reload and another page, the H key, the
 * words On and Off on a phone, the marker and gold looks, a heritage style's own colours, the row on the Settings page
 * (the same value), a site whose owner has switched highlights off, and that a thumbnail, a crop and a printed page
 * never carry a box. Nothing off the machine is reached.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const PAGE = '/archive.html', LARGE = 'images/records/census-1881-leeds-large.png';

function run(args) { cp.execFileSync('python3', args, { stdio: 'pipe' }); }
function site(tmp, name, flags, previous, tweak) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    run([path.join(H.ROOT, 'tests', 'media_fixtures.py'), src].concat(flags));
    const cfgPath = path.join(src, 'site.config.json'), cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    cfg.pages.discoveries = true;
    cfg.language = { default: 'en', available: ['en', 'de'] };
    if (tweak) tweak(cfg, src);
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
    const sites = { on: site(tmp, 'on', [], path.join(tmp, 'before')), off: site(tmp, 'off', ['--off'], path.join(tmp, 'before')),
        gold: site(tmp, 'gold', [], null, cfg => { cfg.media.highlightStyle = 'gold'; }),
        none: site(tmp, 'none', [], null, cfg => { cfg.media.highlights = false; }) };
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
        // the toggle, remembered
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
        check(await page.locator('.mv-finding-text').count() === 1 && await page.locator('.mv-finding-orig').count() === 0, 'a finding with no translation shows its words once, as written');
        await shot(page, 'viewer-finding');
        // a finding with a translation: the translation first, then the words as written
        await page.click('[data-finding="h-thomas"]'); await page.waitForTimeout(450);
        const both = await page.evaluate(() => Array.from(document.querySelectorAll('.mv-finding-text')).map(p => p.innerText.trim()));
        check(both.length === 2 && both[0] === 'Thomas Hartley, head of the household, aged 30, a wool merchant' && /^AS WRITTEN:\s+Thomas Hartley, head, 30, wool merchant$/i.test(both[1]), 'a finding with a translation shows the translation first and the words as written under it', JSON.stringify(both));
        await shot(page, 'viewer-finding-translation');
        await page.click('[data-finding="h-mary"]'); await page.waitForTimeout(450);
        // the Highlights button floats over the bottom right corner of the picture, not in the tools
        const place = await page.evaluate(() => { const b = document.querySelector('.mv-hl-toggle').getBoundingClientRect(), s = document.querySelector('.mv-stage').getBoundingClientRect(); return { inStage: !!document.querySelector('.mv-stage .mv-hl-toggle'), inTools: !!document.querySelector('.mv-tools .mv-hl-toggle'), right: s.right - b.right, bottom: s.bottom - b.bottom, h: b.height }; });
        check(place.inStage && !place.inTools && place.right >= 8 && place.right <= 24 && place.bottom >= 8 && place.bottom <= 24 && place.h >= 44, 'the Highlights button floats over the bottom right corner of the picture', JSON.stringify(place));
        const before = await page.evaluate(() => document.querySelector('.mv-count').textContent);
        await page.dblclick('.mv-hl-toggle'); await page.waitForTimeout(350);
        check(await page.evaluate(() => document.querySelector('.mv-count').textContent) === before && await page.locator('.mv-hl-toggle').getAttribute('aria-pressed') === 'true', 'pressing it twice neither zooms nor turns the page, and leaves it as it was');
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

    // ---------------------------------------------------------------------------------------------
    section('The Highlights choice: one value for the site, kept');
    {
        const page = await open('on', PAGE);
        const state = () => page.evaluate(() => ({ cls: document.documentElement.classList.contains('fse-hl-off'), on: FamilyHighlights.on(), pref: window.FamilyPrefs && FamilyPrefs.get('highlights'),
            stored: localStorage.getItem('fse-prefs.v1:' + FamilyPrefs.root), old: sessionStorage.getItem('fse-media-highlights'),
            inline: Array.from(document.querySelectorAll('svg.mv-inline')).filter(x => getComputedStyle(x).display !== 'none').length }));
        const btn = () => page.evaluate(() => { const b = document.querySelector('.mv-hl-toggle'); return { pressed: b.getAttribute('aria-pressed'), word: b.querySelector('.mv-hl-word').textContent, state: b.querySelector('.mv-hl-state').textContent,
            stateHidden: b.querySelector('.mv-hl-state').getAttribute('aria-hidden'), keys: b.getAttribute('aria-keyshortcuts'), boxes: getComputedStyle(document.querySelector('.mv-hl')).display !== 'none', live: document.querySelector('.mv-live').textContent }; });
        let s = await state();
        check(s.on && !s.cls && s.pref === 'on' && s.stored === null && s.inline === 1, 'on by default: nothing saved, the box drawn on the picture in the page', JSON.stringify(s));
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        let b = await btn();
        check(b.pressed === 'true' && b.word === 'Highlights' && b.state === 'On' && b.stateHidden === 'true' && b.keys === 'h' && b.boxes && b.live === '', 'the button says Highlights and On, is pressed, and names its key', JSON.stringify(b));
        const live = await page.evaluate(() => { const l = document.querySelector('.mv-live'); return { role: l.getAttribute('role'), live: l.getAttribute('aria-live') }; });
        check(live.role === 'status' && live.live === 'polite', 'a quiet live region is there for the change', JSON.stringify(live));
        await page.click('.mv-hl-toggle');
        b = await btn(); s = await state();
        check(b.pressed === 'false' && b.state === 'Off' && !b.boxes && b.live === 'Highlights off', 'off: the button says Off, the boxes go, and "Highlights off" is announced', JSON.stringify(b));
        check(!s.on && s.cls && s.pref === 'off' && JSON.parse(s.stored).highlights === 'off' && s.old === null && s.inline === 0, 'the choice is in the site\'s visitor settings (not the session), and the box on the page is gone too', JSON.stringify(s));
        check(await page.locator('[data-finding]').count() === 2, 'the findings list is still there with the boxes off');
        // next and previous
        await page.click('.mv-next'); await waitImg(page);
        await page.click('.mv-prev'); await waitImg(page); await page.waitForTimeout(200);
        b = await btn();
        check(b.pressed === 'false' && !b.boxes && await page.locator('.mv-count').innerText() === '1 of 3', 'next and back again: still off', JSON.stringify(b));
        // a reload
        await page.keyboard.press('Escape');
        await page.reload({ waitUntil: 'load' }); await page.waitForTimeout(500);
        s = await state();
        check(!s.on && s.cls && s.inline === 0, 'after a reload: still off, no box on the page', JSON.stringify(s));
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(200);
        b = await btn();
        check(b.pressed === 'false' && b.state === 'Off' && !b.boxes, 'and the viewer opens with them off', JSON.stringify(b));
        // the H key
        await page.keyboard.press('h'); b = await btn();
        check(b.pressed === 'true' && b.boxes && b.live === 'Highlights on', 'H turns them on, and says so', JSON.stringify(b));
        await page.keyboard.press('Shift+H'); b = await btn();
        check(b.pressed === 'false' && !b.boxes && b.live === 'Highlights off', 'H again (a capital too) turns them off');
        await page.keyboard.press('Control+h'); b = await btn();
        check(b.pressed === 'false', 'Control and H is left to the browser');
        await page.keyboard.press('h');
        // the selected region has the thicker line
        await page.click('[data-finding="h-thomas"]'); await page.waitForTimeout(450);
        const widths = await page.evaluate(() => ({ sel: parseFloat(getComputedStyle(document.querySelector('.mv-box.is-selected rect')).strokeWidth), other: parseFloat(getComputedStyle(document.querySelector('.mv-box:not(.is-selected) polygon')).strokeWidth),
            scale: getComputedStyle(document.querySelector('.mv-box rect')).vectorEffect }));
        check(widths.sel > widths.other && widths.scale === 'non-scaling-stroke', 'the chosen region has a thicker line, and no line grows with the zoom', JSON.stringify(widths));
        await page.keyboard.press('Escape');
        // where there is nothing to turn off, H does nothing
        await page.click('img[src$="passenger-list-1899.png"]'); await waitImg(page); await page.waitForTimeout(200);
        check(await page.locator('.mv-hl-toggle').isHidden(), 'a picture with no regions has no Highlights button');
        await page.keyboard.press('h');
        check((await state()).on, 'and H changes nothing there');
        await page.keyboard.press('Escape');
        await page.click('img[src$="census-1881-leeds-large-highlighted.png"]'); await waitImg(page);
        await page.keyboard.press('h');
        check((await state()).on && await page.locator('.mv-hl-toggle').isDisabled(), 'nor on a picture with the boxes in its pixels');
        const bk = await page.evaluate(() => { const b = document.querySelector('.mv-hl-toggle'); return { text: b.innerText.trim(), state: b.querySelector('.mv-hl-state').textContent, shown: getComputedStyle(b.querySelector('.mv-hl-state')).display }; });
        check(bk.text === 'Highlights' && bk.state === '' && bk.shown === 'none', 'there the switched-off button says "Highlights" and neither On nor Off', JSON.stringify(bk));
        await page.keyboard.press('Escape');
        // another page of the site, and another tab
        await page.keyboard.press('Escape');
        await page.evaluate(() => FamilyHighlights.set(false));
        await page.goto(srv.on.url + '/story-the-census.html', { waitUntil: 'load' }); await page.waitForTimeout(500);
        s = await state();
        check(!s.on && s.cls && s.inline === 0, 'on another page of the site: the same choice', JSON.stringify(s));
        const tab = await page.context().newPage();
        await tab.goto(srv.on.url + PAGE, { waitUntil: 'load' }); await tab.waitForTimeout(400);
        await tab.evaluate(() => FamilyHighlights.set(true));
        await page.waitForTimeout(300);
        s = await state();
        check(s.on && !s.cls && s.stored === null, 'turned on in another tab: this one follows, and nothing is left saved', JSON.stringify(s));
        await page.context().close();
    }
    {
        // a site with no Settings page does not load prefs.js: the viewer keeps the same key itself
        const page = await open('on', PAGE, { before: c => c.route(/\/prefs\.js/, r => r.fulfill({ contentType: 'text/javascript', body: '' })) });
        check(await page.evaluate(() => !window.FamilyPrefs && FamilyHighlights.on()), 'without prefs.js: on by default');
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page);
        await page.keyboard.press('h');
        const key = await page.evaluate(() => Object.keys(localStorage).filter(k => /^fse-prefs\.v1:/.test(k)).map(k => k + '=' + localStorage.getItem(k)));
        check(key.length === 1 && /"highlights":"off"/.test(key[0]) && await page.evaluate(() => document.documentElement.classList.contains('fse-hl-off')), 'without prefs.js: saved under the same key, and applied', JSON.stringify(key));
        await page.keyboard.press('Escape');
        await page.reload({ waitUntil: 'load' }); await page.waitForTimeout(400);
        check(await page.evaluate(() => !FamilyHighlights.on() && document.documentElement.classList.contains('fse-hl-off')), 'without prefs.js: kept across a reload');
        await page.evaluate(() => FamilyHighlights.set(true));
        check(await page.evaluate(() => Object.keys(localStorage).filter(k => /^fse-prefs\.v1:/.test(k)).length) === 0, 'without prefs.js: back to the default leaves nothing saved');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The Highlights button on a phone');
    for (const lang of ['en', 'de']) {
        const page = await open('on', PAGE, { viewport: { width: 390, height: 844 }, touch: true, lang });
        await page.tap('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        const g = () => page.evaluate(() => { const b = document.querySelector('.mv-hl-toggle'), r = b.getBoundingClientRect(), w = b.querySelector('.mv-hl-word').getBoundingClientRect(), s = b.querySelector('.mv-hl-state').getBoundingClientRect(), t = document.querySelector('.mv-tools');
            return { w: r.width, h: r.height, word: b.querySelector('.mv-hl-word').textContent, wordW: w.width, state: b.querySelector('.mv-hl-state').textContent, stateW: s.width, inside: w.left >= r.left && s.right <= r.right + 0.5, size: parseFloat(getComputedStyle(b).fontSize),
                fits: t.scrollWidth <= t.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth, rows: new Set(Array.from(t.children).filter(x => x.offsetParent).map(x => Math.round(x.getBoundingClientRect().top))).size }; });
        let v = await g();
        const words = lang === 'de' ? ['Markierungen', 'An', 'Aus'] : ['Highlights', 'On', 'Off'];
        check(v.word === words[0] && v.state === words[1] && v.wordW > 20 && v.stateW > 8 && v.size >= 12 && v.inside, lang + ': the word and its state are both shown at 390 pixels', JSON.stringify(v));
        check(v.w >= 44 && v.h >= 44, lang + ': the button is at least 44 by 44 pixels', JSON.stringify(v));
        check(v.fits && v.rows === 1, lang + ': the tools still sit on one row and nothing runs off the side', JSON.stringify(v));
        await page.tap('.mv-hl-toggle'); v = await g();
        check(v.state === words[2] && await page.locator('.mv-hl').isHidden(), lang + ': a tap turns them off and the word changes', JSON.stringify(v));
        if (lang === 'en') await shot(page, 'phone-highlights-off');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The two looks, and a heritage style\'s own colours');
    {
        const look = page => page.evaluate(() => { const r = getComputedStyle(document.querySelector('.mv-box rect')), i = getComputedStyle(document.querySelector('svg.mv-inline rect')), d = getComputedStyle(document.querySelector('.mv-hl-dot'));
            return { line: r.stroke, fill: r.fill, pageLine: i.stroke, pageFill: i.fill, dot: d.borderTopColor, gold: document.documentElement.classList.contains('fse-hl-gold'), style: FamilyHighlights.style() }; });
        const marker = await open('on', PAGE);
        await marker.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(marker); await marker.waitForTimeout(300);
        let v = await look(marker);
        check(v.style === 'marker' && !v.gold && v.line === 'rgba(204, 36, 29, 0.95)' && v.fill === 'rgba(255, 214, 51, 0.24)', 'marker, the default: a red line and a soft yellow tint in the viewer', JSON.stringify(v));
        check(v.pageLine === v.line && v.pageFill === v.fill && v.dot === v.line, 'and the same on the picture in the page and on the button', JSON.stringify(v));
        check(await marker.evaluate(() => !(window.FamilySite || {}).highlights), 'a site that sets none of the highlight settings has nothing about them in its settings file');
        // a heritage style gives its own two colours: they win
        await marker.addStyleTag({ content: ':root { --mv-hl-line: rgb(10, 80, 160); --mv-hl-fill: rgba(10, 80, 160, 0.1); }' });
        v = await look(marker);
        check(v.line === 'rgb(10, 80, 160)' && v.fill === 'rgba(10, 80, 160, 0.1)' && v.pageLine === v.line && v.pageFill === v.fill && v.dot === v.line, 'a style that sets --mv-hl-line and --mv-hl-fill is followed everywhere', JSON.stringify(v));
        await marker.context().close();
        const gold = await open('gold', PAGE);
        await gold.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(gold); await gold.waitForTimeout(300);
        v = await look(gold);
        check(v.style === 'gold' && v.gold && v.line === 'rgba(226, 190, 108, 0.95)' && v.fill === 'rgba(214, 176, 92, 0.2)' && v.pageLine === 'rgba(196, 150, 60, 0.95)' && v.pageFill === v.fill, 'gold: the colours the engine drew before, in the viewer and on the page', JSON.stringify(v));
        check(await gold.evaluate(() => FamilySite.highlights.style) === 'gold', 'and the site\'s settings file says so');
        await shot(gold, 'viewer-gold');
        await gold.context().close();
    }
    {
        // one region over another: both are drawn as a line only
        const before = c => c.route(/media-assets\.json/, async route => {
            const r = await route.fetch(), d = await r.json();
            const t = d.assets[LARGE].highlights.find(h => h.id === 'h-thomas').region;
            d.assets[LARGE].highlights.push({ id: 'h-over', label: 'A stamp over the line', region: { type: 'rect', x: t.x + t.w / 2, y: t.y - 0.01, w: 0.1, h: t.h + 0.01 } });
            await route.fulfill({ response: r, json: d });
        });
        const page = await open('on', PAGE, { before });
        const F = await page.evaluate(() => { const r = (x, y, w, h) => ({ type: 'rect', x, y, w, h }); return FamilyHighlights.overlaps([r(0.1, 0.1, 0.5, 0.05), r(0.1, 0.15, 0.5, 0.05), r(0.3, 0.12, 0.1, 0.1), r(0.8, 0.8, 0.1, 0.1), null]); });
        check(JSON.stringify(F) === '[true,true,true,false,false]', 'the rule: boxes that lie over each other overlap; ones that only share an edge do not', JSON.stringify(F));
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        const o = await page.evaluate(() => Object.fromEntries(Array.from(document.querySelectorAll('.mv-box')).map(g => [g.getAttribute('data-hl'), [g.classList.contains('is-overlap'), getComputedStyle(g.firstElementChild.nextElementSibling).fillOpacity]])));
        check(o['h-thomas'][0] && o['h-over'][0] && o['h-thomas'][1] === '0' && o['h-over'][1] === '0' && !o['h-mary'][0] && o['h-mary'][1] === '1', 'in the viewer: the two that overlap have no tint, the third keeps its own', JSON.stringify(o));
        const inl = await page.$$eval('svg.mv-inline > *', a => a.map(x => getComputedStyle(x).fillOpacity));
        check(inl.filter(x => x === '0').length === 2 && inl.filter(x => x === '1').length === 1, 'and the same on the picture in the page', JSON.stringify(inl));
        await page.click('.mv-box[data-hl="h-over"]', { position: { x: 4, y: 4 } }).catch(() => null);
        check(await page.locator('.mv-box.is-selected').count() === 1, 'a region with no tint can still be chosen by a click inside it');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('The Settings page: the same choice');
    {
        const page = await open('on', '/settings.html');
        const row = () => page.evaluate(() => ({ on: document.getElementById('stg-highlights-on').checked, off: document.getElementById('stg-highlights-off').checked, pref: FamilyPrefs.get('highlights'),
            legend: document.querySelector('[data-stg-highlights]').closest('fieldset').querySelector('legend').textContent.trim(), under: !!document.querySelector('#appearance [data-stg-highlights]') }));
        let r = await row();
        check(r.on && !r.off && r.legend === 'Highlights on records' && r.under, 'under Appearance: "Highlights on records", On chosen', JSON.stringify(r));
        await page.click('label[for="stg-highlights-off"]'); await page.waitForTimeout(150);
        r = await row();
        check(r.off && r.pref === 'off' && await page.locator('[data-stg-toast]').isVisible(), 'Off is saved at once, with "Saved"', JSON.stringify(r));
        await page.goto(srv.on.url + PAGE, { waitUntil: 'load' }); await page.waitForTimeout(500);
        check(await page.evaluate(() => !FamilyHighlights.on() && Array.from(document.querySelectorAll('svg.mv-inline')).every(x => getComputedStyle(x).display === 'none')), 'on a page of records: no box');
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(200);
        check(await page.locator('.mv-hl-toggle').getAttribute('aria-pressed') === 'false' && await page.locator('.mv-hl').isHidden(), 'and the viewer\'s button says Off');
        await page.click('.mv-hl-toggle');
        await page.keyboard.press('Escape');
        await page.goto(srv.on.url + '/settings.html', { waitUntil: 'load' }); await page.waitForTimeout(300);
        r = await row();
        check(r.on && r.pref === 'on', 'turned on in the viewer: the Settings page shows On', JSON.stringify(r));
        await page.click('label[for="stg-highlights-off"]');
        await page.click('[data-stg-reset]'); await page.click('[data-stg-reset-yes]'); await page.waitForTimeout(200);
        r = await row();
        check(r.on && r.pref === 'on' && await page.evaluate(() => !document.documentElement.classList.contains('fse-hl-off')), '"Reset all settings" puts highlights back on', JSON.stringify(r));
        await shot(page, 'settings-highlights');
        await page.context().close();
        const de = await open('on', '/settings.html', { lang: 'de' });
        const words = await de.evaluate(() => { const f = document.querySelector('[data-stg-highlights]').closest('fieldset'); return f.innerText.replace(/\s+/g, ' '); });
        check(/Markierungen auf Dokumenten/.test(words) && /\bAn\b/.test(words) && /\bAus\b/.test(words), 'German: the row speaks German', words.slice(0, 120));
        await de.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('A site whose owner has switched highlights off (media.highlights: false)');
    {
        const page = await open('none', PAGE);
        const st = await page.evaluate(() => ({ enabled: FamilyHighlights.enabled(), on: FamilyHighlights.on(), inline: document.querySelectorAll('svg.mv-inline').length, marked: document.querySelectorAll('img[data-mv="1"]').length }));
        check(st.enabled === false && st.on === false && st.inline === 0 && st.marked > 3, 'on the page: the pictures still open in the viewer, and none has a box', JSON.stringify(st));
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        check(await page.locator('.mv-box').count() === 0 && await page.locator('.mv-hl-toggle').isHidden(), 'in the viewer: no box and no Highlights button');
        check(await page.locator('[data-finding]').count() === 2, 'the findings are still listed in words');
        await page.keyboard.press('h');
        check(await page.locator('.mv-box').count() === 0 && await page.evaluate(() => FamilyPrefs.get('highlights')) === 'on', 'H does nothing');
        await page.click('[data-finding="h-thomas"]'); await page.waitForTimeout(450);
        const z = await page.evaluate(() => { const s = FamilyMediaViewer._state(), st = document.querySelector('.mv-stage').getBoundingClientRect(), i = document.getElementById('lbImg').getBoundingClientRect();
            // the middle of the line (the fixture's box on line 5), as the picture now sits, against the middle of the stage
            const mid = i.left + (170 + 1330 / 2) / 2000 * i.width;
            return { zoomed: s.s > s.fit + 1e-6, mid: Math.abs(mid - (st.left + st.width / 2)), pressed: document.querySelector('[data-finding="h-thomas"]').getAttribute('aria-pressed'), boxes: document.querySelectorAll('.mv-box').length, text: (document.querySelector('.mv-finding-text') || {}).textContent || '' }; });
        check(z.zoomed && z.mid < 30 && z.pressed === 'true' && z.boxes === 0 && /Thomas Hartley, head/.test(z.text), 'choosing a finding still goes to the passage and shows its words, with no box', JSON.stringify(z));
        await page.keyboard.press('Escape');
        await page.click('img[src$="census-1881-leeds-large-highlighted.png"]'); await waitImg(page);
        check(await page.locator('.mv-hl-toggle').isHidden() && await page.locator('.mv-note').isVisible(), 'a picture with boxes in its pixels: the note says so, and there is no button');
        await page.keyboard.press('Escape');
        await page.goto(srv.none.url + '/settings.html', { waitUntil: 'load' }); await page.waitForTimeout(300);
        check(await page.locator('[name="highlights"]').count() === 0 && await page.locator('[name="textSize"]').count() === 3, 'the Settings page has no row for them, and works as before');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Thumbnails stay clean: a box only on the whole record itself');
    {
        const drawn = page => page.evaluate(() => Array.from(document.querySelectorAll('svg.mv-inline')).filter(x => getComputedStyle(x).display !== 'none').length);
        const withRegions = (page, sel) => page.evaluate(async sel => { let n = 0; for (const i of document.querySelectorAll(sel)) { const a = await FamilyMediaViewer.asset(i.getAttribute('src')), b = i.closest('a') ? await FamilyMediaViewer.asset(i.closest('a').getAttribute('href')) : null; if ([a, b].some(x => x && (x.highlights || []).length)) n++; } return n; }, sel);
        // a page of the site's own: every way the engine shows a small picture, each of the record that has regions
        const page = await open('on', PAGE);
        check(await drawn(page) === 1, 'the record shown whole on the page has its boxes');
        await page.evaluate(([large, small]) => {
            const add = (id, html) => { const d = document.createElement('div'); d.id = id; d.innerHTML = html; document.querySelector('main').appendChild(d); };
            add('t-timeline', '<a class="tl-thumb-link" href="' + large + '"><img class="tl-thumb" style="width:96px;height:96px;object-fit:cover" src="' + large + '" alt="a timeline thumb"></a>');
            add('t-map', '<div class="fm"><figure class="pn-hero pn-hero--record"><a class="record-link" href="' + large + '"><img src="' + large + '" alt="a map panel" style="width:100%"></a></figure><a class="record-link ev-crop" href="' + large + '"><img src="' + large + '" alt="a crop on the map" style="height:56px"></a></div>');
            add('t-preview', '<div class="sp-card"><span class="sp-thumb"><img src="' + large + '" alt=""></span></div><div class="sp-drawer"><div class="sp-d-img"><img src="' + large + '" alt="the source preview" style="max-width:100%"></div></div>');
            add('t-occupation', '<div class="occ-pop"><div class="occ-imgwrap"><img src="' + large + '" alt="evidence of an occupation" style="width:300px"></div></div>');
            add('t-marked', '<div data-mv-clean><figure class="record"><img src="' + large + '" alt="marked clean by the site" style="width:300px"></figure></div>');
            add('t-thumb', '<figure class="record"><a href="' + large + '"><img src="' + small + '" alt="the thumb of the record, linking to it"></a></figure>');
            add('t-cropped', '<figure class="record"><img src="' + large + '" alt="the record, cropped by the page" style="width:300px;height:90px;object-fit:cover"></figure>');
            add('t-boxed', '<figure class="record"><img src="' + large + '" alt="the record, letterboxed by the page" style="width:300px;height:300px;object-fit:contain"></figure>');
        }, [LARGE, 'images/records/census-1881-leeds.png']);
        await page.waitForFunction(() => Array.from(document.querySelectorAll('main div[id^="t-"] img')).every(i => i.hasAttribute('data-mv') && i.complete && i.naturalWidth), null, { timeout: 8000 });
        await page.waitForTimeout(400);
        const opens = await page.$$eval('main div[id^="t-"] img', a => a.filter(i => i.getAttribute('data-mv') === '1').length);
        check(opens >= 8, 'each of them still opens in the viewer', String(opens));
        check(await withRegions(page, 'main div[id^="t-"] img') >= 9, 'and each is a picture of the record that has regions');
        check(await drawn(page) === 1, 'a timeline thumb, a map panel, a crop, the source preview, an occupation\'s evidence, a marked container, a thumb, and a picture the page crops or letterboxes: none has a box', String(await drawn(page)));
        // the same record shown whole a second time does get its boxes, sitting on the picture
        await page.evaluate(large => { const d = document.createElement('figure'); d.className = 'record'; d.id = 't-whole'; d.innerHTML = '<img src="' + large + '" alt="the record again, whole" style="width:400px">'; document.querySelector('main').appendChild(d); }, LARGE);
        await page.waitForFunction(() => { const i = document.querySelector('#t-whole img'); return i.hasAttribute('data-mv') && i.complete; }); await page.waitForTimeout(400);
        const two = await page.evaluate(() => { const i = document.querySelector('#t-whole img').getBoundingClientRect(); return Array.from(document.querySelectorAll('svg.mv-inline')).filter(x => getComputedStyle(x).display !== 'none').map(x => x.getBoundingClientRect()).filter(r => Math.abs(r.left - i.left) < 1 && Math.abs(r.top - i.top) < 1 && Math.abs(r.width - i.width) < 1 && Math.abs(r.height - i.height) < 1).length; });
        check(await drawn(page) === 2 && two === 1, 'shown whole a second time, it has its boxes, laid exactly over the picture', JSON.stringify([await drawn(page), two]));
        // paper
        await page.emulateMedia({ media: 'print' });
        check(await page.evaluate(() => getComputedStyle(document.querySelector('.mv-inline-layer')).display) === 'none', 'printed, a page has no boxes');
        await page.emulateMedia({ media: 'screen' });
        // the viewer: the filmstrip is thumbnails, and "Open the full scan" is the file itself
        await page.click('img[src$="census-1881-leeds-large.png"]'); await waitImg(page); await page.waitForTimeout(300);
        const v = await page.evaluate(() => ({ strip: document.querySelectorAll('.mv-strip img').length, stripBoxes: document.querySelectorAll('.mv-strip svg, .mv-strip .mv-box').length, ph: document.querySelectorAll('.mv-stage > svg').length,
            scan: Array.from(document.querySelectorAll('.mv-links a')).map(a => a.getAttribute('href')).pop(), stripNever: Array.from(document.querySelectorAll('.mv-strip img')).every(i => !i.hasAttribute('data-mv') || i.getAttribute('data-mv') === '0') }));
        check(v.strip === 3 && v.stripBoxes === 0 && v.stripNever && v.ph === 0, 'the viewer\'s filmstrip is plain pictures', JSON.stringify(v));
        check(new URL(v.scan, 'http://x/').pathname === '/' + LARGE, '"Open the full scan" is the clean file itself', v.scan);
        await page.context().close();

        // the real pages: the Discovery Timeline, the map and the family tree
        const tl = await open('on', '/discoveries.html');
        const thumbs = await tl.locator('a.tl-thumb-link img').count();
        check(thumbs > 0 && await withRegions(tl, 'a.tl-thumb-link img') > 0 && await drawn(tl) === 0, 'the Discovery Timeline: its thumbs include the record with regions, and none has a box', JSON.stringify([thumbs, await drawn(tl)]));
        await tl.context().close();
        const map = await open('on', '/map.html');
        await map.waitForFunction(() => window.FM && FM.openPlace && FM.DATA && FM.map, null, { timeout: 25000 });
        await map.waitForTimeout(800);
        const seen = await map.evaluate(async () => { let n = 0; for (const p of Object.values(FM.DATA.places || {})) { FM.openPlace(p.id, { push: false }); await new Promise(r => setTimeout(r, 250)); n += document.querySelectorAll('#panelBody img[data-mv="1"]').length; } return n; });
        check(seen > 0 && await drawn(map) === 0, 'the map: every place opened, its panels have pictures that open in the viewer, and none has a box', JSON.stringify([seen, await drawn(map)]));
        await map.context().close();
        const tree = await open('on', '/family-tree.html#/person/thomas-hartley');
        await tree.waitForFunction(() => window.__tree && __tree.S && __tree.S.sel === 'thomas-hartley', null, { timeout: 15000 });
        await tree.waitForTimeout(600);
        check(await tree.locator('img').count() > 0 && await drawn(tree) === 0 && await tree.locator('img[data-mv="1"]').count() === 0, 'the family tree: cards, portraits and the profile\'s pictures are left alone');
        await tree.context().close();
    }

    check(external.length === 0, 'nothing off the machine was requested', external.slice(0, 3).join(' '));
    check(errors.length === 0, 'no script errors', errors.slice(0, 3).join(' | '));
    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    console.log(H.state.failures ? '\n' + H.state.failures + ' failed' : '\nall passed');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
