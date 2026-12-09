/* The site chat, against the sample family: the button, a question answered from the
 * site's own pages, and a question the site does not cover.
 *
 *   node tests/check-chat.js
 *   SHOTS=dir node tests/check-chat.js
 *
 * Starts tools/chat-proxy.py with no key, so the answer is quoted from the passages.
 * Needs Node 18 or later and Playwright with Chromium.
 */
const fs = require('fs'), path = require('path'), http = require('http'), cp = require('child_process');
const { chromium } = require('playwright');
const { ROOT, check, serveStatic, tmpdir, state } = require('./helpers');
const SHOTS = process.env.SHOTS || '';

function startProxy() {
    return new Promise((resolve, reject) => {
        const proc = cp.spawn('python3', [path.join(ROOT, 'tools', 'chat-proxy.py'), '--port', '0'], { stdio: ['ignore', 'pipe', 'pipe'] });
        let buf = '', err = '';
        const timer = setTimeout(() => reject(new Error('proxy did not start: ' + err)), 8000);
        proc.stdout.on('data', d => {
            buf += d.toString();
            const m = buf.match(/chat-proxy (\S+):(\d+)/);
            if (m) { clearTimeout(timer); resolve({ proc, port: m[2] }); }
        });
        proc.stderr.on('data', d => { err += d.toString(); });
        proc.on('exit', code => { if (!/chat-proxy/.test(buf)) reject(new Error('proxy exited ' + code + ' ' + err)); });
    });
}

function status(port) {
    return new Promise((resolve, reject) => {
        http.get('http://127.0.0.1:' + port + '/status', res => {
            let b = '';
            res.on('data', d => { b += d; });
            res.on('end', () => { try { resolve(JSON.parse(b)); } catch (e) { reject(e); } });
        }).on('error', reject);
    });
}

async function shot(page, name) {
    if (!SHOTS) return;
    fs.mkdirSync(SHOTS, { recursive: true });
    await page.screenshot({ path: path.join(SHOTS, name) });
}

async function ask(page, q, pattern) {
    const box = page.locator('#site-chat');
    await box.getByLabel('Question', { exact: true }).fill(q);
    await box.getByRole('button', { name: 'Send' }).click();
    await page.waitForFunction(re => new RegExp(re, 'i').test(document.querySelector('#site-chat .sc-log').innerText), pattern, { timeout: 10000 });
}

(async () => {
    const proxy = await startProxy();
    const tmp = tmpdir('engine-chat-');
    const site = path.join(tmp, 'site');
    fs.cpSync(path.join(ROOT, 'sample'), site, { recursive: true });
    const cfg = JSON.parse(fs.readFileSync(path.join(site, 'site.config.json'), 'utf8'));
    cfg.chat = {
        enabled: true,
        name: 'Guide',
        greeting: 'Ask a question about this family. I answer only from the pages and records on this site.',
        endpoint: 'http://127.0.0.1:' + proxy.port + '/chat'
    };
    fs.writeFileSync(path.join(site, 'site.config.json'), JSON.stringify(cfg, null, 1));
    const dist = path.join(tmp, '_site');
    cp.execFileSync('python3', [path.join(ROOT, 'build', 'build_site.py'), '--site', site, '--out', dist], { stdio: 'inherit' });

    const build = JSON.parse(fs.readFileSync(path.join(dist, 'engine-build.json'), 'utf8'));
    const chat = require(path.join(dist, 'engine', build.engine, 'chat.js'));
    const idx = JSON.parse(fs.readFileSync(path.join(dist, 'chat', 'index.json'), 'utf8'));
    const hits = chat.rank(idx.passages, 'Where did Thomas Hartley live?');
    check(hits.some(h => /Park Row|Leeds/.test(h.text)), 'the index search finds Park Row or Leeds', hits.map(h => h.title).join(', '));
    check(chat.rank(idx.passages, 'What is the capital of Japan?').length === 0, 'an unrelated question matches nothing');
    check(!/Tokyo/.test(hits.map(h => h.text).join(' ')), 'the passages for that question do not mention Tokyo');

    const srv = await serveStatic(dist);
    const browser = await chromium.launch();
    const errors = [];
    try {
        const desk = await browser.newContext({ viewport: { width: 1280, height: 800 } });
        const page = await desk.newPage();
        page.on('pageerror', e => errors.push(String(e)));
        await page.goto(srv.url + '/index.html', { waitUntil: 'load' });
        const guide = page.getByRole('button', { name: 'Ask Guide' });
        const stuart = page.getByRole('button', { name: 'Ask Stuart' });
        await guide.waitFor({ timeout: 10000 });
        await stuart.waitFor({ timeout: 10000 });
        await page.waitForFunction(() => {
            const g = document.querySelector('.sc-launch'), s = document.querySelector('.st-launch');
            if (!g || !s) return false;
            const a = g.getBoundingClientRect(), b = s.getBoundingClientRect();
            if (a.height < 8 || b.height < 8) return false;
            return !(a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y);
        }, null, { timeout: 8000 });
        check(true, 'Ask Guide sits clear of Ask Stuart');
        await shot(page, 'chat-buttons.png');

        await guide.click();
        await page.getByText('Ask a question about this family.').waitFor();
        await ask(page, 'Where did Thomas Hartley live?', 'Leeds|Park Row');
        const answer = await page.locator('.sc-log').innerText();
        check(/from the site/i.test(answer), 'the answer names the passages it used');
        const bots = await page.locator('.sc-msg--bot').allInnerTexts();
        check(bots.every(t => !/Tokyo/.test(t)), 'no answer invents a place the site does not mention');
        await shot(page, 'chat-answer.png');
        await ask(page, 'What is the capital of Japan?', 'could not find anything');
        await shot(page, 'chat-nothing.png');
        const afterHome = await status(proxy.port);
        check(afterHome.requests === 1, 'only the question the site can cover called the service', JSON.stringify(afterHome));

        const askCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
        const askPage = await askCtx.newPage();
        askPage.on('pageerror', e => errors.push(String(e)));
        await askPage.goto(srv.url + '/ask.html', { waitUntil: 'load' });
        await askPage.getByRole('button', { name: 'Ask Guide' }).click();
        await ask(askPage, 'Where did Thomas Hartley live?', 'Leeds|Park Row');
        await shot(askPage, 'chat-on-stuart.png');
        const afterAsk = await status(proxy.port);
        check(afterAsk.requests === 2, "Stuart's page allows the call", JSON.stringify(afterAsk));

        const phoneCtx = await browser.newContext({ viewport: { width: 390, height: 844 } });
        const phone = await phoneCtx.newPage();
        phone.on('pageerror', e => errors.push(String(e)));
        await phone.goto(srv.url + '/index.html', { waitUntil: 'load' });
        await phone.getByRole('button', { name: 'Ask Guide' }).click();
        await ask(phone, 'Where did Thomas Hartley live?', 'Leeds|Park Row');
        const box = await phone.locator('.sc-panel').boundingBox();
        check(box && box.x >= 0 && box.x + box.width <= 390 + 1, 'the window fits a phone', JSON.stringify(box));
        await shot(phone, 'chat-phone.png');
        check(errors.length === 0, 'no page errors', errors.join('; '));
    } finally {
        await browser.close();
        await srv.close();
        proxy.proc.kill();
    }
    console.log(state.failures ? '\n' + state.failures + ' failed' : '\nall passed');
    process.exit(state.failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
