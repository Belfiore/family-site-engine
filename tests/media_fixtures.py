#!/usr/bin/env python3
"""A made-up site for the archival media checks, built from the sample family.

    python3 tests/media_fixtures.py DEST [--off] [--no-assets]

Copies sample/ to DEST and adds:
  * images/records/census-1881-leeds-large.png: a made-up census page, 2000 by 1300 pixels, drawn here (ruled lines and
    blocks for handwriting), and images/records/census-1881-leeds-large-highlighted.png, the same page with a box drawn
    into the pixels, as some sites have;
  * data/assets.json with highlights on the large page: verified, unchecked, disputed, a verified one that supports a
    living person (held back), and a polygon; and an entry for the baked copy;
  * the large page in Thomas's and Mary Ann's media (the same file on two people), and in Susan's (living);
  * archive.html, a page of the site's own with every pattern: figure.record linking to an outside archive,
    .document-image, a.record-link, a picture with no pattern whose file is an asset, one the data does not know,
    data-archival="false", an icon, and a picture that links to another page;
  * a Markdown story with a picture;
  * media.viewer on (unless --off).
Nothing here is about a real person. No dependencies: the pictures are written as PNG by hand.
"""
import argparse, json, os, shutil, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H = 2000, 1300
# the made-up page: a header band, 30 ruled lines, and "writing" blocks on some lines
LINES = [(140 + i * 38) for i in range(30)]
WRITING = {4: (180, 1480), 5: (180, 1250), 12: (180, 1620), 13: (180, 990), 20: (180, 1380)}
BOX = (170, LINES[4] - 30, 1330, 34)            # line 5 (index 4), drawn into the baked copy


def png(path, pixel, signature):
    raw, rows = bytearray(), {}
    for y in range(H):
        raw.append(0)
        key = signature(y)                # rows that look the same are drawn once
        if key not in rows: rows[key] = b''.join(bytes(pixel(x, y)) for x in range(W))
        raw.extend(rows[key])
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b'')
    with open(path, 'wb') as f: f.write(data)


def signature(baked):
    def sig(y):
        bx, by, bw, bh = BOX
        edge = baked and (abs(y - by) < 3 or abs(y - by - bh) < 3)
        side = baked and by <= y <= by + bh
        line = next((i for i, ly in enumerate(LINES) if ly - 1 <= y <= ly), None)
        ink = next((i for i, ly in enumerate(LINES) if i in WRITING and ly - 26 <= y <= ly - 8), None)
        return (y < 90, y > 100, line, ink, edge, side)
    return sig


def page_pixel(baked):
    paper, rule, ink, head, box = (236, 228, 210), (170, 160, 140), (60, 52, 44), (210, 198, 172), (190, 30, 30)
    def px(x, y):
        if baked:
            bx, by, bw, bh = BOX
            if ((abs(x - bx) < 3 or abs(x - bx - bw) < 3) and by <= y <= by + bh) or ((abs(y - by) < 3 or abs(y - by - bh) < 3) and bx <= x <= bx + bw):
                return box
        if y < 90: return head
        for i, ly in enumerate(LINES):
            if ly - 1 <= y <= ly: return rule
            if i in WRITING and ly - 26 <= y <= ly - 8 and WRITING[i][0] <= x <= WRITING[i][1] and (x // 9) % 4: return ink
        if 150 <= x <= 152 and y > 100: return rule
        return paper
    return px


PAGE = """<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>The archive (made up)</title>
<link rel="stylesheet" href="styles.css">
<style>.wrap{max-width:900px;margin:0 auto;padding:24px}.row{display:flex;gap:16px;flex-wrap:wrap}.row img{width:260px;height:auto}figure{margin:0}</style>
</head>
<body>
<nav class="main-nav"><div class="nav-inner"><a href="index.html" class="nav-logo">Hartley &amp; Moreau</a></div></nav>
<main class="wrap">
<h1>The archive</h1>
<section id="census">
  <h2>The census</h2>
  <div class="row">
    <figure class="record"><a href="https://example.org/archive/census-1881"><img src="images/records/census-1881-leeds-large.png" alt="The 1881 census page, made up"></a><figcaption>1881 census, Leeds (made up)</figcaption></figure>
    <div class="document-image"><img src="images/records/passenger-list-1899.png" alt="The 1899 passenger list, made up"><p class="image-caption">Passenger list, 1899</p></div>
    <a class="record-link" href="images/records/marriage-1874.png"><img src="images/records/marriage-1874.png" alt="The 1874 marriage, made up"></a>
  </div>
</section>
<section id="more">
  <h2>More</h2>
  <div class="row">
    <img src="images/records/census-1881-leeds.png" alt="The small 1881 census crop">
    <div class="document-image"><img src="images/people/edith-clarke-unknown.png" alt="A picture the data does not know"></div>
    <img src="images/records/census-1881-leeds-large-highlighted.png" alt="The same census with a box in the scan">
    <img src="images/people/thomas-hartley.png" alt="Not archival on purpose" data-archival="false">
    <img src="images/icon.png" alt="" width="24" height="24">
    <a href="index.html"><img src="images/people/arthur-hartley.png" alt="A picture that links to the home page"></a>
  </div>
</section>
</main>
</body>
</html>
"""


SAMPLE_PAGE = 'images/records/census-1881-park-row.png'


def plain(dest):
    """A copy of the sample without its own archival example (the census page with one household marked, its
    data/assets.json and media.viewer). These tests bring their own page, regions and settings, and say exactly what
    they expect of them, so they start from a site that has none."""
    if os.path.exists(dest): shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    for f in (os.path.join(dest, 'data', 'assets.json'), os.path.join(dest, *SAMPLE_PAGE.split('/'))):
        if os.path.exists(f): os.remove(f)
    pp = os.path.join(dest, 'data', 'people.json')
    with open(pp, encoding='utf-8') as f: pdoc = json.load(f)
    for p in pdoc['people']:
        if p.get('media'): p['media'] = [m for m in p['media'] if m.get('file') != SAMPLE_PAGE]
    with open(pp, 'w', encoding='utf-8') as f: json.dump(pdoc, f, indent=1, ensure_ascii=False)
    ip = os.path.join(dest, 'index.html')
    with open(ip, encoding='utf-8') as f: page = f.read()
    start, end = page.index('<section id="h-census">'), page.index('<section id="h-photos">')
    with open(ip, 'w', encoding='utf-8') as f: f.write(page[:start] + page[end:])
    cp = os.path.join(dest, 'site.config.json')
    with open(cp, encoding='utf-8') as f: cfg = json.load(f)
    cfg.pop('media', None)
    with open(cp, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1, ensure_ascii=False)
    return dest


def make(dest, on=True, assets=True):
    plain(dest)
    rec = os.path.join(dest, 'images', 'records')
    png(os.path.join(rec, 'census-1881-leeds-large.png'), page_pixel(False), signature(False))
    png(os.path.join(rec, 'census-1881-leeds-large-highlighted.png'), page_pixel(True), signature(True))
    shutil.copy(os.path.join(dest, 'images', 'people', 'thomas-hartley.png'), os.path.join(dest, 'images', 'people', 'edith-clarke-unknown.png'))
    shutil.copy(os.path.join(dest, 'images', 'people', 'thomas-hartley.png'), os.path.join(dest, 'images', 'icon.png'))
    with open(os.path.join(dest, 'archive.html'), 'w', encoding='utf-8') as f: f.write(PAGE)
    # people: the large page on Thomas, Mary Ann and Susan (living)
    pp = os.path.join(dest, 'data', 'people.json')
    with open(pp, encoding='utf-8') as f: pdoc = json.load(f)
    by = {p['id']: p for p in pdoc['people']}
    entry = {'type': 'document', 'file': 'images/records/census-1881-leeds-large.png', 'thumb': 'images/records/census-1881-leeds.png',
             'caption': '1881 census, Leeds, made up', 'alt': 'The made-up 1881 census page for the Hartleys', 'sourceId': 'census-1881-leeds',
             'transcription': 'Thomas Hartley, head, 30, wool merchant\nMary Ann Hartley, wife, 28'}
    for pid in ('thomas-hartley', 'mary-ann-briggs', 'susan-hartley'):
        by[pid].setdefault('media', []).insert(0, dict(entry))
    with open(pp, 'w', encoding='utf-8') as f: json.dump(pdoc, f, indent=1, ensure_ascii=False)
    if assets:
        doc = {'assets': [
            {'id': 'census-1881-leeds-large', 'file': 'images/records/census-1881-leeds-large.png', 'type': 'document',
             'title': '1881 census, Leeds (made up)', 'title_de': 'Volkszählung 1881, Leeds (erfunden)',
             'description': 'A made-up census page with the Hartley household on lines 5 and 6.', 'date': '1881-04-03', 'place': 'Leeds, Yorkshire',
             'language': 'en', 'establishes': 'Thomas and Mary Ann lived together in Leeds in April 1881.', 'significance': 'The first record of the household.',
             'sourceIds': ['census-1881-leeds'], 'personIds': ['thomas-hartley', 'mary-ann-briggs', 'susan-hartley'], 'originalUrl': 'https://example.org/archive/census-1881',
             'highlights': [
                 {'id': 'h-thomas', 'label': 'Thomas Hartley, line 5', 'region': {'type': 'rect', 'x': BOX[0] / W, 'y': BOX[1] / H, 'w': BOX[2] / W, 'h': BOX[3] / H},
                  'supports': {'personId': 'thomas-hartley', 'field': 'name', 'sourceId': 'census-1881-leeds'}, 'transcription': 'Thomas Hartley, head, 30, wool merchant', 'translation': 'Thomas Hartley, head of the household, aged 30, a wool merchant',
                  'verification': 'verified', 'locatedBy': 'owner', 'verifiedBy': 'the sample owner', 'method': 'read against the page'},
                 {'id': 'h-mary', 'label': 'Mary Ann Hartley, line 6', 'region': {'type': 'polygon', 'points': [[0.085, 0.231], [0.63, 0.231], [0.63, 0.258], [0.085, 0.258]]},
                  'supports': {'personId': 'mary-ann-briggs'}, 'transcription': 'Mary Ann Hartley, wife, 28',
                  'verification': 'verified', 'locatedBy': 'stuart', 'verifiedBy': 'the sample owner', 'method': 'read against the page'},
                 {'id': 'h-unchecked', 'label': 'A line not yet checked', 'region': {'type': 'rect', 'x': 0.09, 'y': 0.5, 'w': 0.7, 'h': 0.03}, 'verification': 'unchecked', 'locatedBy': 'suggestion'},
                 {'id': 'h-disputed', 'label': 'A reading in doubt', 'region': {'type': 'rect', 'x': 0.09, 'y': 0.53, 'w': 0.4, 'h': 0.03}, 'verification': 'disputed'},
                 {'id': 'h-living', 'label': 'Susan, a living person', 'region': {'type': 'rect', 'x': 0.09, 'y': 0.73, 'w': 0.6, 'h': 0.03},
                  'supports': {'personId': 'susan-hartley'}, 'verification': 'verified', 'verifiedBy': 'the sample owner', 'method': 'read against the page'}]},
            {'id': 'census-1881-leeds-large-highlighted', 'file': 'images/records/census-1881-leeds-large-highlighted.png', 'type': 'document',
             'title': '1881 census with a box in the scan (made up)', 'bakedHighlight': True, 'personIds': ['thomas-hartley']}]}
        with open(os.path.join(dest, 'data', 'assets.json'), 'w', encoding='utf-8') as f: json.dump(doc, f, indent=1, ensure_ascii=False)
    os.makedirs(os.path.join(dest, 'content', 'stories'), exist_ok=True)
    with open(os.path.join(dest, 'content', 'stories', 'the-census.md'), 'w', encoding='utf-8') as f:
        f.write('---\ntitle: The Census\ndate: 1881-04\n---\nThe enumerator came in April.\n\n![The made-up census page](images/records/census-1881-leeds-large.png)\n\n'
                'And the passenger list, later:\n\n![The made-up passenger list](images/records/passenger-list-1899.png)\n')
    cp = os.path.join(dest, 'site.config.json')
    with open(cp, encoding='utf-8') as f: cfg = json.load(f)
    cfg['nav'].insert(len(cfg['nav']) - 1, {'href': 'archive.html', 'label': 'Archive'})
    if on: cfg['media'] = {'viewer': True}
    with open(cp, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1, ensure_ascii=False)
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dest')
    ap.add_argument('--off', action='store_true', help='leave media.viewer off')
    ap.add_argument('--no-assets', action='store_true', help='no data/assets.json')
    a = ap.parse_args(argv)
    make(a.dest, not a.off, not a.no_assets)
    return 0


if __name__ == '__main__':
    sys.exit(main())
