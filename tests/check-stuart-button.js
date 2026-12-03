/* The Ask Stuart button, in a browser: Stuart's portrait on the red seal, the gold edge, the question mark on hover and
 * keyboard focus, touch screens, reduced motion.
 *
 *   node tests/check-stuart-button.js                builds the sample and checks it
 *   DIST=path/to/_site node tests/check-stuart-button.js   checks a build that is already made (a real site's)
 *   SHOTS=dir node tests/check-stuart-button.js      also saves screenshots to dir
 *
 * Needs Playwright with Chromium.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const { ROOT, state, check, section, serveStatic, tmpdir } = require('./helpers');

const SHOTS = process.env.SHOTS;
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
    const tmp = tmpdir('engine-stuart-btn-');
    let dist = process.env.DIST ? path.resolve(process.env.DIST) : null;
    if (!dist) {
        dist = path.join(tmp, 'out');
        cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', path.join(ROOT, 'sample'), '--out', dist, '--previous', 'none'], { stdio: 'pipe' });
    }
    const srv = await serveStatic(dist);
    const browser = await chromium.launch();
    const open = async (opts, file) => {
        const ctx = await browser.newContext(opts);
        await ctx.addInitScript(() => { const g = Storage.prototype.getItem; Storage.prototype.getItem = function (k) { return String(k).indexOf('fs.visitor.v1:') === 0 ? JSON.stringify({ v: 1, id: null, skipped: true }) : g.call(this, k); }; });
        const page = await ctx.newPage();
        await page.route(/^(?!http:\/\/127\.0\.0\.1)/, r => r.abort());
        await page.goto(srv.url + '/' + (file || 'index.html'), { waitUntil: 'load' });
        await page.waitForSelector('.st-launch', { state: 'attached' });
        await sleep(1200);                                                   // the button's pop-in
        return { ctx, page };
    };
    const look = page => page.evaluate(() => {
        const q = s => document.querySelector(s), cs = (e, p) => getComputedStyle(e, p || null);
        const b = q('.st-launch'), r = b.getBoundingClientRect(), ph = q('.st-pseal-photo'), qm = q('.st-pseal-q'), bs = cs(b), bf = cs(b, '::before');
        return { w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10, photo: +cs(ph).opacity, mark: +cs(qm).opacity, photoT: cs(ph).transform, anim: bs.animationName,
            glintClass: b.classList.contains('st-launch--glint'), ringBg: bs.backgroundImage, clip: bs.backgroundClip, border: parseFloat(bs.borderTopWidth), before: bf.content, lift: cs(b).transform };
    });
    // a heavy page can take a moment to start a transition, so wait (up to three seconds) for the state rather than for a fixed time
    const until = async (page, test) => { const end = Date.now() + 3000; let l = await look(page); while (!test(l) && Date.now() < end) { await sleep(100); l = await look(page); } await sleep(60); return l; };
    const sealClip = async page => { const r = await page.evaluate(() => { const e = document.querySelector('.st-launch').getBoundingClientRect(); return { x: e.x - 8, y: e.y - 8, width: e.width + 16, height: e.height + 16 }; }); return r; };
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png'), clip: await sealClip(page), scale: 'device' }); };

    section('Desktop: at rest');
    const d = await open({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 3 });
    const page = d.page;
    check(await page.locator('.st-launch .st-pseal .st-pseal-wax').count() === 1 && await page.locator('.st-pseal-face .st-pseal-photo').count() === 1 && await page.locator('.st-pseal-q').count() === 1, 'the seal has the wax, the photograph, the question mark and the gold ring');
    check(await page.locator('.st-launch .st-seal').count() === 0, 'the drawn S is gone from the button');
    check(await page.locator('.st-pseal').getAttribute('aria-hidden') === 'true' && /Ask Stuart/i.test(await page.locator('.st-launch').innerText()), 'the seal is decorative and the button still says Ask Stuart');
    const bg = await page.evaluate(() => getComputedStyle(document.querySelector('.st-pseal-photo')).backgroundImage);
    const url = (bg.match(/url\("?([^")]+)"?\)/) || [])[1];
    check(!!url && /img\/stuart-portrait\.webp$/.test(url), 'the photograph is the engine file', bg);
    const resp = url ? await page.request.get(url) : null;
    check(!!resp && resp.status() === 200, 'the photograph is served', resp ? String(resp.status()) : 'no url');
    const px = await page.evaluate(u => new Promise(res => { const i = new Image(); i.onload = () => res([i.naturalWidth, i.naturalHeight]); i.onerror = () => res(null); i.src = u; }), url);
    check(px && px[0] >= 144 && px[0] === px[1], 'it is square and big enough to stay crisp at three times the size', JSON.stringify(px));
    const rest = await look(page);
    check(rest.photo === 1 && rest.mark === 0, 'the photograph shows and the question mark does not');
    check(/conic-gradient/.test(rest.ringBg) && /linear-gradient/.test(rest.ringBg), 'the gold edge is a metallic gradient with a light layer');
    check(/padding-box/.test(rest.clip || '') && /border-box/.test(rest.clip || '') && rest.border >= 1.5, 'the edge is the button\'s own border: the midnight fills the inside, the gold only the edge', rest.clip + ' ' + rest.border);
    check(!rest.before || rest.before === 'none' || rest.before === 'normal', 'nothing is drawn outside the button, so the edge cannot be clipped flat', rest.before);
    const qc = await page.evaluate(() => {
        const svg = document.querySelector('.st-pseal-q svg'); if (!svg) return null;
        const vb = svg.viewBox.baseVal, path = svg.querySelector('path'), dot = svg.querySelector('circle'), a = path.getBBox(), c = dot.getBBox();
        const sw = parseFloat(path.getAttribute('stroke-width')) / 2;
        const x0 = Math.min(a.x - sw, c.x), x1 = Math.max(a.x + a.width + sw, c.x + c.width), y0 = Math.min(a.y - sw, c.y), y1 = Math.max(a.y + a.height + sw, c.y + c.height);
        return { dx: (x0 + x1) / 2 - (vb.x + vb.width / 2), dy: (y0 + y1) / 2 - (vb.y + vb.height / 2), fill: (y1 - y0) / vb.height };
    });
    check(qc && Math.abs(qc.dx) < 0.1 && Math.abs(qc.dy) < 0.1, 'the question mark is drawn in the exact middle of the seal', JSON.stringify(qc));
    check(qc && qc.fill > 0.4 && qc.fill < 0.6, 'and fills about half of it', JSON.stringify(qc));
    check(rest.glintClass && /st-glint-move/.test(rest.anim) && !/hot/.test(rest.anim), 'the light travels on its slow, resting cycle', rest.anim);
    check(rest.w > 120 && rest.w < 240 && rest.h >= 50 && rest.h <= 64, 'the button keeps its size', rest.w + ' x ' + rest.h);
    await shot(page, 'stuart-button-rest');

    section('Desktop: the light');
    const cycle = await page.evaluate(() => { const a = document.getAnimations().filter(x => /^st-glint/.test(x.animationName)); return a.map(x => ({ n: x.animationName, d: x.effect.getTiming().duration, delay: x.effect.getTiming().delay })); });
    const move = cycle.find(c => c.n === 'st-glint-move');
    check(move && move.d >= 10000 && move.d <= 15000, 'a glimmer comes round every 10 to 15 seconds', JSON.stringify(cycle));
    if (SHOTS) {
        for (const t of [0.4, 0.9, 1.7]) {
            await page.evaluate(sec => document.getAnimations().filter(x => /^st-glint/.test(x.animationName)).forEach(x => { x.pause(); x.currentTime = x.effect.getTiming().delay + sec * 1000; }), t);
            await shot(page, 'stuart-button-glimmer-' + t);
        }
        await page.evaluate(() => document.getAnimations().filter(x => /^st-glint/.test(x.animationName)).forEach(x => x.play()));
    }

    section('Desktop: hover');
    const box = await page.locator('.st-launch').boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    const hov = await until(page, l => l.photo === 0 && l.mark === 1);
    check(hov.photo === 0 && hov.mark === 1, 'on hover the photograph gives way to the question mark');
    check(/hot/.test(hov.anim), 'and the light quickens', hov.anim);
    check(hov.w === rest.w && hov.h === rest.h, 'the button does not change size', hov.w + ' x ' + hov.h);
    check(hov.lift !== 'none', 'it lifts a little');
    await shot(page, 'stuart-button-hover');
    if (SHOTS) {
        for (const sec of [0.35, 0.8, 1.3]) {
            await page.evaluate(x => document.getAnimations().filter(a => /^st-glint/.test(a.animationName)).forEach(a => { a.pause(); a.currentTime = x * 1000; }), sec);
            await shot(page, 'stuart-button-hover-glimmer-' + sec);
        }
        await page.evaluate(() => document.getAnimations().filter(a => /^st-glint/.test(a.animationName)).forEach(a => a.play()));
    }
    await page.mouse.move(40, 40);
    const back = await until(page, l => l.photo === 1 && l.mark === 0);
    check(back.photo === 1 && back.mark === 0, 'leaving brings the photograph back');
    // fast in and out, ten times, then rest
    for (let i = 0; i < 10; i++) { await page.mouse.move(box.x + 20, box.y + 20); await sleep(30 + (i % 3) * 20); await page.mouse.move(40, 40); await sleep(25); }
    await sleep(700);
    const after = await look(page);
    check(after.photo === 1 && after.mark === 0 && after.w === rest.w, 'quick in and out settles back on the photograph');
    await page.mouse.move(box.x + 20, box.y + 20); await sleep(120);
    const mid = await look(page);
    check(mid.photo > 0 && mid.photo < 1, 'part-way through the change the two faces are mixed (a crossfade, not a cut)', String(mid.photo));
    await page.mouse.move(40, 40); await sleep(80);
    const mid2 = await look(page);
    check(mid2.photo > mid.photo - 0.001, 'and leaving part-way reverses from where it was, without a jump', mid.photo + ' then ' + mid2.photo);
    await page.mouse.move(40, 40); await sleep(700);

    section('Desktop: keyboard');
    let focused = false;
    for (let i = 0; i < 80 && !focused; i++) { await page.keyboard.press('Tab'); focused = await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('st-launch')); }
    check(focused, 'Tab reaches the button');
    const foc = await until(page, l => l.photo === 0 && l.mark === 1);
    check(foc.photo === 0 && foc.mark === 1, 'keyboard focus does what hover does');
    check(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== 'none'), 'and the button shows a focus outline');
    await shot(page, 'stuart-button-focus');
    await page.keyboard.press('Enter'); await sleep(500);
    check(await page.locator('.st-panel.is-open, .st-panel:not([hidden])').count() > 0, 'Enter still opens Stuart');
    await d.ctx.close();

    section('Reduced motion');
    const rm = await open({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
    const r0 = await look(rm.page);
    check(r0.anim === 'none', 'no travelling light', r0.anim);
    const rb = await rm.page.locator('.st-launch').boundingBox();
    await rm.page.mouse.move(rb.x + rb.width / 2, rb.y + rb.height / 2);
    const r1 = await until(rm.page, l => l.mark === 1);
    check(r1.mark === 1 && r1.photo === 0, 'the question mark still replaces the photograph, at once');
    check(r1.photoT === 'none' && (r1.lift === 'none'), 'with nothing scaled or lifted', r1.photoT + ' / ' + r1.lift);
    await rm.ctx.close();

    section('Phone (touch, no hover)');
    const m = await open({ viewport: { width: 390, height: 780 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true });
    check(await m.page.evaluate(() => !matchMedia('(hover: hover)').matches), 'the phone has no hover');
    const m0 = await look(m.page);
    check(m0.photo === 1 && m0.mark === 0, 'Stuart\'s photograph is showing');
    const mb = await m.page.locator('.st-launch').boundingBox();
    const lv = await m.page.evaluate(() => [innerWidth, innerHeight]);                // (a page wider than the phone, as Kohlmann's is, scales the layout viewport)
    check(mb.x + mb.width <= lv[0] && mb.y + mb.height <= lv[1] && mb.x >= 0, 'the button is inside the screen', JSON.stringify(mb) + ' in ' + lv);
    await shot(m.page, 'stuart-button-phone');
    await m.page.touchscreen.tap(mb.x + mb.width / 2, mb.y + mb.height / 2); await sleep(700);
    check(await m.page.locator('.st-panel:not([hidden])').count() > 0, 'a tap opens Stuart');
    await m.page.evaluate(() => { const c = document.querySelector('.st-head-tools button.st-icon-btn:last-child'); if (c) c.click(); }); await sleep(500);
    const m1 = await look(m.page);
    check(m1.photo === 1 && m1.mark === 0, 'and the photograph is still there after the tap, with no hover state left behind');
    await m.ctx.close();

    section('A page that fills the screen (the compact button)');
    const t = await open({ viewport: { width: 1280, height: 800 } }, 'family-tree.html').catch(() => null);
    if (t) {
        const c = await t.page.evaluate(() => { const b = document.querySelector('.st-launch'), r = b.getBoundingClientRect(); return { compact: b.classList.contains('st-launch--compact'), w: Math.round(r.width), h: Math.round(r.height) }; });
        check(c.compact ? Math.abs(c.w - c.h) <= 2 : true, 'the compact button is a round seal', JSON.stringify(c));
        await shot(t.page, 'stuart-button-compact');
        await t.ctx.close();
    }

    await browser.close(); await srv.close();
    console.log(state.failures ? '\n' + state.failures + ' failed' : '\nall passed');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
