/* Family Stories, Branches and the Settings page, in a browser, against made-up sites built from the sample family
 * (tests/stories_fixtures.py).
 *
 *   node tests/check-stories.js               builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-stories.js     also saves screenshots: 1, 2, 6 and 20 stories on a desktop, a tablet and a phone
 *
 * Needs Node 18 or later and Playwright with Chromium. Nothing off the machine is reached; the checks fail if the page tries.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

const SIZES = { desktop: { width: 1440, height: 900 }, tablet: { width: 820, height: 1180 }, phone: { width: 390, height: 844 } };

function build(tmp, name, flags) {
    const site = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    cp.execFileSync('python3', [path.join(H.ROOT, 'tests', 'stories_fixtures.py'), site].concat(flags), { stdio: 'pipe' });
    cp.execFileSync('python3', [path.join(H.ROOT, 'build', 'build_site.py'), '--site', site, '--out', out], { stdio: 'pipe' });
    return out;
}

(async () => {
    const tmp = H.tmpdir('engine-stories-');
    const sites = {
        none: build(tmp, 'none', ['--stories', '0']),
        one: build(tmp, 'one', ['--stories', '0', '--markdown']),
        two: build(tmp, 'two', ['--stories', '2']),
        six: build(tmp, 'six', ['--stories', '5', '--markdown', '--branches', '--visitor', '--german']),
        twenty: build(tmp, 'twenty', ['--stories', '20']),
        explore: build(tmp, 'explore', ['--stories', '2', '--branches', '--german', '--explore']),
        portrait: build(tmp, 'portrait', ['--stories', '2', '--visitor', '--avatar', 'edward']),
    };
    const srv = {};
    for (const k of Object.keys(sites)) srv[k] = await H.serveStatic(sites[k]);
    const browser = await chromium.launch();
    const external = [], errors = [];
    async function open(key, p, size, init) {
        const c = await browser.newContext({ viewport: SIZES[size || 'desktop'], hasTouch: size === 'phone', isMobile: size === 'phone' });
        c.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(r.url())) external.push(r.url()); });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        // the first-visit question is checked in check-visitor.js; here it is answered "not saying"
        await c.addInitScript(() => { try { if (!localStorage.getItem('fs.visitor.v1:/')) localStorage.setItem('fs.visitor.v1:/', JSON.stringify({ v: 1, id: null, skipped: true })); } catch (e) { /* none */ } });
        if (init) await c.addInitScript(init);
        const page = await c.newPage();
        page.on('pageerror', e => errors.push(key + p + ': ' + e.message));
        page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(key + p + ': ' + m.text()); });
        await page.goto(srv[key].url + p, { waitUntil: 'load' });
        await page.waitForTimeout(300);
        return page;
    }
    const fits = page => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png'), fullPage: true }); };

    // ---------------------------------------------------------------------------------------------
    section('No stories: no Family Stories');
    {
        const page = await open('none', '/index.html');
        check(await page.locator('.nav-group--stories').count() === 0, 'the bar has no Family Stories when the site has no story');
        check(!fs.existsSync(path.join(sites.none, 'stories.html')), 'and no Family Stories page is made');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    for (const [key, count, layout] of [['one', 1, 'feature'], ['two', 2, 'feature'], ['six', 6, 'grid'], ['twenty', 20, 'grid']]) {
        section(count + ' ' + (count === 1 ? 'story' : 'stories'));
        for (const size of ['desktop', 'tablet', 'phone']) {
            const page = await open(key, '/stories.html', size);
            const cards = page.locator('.fs-card');
            if (size === 'desktop') {
                check(await cards.count() === count, count + ' cards', await cards.count());
                check(await page.locator('.fs-list--' + layout).count() >= 1, 'laid out as ' + layout);
                const onPage = await page.$$eval('.fs-card-link', a => a.map(x => x.getAttribute('href')));
                const inBar = await page.$$eval('#navGroupStories .nav-panel-list a', a => a.map(x => x.getAttribute('href')));
                if (count === 1) {
                    // one story: a plain Family Stories link to this page (the standard bar), not a dropdown of one
                    check(inBar.length === 0 && await page.locator('.nav-links > a[href="stories.html"].active').count() === 1, 'one story: a plain Family Stories link, lit here', JSON.stringify(inBar));
                } else check(JSON.stringify(onPage) === JSON.stringify(inBar), 'the dropdown and the page list the stories in the same order', JSON.stringify([onPage, inBar]));
                const years = await page.$$eval('.fs-card time', t => t.map(x => +x.getAttribute('datetime').slice(0, 4)));
                check(years.every((y, i) => !i || y >= years[i - 1]), 'oldest events first', JSON.stringify(years));
                check(await page.locator('.fs-card-title').evaluateAll(t => t.every(x => x.textContent.trim())), 'every card has its title');
                check(await page.locator('.fs-card-summary').count() === count, 'and a summary');
                check(await page.locator('.fs-time').count() === count, 'and a reading time');
                check(await page.locator('.fs-card-media img').count() === count, 'and a picture from the story');
                const empty = await page.$$eval('.fs-card *', e => e.filter(x => !x.children.length && !x.textContent.trim() && !/^(IMG|svg|path|TIME)$/i.test(x.tagName) && x.tagName !== 'path').length);
                check(empty === 0, 'no empty fields or placeholders', empty);
                if (count === 20) {
                    check(await page.locator('.fs-era').count() >= 2, 'twenty stories over three centuries are grouped by century', await page.locator('.fs-era').count());
                    check(await page.locator('.nav-panel-list--wide').count() === 1, 'and the dropdown has two columns');
                } else {
                    check(await page.locator('.fs-era').count() === 0, 'no century sections for a short list');
                }
                // the whole card is the link: a click on the picture opens the story
                const first = await page.locator('.fs-card-link').first().getAttribute('href');
                const box = await page.locator('.fs-card-media').first().boundingBox();
                await Promise.all([page.waitForNavigation(), page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)]);
                check(page.url().endsWith('/' + first), 'a click on the picture opens the story', page.url());
                await page.goBack({ waitUntil: 'load' });
            }
            check(await fits(page), size + ': nothing runs off the side');
            if (size !== 'phone') {
                const ok = await page.evaluate(() => { const c = [...document.querySelectorAll('.fs-card-in')].map(x => x.getBoundingClientRect()); return c.every(r => r.width > 200); });
                check(ok, size + ': the cards keep a readable width');
            }
            if (layout === 'feature') {
                const half = await page.evaluate(() => [...document.querySelectorAll('.fs-list--feature .fs-card-in')].every(card => {
                    const body = card.querySelector('.fs-card-body'), media = card.querySelector('.fs-card-media');
                    if (!body || !media) return true;
                    const b = body.getBoundingClientRect(), m = media.getBoundingClientRect();
                    return b.width + 4 >= m.width;
                }));
                check(half, size + ': beside a picture, the words are at least as wide as the picture');
            }
            await shot(page, 'stories-' + count + '-' + size);
            await page.context().close();
        }
    }

    // ---------------------------------------------------------------------------------------------
    section('The Family Stories dropdown');
    {
        const page = await open('six', '/index.html');
        const group = page.locator('.nav-group--stories');
        await page.hover('.nav-group--stories .nav-group-link'); await page.waitForTimeout(450);
        check(await group.evaluate(g => g.classList.contains('is-open')), 'resting the pointer on Family Stories opens the list');
        check(await page.locator('#navGroupStories .nav-panel-all').getAttribute('href') === 'stories.html', 'All Stories comes first');
        await shot(page, 'dropdown-desktop');
        await Promise.all([page.waitForNavigation(), page.click('.nav-group--stories .nav-group-link')]);
        check(page.url().endsWith('/stories.html'), 'a click on Family Stories itself opens the Family Stories page');
        check(await page.locator('.nav-group--stories .nav-group-link').getAttribute('aria-current') === 'page', 'which the bar marks as the current page');
        // the keyboard: Tab reaches the link, then the chevron, which opens the list; Escape closes it
        await page.goto(srv.six.url + '/index.html', { waitUntil: 'load' });
        await page.focus('.nav-group--stories .nav-group-link');
        await page.keyboard.press('Tab');
        await page.waitForTimeout(150);
        check(await page.evaluate(() => document.activeElement.matches('.nav-group--stories .nav-group-toggle')) && await group.evaluate(g => g.classList.contains('is-open')), 'Tab reaches the chevron, and the list opens');
        await page.keyboard.press('Tab');
        check(await page.evaluate(() => document.activeElement.classList.contains('nav-panel-all')), 'the next Tab goes into the list');
        await page.keyboard.press('Escape'); await page.waitForTimeout(150);
        check(!(await group.evaluate(g => g.classList.contains('is-open'))), 'Escape closes it');
        // a story page lights its own entry and the group
        await page.goto(srv.six.url + '/story-page-1.html', { waitUntil: 'load' });
        check(await page.locator('#navGroupStories a[aria-current="page"]').getAttribute('href') === 'story-page-1.html' && await group.evaluate(g => g.classList.contains('has-active')), 'a story page lights its entry and Family Stories');
        check(await page.locator('.nav-links > a[href^="story-page-"]').count() === 0, 'no story has a place of its own in the bar');
        await page.context().close();
    }
    {
        const page = await open('six', '/index.html', 'phone');
        await page.tap('.nav-toggle'); await page.waitForTimeout(250);
        await page.tap('.nav-group--stories .nav-group-toggle'); await page.waitForTimeout(400);
        check(await page.locator('#navGroupStories .nav-panel-list a').first().isVisible(), 'phone: the chevron opens the stories in the menu');
        check(await fits(page), 'phone: the open menu fits');
        await shot(page, 'dropdown-phone');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Branches');
    {
        const page = await open('six', '/branch-moreau.html');
        const g = page.locator('.nav-group--branches');
        check(await g.count() === 1 && await g.locator('.nav-group-link').getAttribute('href') === 'branches.html', 'Branches is one dropdown that links to its overview');
        check(await page.$$eval('#navGroupBranches .nav-panel-list a', a => a.map(x => x.getAttribute('href')).join(',')) === 'branch-hartley.html,branch-moreau.html,branch-briggs.html', 'its pages are listed in the order of nav');
        check(await page.locator('#navGroupBranches a[aria-current="page"]').getAttribute('href') === 'branch-moreau.html', 'a branch page lights its own entry');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Settings: the gear');
    {
        const page = await open('six', '/index.html');
        const gear = page.locator('.main-nav .nav-settings');
        check(await gear.count() === 1 && await gear.getAttribute('href') === 'settings.html', 'one gear, linking to settings.html');
        const gb = await gear.boundingBox(), lb = await page.locator('.nav-links').boundingBox();
        check(gb && lb && Math.abs((gb.x + gb.width) - (lb.x + lb.width)) < 2, 'at the far right of the bar');
        check(await page.locator('.fv-chip, .lang-switch').count() === 0, 'the bar has no "Who are you?" control and no language switcher');
        await gear.hover(); await page.waitForTimeout(600);
        check(await page.locator('.nav-settings-label').evaluate(e => getComputedStyle(e).opacity === '1') && (await page.locator('.nav-settings-label').innerText()).trim() === 'Settings', 'hovering shows "Settings"');
        check((await gear.evaluate(a => a.textContent.trim())) === 'Settings', 'and screen readers hear "Settings"');
        await shot(page, 'gear-tooltip');
        await Promise.all([page.waitForNavigation(), gear.click()]);
        check(page.url().endsWith('/settings.html') && await page.locator('.nav-settings.active[aria-current="page"]').count() === 1, 'it opens the Settings page, not a menu');
        await page.context().close();
    }
    {
        const page = await open('six', '/index.html', 'phone');
        await page.tap('.nav-toggle'); await page.waitForTimeout(250);
        const lbl = page.locator('.nav-links.open .nav-settings-label');
        check(await lbl.isVisible() && (await lbl.innerText()).trim().toUpperCase() === 'SETTINGS', 'phone: the menu has a labelled Settings entry');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Settings: a plain gear by default');
    {
        const page = await open('six', '/index.html');
        const gear = page.locator('.main-nav .nav-settings');
        check(await page.locator('.nav-settings .nav-avatar').count() === 0, 'no portrait of Stuart in the bar, beside his own button');
        check(await page.locator('.main-nav .nav-settings > svg.nav-gear').isVisible(), 'just the gear icon');
        check((await gear.evaluate(a => a.textContent.trim())) === 'Settings', 'screen readers hear "Settings"');
        const gb = await gear.boundingBox(), lb = await page.locator('.nav-links').boundingBox();
        check(gb && lb && Math.abs((gb.x + gb.width) - (lb.x + lb.width)) < 2, 'at the far right of the bar');
        await shot(page, 'gear-plain');
        await page.context().close();
    }

    section('Settings: Edward\'s portrait on the gear, when the site asks for it');
    {
        const page = await open('portrait', '/index.html');
        const gear = page.locator('.main-nav .nav-settings');
        const av = await page.locator('.nav-settings .nav-avatar').evaluate(e => { const c = getComputedStyle(e), r = e.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), radius: c.borderTopLeftRadius, bg: c.backgroundImage, ring: c.boxShadow }; });
        check(av.w === 32 && av.h === 32 && /50%|16px/.test(av.radius), 'a small round portrait', JSON.stringify(av));
        check(/stuart-portrait\.webp/.test(av.bg), 'it is Edward\'s portrait from the engine', av.bg);
        const ok = await page.evaluate(() => new Promise(res => { const m = getComputedStyle(document.querySelector('.nav-avatar')).backgroundImage.match(/url\("?([^")]+)"?\)/); const i = new Image(); i.onload = () => res(i.naturalWidth > 0); i.onerror = () => res(false); i.src = m[1]; }));
        check(ok, 'and the picture loads');
        check(await page.locator('.nav-settings .nav-gear-badge .nav-gear').isVisible(), 'a small gear badge on it still reads as settings');
        check((await gear.evaluate(a => a.textContent.trim())) === 'Settings', 'screen readers hear "Settings"');
        const gb = await gear.boundingBox(), lb = await page.locator('.nav-links').boundingBox();
        check(gb && lb && gb.width === 32 && Math.abs((gb.x + gb.width) - (lb.x + lb.width)) < 2, 'the link is still 32 pixels wide, at the far right of the bar');
        const ring = await page.locator('.nav-settings .nav-avatar').evaluate(e => getComputedStyle(e).boxShadow);
        check(ring !== 'none' && !/rgba\(0, 0, 0, 0\)/.test(ring), 'it has a ring in the colour of the bar\'s links', ring);
        await gear.focus(); await page.waitForTimeout(400);
        check(await page.locator('.nav-settings-label').evaluate(e => getComputedStyle(e).opacity === '1'), 'keyboard focus shows "Settings"');
        await shot(page, 'gear-avatar');
        await page.context().close();
    }
    {
        const page = await open('portrait', '/index.html', 'phone');
        await page.tap('.nav-toggle'); await page.waitForTimeout(250);
        const r = await page.evaluate(() => { const l = document.querySelector('.nav-links.open .nav-settings'), a = l.querySelector('.nav-avatar').getBoundingClientRect(), t = l.getBoundingClientRect(); return { aw: Math.round(a.width), th: Math.round(t.height), label: l.querySelector('.nav-settings-label').getBoundingClientRect().width > 0 }; });
        check(r.aw === 32 && r.th >= 44 && r.label, 'phone: the menu entry has the portrait, the word Settings and a touch-sized row', JSON.stringify(r));
        check(await fits(page), 'phone: nothing spills sideways');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('A dropdown the site names itself');
    {
        const page = await open('explore', '/index.html');
        const g = page.locator('.nav-group--custom');
        check(await g.count() === 1 && (await g.locator('.nav-group-label').innerText()).trim().toLowerCase() === 'explore', 'two entries with one "group" are one dropdown, named by the site');
        check(await page.locator('.nav-links > a[href="family-tree.html"], .nav-links > a[href="map.html"]').count() === 0, 'the two pages are no longer in the bar on their own');
        await g.locator('.nav-group-toggle').hover(); await page.waitForTimeout(500);
        check(await g.evaluate(e => e.classList.contains('is-open')) && await g.locator('.nav-panel a').evaluateAll(a => a.map(x => x.getAttribute('href')).join(',')) === 'family-tree.html,map.html', 'it opens on hover with the two pages, in the order of nav');
        check(await g.locator('.nav-panel a').first().isVisible(), 'and they can be seen');
        await page.keyboard.press('Escape'); await page.waitForTimeout(250);
        check(await g.evaluate(e => !e.classList.contains('is-open')), 'Escape closes it');
        const gb = await page.locator('.nav-settings').boundingBox(), lb = await page.locator('.nav-links').boundingBox();
        check(gb && lb && Math.abs((gb.x + gb.width) - (lb.x + lb.width)) < 2, 'the gear is still at the far right of the bar');
        check(await page.locator('.main-nav').getAttribute('data-nav-fit') === null, 'the bar is not folded into the menu');
        await shot(page, 'group-explore');
        await page.context().close();
    }
    {
        const page = await open('explore', '/family-tree.html');
        check(await page.locator('.nav-group--custom').evaluate(e => e.classList.contains('has-active')) && await page.locator('.nav-group--custom a[aria-current="page"]').getAttribute('href') === 'family-tree.html', 'the page being read lights its entry and the dropdown');
        await page.context().close();
    }
    {
        const page = await open('explore', '/index.html', 'phone');
        await page.tap('.nav-toggle'); await page.waitForTimeout(250);
        await page.tap('.nav-links.open .nav-group--custom .nav-group-toggle'); await page.waitForTimeout(400);
        check(await page.locator('.nav-links.open .nav-group--custom .nav-panel a[href="map.html"]').isVisible(), 'phone: a tap opens it in the menu');
        check(await fits(page), 'phone: nothing spills sideways');
        await page.context().close();
    }

    // ---------------------------------------------------------------------------------------------
    section('Settings: what can be chosen');
    {
        const page = await open('six', '/settings.html');
        check(await page.locator('#who').count() === 1 && await page.locator('#language').count() === 1 && await page.locator('#appearance').count() === 1 && await page.locator('#privacy').count() === 1, 'Who are you, Language, Appearance, Privacy and data');
        check(await page.locator('#language input[name=lang]').count() === 2, 'two languages, as the site offers');
        check(await page.locator('[data-stg-lock]').count() === 0, 'no "Lock this device" on a site without the password gate');
        await shot(page, 'settings-desktop');
        // text size: saved at once, and every page follows
        await page.locator('label[for="stg-textSize-larger"]').click();
        check(await page.evaluate(() => document.documentElement.getAttribute('data-fse-text')) === 'larger' && await page.evaluate(() => getComputedStyle(document.documentElement).fontSize) === '20px', 'Larger makes the text larger at once');
        await page.waitForSelector('.stg-toast:not([hidden])').then(() => check(true, 'and says "Saved"'), () => check(false, 'and says "Saved"'));
        check(await page.locator('.stg-toast').getAttribute('role') === 'status', 'which a screen reader hears');
        await page.goto(srv.six.url + '/story-page-2.html', { waitUntil: 'load' });
        check(await page.evaluate(() => document.documentElement.getAttribute('data-fse-text')) === 'larger', 'the next page has the larger text from the start');
        check(await fits(page), 'and still fits');
        await page.goto(srv.six.url + '/family-tree.html', { waitUntil: 'load' });
        check(await page.evaluate(() => document.documentElement.getAttribute('data-fse-text')) === 'larger', 'so does the family tree');
        // motion
        await page.goto(srv.six.url + '/settings.html', { waitUntil: 'load' });
        check(await page.locator('#stg-textSize-larger').isChecked(), 'Settings shows the saved choice');
        await page.locator('label[for="stg-motion-reduce"]').click();
        check(await page.evaluate(() => document.documentElement.classList.contains('fse-reduce-motion') && FamilyPrefs.reduceMotion()), 'Reduce motion applies at once');
        await page.goto(srv.six.url + '/stories.html', { waitUntil: 'load' });
        check(await page.evaluate(() => getComputedStyle(document.querySelector('.fs-card-media img')).transitionDuration) !== '0.7s', 'and the pages move no more');
        // scoped to the site
        const keys = await page.evaluate(() => Object.keys(localStorage).sort());
        check(keys.includes('fse-prefs.v1:/') && !keys.includes('fse-prefs'), 'kept under a key for this site', JSON.stringify(keys));
        // the keyboard
        await page.goto(srv.six.url + '/settings.html', { waitUntil: 'load' });
        await page.focus('#stg-textSize-larger'); await page.keyboard.press('ArrowLeft');
        check(await page.evaluate(() => FamilyPrefs.get('textSize')) === 'large', 'the arrow keys change a choice, as with any radio button');
        // reset
        await page.click('[data-stg-reset]');
        check(await page.locator('[data-stg-confirm]').isVisible(), 'Reset asks first');
        await page.click('[data-stg-reset-yes]');
        check(await page.evaluate(() => FamilyPrefs.get('textSize') === 'standard' && FamilyPrefs.get('motion') === 'device' && !document.documentElement.hasAttribute('data-fse-text')), 'and puts everything back');
        check(await page.evaluate(() => localStorage.getItem('fse-prefs.v1:/')) === null && await page.evaluate(() => localStorage.getItem('fs.visitor.v1:/')) === null, 'nothing of it is left in this browser');
        await page.context().close();
    }
    {
        // a site with one language and no visitor identity shows only what it has
        const page = await open('two', '/settings.html', 'phone');
        check(await page.locator('#who').count() === 0 && await page.locator('#language').count() === 0, 'one language and no "Who are you?": those sections are not shown');
        check(await fits(page), 'phone: Settings fits');
        await shot(page, 'settings-phone');
        await page.context().close();
    }
    {
        // Stuart's button keeps clear of the controls when the page fills in after it is placed ("Who are you?" does):
        // push a control into the button's corner, as late content does, and the button moves at once, not at the next check
        const page = await open('six', '/settings.html', 'phone');
        const avoid = await page.getAttribute('script[data-avoid]', 'data-avoid');
        const pushed = await page.evaluate(avoid => {
            const b = document.querySelector('.st-launch').getBoundingClientRect();
            const above = [...document.querySelectorAll(avoid)].filter(e => { const x = e.getBoundingClientRect(); return x.width && x.height && x.bottom < b.top; }).pop();
            if (!above) return false;
            const pad = document.createElement('div');
            pad.style.height = Math.round(b.top + 10 - above.getBoundingClientRect().top) + 'px';
            const main = document.querySelector('main') || document.body;
            main.insertBefore(pad, main.firstChild);
            return true;
        }, avoid);
        await page.waitForTimeout(150);
        const hits = await page.evaluate(avoid => {
            const r = document.querySelector('.st-launch').getBoundingClientRect();
            return [...document.querySelectorAll(avoid)].filter(e => { const x = e.getBoundingClientRect(); return x.width && x.height && !(x.right <= r.left || x.left >= r.right || x.bottom <= r.top || x.top >= r.bottom); }).map(e => e.className);
        }, avoid);
        check(pushed, 'phone: a Settings control can be moved into the button\'s corner');
        check(hits.length === 0, 'phone: Stuart\'s button moves clear of it at once', hits.join());
        await page.context().close();
    }
    {
        // a choice made before Settings existed is still honoured
        const page = await open('six', '/index.html', 'desktop', () => { try { if (!sessionStorage.getItem('x')) { localStorage.setItem('fse-language', 'de'); sessionStorage.setItem('x', '1'); } } catch (e) { /* none */ } });
        check(await page.evaluate(() => FamilyI18n.lang) === 'de', 'a language chosen before this release is kept');
        await page.context().close();
    }

    check(external.length === 0, 'nothing off the machine was requested', external.slice(0, 3).join(' '));
    check(errors.length === 0, 'no script errors on any page', errors.slice(0, 3).join(' | '));
    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    console.log(H.state.failures ? '\n' + H.state.failures + ' failed' : '\nall passed');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
