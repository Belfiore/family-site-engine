#!/usr/bin/env python3
"""Crop every region of a site's records and lay the crops out on one page, for a person to check.

    python3 tools/check-highlights.py --site path/to/site
    python3 tools/check-highlights.py --site path/to/site --asset census-1881-leeds --out check.html
    python3 tools/check-highlights.py --site path/to/site --regions page.regions.json     (a file from regions-from-baked.py)
    python3 tools/check-highlights.py --site path/to/site --ocr                           (also read each crop with tesseract)

A region is only as good as the words inside it. This script cuts each region out of its clean picture, with one line
of the page above and below it for context and, when it can find one, the band of column headings from the top of the
table. It writes a single HTML file, the contact sheet, with for each region: the crop (the region outlined on the
crop, never on the site's picture), the words it should contain (`transcription`), the person it supports (by id),
the region's id, and the share of the picture it covers. A person reads the sheet and sees at a glance whether each
box is on its words. The sheet goes in the pull request that adds the regions.

It reports and never decides. Nothing here marks a region verified, moves it, or removes it, and the exit code is
always 0, whatever it finds. The owner decides, by reading the sheet.

What it flags, in words on the sheet and in what it prints:
  * a region that is not usable, or that covers 85% of the picture or more (never drawn; build/media.py);
  * a region with no `transcription` (nothing to check the crop against);
  * a region that marks a person but has no `supports.personId`.

What it leaves out: a region that supports a living person, or a person the tree does not show, is listed by id with
no crop and no words, because the sheet is shared in a pull request. Photographs and pictures with boxes in their
pixels have no regions to check.

--ocr is optional and only a second opinion. It can read printed text; it cannot read handwriting, and it never places
or moves a box. The match is loose on purpose: upper and lower case are the same, accents are folded, and a word may
be a letter or two out. The sheet shows how many of the expected words OCR found; it draws no conclusion from it.

Needs Pillow:  python3 -m pip install pillow      (the site build does not). OCR needs the tesseract program.
The contact sheet is not part of the site: write it outside the site folder, or leave the default name, which the
build never publishes.
"""
import argparse, base64, html, io, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'build'))
import media  # noqa: E402
import sitecfg  # noqa: E402

DEFAULT_OUT = 'highlights.check.html'
PAGE_HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Highlights to check</title>
<style>
body{font:16px/1.45 Georgia,serif;margin:1.5rem auto;max-width:72rem;padding:0 1rem;color:#222;background:#faf7f0}
h1{font-size:1.5rem;margin:0 0 .3rem}h2{font-size:1.1rem;margin:2rem 0 .5rem;border-top:1px solid #cbbfa8;padding-top:1rem}
.f{font-weight:normal;color:#6a6255;font-size:.9rem}.card{background:#fff;border:1px solid #d8cfbc;border-radius:6px;padding:.7rem .9rem;margin:0 0 .9rem}
.card.flag{border-color:#b3261e}.ids{margin:0 0 .5rem;font-size:.9rem;color:#4a443a}.card img{display:block;max-width:100%;height:auto;border:1px solid #e3dccb}
.want{margin:.5rem 0 0}.want span{display:block;font-size:.75rem;letter-spacing:.06em;text-transform:uppercase;color:#6a6255}
.warn{margin:.4rem 0 0;color:#8c1d18;font-weight:bold}.quiet{margin:.3rem 0 0;color:#6a6255;font-size:.88rem}.lead{color:#4a443a}
</style></head><body>
"""


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def header_band(im, x0, x1, top):
    """(y0, y1) of the band of column headings above a region, or None. Looked for as the space between the two
    highest ruled lines that cross the region's width above it: on a ruled form, that is where the headings are."""
    from PIL import Image
    if top < 12 or x1 - x0 < 40: return None
    strip = im.crop((x0, 0, x1, top)).convert('L')
    paper = sorted(strip.resize((64, 64)).tobytes())[int(64 * 64 * 0.7)]            # the paper is the common, lighter tone (one byte a pixel in 'L')
    dark = strip.point(lambda v: 255 if v < paper - 28 else 0)
    rows = list(dark.resize((1, strip.size[1]), Image.BOX).tobytes())               # for each row, how much of it is dark
    rules, y = [], 0
    while y < len(rows):
        if rows[y] >= 0.7 * 255:
            start = y
            while y < len(rows) and rows[y] >= 0.7 * 255: y += 1
            rules.append((start, y))
        else:
            y += 1
    if len(rules) < 2: return None
    y0, y1 = rules[0][0], rules[1][1]
    if y1 - y0 < 10 or y1 - y0 > 0.4 * im.size[1]: return None
    return y0, y1


def crop_of(im, rg):
    """(picture for the sheet, True when a header band was found). The region with a line above and below, the
    region outlined, and the header band stacked on top when there is one."""
    from PIL import Image, ImageDraw
    W, H = im.size
    b = rg if rg['type'] == 'rect' else None
    if b is None:
        xs, ys = [p[0] for p in rg['points']], [p[1] for p in rg['points']]
        b = {'x': min(xs), 'y': min(ys), 'w': max(xs) - min(xs), 'h': max(ys) - min(ys)}
    x0, y0, x1, y1 = int(b['x'] * W), int(b['y'] * H), int(round((b['x'] + b['w']) * W)), int(round((b['y'] + b['h']) * H))
    line = max(8, y1 - y0)                                    # one line of the page is about as tall as the region
    side = max(8, int(0.02 * W))
    cx0, cy0, cx1, cy1 = max(0, x0 - side), max(0, y0 - line), min(W, x1 + side), min(H, y1 + line)
    piece = im.crop((cx0, cy0, cx1, cy1)).convert('RGB')
    d = ImageDraw.Draw(piece)
    width = max(2, int(round(piece.size[0] / 500.0)))
    if rg['type'] == 'rect':
        d.rectangle((x0 - cx0, y0 - cy0, x1 - cx0 - 1, y1 - cy0 - 1), outline=(200, 30, 30), width=width)
    else:
        pts = [(p[0] * W - cx0, p[1] * H - cy0) for p in rg['points']]
        d.line(pts + [pts[0]], fill=(200, 30, 30), width=width)
    band = header_band(im, cx0, cx1, cy0)
    if band:
        head = im.crop((cx0, band[0], cx1, band[1])).convert('RGB')
        both = Image.new('RGB', (piece.size[0], head.size[1] + 6 + piece.size[1]), (255, 255, 255))
        both.paste(head, (0, 0)); both.paste(piece, (0, head.size[1] + 6))
        piece = both
    if piece.size[0] > 1400:
        piece = piece.resize((1400, max(1, int(piece.size[1] * 1400.0 / piece.size[0]))))
    return piece, bool(band)


def data_uri(piece):
    buf = io.BytesIO()
    piece.save(buf, 'JPEG', quality=82)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')


def ocr_text(piece):
    """What tesseract reads in a crop, or None when it is not installed or fails."""
    exe = shutil.which('tesseract')
    if not exe: return None
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'crop.png')
        piece.save(p)
        try:
            return subprocess.run([exe, p, 'stdout'], capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            return None


def ocr_match(expected, read):
    """(found, of): how many of the expected words OCR read, matched loosely (media.loosely)."""
    want = [w for w in media.fold(expected).split() if len(w) > 1]
    got = media.fold(read).split()
    return sum(1 for w in want if any(media.loosely(w, g) for g in got)), len(want)


def gather(site, cfg, only=None, regions_file=None):
    """[(asset, [highlight, ...])] to check: every asset with regions, or the ones named, or a file of recovered regions."""
    table = media.derive(site, cfg)
    if regions_file:
        with open(regions_file, encoding='utf-8') as f: doc = json.load(f)
        named = doc.get('file') or ''
        # the clean file as the regions file names it: a path in the site, or a path from where the tool was run
        key = media.norm(named if os.path.exists(os.path.join(site, named)) else os.path.relpath(os.path.abspath(named), os.path.abspath(site)))
        a = dict(table.get(key) or {'id': os.path.splitext(os.path.basename(key))[0], 'file': key, 'personIds': []})
        a['highlights'] = doc.get('highlights') or []
        a.pop('bakedHighlight', None)
        return [(a, a['highlights'])]
    out = []
    for k, a in table.items():
        hs = [h for h in a.get('highlights') or [] if isinstance(h, dict)]
        if not hs or (only and a.get('id') not in only): continue
        out.append((a, hs))
    return out


def sheet(site, cfg, items, use_ocr=False):
    """(html, lines to print). One card for each region."""
    from PIL import Image
    people = {p['id']: p for p in (media._load(site, cfg, 'people.json') or {}).get('people') or [] if isinstance(p, dict) and p.get('id')}
    limit = media.max_area(cfg)
    cards, lines, n, flagged = [], [], 0, 0
    have_ocr = use_ocr and shutil.which('tesseract')
    if use_ocr and not have_ocr: lines.append('OCR was asked for, but tesseract is not installed: the sheet has no OCR column.')
    for a, hs in items:
        path = os.path.join(site, a['file'])
        note = None
        if a.get('bakedHighlight'): note = 'boxes are in the pixels of this file: no region is drawn on it until a clean file replaces it'
        elif media.record_type(a) == 'photo': note = 'a photograph: regions are not drawn on it'
        im = None
        if not note:
            try:
                im = Image.open(path); im.load()
            except (OSError, ValueError) as e:
                note = 'the picture could not be read (%s)' % e
        cards.append('<h2>%s <span class="f">%s</span></h2>' % (esc(a.get('id')), esc(a['file'])) + ('<p class="warn">%s</p>' % esc(note) if note else ''))
        if note:
            lines.append('%s: %s' % (a.get('id'), note)); flagged += 1
            continue
        for h in hs:
            n += 1
            rid, rg = h.get('id'), h.get('region')
            sup = h.get('supports') if isinstance(h.get('supports'), dict) else {}
            pid = sup.get('personId') or ''
            state = h.get('verification') or 'unchecked'
            flags = []
            problem = media.region_problem(rg)
            area = media.region_area(rg)
            if problem: flags.append('the region is not usable: %s' % problem)
            elif media.too_large(rg, limit): flags.append('covers %s of the picture (the limit is %s): never drawn' % (media.pct(area), media.pct(limit)))
            words = h.get('transcription') or ''
            if not str(words).strip(): flags.append('no transcription: nothing to check the crop against')
            if not pid and media.marks_a_person(h, a, people): flags.append('marks a person but has no supports.personId')
            person = people.get(pid) if pid else None
            private = bool(pid) and (not person or person.get('isLiving') or not media._shown(person, cfg))
            head = '<div class="card%s"><p class="ids"><b>%s</b> %s &middot; %s &middot; %s</p>' % (
                ' flag' if flags else '', esc(rid), esc(state), 'supports %s' % esc(pid) if pid else 'supports no one',
                '%s of the picture' % media.pct(area) if area is not None else 'no area')
            if private:
                cards.append(head + '<p class="warn">Supports a living person or one the tree does not show: no crop and no words on this sheet.</p></div>')
                lines.append('%s %s: supports a living or hidden person (%s); not shown' % (a.get('id'), rid, pid)); flagged += 1
                continue
            body = ''
            if not problem:
                piece, band = crop_of(im, rg)
                body += '<img src="%s" alt="The crop of region %s">' % (data_uri(piece), esc(rid))
                if not band: body += '<p class="quiet">No band of column headings was found above this region.</p>'
                if have_ocr and str(words).strip():
                    read = ocr_text(piece)
                    if read is not None:
                        found, of = ocr_match(words, read)
                        body += '<p class="quiet">OCR read %d of the %d expected words (a second opinion only; it cannot read handwriting).</p>' % (found, of)
                        lines.append('%s %s: OCR read %d of %d expected words' % (a.get('id'), rid, found, of))
            body += '<p class="want"><span>Should contain</span> %s</p>' % (esc(words) if str(words).strip() else '<i>nothing given</i>')
            for f in flags:
                body += '<p class="warn">%s</p>' % esc(f)
                lines.append('%s %s: %s' % (a.get('id'), rid, f))
            if flags: flagged += 1
            cards.append(head + body + '</div>')
    lead = ('%d region%s on %d picture%s. Each crop shows the region outlined, with a line of the page above and below, and the column headings where they were found. '
            'Read each crop against the words under it. This sheet reports and decides nothing: a region is drawn on the site only once the owner marks it verified.'
            % (n, '' if n == 1 else 's', len(items), '' if len(items) == 1 else 's'))
    page = PAGE_HEAD + '<h1>Highlights to check</h1>\n<p class="lead">' + lead + '</p>\n'
    page += '\n'.join(cards) + '\n</body></html>\n'
    lines.insert(0, '%d region%s on %d picture%s; %d flagged' % (n, '' if n == 1 else 's', len(items), '' if len(items) == 1 else 's', flagged))
    return page, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--site', default='.', help='the site folder (the one with site.config.json)')
    ap.add_argument('--asset', action='append', help='only this asset id (may be given more than once)')
    ap.add_argument('--regions', help='check the regions in a file written by tools/regions-from-baked.py instead of data/assets.json')
    ap.add_argument('--out', help='where to write the contact sheet (default: %s in the site folder, which the build never publishes)' % DEFAULT_OUT)
    ap.add_argument('--ocr', action='store_true', help='also read each crop with tesseract, as a second opinion')
    args = ap.parse_args(argv)
    try:
        import PIL  # noqa: F401
    except ImportError:
        print('This needs Pillow, which is not installed. Install it with: python3 -m pip install pillow\nNo contact sheet was written.')
        return 0
    try:
        cfg = sitecfg.load(args.site)
        items = gather(args.site, cfg, set(args.asset) if args.asset else None, args.regions)
    except (OSError, ValueError, KeyError, SystemExit) as e:        # (the settings loader stops the program for a folder that is not a site)
        print('The site could not be read (%s). No contact sheet was written.' % e)
        return 0
    if not items:
        print('No regions to check%s. No contact sheet was written.' % (' for %s' % ', '.join(args.asset) if args.asset else ''))
        return 0
    try:
        page, lines = sheet(args.site, cfg, items, args.ocr)
    except Exception as e:            # whatever goes wrong, this tool reports and never fails a run
        print('The contact sheet could not be made (%s: %s). No contact sheet was written.' % (type(e).__name__, e))
        return 0
    out = args.out or os.path.join(args.site, DEFAULT_OUT)
    with open(out, 'w', encoding='utf-8') as f: f.write(page)
    for line in lines: print(line)
    print('contact sheet: %s' % out)
    return 0            # always: this reports, it never decides


if __name__ == '__main__':
    sys.exit(main())
