/* The Photos page in a browser, against a made-up site (tests/photos_fixtures.py).
 *
 *   node tests/check-photos.js                builds the sites it needs into a temporary folder, then checks them
 *   SHOTS=dir node tests/check-photos.js      also saves screenshots
 *
 * The wall (rows of whole pictures of one height, nothing cropped, pictures loaded as they are neared), the search (all words, beginnings,
 * case and accents, another spelling of a name, German words, a page of a document), the names under the box, the chips and
 * their counts, the address, every key, the viewer (the filtered list in its order, the link of a picture, Back, and the
 * return to the tile last seen), a phone, less motion, German, no JavaScript, a site by family name, and how long a
 * search takes and how soon the viewer opens with a thousand pictures. Nothing off the machine is reached.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
const G = 'images-gallery-';

const run = args => new Promise((res, rej) => cp.execFile('python3', args, (e, out, err) => e ? rej(new Error(out + err)) : res(out)));
async function site(tmp, name, flags) {
    const src = path.join(tmp, name + '-src'), out = path.join(tmp, name);
    await run([path.join(H.ROOT, 'tests', 'photos_fixtures.py'), src].concat(flags));
    await run([path.join(H.ROOT, 'build', 'build_site.py'), '--site', src, '--out', out, '--previous', 'none']);
    return out;
}

(async () => {
    const tmp = H.tmpdir('engine-photos-');
    const [on, nobody, many] = await Promise.all([site(tmp, 'on', []), site(tmp, 'nobody', ['--nobody']), site(tmp, 'many', ['--many', '1000'])]);
    const srv = { on: await H.serveStatic(on), nobody: await H.serveStatic(nobody), many: await H.serveStatic(many) };
    const browser = await chromium.launch();
    const external = [], errors = [];
    async function open(key, hash, opts) {
        opts = opts || {};
        const c = await browser.newContext({ viewport: opts.viewport || { width: 1280, height: 800 }, reducedMotion: opts.reduced ? 'reduce' : 'no-preference', hasTouch: !!opts.phone, isMobile: !!opts.phone, javaScriptEnabled: !opts.noScript });
        c.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(r.url())) external.push(r.url()); });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        if (opts.lang) await c.addInitScript(v => { try { localStorage.setItem('fse-language', v); } catch (e) { /* none */ } }, opts.lang);
        const page = await c.newPage();
        page.setDefaultTimeout(6000);
        page.requested = [];
        page.on('request', r => page.requested.push(decodeURIComponent(new URL(r.url()).pathname)));
        page.on('pageerror', e => errors.push(key + (hash || '') + ': ' + e.message));
        const at = opts.people ? hash || '' : '#' + [(hash || '').slice(1), 'view=timeline'].filter(Boolean).join('&');       // most checks are of the wall by time
        await page.goto(srv[key].url + '/photos.html' + at, { waitUntil: 'load' });
        if (!opts.noScript) await page.waitForSelector('#ph[data-ready]', { timeout: 10000 });
        return page;
    }
    const done = page => page.context().close();
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png') }); };
    const shown = page => page.$$eval('.ph-view:not([hidden]) .ph-tile', a => a.filter(t => !t.hidden && !t.closest('.ph-group').hidden && !t.closest('.ph-view').hidden).map(t => t.firstElementChild.getAttribute('href').slice(7)));
    const type = async (page, q) => { await page.fill('#ph-q', q); return shown(page); };
    const isOpen = page => page.evaluate(() => FamilyMediaViewer.isOpen());
    const opened = page => page.waitForFunction(() => FamilyMediaViewer.isOpen(), null, { timeout: 5000 }).then(() => true, () => false);
    const closed = page => page.waitForFunction(() => !FamilyMediaViewer.isOpen(), null, { timeout: 5000 }).then(() => true, () => false);
    const at = page => page.evaluate(() => { const a = document.activeElement; return a && a.closest('.ph-tile') ? a.getAttribute('href').slice(7) : a && a.id; });
    const hash = page => page.evaluate(() => location.hash.replace(/([#&])view=timeline&?/, '$1').replace(/[#&]$/, ''));
    const count = page => page.locator('.ph-count').innerText();
    const settled = page => page.waitForTimeout(260);
    // whether the tile with the keyboard is in full view, under the bar and its heading
    const inView = page => page.evaluate(() => { const r = document.activeElement.getBoundingClientRect(), b = document.querySelector('.ph-bar').getBoundingClientRect().bottom; return r.top >= b - 1 && r.bottom <= innerHeight + 1; });

    // ---------------------------------------------------------------------------------------------
    section('By person: how the page opens');
    {
        const page = await open('on', '', { people: true });
        const under = who => page.$$eval('#ph-p-' + who + ' .ph-tile', a => a.filter(t => !t.hidden).map(t => t.firstElementChild.getAttribute('href').slice(7)));
        const heads = () => page.$$eval('.ph-view:not([hidden]) .ph-group', a => a.filter(g => !g.hidden).map(g => g.querySelector('.ph-h span').textContent));
        check((await heads()).join() === 'Mary Ann Hartley,Thomas Hartley,Susan Hartley,Henri Moreau,Marguerite Hartley,Other pictures', 'everyone who is on a picture, by family name, and the pictures of nobody last', (await heads()).join());
        check(await count(page) === '5 people · 19 pictures' && await page.locator('.ph-by [aria-pressed=true]').innerText() === 'People', 'with how many', await count(page));
        const [mary, thomas] = [await under('mary-ann-briggs'), await under('thomas-hartley')];
        check(mary.includes(G + 'copy-a') && thomas.includes(G + 'copy-a'), 'a picture of two people is under both names');
        const flat = await page.evaluate(() => { const r = id => document.getElementById(id).getBoundingClientRect(); const a = r('ph-p-susan-hartley'), b = r('ph-p-henri-moreau'); return document.documentElement.scrollWidth <= innerWidth && a.width < innerWidth / 2 && b.width > 0; });
        check(flat, 'someone with one picture takes no more room than it needs');
        const level = await page.evaluate(() => { const rows = {}; document.querySelectorAll('.ph-view:not([hidden]) .ph-tile .ph-pic').forEach(p => { const r = p.getBoundingClientRect(); (rows[Math.round(r.bottom / 3)] = rows[Math.round(r.bottom / 3)] || []).push(r.height); }); return Math.max(...Object.values(rows).map(h => Math.max(...h) - Math.min(...h))); });
        check(level < 3, 'the pictures of people side by side are level', level);
        await shot(page, 'people');
        // the keys, from one person to the next
        const order = await shown(page);
        await page.evaluate(() => document.querySelector('.ph-tile a').focus());
        for (let i = 0; i < mary.length; i++) await page.keyboard.press('ArrowRight');
        check(await at(page) === thomas[0] && await page.evaluate(() => !!document.activeElement.closest('#ph-p-thomas-hartley')), 'right goes on to the next person', await at(page));
        let steps = 0, ok = true;
        for (; steps < 30; steps++) { const was = await page.evaluate(() => document.activeElement.getBoundingClientRect().top + scrollY); await page.keyboard.press('ArrowDown'); await page.waitForTimeout(40); const now = await page.evaluate(() => document.activeElement.getBoundingClientRect().top + scrollY); if (Math.abs(now - was) < 2) break; if (now < was || !(await inView(page))) ok = false; }
        check(ok && steps > 2, 'down goes a row at a time, past the names', steps);
        // the viewer: the wall's own order, and back to the same place, not to the same picture under somebody else
        const second = '#ph-p-thomas-hartley .ph-tile a[href="#photo=' + G + 'copy-a"]';
        await page.click(second); await opened(page);
        const run = order.filter((x, i) => x !== order[i - 1]).length;
        check((await page.locator('.mv-count').innerText()).endsWith(' of ' + run), 'the viewer has the wall in its order', await page.locator('.mv-count').innerText() + ' for ' + run);
        await page.keyboard.press('Escape'); await closed(page); await settled(page);
        check(await page.evaluate(s => document.activeElement === document.querySelector(s), second), 'and closes on the place it was opened from');
        // everyone in one list
        await page.click('.ph-all');
        check((await page.locator('.ph-people button').count()) === 6 && await page.getAttribute('.ph-all', 'aria-expanded') === 'true' && await page.evaluate(() => document.querySelector('.ph-people').contains(document.activeElement)), 'All people opens the list of them');
        check(!/\d{4}/.test(await page.locator('.ph-people button', { hasText: 'Susan' }).innerText()), 'a living person without years');
        await shot(page, 'people-list');
        await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowUp'); await page.keyboard.press('Enter'); await page.waitForTimeout(500);
        const off = await page.evaluate(() => document.getElementById('ph-p-thomas-hartley').getBoundingClientRect().top - document.querySelector('.ph-bar').getBoundingClientRect().bottom);
        check(await page.locator('.ph-people').isHidden() && Math.abs(off) < 4 && await page.evaluate(() => document.activeElement.id === 'ph-h-p-thomas-hartley'), 'a name in it goes to that person', off);
        await page.click('.ph-all'); await page.keyboard.press('Escape');
        check(await page.locator('.ph-people').isHidden() && await page.evaluate(() => document.activeElement.className === 'ph-all'), 'Escape shuts it');
        await page.click('.ph-strip:not([hidden]) .ph-jump[data-group=f-moreau]'); await page.waitForTimeout(500);
        check(await page.locator('.ph-strip:not([hidden]) .ph-jump[aria-current]').innerText() === 'Moreau', 'the strip goes to a family');
        // the search
        await type(page, 'mary');
        check((await heads()).join() === 'Mary Ann Hartley' && (await under('mary-ann-briggs')).length === mary.length, 'a name shows that person, and not everyone they were pictured with', (await heads()).join());
        await type(page, 'morrow'); check((await heads()).join() === 'Henri Moreau', 'by another name too', (await heads()).join());
        await type(page, 'outing'); check((await heads()).join() === 'Mary Ann Hartley,Thomas Hartley' && /^2 people · 1 of 19/.test(await count(page)), 'another word shows it under everyone, counted once', await count(page));
        await type(page, 'porch'); check((await heads()).join() === 'Other pictures', 'and a picture of nobody under the others');
        await type(page, 'henri'); await page.keyboard.press('ArrowDown'); await page.keyboard.press('Enter'); await settled(page);
        check((await heads()).join() === 'Henri Moreau' && /person=henri-moreau/.test(await hash(page)), 'a name chosen under the box is that person alone');
        // the other arrangement
        await page.click('.ph-by [data-view=time]'); await settled(page);
        check((await shown(page)).length === 3 && /view=timeline/.test(await page.evaluate(() => location.hash)) && await page.locator('.ph-all').isHidden(), 'Timeline keeps the search, and is in the address', await page.evaluate(() => location.hash));
        await page.click('.ph-clear');
        const byTime = await shown(page);
        check(byTime.length === 19 && new Set(byTime).size === 19, 'and has every picture once', byTime.length);
        await page.evaluate(() => window.scrollTo({ top: 1e6, behavior: 'instant' })); await page.waitForTimeout(400);
        check(await page.evaluate(() => { const i = [...document.querySelectorAll('.ph-view[data-view=time] .ph-tile .ph-pic > img')].pop(); return i.complete && i.naturalWidth > 0; }), 'its pictures load');
        await page.click('.ph-by [data-view=people]'); await settled(page);
        check((await shown(page)).join() === order.join() && await page.evaluate(() => location.hash) === '', 'and People goes back');
        await done(page);
        const small = await open('on', '', { people: true, viewport: { width: 390, height: 780 }, phone: true });
        const fit = await small.evaluate(() => { const out = e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.left < 0 || r.right > innerWidth + 1); }; return document.documentElement.scrollWidth <= innerWidth && ![...document.querySelectorAll('.ph-by button, .ph-all, .ph-chip:not([hidden]), .ph-count, .ph-tile')].some(out); });
        const pair = await small.evaluate(() => { const t = [...document.querySelectorAll('#ph-p-thomas-hartley .ph-pic')].map(p => Math.round(p.getBoundingClientRect().top)); return Math.max(...t.map(y => t.filter(z => Math.abs(z - y) < 3).length)); });
        check(fit && (pair === 2 || pair === 3), 'on a phone everything fits, two or three to a row', fit + ' ' + pair);
        await small.click('.ph-all'); check(await small.evaluate(() => { const r = document.querySelector('.ph-people').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }), 'and the list of people is on the screen');
        await shot(small, 'people-phone');
        await done(small);
    }

    // ---------------------------------------------------------------------------------------------
    section('The wall');
    {
        const page = await open('on');
        const ids = await shown(page);
        check(ids.length === 19 && await count(page) === '19 pictures', 'every picture is there, with the count', ids.length + ', ' + await count(page));
        check(await page.locator('.ph-chip[aria-pressed=true]').innerText() === 'All 19', 'it opens on All');
        const g = await page.evaluate(() => {
            const rows = {}, wrong = [];
            document.querySelectorAll('.ph-view:not([hidden]) .ph-tile').forEach(t => {
                const p = t.querySelector('.ph-pic').getBoundingClientRect(), i = t.querySelector('img'), r = i.width / i.height, want = i.getAttribute('width') / i.getAttribute('height');
                (rows[t.closest('.ph-group').id + Math.round(p.top)] = rows[t.closest('.ph-group').id + Math.round(p.top)] || []).push(p.height);
                if (Math.abs(p.width / p.height - want) > .04 * want && want < 3.2 && want > .45) wrong.push(t.textContent.trim().slice(0, 30) + ' ' + (p.width / p.height).toFixed(2) + ' for ' + want.toFixed(2));
                if (getComputedStyle(i).objectFit !== 'contain') wrong.push('object-fit');
            });
            return { uneven: Object.values(rows).filter(h => Math.max(...h) - Math.min(...h) > 2).length, longest: Math.max(...Object.values(rows).map(h => h.length)), wrong };
        });
        check(!g.wrong.length, 'every picture keeps its shape', g.wrong.join('; '));
        check(!g.uneven && g.longest > 1, 'the pictures of a row are one height');
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'nothing is wider than the page');
        const lines = await page.$$eval('.ph-view:not([hidden]) .ph-tile a', a => Math.max(...a.map(x => { const p = x.querySelector('.ph-pic').getBoundingClientRect(), r = x.getBoundingClientRect(); return r.bottom - p.bottom; })));
        check(lines < 60, 'two lines at most under a tile', lines);
        const far = await page.$$eval('.ph-view:not([hidden]) .ph-tile img[data-src]', a => a.length);
        check(far > 0, 'pictures further down have not been asked for', far);
        check(!page.requested.some(p => /mary-ann\.png|census-1881-highlighted|on-disk|excluded/.test(p)), 'and nothing that is not on the screen');
        const tall = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.evaluate(() => window.scrollTo({ top: 1e6, behavior: 'instant' })); await page.waitForTimeout(400);
        check(await page.evaluate(() => { const i = [...document.querySelectorAll('.ph-view:not([hidden]) .ph-tile img')].pop(); return i.complete && i.naturalWidth > 0; }), 'they load when they are neared');
        const after = await page.evaluate(() => document.documentElement.scrollHeight);
        check(Math.abs(after - tall) < tall * .15, 'and the page keeps its length', tall + ' and ' + after);
        const bar = await page.evaluate(() => [document.querySelector('.ph-bar').getBoundingClientRect().top, document.querySelector('#ph-h-undated').getBoundingClientRect().top - document.querySelector('.ph-bar').getBoundingClientRect().bottom]);
        check(Math.abs(bar[0] - 56) < 2 && bar[1] > -3 && bar[1] < 800, 'the bar stays under the navigation', bar.join(', '));
        check(await page.locator('.ph-strip:not([hidden]) .ph-jump[aria-current]').innerText() === 'Undated', 'the strip marks the decade on the screen');
        await page.click('.ph-strip:not([hidden]) .ph-jump[data-group="1890"]'); await page.waitForTimeout(500);
        const off = await page.evaluate(() => document.getElementById('ph-1890').getBoundingClientRect().top - document.querySelector('.ph-bar').getBoundingClientRect().bottom);
        check(Math.abs(off) < 3 && await page.locator('.ph-strip:not([hidden]) .ph-jump[aria-current]').innerText() === '1890s', 'a decade in the strip goes there', off);
        await shot(page, 'wall');
        await done(page);
    }

    // ---------------------------------------------------------------------------------------------
    section('The search');
    {
        const page = await open('on');
        const has = async (q, want, m) => { const got = await type(page, q); check(want.every(x => got.includes(G + x) || got.includes(x)) && got.length < 19, m + ' (' + q + ')', got.join(', ') || 'nothing'); return got; };
        const only = async (q, want, m) => { const got = await type(page, q); check(got.length === want.length && want.every(x => got.includes(G + x) || got.includes(x)), m + ' (' + q + ')', got.join(', ') || 'nothing'); };
        await only('porch scar', ['porch-1950'], 'every word must match, and a beginning is enough');
        await only('porch leeds', [], 'one word that does not match leaves nothing');
        await only('CHAIRS', ['porch-1950'], 'the alt text, in capitals');
        await only('boilermaker', ['census-1881'], 'a transcription');
        await only('kesselschmied', ['census-1881'], 'a translation in German');
        await has('fabrik', ['thomas-1890'], 'a German title, on the English page');
        await has('passenger normandie', ['images-records-passenger-list-1899'], 'the title of a source');
        await only('zeppelin', ['twin-one'], 'the words of another copy of the picture');
        await only('organ', ['minutes-p1'], 'what one page of a document says');
        await has('1912', ['minutes-p1'], 'a year');
        await has('1890s', ['thomas-1890'], 'a decade');
        const henri = await has('henri', ['clipping-1931', 'twin-one'], 'a name');
        for (const q of ['Henry', 'morrow', 'MULLER', 'Müller', 'mueller', 'moreu', 'Moraeu']) {
            const got = await type(page, q);
            check(henri.every(x => got.includes(x)), 'another spelling of it (' + q + ')', got.join(', ') || 'nothing');
        }
        const hart = (await type(page, 'hartley')).length;
        check(hart > 5 && (await type(page, 'hartly')).length >= hart && (await type(page, 'Hartlay')).length >= hart, 'Hartly and Hartlay find Hartley', hart);
        await only('quillfeather', [], 'nothing else is known of a living person');
        await type(page, 'henri'); await settled(page);
        check(await count(page) === henri.length + ' of 19 pictures' && await hash(page) === '#q=henri', 'the count and the address follow', await count(page) + ' ' + await hash(page));
        check(await page.locator('.ph-chip[data-kind=document]').isVisible() && await page.locator('.ph-chip[data-kind=newspaper] .ph-n').innerText() === '1', 'so do the chips');
        check(await page.locator('.ph-jump:visible').allInnerTexts().then(t => t.join()) === '1890s,1900s,1930s', 'and the strip', await page.locator('.ph-jump:visible').allInnerTexts());
        await page.keyboard.press('Enter');           // the names go, the search stays
        check(await page.locator('.ph-names').isHidden() && await page.inputValue('#ph-q') === 'henri', 'Enter with no name chosen closes the names');
        await page.click('.ph-chip[data-kind=newspaper]'); await settled(page);
        check((await shown(page)).join() === G + 'clipping-1931' && await hash(page) === '#q=henri&kind=newspaper', 'a chip narrows it', await hash(page));
        check(await page.locator('.ph-chip[data-kind=""] .ph-n').innerText() === String(henri.length), 'and the other chips keep their counts');
        await type(page, 'porch');
        check(!(await page.locator('.ph-chip[data-kind=newspaper]').isVisible()) && await page.locator('.ph-chip[aria-pressed=true]').getAttribute('data-kind') === '', 'a chip with nothing goes, and All is chosen');
        await type(page, 'xylophone');
        check(await page.locator('.ph-none').isVisible() && /“xylophone”/.test(await page.locator('.ph-none').innerText()) && !(await page.locator('.ph-tile:visible').count()), 'nothing found is said');
        await shot(page, 'none');
        await page.click('.ph-again');
        check((await shown(page)).length === 19 && await page.inputValue('#ph-q') === '' && await page.locator('.ph-none').isHidden(), 'and one click clears it');
        await done(page);
    }

    // ---------------------------------------------------------------------------------------------
    section('The names under the box');
    {
        const page = await open('on');
        await page.click('#ph-q'); await page.keyboard.type('hart');
        const names = await page.locator('.ph-names li > span:first-child').allInnerTexts();
        check(['Thomas Hartley', 'Mary Ann Hartley', 'Marguerite Hartley', 'Susan Hartley'].every(n => names.includes(n)), 'the people who are in a picture', names.join(', '));
        check(!/\d{4}/.test(await page.locator('.ph-names li', { hasText: 'Susan' }).innerText()), 'a living person without years', await page.locator('.ph-names li', { hasText: 'Susan' }).innerText());
        check(await page.getAttribute('#ph-q', 'aria-expanded') === 'true', 'the box says the list is there');
        const top = await page.evaluate(() => scrollY);
        await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowUp');
        const id = await page.getAttribute('#ph-q', 'aria-activedescendant');
        check(id === 'ph-name-0' && await page.locator('#ph-name-0').getAttribute('aria-selected') === 'true' && await page.evaluate(() => scrollY) === top, 'down and up move in the list, not on the page', id);
        await page.keyboard.press('ArrowUp');
        check(await page.locator('.ph-names li').last().getAttribute('aria-selected') === 'true', 'and round to its end');
        await shot(page, 'names');
        await page.keyboard.press('ArrowDown');
        const who = names[0]; await page.keyboard.press('Enter'); await settled(page);
        check(await page.inputValue('#ph-q') === who && /^#person=/.test(await hash(page)) && await page.locator('.ph-names').isHidden(), 'Enter chooses the person', await hash(page));
        const mine = await page.$$eval('.ph-view:not([hidden]) .ph-tile', a => a.filter(t => !t.hidden).map(t => t.querySelector('.ph-who').textContent));
        check(mine.length > 0 && mine.every(t => t.includes(who)), 'and only their pictures stay', mine.join(' | '));
        await page.keyboard.press('Home'); await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight');
        check(await page.evaluate(() => document.activeElement.id === 'ph-q' && document.activeElement.selectionStart === 2), 'left and right in the box move the cursor, not the wall');
        await page.keyboard.press('Escape');
        check(await page.inputValue('#ph-q') === '' && (await shown(page)).length === 19, 'Escape clears it');
        await page.keyboard.type('morrow'); await page.click('.ph-names li');
        check(await page.inputValue('#ph-q') === 'Henri Moreau', 'a click chooses too, by a name he was also called');
        await page.click('.ph-clear');
        check((await shown(page)).length === 19 && await at(page) === 'ph-q', 'Clear clears it, and the box keeps the cursor');
        await done(page);
    }

    // ---------------------------------------------------------------------------------------------
    section('The keys on the wall');
    {
        const page = await open('on', null, { viewport: { width: 900, height: 640 } });
        const ids = await shown(page);
        await page.evaluate(() => document.querySelector('.ph-view:not([hidden]) .ph-tile a').focus());
        check(await page.$$eval('.ph-view:not([hidden]) .ph-tile a[tabindex="0"]', a => a.length) === 1, 'one Tab stop for the whole wall');
        await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight');
        check(await at(page) === ids[2], 'right moves to the next, into the next group too', await at(page));
        await page.keyboard.press('ArrowLeft');
        check(await at(page) === ids[1], 'left moves back');
        await page.evaluate(() => document.querySelector('.ph-view:not([hidden]) .ph-tile a').focus());
        await page.keyboard.press('ArrowLeft');
        check(await at(page) === ids[0], 'and stops at the first');
        const place = () => page.evaluate(() => { const r = document.activeElement.getBoundingClientRect(); return { top: r.top + scrollY, mid: r.left + r.width / 2 }; });
        let ok = true, last = await place(), steps = 0;
        for (let i = 0; i < 30; i++) {
            const was = await at(page); await page.keyboard.press('ArrowDown');
            if (await at(page) === was) break;
            await page.waitForTimeout(60);
            const now = await place(); steps++;
            if (now.top <= last.top || !(await inView(page))) ok = false;
            last = now;
        }
        check(ok && steps > 5, 'down moves a row at a time and the tile is always in view', steps);
        const bottom = await at(page);
        check(ids.slice(-6).includes(bottom), 'to the last row', bottom);
        await page.keyboard.press('ArrowUp'); await page.waitForTimeout(60);
        check((await place()).top < last.top && await inView(page), 'up moves back a row');
        await page.keyboard.press('/');
        check(await at(page) === 'ph-q', '/ goes to the search');
        await page.keyboard.type('a/b');
        check(await page.inputValue('#ph-q') === 'a/b', 'and is a letter once you are there');
        await page.keyboard.press('Escape');
        await type(page, 'hartley'); const few = await shown(page);
        await page.evaluate(() => document.querySelector('.ph-view:not([hidden]) .ph-tile a[tabindex="0"]').focus());
        for (let i = 0; i < few.length; i++) await page.keyboard.press('ArrowRight');
        check(await at(page) === few[few.length - 1], 'the arrows pass over what the search has hidden');
        await page.keyboard.press('Escape');
        check((await shown(page)).length === 19 && await at(page) === few[few.length - 1], 'Escape on the wall clears the search and stays on the tile');
        const ring = await page.evaluate(() => { const c = getComputedStyle(document.activeElement.querySelector('.ph-pic')); return c.outlineStyle + ' ' + c.outlineWidth; });
        check(ring === 'solid 3px', 'the tile with the keyboard has a ring', ring);
        await page.keyboard.press('Enter');
        check(await opened(page), 'Enter opens it'); await page.keyboard.press('Escape'); await closed(page); await settled(page);
        await page.keyboard.press(' ');
        check(await opened(page), 'so does Space');
        await done(page);
    }

    // ---------------------------------------------------------------------------------------------
    section('The viewer');
    {
        const page = await open('on', null, { viewport: { width: 1000, height: 640 } });
        const title = () => page.locator('#lbTitle').innerText(), n = () => page.locator('.mv-count').innerText();
        const list = await type(page, 'henri'); await settled(page);
        const start = await page.evaluate(() => history.length);
        await page.click('.ph-view:not([hidden]) .ph-tile a[href="#photo=' + list[1] + '"]'); await opened(page);
        check(await n() === '2 of ' + list.length, 'it has the pictures on show, in their order', await n());
        check(await hash(page) === '#q=henri&photo=' + list[1], 'the picture has its own address', await hash(page));
        check(await page.locator('.lightbox, #lightbox').count() === 1, 'there is one viewer on the page');
        await page.keyboard.press('ArrowRight'); await page.waitForTimeout(100);
        check(await hash(page) === '#q=henri&photo=' + list[2], 'the address follows the arrows', await hash(page));
        check(/Henri Moreau/.test(await page.locator('.mv-side').innerText()), 'and the viewer tells who is in it');
        await page.keyboard.press('Escape'); await closed(page); await settled(page);
        check(await at(page) === list[2] && await inView(page), 'Escape comes back to the tile last seen', await at(page));
        check(await hash(page) === '#q=henri' && await page.inputValue('#ph-q') === 'henri', 'with the search as it was', await hash(page));
        // Back
        await page.keyboard.press('Enter'); await opened(page);
        await page.goBack(); check(await closed(page), 'Back closes the viewer');
        await settled(page);
        check(await hash(page) === '#q=henri' && await at(page) === list[2], 'and stays on the page, on the tile', await hash(page));
        await page.goForward(); check(await opened(page), 'Forward opens it again');
        await page.click('#lbClose'); await closed(page); await settled(page);
        check(await page.evaluate(() => history.length) <= start + 1, 'opening and closing does not fill the history');
        // far down the page
        await page.click('.ph-clear');
        await page.evaluate(() => window.scrollTo({ top: 1e6, behavior: 'instant' })); await page.waitForTimeout(300);
        await page.locator('.ph-view:not([hidden]) .ph-tile a').last().click(); await opened(page);
        const y = await page.evaluate(() => scrollY);
        await page.keyboard.press('Escape'); await closed(page); await settled(page);
        check(Math.abs(await page.evaluate(() => scrollY) - y) < 3, 'the page is where it was');
        for (let i = 0; i < 1; i++) await page.keyboard.press('Enter');
        await opened(page);
        for (let i = 0; i < 12; i++) { await page.keyboard.press('ArrowLeft'); await page.waitForTimeout(30); }
        await page.keyboard.press('Escape'); await closed(page); await settled(page);
        check(await inView(page) && await page.evaluate(() => scrollY) < y - 200, 'after moving far, the wall is at the picture last seen');
        await shot(page, 'returned');
        // a document of pages
        await page.goto('about:blank'); await page.goto(srv.on.url + '/photos.html#photo=the-mill-notebook&page=4'); await page.waitForSelector('#ph[data-ready]'); await opened(page);
        check(/page 4 of 6/.test(await title()), 'a link to a page of a document opens that page', await title());
        await settled(page); await page.reload(); await page.waitForSelector('#ph[data-ready]');
        check(await opened(page) && /page 4 of 6/.test(await title()), 'and so does loading it again');
        check(/Notes on orchards/.test(await page.locator('.mv-side').innerText()), 'with its own words');
        await page.keyboard.press('ArrowRight'); await page.waitForTimeout(100);
        check(/page 5 of 6/.test(await title()) && /page=5/.test(await hash(page)), 'the arrows turn its pages', await title() + ' ' + await hash(page));
        await page.keyboard.press('Escape'); await closed(page); await settled(page);
        check(await at(page) === 'the-mill-notebook', 'and it closes on its tile');
        await type(page, 'ferries'); await page.click('.ph-view:not([hidden]) .ph-tile:not([hidden]) a'); await opened(page);
        check(/page 6 of 6/.test(await title()), 'a document found by a page opens there', await title());
        await done(page);
    }
    {
        const page = await open('on', '#photo=' + G + 'census-1881-crop');
        check(await opened(page) && /Hartley household/.test(await page.locator('#lbTitle').innerText()), 'the link of another cut opens its picture');
        await page.goBack().catch(() => null); check(await closed(page) && /photos\.html$/.test(page.url().split('#')[0]), 'Back from a link closes it and stays on the page');
        await done(page);
        const p2 = await open('on', '#q=porch&kind=photo');
        check(await p2.inputValue('#ph-q') === 'porch' && (await shown(p2)).length === 1 && await p2.locator('.ph-chip[data-kind=photo]').getAttribute('aria-pressed') === 'true', 'a link to a search opens as it was');
        await done(p2);
        const p3 = await open('on', '#person=henri-moreau');
        check(await p3.inputValue('#ph-q') === 'Henri Moreau' && (await shown(p3)).length === 3, 'so does a link to a person');
        await done(p3);
        const p4 = await open('on', '#photo=no-such-picture');
        check(!(await isOpen(p4)) && (await shown(p4)).length === 19 && await hash(p4) === '', 'a link to nothing shows the wall');
        await done(p4);
    }

    // ---------------------------------------------------------------------------------------------
    section('A phone, German, less motion, no JavaScript, by family');
    {
        const page = await open('many', null, { viewport: { width: 390, height: 780 }, phone: true });
        const rows = await page.$$eval('#ph-1870 .ph-tile', a => { const r = {}; a.forEach(t => { const y = Math.round(t.getBoundingClientRect().top); r[y] = (r[y] || 0) + 1; }); return Object.values(r).slice(0, -1); });
        check(rows.length > 3 && rows.every(n => n === 2 || n === 3), 'two or three to a row', rows.join(' '));
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'nothing is wider than the phone');
        check(await page.$$eval('.ph-chip', a => a.filter(c => !c.hidden).every(c => { const r = c.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.height >= 32; })), 'every chip can be reached');
        check(await page.locator('.ph-keys').isHidden(), 'no talk of keys');
        await shot(page, 'phone');
        await page.locator('.ph-view:not([hidden]) .ph-tile a').first().tap(); await opened(page);
        const st = await page.locator('#lbStage').boundingBox(), before = await page.locator('.mv-count').innerText();
        await page.mouse.move(st.x + st.width * .8, st.y + st.height / 2); await page.mouse.down();
        await page.mouse.move(st.x + st.width * .2, st.y + st.height / 2, { steps: 6 }); await page.mouse.up(); await page.waitForTimeout(250);
        check(/^1 of/.test(before) && /^2 of/.test(await page.locator('.mv-count').innerText()), 'a swipe moves to the next', await page.locator('.mv-count').innerText());
        await done(page);

        const de = await open('on', '#q=fabrik', { lang: 'de' });
        check(await de.locator('html').getAttribute('lang') === 'de' && await de.getAttribute('#ph-q', 'placeholder') === 'Namen, Orte, Jahre, Wörter suchen', 'German: the box');
        check(await de.locator('.ph-chip').first().innerText() === 'Alle 1' && await count(de) === '1 von 19 Bildern', 'the chips and the count', await count(de));
        check(await de.locator('.ph-tile:visible .ph-title').innerText() === 'Thomas in der Fabrik, 1890', 'the titles the site has in German');
        await de.click('.ph-clear');
        check(await de.locator('.ph-view[data-view=time] .ph-h').last().innerText().then(t => /Ohne Jahr/i.test(t)), 'the headings');
        await shot(de, 'german');
        await done(de);

        const less = await open('on', null, { reduced: true });
        check(await less.evaluate(() => getComputedStyle(document.querySelector('.ph-pic img')).transitionDuration === '0s'), 'less motion: pictures do not fade in');
        await done(less);

        const plain = await open('on', null, { noScript: true });
        check(await plain.locator('.ph-view[data-view=people] .ph-tile[id] noscript').count() === 19, 'without JavaScript the pictures are in the page');
        await done(plain);

        const time = await open('nobody', '', { people: true });
        check(!(await time.locator('.ph-by').count()) && (await time.locator('.ph-jump:visible').allInnerTexts()).includes('1950s') && (await shown(time)).length > 5, 'a site whose pictures have no people is by time, with nothing to turn');
        await done(time);
    }

    // ---------------------------------------------------------------------------------------------
    section('A thousand pictures');
    {
        const page = await open('many', '', { people: true });
        const turn = await page.evaluate(() => { const t = performance.now(); document.querySelector('.ph-by [data-view=time]').click(); document.documentElement.offsetHeight; return performance.now() - t; });
        console.log('       turning 1,019 pictures to the timeline: ' + Math.round(turn) + ' ms');
        check(turn < 400, 'the turn to the timeline is quick', Math.round(turn));
        check((await shown(page)).length === 1019, 'they are all on one page');
        const bytes = fs.statSync(path.join(many, 'photos-index.json')).size;
        const ms = await page.evaluate(() => {
            const q = document.getElementById('ph-q'), out = [];
            for (const s of ['m', 'ma', 'mad', 'made', 'made u', 'made up l', 'made up leeds', 'made up leeds 19', 'hartl', 'hartly', 'moraeu', 'whitby 1900', 'zzz', '']) {
                const t = performance.now(); q.value = s; q.dispatchEvent(new Event('input')); document.documentElement.offsetHeight; out.push(Math.round((performance.now() - t) * 10) / 10);
            }
            return out;
        });
        const mid = ms.slice().sort((a, b) => a - b)[ms.length >> 1];
        console.log('       each search, with the page laid out again: ' + ms.join(', ') + ' ms; the index is ' + Math.round(bytes / 1024) + ' KB');
        check(mid < 50, 'a search takes under 50 ms', mid);
        const t = await page.evaluate(() => { const a = document.querySelectorAll('.ph-view:not([hidden]) .ph-tile a')[500], t = performance.now(); a.click(); document.documentElement.offsetHeight; return performance.now() - t; });
        console.log('       the viewer opened on 1,019 pictures in ' + Math.round(t) + ' ms');
        check(await isOpen(page) && t < 250, 'the viewer opens at once', Math.round(t));
        const before = page.requested.filter(p => /\/many\//.test(p)).length;
        check(before < 400, 'and has not loaded every picture', before);
        await done(page);
    }

    section('Everywhere');
    check(!errors.length, 'no page error', errors.join('; '));
    check(!external.length, 'nothing off the machine was asked for', [...new Set(external)].join(', '));

    await browser.close();
    for (const k of Object.keys(srv)) await srv[k].close();
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log(H.state.failures ? '\n' + H.state.failures + ' failed' : '\nAll the Photos page checks passed.');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
