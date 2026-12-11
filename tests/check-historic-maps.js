/* Then on the family map: Britain, Ireland and a covered place in the United States, and not Italy, Canada or France.
 *
 *   node tests/check-historic-maps.js              builds the made-up sample with historic maps on
 *   SHOTS=dir node tests/check-historic-maps.js    also saves screenshots to dir
 *
 * Needs Node 18 or later and Playwright with Chromium. The USGS query is answered here, not on the network.
 * Only the made-up sample family (sample/) is used. The MapTiler value in the fixture is not a real key.
 */
const fs = require('fs'), path = require('path'), http = require('http'), cp = require('child_process');
const { ROOT, check, section, state, tmpdir } = require('./helpers');
const { chromium } = require('playwright');

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.pbf': 'application/x-protobuf' };

function serve(dir) {
    return new Promise(res => {
        const srv = http.createServer((req, rsp) => {
            const p = decodeURIComponent(req.url.split('?')[0].split('#')[0]);
            const f = path.join(dir, p === '/' ? 'index.html' : p);
            if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { rsp.writeHead(404); return rsp.end('not found'); }
            rsp.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
            fs.createReadStream(f).pipe(rsp);
        });
        srv.listen(0, '127.0.0.1', () => res({ url: 'http://127.0.0.1:' + srv.address().port + '/', close: () => srv.close() }));
    });
}

function place(id, name, lat, lng, country) {
    return {
        id: id, name: name, historicName: name, variants: [], kind: 'town', address: name, modernAddress: name,
        precision: 'town', lat: lat, lng: lng, uncertaintyMetres: 500, coordinateMethod: null, coordinatePrecision: 'town',
        coordinateSourceIds: [], drawAs: 'pin', inHomeRegion: false, noProvenLink: false, standsToday: 'unknown',
        standsTodaySource: '', todayNote: '', status: 'published', significance: '', blurb: null, blurbSourceIds: [],
        boundary: null, historicMap: null, images: [], streetView: null, streetViewReason: null, country: country,
        events: [{
            id: 'ev-' + id, type: 'lived', personIds: ['jean-baptiste-moreau'], date: '1900', dateStart: '1900-01-01',
            dateEnd: '1900-12-31', datePrecision: 'year', approximate: false, factRef: '', pages: [], recordCrops: [],
            sourceIds: [], confidence: 'confirmed', familyStatement: false, summary: 'A made-up stay.'
        }]
    };
}

(async () => {
    const tmp = tmpdir('engine-historic-');
    const site = path.join(tmp, 'src');
    cp.execFileSync('cp', ['-a', path.join(ROOT, 'sample'), site]);
    const cfgPath = path.join(site, 'site.config.json');
    const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    cfg.map.historicMaps = 'vintage';
    cfg.map.maptilerKey = 'test-key';
    fs.writeFileSync(cfgPath, JSON.stringify(cfg, null, 1));
    const out = path.join(tmp, 'site');
    cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', out], { stdio: 'pipe' });
    const placesPath = path.join(out, 'data', 'places.json');
    const places = JSON.parse(fs.readFileSync(placesPath, 'utf8'));
    places.places.push(
        place('new-rochelle', 'New Rochelle', 40.911, -73.782, 'United States'),
        place('dublin', 'Dublin', 53.349, -6.261, 'Ireland'),
        place('naples', 'Naples', 40.852, 14.268, 'Italy'),
        place('montreal', 'Montreal', 45.501, -73.567, 'Canada')
    );
    fs.writeFileSync(placesPath, JSON.stringify(places));

    const srv = await serve(out);
    const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    await ctx.route(/https?:\/\//, route => {
        const url = route.request().url();
        if (url.startsWith(srv.url)) return route.continue();
        if (/USGS_Historical_Topographic_Maps/.test(url) && /\/query/.test(url)) {
            const count = url.indexOf('40.911') >= 0 ? 4 : 0;
            return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ count: count }) });
        }
        if (/historical1\.arcgis\.com/.test(url) && /exportImage/.test(url)) {
            return route.fulfill({ status: 200, contentType: 'image/png', body: PNG });
        }
        return route.abort();
    });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    const shot = async name => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, name + '.png') }); } };

    async function openPlace(id) {
        await page.goto(srv.url + 'map.html?place=' + id, { waitUntil: 'load' });
        await page.waitForFunction(() => window.FM && FM.ready, null, { timeout: 30000 });
        await page.waitForSelector('#panelBody .pn-tn [data-style-set="then"]');
    }
    async function thenButton() {
        return page.evaluate(() => {
            const b = document.querySelector('#panelBody .pn-tn [data-style-set="then"]');
            const ed = document.getElementById('edition');
            return { disabled: b.disabled, title: b.title || '', edition: ed && !ed.hidden ? ed.textContent : '' };
        });
    }

    section('Great Britain keeps the year edition');
    await openPlace('soho');
    let t = await thenButton();
    check(!t.disabled, 'Soho offers Then', t.title);
    await page.click('#panelBody .pn-tn [data-style-set="then"]');
    await page.waitForFunction(() => { const e = document.getElementById('edition'); return e && !e.hidden && /1885/.test(e.textContent); }, null, { timeout: 10000 });
    t = await thenButton();
    check(/1885/.test(t.edition) && /National Library of Scotland/.test(t.edition), 'the 1881 stay uses the 1885 Ordnance Survey', t.edition);
    await shot('soho-then');

    section('Ireland uses the 1940 Bartholomew sheet');
    await openPlace('dublin');
    t = await thenButton();
    check(!t.disabled, 'Dublin offers Then', t.title);
    await page.click('#panelBody .pn-tn [data-style-set="then"]');
    await page.waitForFunction(() => { const e = document.getElementById('edition'); return e && !e.hidden && /Ireland/.test(e.textContent); }, null, { timeout: 10000 });
    t = await thenButton();
    check(/Bartholomew/.test(t.edition) && /1940/.test(t.edition), 'Dublin names the 1940 Ireland sheet', t.edition);
    await shot('dublin-then');

    section('A covered place in the United States uses the USGS sheet from about 1900');
    await openPlace('new-rochelle');
    await page.waitForFunction(() => { const b = document.querySelector('#panelBody .pn-tn [data-style-set="then"]'); return b && !b.disabled; }, null, { timeout: 10000 });
    t = await thenButton();
    check(!t.disabled, 'New Rochelle offers Then once a 1900 sheet is known', t.title);
    await page.click('#panelBody .pn-tn [data-style-set="then"]');
    await page.waitForFunction(() => { const e = document.getElementById('edition'); return e && !e.hidden && /1900/.test(e.textContent); }, null, { timeout: 10000 });
    t = await thenButton();
    check(/USGS/.test(t.edition) && /1900/.test(t.edition) && /Geological Survey/.test(t.edition), 'New Rochelle names the USGS sheet', t.edition);
    await shot('new-rochelle-then');

    section('Italy, Canada and France do not offer Then');
    for (const [id, label] of [['naples', 'Naples'], ['montreal', 'Montreal'], ['le-havre', 'Le Havre']]) {
        await openPlace(id);
        t = await thenButton();
        check(t.disabled && /do not cover this place/.test(t.title), label + ' leaves Then off', t.title);
        await shot(id + '-no-then');
    }

    check(!errors.length, 'no page errors', errors.join(' | '));
    await browser.close();
    srv.close();
    console.log(state.failures ? '\n' + state.failures + ' check(s) failed.' : '\nAll checks passed.');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
