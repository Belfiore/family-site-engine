/* Every archival picture on a built site is wired to the viewer (docs/archival-media.md, rule 7).
 *
 *   DIST=path/to/_site node tests/check-archival-wiring.js     a real site's build, made with media.viewer on
 *   node tests/check-archival-wiring.js                        the made-up fixture (tests/media_fixtures.py)
 *
 * Opens every page of the build and finds the archival pictures the way the rule says, independently of the viewer:
 * a picture inside one of the containers in engine/media-selectors.json, one marked data-archival, or one whose file
 * is in the site's asset table (media-assets.json); never one in the bar, in a button, on the tree page, in a link to
 * another page, an icon, or one marked data-archival="false". It fails if any of them is not wired (data-mv="1"),
 * and lists the ones that are wired but have no data ("needs data": a warning, not a failure).
 */
const fs = require('fs'), path = require('path'), cp = require('child_process');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;

(async () => {
    let dist = process.env.DIST && path.resolve(process.env.DIST);
    if (!dist) {
        const tmp = H.tmpdir('engine-wiring-');
        cp.execFileSync('python3', [path.join(H.ROOT, 'tests', 'media_fixtures.py'), path.join(tmp, 'src')], { stdio: 'pipe' });
        cp.execFileSync('python3', [path.join(H.ROOT, 'build', 'build_site.py'), '--site', path.join(tmp, 'src'), '--out', path.join(tmp, 'out'), '--previous', 'none'], { stdio: 'pipe' });
        dist = path.join(tmp, 'out');
    }
    const rule = JSON.parse(fs.readFileSync(path.join(H.ROOT, 'engine', 'media-selectors.json'), 'utf8'));
    const cfgText = fs.readFileSync(path.join(dist, 'site-config.js'), 'utf8');
    section('The build at ' + dist);
    if (!/"media"\s*:/.test(cfgText)) {
        check(false, 'the build has the archival viewer on (media.viewer); build the site with it on to check its wiring');
        console.log('\n1 failed'); process.exit(1);
    }
    const table = JSON.parse(fs.readFileSync(path.join(dist, 'media-assets.json'), 'utf8')).assets || {};
    const keys = new Set();
    for (const [k, a] of Object.entries(table)) { keys.add(k); if (a.thumb) keys.add(a.thumb); if (a.original) keys.add(a.original); }
    const pages = fs.readdirSync(dist).filter(n => n.endsWith('.html')).sort();
    const srv = await H.serveStatic(dist);
    const browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    await ctx.route(u => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(u.href), r => r.abort());
    await ctx.addInitScript(() => { try { localStorage.setItem('fs.visitor.v1:/', JSON.stringify({ v: 1, id: null, skipped: true })); } catch (e) { /* none */ } });
    let total = 0, unwired = [], needs = [];
    for (const name of pages) {
        const page = await ctx.newPage();
        try { await page.goto(srv.url + '/' + name, { waitUntil: 'load', timeout: 30000 }); } catch (e) { check(false, name + ' loads', e.message); await page.close(); continue; }
        await page.waitForFunction(() => !window.FamilyMediaViewer || window.FamilyMediaViewer.wired || !document.querySelector('img'), null, { timeout: 8000 }).catch(() => null);
        await page.waitForTimeout(250);
        const found = await page.evaluate(([rule, keys]) => {
            const key = src => { try { const u = new URL(src, location.href); return u.origin === location.origin ? decodeURIComponent(u.pathname).replace(/^\//, '') : u.href; } catch (e) { return src; } };
            const isPage = h => { if (!h) return false; try { const u = new URL(h, location.href); return u.origin === location.origin && !/\.(jpe?g|png|gif|webp|svg|tiff?|pdf)$/i.test(u.pathname); } catch (e) { return false; } };
            const out = [];
            for (const img of document.querySelectorAll('img')) {
                if (rule.never.some(s => img.closest(s))) continue;
                const a = img.closest('a[href]');
                if (a && isPage(a.getAttribute('href')) && img.getAttribute('data-archival') == null) continue;
                const w = +img.getAttribute('width') || 0, h = +img.getAttribute('height') || 0;
                if ((w && w < rule.minSize) || (h && h < rule.minSize)) continue;
                const inBox = rule.containers.some(s => img.closest(s));
                if (/\.(ico|svg)(\?|$)/i.test(img.getAttribute('src') || '') && !inBox && img.getAttribute('data-archival') == null) continue;     // a drawing, not a record
                const byPlace = inBox || rule.images.some(s => img.matches(s));
                const byData = keys.includes(key(img.getAttribute('src'))) || (a && keys.includes(key(a.getAttribute('href'))));
                if (!byPlace && !byData) continue;
                out.push({ src: img.getAttribute('src'), wired: img.getAttribute('data-mv') === '1', needs: img.getAttribute('data-mv-needs') === 'data' });
            }
            return out;
        }, [rule, Array.from(keys)]);
        total += found.length;
        for (const f of found) {
            if (!f.wired) unwired.push(name + ': ' + f.src);
            else if (f.needs) needs.push(name + ': ' + f.src);
        }
        await page.close();
    }
    check(total > 0, 'archival pictures found on the pages: ' + total);
    check(unwired.length === 0, 'every archival picture is wired to the viewer', unwired.slice(0, 10).join(' | ') + (unwired.length > 10 ? ' and ' + (unwired.length - 10) + ' more' : ''));
    console.log('\nneeds data (opens with only what the page says; add it to people.json media or data/assets.json): ' + needs.length);
    needs.slice(0, 40).forEach(n => console.log('  ' + n));
    if (needs.length > 40) console.log('  and ' + (needs.length - 40) + ' more');
    await browser.close(); await srv.close();
    console.log(H.state.failures ? '\n' + H.state.failures + ' failed' : '\nall passed');
    process.exit(H.state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
