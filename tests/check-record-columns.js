/* Story text beside a picture is at least half the column.
 *
 * A site sheet floats figure.record the old way (two figures can sit side by side, and a
 * heading then wraps in the strip that is left) and makes a .split row give the picture
 * the wider column. engine/nav.css loads after that sheet. This page checks the result
 * at desktop, tablet and phone, and that a record link still opens the lightbox.
 *
 *   node tests/check-record-columns.js
 *
 * Needs Node 18 or later and Playwright with Chromium.
 */
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const H = require('./helpers');
const { check, section } = H;

const SITE_CSS = `
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; font: 1.08rem/1.8 Georgia, serif; }
.page-container { max-width: 960px; margin: 0 auto; padding: 2rem; }
.section-header { font-size: 1.45rem; margin: 2.4rem 0 1rem; letter-spacing: 0.5px; }
.prose p { margin: 0 0 1rem; }
.record {
    float: right;
    width: min(340px, 46%);
    margin: 0.2rem 0 1rem 1.2rem;
    border: 1px solid #d4c5a9;
    padding: 0.45rem;
}
.record img { width: 100%; height: auto; display: block; }
@media (max-width: 860px) {
    .record { float: none; width: 100%; max-width: 100%; margin: 0 0 1rem; }
}
.split { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 2.5rem; max-width: 72rem; margin: 3rem auto; padding: 0 1.25rem; }
.split img { width: 100%; height: auto; display: block; }
@media (max-width: 860px) {
    .split { grid-template-columns: 1fr; }
}
.fs-list { list-style: none; margin: 2rem; padding: 0; }
`;

function pageHtml() {
    return `<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Record columns</title>
<link rel="stylesheet" href="site.css">
<link rel="stylesheet" href="engine/nav.css">
<link rel="stylesheet" href="engine/content-pages.css">
</head><body>
<div class="page-container">
    <h2 class="section-header" id="one">Raymond le Gros</h2>
    <figure class="record" id="fig1">
        <a class="record-link" href="tall.svg"><img src="tall.svg" alt="A tall record of Raymond"></a>
        <figcaption>A tall picture with a long caption, so the next heading used to sit in the strip beside it and the figure after this one used to sit beside it as well.</figcaption>
    </figure>
    <div class="prose"><p id="beside">A short paragraph beside the picture.</p></div>
    <h2 class="section-header" id="two">Twenty Lords of Kerry</h2>
    <figure class="record" id="fig2">
        <a class="record-link" href="wide.svg"><img src="wide.svg" alt="A wide chart"></a>
        <figcaption>The chart of the lords.</figcaption>
    </figure>
    <div class="prose"><p id="after">Across the chart the lords run one generation after another, and the words stay wide enough to read in one column.</p></div>
</div>
<div class="split" id="split">
    <div class="visual"><img src="wide.svg" alt="A map of the valley"></div>
    <div class="text"><p id="split-text">The towns sit close together. The words take half of this row, and the picture does not take more.</p></div>
</div>
<ul class="fs-list fs-list--feature">
    <li class="fs-card"><article class="fs-card-in">
        <div class="fs-card-media"><img src="wide.svg" alt=""></div>
        <div class="fs-card-body"><h2 class="fs-card-title">From the valley to the harbour</h2><p class="fs-card-summary">The words sit beside the picture and take half the row.</p></div>
    </article></li>
</ul>
<script src="engine/records.js"></script>
</body></html>`;
}

function svg(w, h, label) {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="100%" height="100%" fill="#e7d7b8"/><text x="24" y="48" font-size="28" fill="#333">${label}</text></svg>`;
}

function measure() {
    const host = document.querySelector('.page-container');
    const hs = getComputedStyle(host);
    const hb = host.getBoundingClientRect();
    const padL = parseFloat(hs.paddingLeft) || 0;
    const padR = parseFloat(hs.paddingRight) || 0;
    const contentW = hb.width - padL - padR;
    const contentLeft = hb.left + padL;
    function box(sel) { const el = document.querySelector(sel); const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height, float: getComputedStyle(el).float }; }
    const fig1 = box('#fig1'), fig2 = box('#fig2'), h2 = box('#two'), beside = box('#beside');
    const figMargin = parseFloat(getComputedStyle(document.querySelector('#fig1')).marginLeft) || 0;
    const textBeside = fig1.left - figMargin - contentLeft;
    const overlap = Math.min(beside.bottom, fig1.bottom) - Math.max(beside.top, fig1.top);
    const figsOverlapX = Math.min(fig1.right, fig2.right) - Math.max(fig1.left, fig2.left);
    const split = document.querySelector('#split');
    const visual = split.querySelector('.visual').getBoundingClientRect();
    const text = split.querySelector('.text').getBoundingClientRect();
    const card = document.querySelector('.fs-card-in');
    const media = card.querySelector('.fs-card-media').getBoundingClientRect();
    const body = card.querySelector('.fs-card-body').getBoundingClientRect();
    return {
        contentW, textBeside, overlap,
        fig1w: fig1.width, fig2w: fig2.width, fig1float: fig1.float,
        fig2Below: fig2.top >= fig1.bottom - 2,
        figsOverlapX,
        headingBelow: h2.top >= fig1.bottom - 2,
        headingW: h2.width,
        splitText: text.width, splitVisual: visual.width,
        splitStacked: text.top >= visual.bottom - 4 || visual.top >= text.bottom - 4,
        cardText: body.width, cardMedia: media.width,
    };
}

(async () => {
    const tmp = H.tmpdir('engine-columns-');
    fs.writeFileSync(path.join(tmp, 'site.css'), SITE_CSS);
    fs.writeFileSync(path.join(tmp, 'index.html'), pageHtml());
    fs.writeFileSync(path.join(tmp, 'tall.svg'), svg(600, 900, 'tall'));
    fs.writeFileSync(path.join(tmp, 'wide.svg'), svg(1600, 900, 'wide'));
    fs.symlinkSync(path.join(H.ROOT, 'engine'), path.join(tmp, 'engine'));
    const srv = await H.serveStatic(tmp);
    const browser = await chromium.launch();
    try {
        section('Floated records, desktop and tablet');
        for (const [name, width] of [['1440', 1440], ['1280', 1280], ['1024', 1024]]) {
            const page = await browser.newPage({ viewport: { width, height: 900 } });
            await page.goto(srv.url + '/index.html', { waitUntil: 'load' });
            const m = await page.evaluate(measure);
            check(m.fig1float === 'right', name + ': the record still floats', m.fig1float);
            check(m.fig1w <= m.contentW * 0.5 + 1, name + ': one figure is at most half the column', Math.round(m.fig1w) + '/' + Math.round(m.contentW));
            check(m.fig2w <= m.contentW * 0.5 + 1, name + ': a wide picture does not grow the figure', Math.round(m.fig2w) + '/' + Math.round(m.contentW));
            check(m.fig2Below || m.figsOverlapX < 8, name + ': the second figure is not beside the first');
            check(m.overlap > 16 && m.textBeside + 1 >= m.contentW * 0.5, name + ': the paragraph beside the picture is at least half', Math.round(m.textBeside) + '/' + Math.round(m.contentW));
            check(m.headingBelow, name + ': the next heading starts below the tall picture');
            check(m.headingW + 1 >= m.contentW * 0.9, name + ': that heading keeps the full column', Math.round(m.headingW) + '/' + Math.round(m.contentW));
            check(m.splitText + 4 >= m.splitVisual, name + ': a split row gives the words at least as much as the picture', Math.round(m.splitText) + ' vs ' + Math.round(m.splitVisual));
            check(m.cardText + 4 >= m.cardMedia, name + ': a feature story gives the words at least as much as the picture', Math.round(m.cardText) + ' vs ' + Math.round(m.cardMedia));
            await page.close();
        }

        section('Phone and a narrow tablet: stacked, and the lightbox still opens');
        for (const [name, width, height] of [['820', 820, 1100], ['390', 390, 844]]) {
            const page = await browser.newPage({ viewport: { width, height } });
            await page.goto(srv.url + '/index.html', { waitUntil: 'load' });
            const m = await page.evaluate(measure);
            check(m.fig1float === 'none', name + ': the record is not floated', m.fig1float);
            check(m.headingW + 1 >= m.contentW * 0.9, name + ': the heading is the full column', Math.round(m.headingW) + '/' + Math.round(m.contentW));
            check(m.splitStacked, name + ': the split row stacks');
            check(m.splitText + 1 >= m.contentW * 0.5, name + ': stacked words are at least half the page', Math.round(m.splitText));
            if (name === '390') {
                await page.locator('#fig1 a.record-link').click();
                check(await page.locator('.record-lightbox').count() === 1, 'a record link still opens the lightbox');
                const alt = await page.locator('.record-lightbox img').getAttribute('alt');
                check(alt === 'A tall record of Raymond', 'the lightbox shows that picture', alt);
                await page.keyboard.press('Escape');
                check(await page.locator('.record-lightbox').count() === 0, 'Escape closes it');
            }
            await page.close();
        }
    } finally {
        await browser.close();
        await srv.close();
        fs.rmSync(tmp, { recursive: true, force: true });
    }
    if (H.state.failures) { console.log('\n' + H.state.failures + ' failed'); process.exit(1); }
    console.log('\nAll record-column checks passed');
})().catch(err => { console.error(err); process.exit(1); });
