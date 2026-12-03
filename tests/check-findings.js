/* Findings grouped by source, in a browser, against a made-up site (tests/findings_fixtures.py): two publications, a
 * source with 25 findings, one with 10, the 1881 census page with 5 (two with their own verified highlight), a
 * duplicate, and a living person who is never shown.
 *
 *   node tests/check-findings.js          SHOTS=dir saves screenshots
 *
 * One source is one card; its findings are under it, each with its own type; a big group opens with "Show all";
 * "Show the passage" (or a click on the finding) opens the viewer on that finding's own highlight; the counts tell
 * findings and sources apart; links to a finding land even when it is folded away; a profile in the tree and a site's
 * own page show the same cards.
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;
const SHOTS = process.env.SHOTS && path.resolve(process.env.SHOTS);
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

function run(args) { cp.execFileSync('python3', args, { stdio: 'pipe' }); }

(async () => {
    const tmp = H.tmpdir('engine-findings-');
    run([path.join(H.ROOT, 'tests', 'findings_fixtures.py'), tmp]);
    const B = path.join(H.ROOT, 'build', 'build_site.py');
    run([B, '--site', path.join(tmp, 'v1'), '--out', path.join(tmp, 'o1'), '--previous', 'none', '--now', '2026-11-20T10:00:00Z']);
    run([B, '--site', path.join(tmp, 'v2'), '--out', path.join(tmp, 'o2'), '--previous', path.join(tmp, 'o1'), '--now', '2026-11-27T10:00:00Z']);
    const out = path.join(tmp, 'o2');
    const hist = JSON.parse(fs.readFileSync(path.join(out, 'discoveries', 'history.json'), 'utf8'));
    const srv = await H.serveStatic(out);
    const browser = await chromium.launch();
    const errors = [];
    async function open(p, opts) {
        opts = opts || {};
        const c = await browser.newContext({ viewport: opts.viewport || { width: 1280, height: 900 }, reducedMotion: 'reduce' });
        await c.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
        await c.addInitScript(v => { try { if (v) localStorage.setItem('fse-timeline-visit:/discoveries.html', v); } catch (e) { /* none */ } }, opts.visit || '');
        const page = await c.newPage();
        page.on('pageerror', e => errors.push(p + ': ' + e.message));
        await page.goto(srv.url + p, { waitUntil: 'load' });
        await page.waitForTimeout(400);
        return page;
    }
    const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png') }); };
    const viewer = page => page.evaluate(() => ({
        open: !!window.FamilyMediaViewer && FamilyMediaViewer.isOpen(),
        selected: [...document.querySelectorAll('.mv-box.is-selected')].map(b => b.getAttribute('data-hl')),
    }));
    const waitSelected = (page, id) => page.waitForFunction(id => !!document.querySelector('.mv-box.is-selected[data-hl="' + id + '"]'), id, { timeout: 8000 }).then(() => true, () => false);
    const g25 = hist.groups.find(g => g.count === 25), census = hist.groups.find(g => g.sourceId === 'census-1881-leeds');
    const byText = t => hist.entries.find(e => e.headline.indexOf(t) >= 0);

    section('One card for each source, its findings under it');
    {
        const page = await open('/discoveries.html');
        const card = page.locator('#src-' + g25.id);
        check(await card.count() === 1, 'the register is one card');
        check((await card.locator('.tl-src-kind').textContent()).trim() === '25 findings from this source', 'it says how many findings came from it');
        check(await card.locator('img').count() === 0 && await page.locator('#src-' + census.id + ' img').count() === 1, 'one picture at most, on the card, not on each finding');
        const shown = await card.locator('.tl-finding').evaluateAll(fs => fs.filter(f => !f.closest('details:not([open])')).length);
        check(shown === 3, 'a big group shows its first three findings', String(shown));
        await shot(page, 'findings-folded');
        await card.locator('details.tl-findings-more > summary').click();
        const all = await card.locator('.tl-finding').evaluateAll(fs => fs.filter(f => !f.closest('details:not([open])')).length);
        check(all === 25, '"Show all 25 findings" opens every one', String(all));
        check((await card.locator('details.tl-findings-more > summary').innerText()).trim() === 'Show fewer', 'and then offers to fold them again');
        const types = await card.locator('.tl-finding').evaluateAll(fs => [...new Set(fs.map(f => f.dataset.type))].sort().join(','));
        check(types === 'connection,record', 'each finding keeps its own type', types);
        const c5 = page.locator('#src-' + census.id);
        check(await c5.locator('details').count() === 0 && await c5.locator('.tl-finding:visible').count() === 5, 'a small group is open from the start');
        check(!(await page.content()).includes('Susan'), 'the living person is not on the page');
        await page.context().close();
    }

    section('Each finding opens its own passage');
    {
        const page = await open('/discoveries.html#src-' + census.id);
        const thomas = byText('Thomas Hartley as head'), mary = byText('Mary Ann Hartley as his wife');
        await page.locator('#find-' + thomas.id + ' a.tl-passage').click();
        check(await waitSelected(page, 'h-thomas'), 'Thomas\'s "Show the passage" opens the census page on his line');
        let v = await viewer(page);
        check(v.open && v.selected.join() === 'h-thomas', 'and only his line is selected', JSON.stringify(v));
        await shot(page, 'findings-passage-thomas');
        await page.keyboard.press('Escape');
        await page.locator('#find-' + mary.id + ' a.tl-passage').click();
        check(await waitSelected(page, 'h-mary'), 'Mary Ann\'s opens the same page on her line, a different place');
        await page.keyboard.press('Escape');
        check(!(await viewer(page)).open, 'Escape closes it');
        await page.locator('#find-' + thomas.id + ' .tl-finding-text').click();
        check(await waitSelected(page, 'h-thomas'), 'a click on the finding itself opens its passage too');
        await page.keyboard.press('Escape');
        const house = byText('census night');
        check(await page.locator('#find-' + house.id + ' a.tl-passage').count() === 0, 'a finding with no passage of its own offers none');
        await page.locator('#src-' + census.id + ' a.tl-thumb-link').click();
        await page.waitForTimeout(500);
        check((await viewer(page)).open, 'the card\'s picture opens the document in the viewer');
        await page.keyboard.press('Escape');
        await page.context().close();
    }

    section('Findings and sources are counted apart');
    {
        const page = await open('/discoveries.html', { visit: '2026-11-25T00:00:00Z' });
        const text = (await page.locator('#tlBannerText').textContent()).trim();
        check(/^2 new findings from 1 source since your last visit on /.test(text), 'the banner counts the two new findings and their one source', text);
        const card = page.locator('#src-' + census.id);
        check(await card.evaluate(c => c.classList.contains('is-new')), 'the source\'s card is marked');
        check(/2 new/.test(await card.locator('.tl-group-head .tl-new-tag').textContent()), 'and says how many of its findings are new');
        check(await card.locator('.tl-finding.is-new').count() === 2, 'the two new findings are marked, the three earlier ones are not');
        const day = (await page.locator('.tl-day[data-date="2026-11-20"] .tl-summary').textContent()).trim();
        check(day === '41 new findings, 39 of them from 6 sources.', 'a day says how many findings from how many sources', day);
        await page.click('#tlFilters summary');
        await page.click('.tl-chips[data-filter="type"] .tl-chip[data-value="connection"]');
        const shown = await page.locator('#src-' + g25.id + ' .tl-finding').evaluateAll(fs => fs.filter(f => !f.hidden).length);
        const want = g25.findings.filter(id => hist.entries.find(e => e.id === id).type === 'connection').length;
        check(shown === want, 'a type filter shows only that type of finding inside a source\'s card', shown + ' vs ' + want);
        await page.context().close();
    }

    section('A link to one finding lands, folded or repeated');
    {
        const last = g25.findings[g25.findings.length - 1];
        const page = await open('/discoveries.html#find-' + last);
        await page.waitForTimeout(500);
        const at = await page.evaluate(id => { const f = document.getElementById('find-' + id); const r = f.getBoundingClientRect(); return { open: !!f.closest('details[open]'), inView: r.top >= 0 && r.top < innerHeight }; }, last);
        check(at.open && at.inView, 'a finding folded inside its source\'s card is opened and shown', JSON.stringify(at));
        const dup = hist.entries.find(e => e.duplicateOf);
        await page.goto(srv.url + '/discoveries.html#find-' + dup.id);
        await page.waitForTimeout(500);
        const lands = await page.evaluate(id => { const a = document.getElementById('find-' + id); const c = a && a.closest('.tl-card'); return c ? c.textContent.indexOf('Choral Society') >= 0 : false; }, dup.id);
        check(lands, 'a link to a finding shown once, as the same words again, lands on it');
        await page.context().close();
    }

    section('A profile in the tree shows the person\'s findings by source');
    {
        const page = await open('/family-tree.html#/person/thomas-hartley');
        await page.waitForTimeout(1200);
        if (!(await page.locator('#pf-finds').count())) { await page.locator('#drExpand').click(); await page.waitForTimeout(600); }
        const sec = page.locator('#pf-finds');
        check(await sec.count() === 1, 'the profile has a Discoveries section');
        check(/^\d+ findings from \d+ sources$/.test((await sec.locator('.tl-embed-count').textContent()).trim()), 'it counts findings and sources');
        const cen = sec.locator('.tl-group', { hasText: 'census' });
        check(await cen.locator('.tl-finding').count() === 4, 'the census card holds his four findings, not Mary Ann\'s');
        await cen.locator('a.tl-passage').first().click();
        check(await waitSelected(page, 'h-thomas'), 'his passage opens on his line here too');
        await page.keyboard.press('Escape');
        await sec.scrollIntoViewIfNeeded();
        await shot(page, 'findings-profile');
        await page.context().close();
    }

    section('A site\'s own page shows the same cards');
    {
        const page = await open('/research-notes.html');
        check(await page.locator('[data-findings="person:thomas-hartley"] .tl-card').count() > 0, 'a person\'s findings');
        check(await page.locator('[data-findings="source:census-1881-leeds"] .tl-group .tl-finding').count() === 5, 'a source and its five findings');
        check(await page.locator('[data-findings="recent"] .tl-list > .tl-card').count() === 3, 'the three newest cards');
        await page.locator('[data-findings="source:census-1881-leeds"] .tl-finding a.tl-passage').first().click();
        await page.waitForTimeout(600);
        check((await viewer(page)).open, 'a passage opens in the viewer from a site\'s page');
        await page.keyboard.press('Escape');
        await page.context().close();
    }

    section('On a phone');
    for (const p of ['/discoveries.html', '/research-notes.html']) {
        const page = await open(p, { viewport: { width: 390, height: 844 } });
        const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        check(over <= 1, p + ': nothing runs off the side', String(over));
        const small = await page.$$eval('.tl-passage, .tl-findings-more > summary > span', els => els.filter(e => e.offsetParent && e.getBoundingClientRect().height < 40).length);
        check(small === 0, p + ': every way into a passage or a fold is at least 40 pixels tall', String(small));
        if (p === '/discoveries.html') { await page.locator('#src-' + census.id).scrollIntoViewIfNeeded(); await shot(page, 'findings-phone'); }
        await page.context().close();
    }

    check(!errors.length, 'no page errors', errors.join(' | '));
    await browser.close();
    srv.close();
    H.state.failures ? console.log("\n" + H.state.failures + " check(s) failed") : console.log("\nall passed");
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
