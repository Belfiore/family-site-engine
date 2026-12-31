#!/usr/bin/env python3
"""A made-up site for the Photos page checks, built from the sample family.

    python3 tests/photos_fixtures.py DEST [--off] [--undated] [--hide-living] [--many N]

Copies sample/ to DEST and adds pictures drawn here (plain colours, no real person), each there to show one rule:

  gallery/thomas-1890.png            a photograph of Thomas, with a thumbnail of the same shape (one tile, small file in the grid)
  gallery/mary-ann.png               a photograph whose thumbnail is a crop (the grid must not use it)
  gallery/census-1881.png            and census-1881-highlighted.png, census-1881-crop.png: one record in three cuts
  gallery/copy-a.png, copy-b.png     the same bytes under two names, on two people
  gallery/minutes-p1.png to -p3.png  a document of three pages
  gallery/notebook/n01.png to n06    a notebook, named in pages.photos.documents
  gallery/clipping-1931.png          a newspaper cutting
  gallery/porch-1950.png             on a page, not in the data, with alt text and a caption
  gallery/susan.png                  of a living person: her name, and nothing else about her
  gallery/pratt.png                  only of a person in a hidden region: not on the wall
  gallery/twin-one.png, twin-two.png the same picture under names nothing connects (pages.photos.same)
  gallery/excluded.png               named in pages.photos.exclude
  gallery/barge-1902.png             a page shows only its small copy in thumbs/, marked: one tile, of the clean whole picture
  gallery/on-disk.png                nobody shows it
  gallery/review/sheet.png           in a review folder
  gallery/unpublished.png            only on a page that is not published
  gallery/undated.png                1607 is a page count and 2026 the day it was scanned: no year
Nothing here is about a real person. No dependencies: the pictures are written as PNG by hand.
"""
import argparse, json, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import media_fixtures  # noqa: E402

G = 'images/gallery/'


def png(path, w, h, rgb, band=None):
    """A plain picture with a frame, so that a cropped one can be told from a whole one by eye."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    dark, band = tuple(c // 2 for c in rgb), band or rgb
    edge, mid = bytes(dark) * w, bytes(dark) * 4 + bytes(rgb) * (w - 8) + bytes(dark) * 4
    stripe = bytes(dark) * 4 + bytes(band) * (w - 8) + bytes(dark) * 4
    raw = b''.join(b'\0' + (edge if y < 4 or y >= h - 4 else stripe if h // 3 < y < h // 2 else mid) for y in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


PAGE = """<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>%s</title><link rel="stylesheet" href="styles.css"></head>
<body>
<nav class="main-nav"><div class="nav-inner"><a href="index.html" class="nav-logo">Hartley &amp; Moreau</a></div></nav>
<main>
<h1>%s</h1>
%s
</main>
</body>
</html>
"""


def figure(f, alt, caption, thumb=None):
    return '<figure class="record"><a href="%s"><img src="%s" alt="%s"></a><figcaption>%s</figcaption></figure>' % (f, thumb or f, alt, caption)


def load(*p):
    with open(os.path.join(*p), encoding='utf-8') as f: return json.load(f)


def save(doc, *p):
    with open(os.path.join(*p), 'w', encoding='utf-8') as f: json.dump(doc, f, indent=1, ensure_ascii=False)


def make(dest, on=True, undated=False, hide=False, many=0):
    media_fixtures.plain(dest)
    at = lambda f: os.path.join(dest, *(G + f).split('/'))
    png(at('thomas-1890.png'), 900, 1200, (150, 120, 90))
    png(at('thumbs/thomas-1890.png'), 300, 400, (150, 120, 90))
    png(at('mary-ann.png'), 1200, 800, (120, 140, 100))
    png(at('thumbs/mary-ann.png'), 300, 300, (120, 140, 100))
    png(at('census-1881.png'), 1400, 900, (230, 224, 206))
    png(at('census-1881-highlighted.png'), 1400, 900, (230, 224, 206), (240, 220, 90))
    png(at('census-1881-crop.png'), 700, 200, (230, 224, 206))
    for n in ('copy-a', 'copy-b'): png(at(n + '.png'), 640, 480, (90, 110, 150))
    for i in range(1, 4): png(at('minutes-p%d.png' % i), 800, 1100, (236, 230, 210 - i))
    for i in range(1, 7): png(at('notebook/n%02d.png' % i), 700, 900, (222, 214, 190 + i))
    png(at('clipping-1931.png'), 500, 1000, (214, 208, 196))
    png(at('porch-1950.png'), 1000, 700, (110, 150, 160))
    png(at('susan.png'), 700, 700, (170, 130, 150))
    png(at('pratt.png'), 700, 701, (130, 130, 130))
    png(at('twin-one.png'), 800, 600, (200, 170, 120))
    png(at('twin-two.png'), 802, 600, (201, 170, 120))
    png(at('excluded.png'), 640, 400, (100, 60, 60))
    for n in ('barge-1902', 'barge-1902-boxed'):
        png(at(n + '.png'), 900, 600, (90, 120, 140 + len(n)))
        png(at('thumbs/' + n + '.png'), 300, 200, (90, 120, 140 + len(n)))
    png(at('on-disk.png'), 640, 401, (60, 100, 60))
    png(at('review/sheet.png'), 640, 402, (60, 60, 100))
    png(at('unpublished.png'), 640, 403, (60, 90, 100))
    png(at('undated.png'), 640, 640, (180, 180, 150))

    people = load(dest, 'data', 'people.json')
    by = {p['id']: p for p in people['people']}
    def media(pid, *items): by[pid].setdefault('media', []).extend(items)
    media('thomas-hartley', {'file': G + 'thomas-1890.png', 'thumb': G + 'thumbs/thomas-1890.png', 'type': 'photo', 'caption': 'Thomas at the works, 1890', 'caption_de': 'Thomas in der Fabrik, 1890', 'alt': 'A man in a flat cap by a gate'},
          {'file': G + 'census-1881.png', 'type': 'document', 'caption': '1881 census, the Hartley household', 'transcription': 'Thomas Hartley, head, boilermaker', 'translation_de': 'Thomas Hartley, Haushaltsvorstand, Kesselschmied'},
          {'file': G + 'copy-a.png', 'type': 'photo', 'caption': 'The Leeds outing'})
    media('mary-ann-briggs', {'file': G + 'mary-ann.png', 'thumb': G + 'thumbs/mary-ann.png', 'type': 'photo', 'caption': 'Mary Ann in the garden'},
          {'file': G + 'copy-b.png', 'type': 'photo', 'caption': 'The Leeds outing'})
    media('henri-moreau', {'file': G + 'clipping-1931.png', 'type': 'clipping', 'caption': 'Regatta at Whitby, newspaper cutting, 1931'},
          {'file': G + 'twin-one.png', 'type': 'photo', 'caption': 'Henri by the harbour, 1905'})
    media('susan-hartley', {'file': G + 'susan.png', 'type': 'photo', 'caption': 'A garden party'})
    media('edwin-pratt', {'file': G + 'pratt.png', 'type': 'photo', 'caption': 'Edwin Pratt at his desk, 1911'})
    by['susan-hartley']['nameVariants'] = [{'name': 'Susie Quillfeather'}]
    by['susan-hartley'].setdefault('birth', {}).update({'date': '1961-04-05', 'display': '5 April 1961'})
    by['henri-moreau']['nameVariants'] = [{'name': 'Henry Morrow'}, {'name': 'Henri Müller'}]
    save(people, dest, 'data', 'people.json')

    body = [figure(G + 'porch-1950.png', 'Two chairs on a porch', 'The porch at Scarborough, summer 1950'),
            figure(G + 'census-1881-highlighted.png', 'The 1881 census with a line marked', 'The marked line'), figure(G + 'census-1881-crop.png', 'The line, close up', 'Close up'),
            figure(G + 'undated.png', 'A letter', 'A letter, image 696 of 1607, scanned in 2026'),
            figure(G + 'twin-two.png', 'A quayside with a zeppelin', 'On the quay'),
            figure(G + 'pratt.png'.replace('pratt', 'excluded'), 'Left out by name', 'Left out by name'),
            figure(G + 'review/sheet.png', 'A check sheet', 'A check sheet')]
    body += ['<figure class="record"><img src="%sthumbs/barge-1902%s.png" alt="A barge%s"></figure>' % (G, x, w) for x, w in (('-boxed', ' with its name marked'), ('', ''))]
    body.append('<a href="%sbarge-1902.png">The barge, 1902</a><a href="%sbarge-1902-boxed.png">Marked</a>' % (G, G))
    body += [figure(G + 'minutes-p%d.png' % i, 'Chapel minutes, page %d' % i, 'Chapel minutes, 1912, page %d%s' % (i, ', about the new organ' if i == 2 else '')) for i in (1, 2, 3)]
    body += [figure(G + 'notebook/n%02d.png' % i, 'Notebook leaf %d' % i, 'Leaf %d<br>Notes on %s.' % (i, ['looms', 'barges', 'chapels', 'orchards', 'lanterns', 'ferries'][i - 1])) for i in range(1, 7)]
    for i in range(many):
        f = 'many/m%04d.png' % i
        png(at(f), 48 + 8 * (i % 7), 48, (60 + i % 180, 60 + (i // 7) % 180, 90 + i // 180))
        body.append(figure(G + f, 'Made-up picture %d' % i, 'Made-up picture %d, %s, %d' % (i, ['Leeds', 'Hull', 'Whitby', 'York', 'Filey'][i % 5], 1850 + i % 120)))
    with open(os.path.join(dest, 'gallery.html'), 'w', encoding='utf-8') as f: f.write(PAGE % ('A page of pictures (made up)', 'A page of pictures', '\n'.join(body)))
    with open(os.path.join(dest, 'draft.html'), 'w', encoding='utf-8') as f: f.write(PAGE % ('A draft', 'A draft', figure(G + 'unpublished.png', 'Not published', 'Not published')))

    cfg = load(dest, 'site.config.json')
    cfg['media'] = {'viewer': True}
    cfg['language'] = {'default': 'en', 'available': ['en', 'de']}
    cfg.setdefault('publish', {}).setdefault('exclude', []).append('draft.html')
    if on:
        cfg['pages']['photos'] = {'exclude': [G + 'excl*'], 'documents': [{'match': [G + 'notebook/*'], 'title': 'The mill notebook', 'title_de': 'Das Notizbuch der Mühle', 'date': '1888'}],
                                  'same': [[G + 'twin-one.png', G + 'twin-two.png']]}
    if hide: cfg['privacy'] = {'hideLiving': True}
    save(cfg, dest, 'site.config.json')
    if undated:                 # no years: the wall is by family
        for p in people['people']:
            for m in p.get('media') or []:
                for k in [k for k in m if k.startswith('caption')]: m[k] = ''.join(c for c in m[k] if not c.isdigit()).strip(' ,')
        save(people, dest, 'data', 'people.json')
        for a, b in (('thomas-1890', 'thomas-works'), ('census-1881', 'census-page'), ('clipping-1931', 'clipping-regatta')):
            for d, _, fs in os.walk(at('')):
                for f in fs:
                    if f.startswith(a): os.rename(os.path.join(d, f), os.path.join(d, f.replace(a, b)))
            for f in ('gallery.html', 'data/people.json'):
                p = os.path.join(dest, *f.split('/'))
                with open(p, encoding='utf-8') as fh: s = fh.read()
                with open(p, 'w', encoding='utf-8') as fh: fh.write(s.replace('gallery/' + a, 'gallery/' + b).replace('thumbs/' + a, 'thumbs/' + b))
    return dest


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('dest')
    ap.add_argument('--off', action='store_true')
    ap.add_argument('--undated', action='store_true')
    ap.add_argument('--hide-living', action='store_true')
    ap.add_argument('--many', type=int, default=0)
    a = ap.parse_args()
    make(a.dest, not a.off, a.undated, a.hide_living, a.many)
