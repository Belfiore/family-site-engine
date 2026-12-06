#!/usr/bin/env python3
"""Recover the boxes that were painted into a record picture, as regions in data.

    python3 tools/regions-from-baked.py --baked images/records/page-highlighted.jpg --clean images/records/page.jpg
    python3 tools/regions-from-baked.py --baked ... --clean ... --verified-by "The owner's name" --out page.regions.json

Some record pictures on the sites have their boxes drawn into the pixels (a file whose name contains "highlight" or
"boxed"). The rule now is a clean file with the regions kept as data (docs/archival-media.md). When the clean original
of the same capture exists, the boxes do not have to be placed again by eye: this script takes the two pictures,
finds where they differ, and writes each painted box as a region in fractions of the clean file, in the same form as
`highlights` in data/assets.json.

It needs the two pictures to be the same capture at the same pixel size. It refuses, and says why, when

  * the sizes differ (a region measured on one would not sit on the other);
  * the pictures do not differ at all, differ all over, or differ in dozens of places (another scan, another crop,
    another page, or a re-processed copy);
  * the difference is not box shaped (it found marks, and none of them is the outline or the tint of a rectangle).

A box that covers 85% of the picture or more is the page, not the evidence. It is never recovered (the size cap,
build/media.py), and the script says so.

What it writes is for a person to read before anything is copied into data/assets.json:

  * with --verified-by, each region is "verified" with "method": "recovered-from-published-marked-copy". This is the
    one case where a region may arrive verified: the box was already on the published site, in exactly this place,
    and the name given is the owner's;
  * without it, each region is "unchecked", like any other new region, and is not drawn until the owner approves it;
  * `label`, `transcription` and `supports` are left empty. The script knows where a box is, not what it marks.

It never edits a picture or a data file. It writes one JSON file (or prints it), and that file is not published.

Needs Pillow:  python3 -m pip install pillow      (numpy is not needed). The site build needs neither.
Exit code: 0 when at least one box was recovered, 2 when it refused.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'build'))
import media  # noqa: E402

METHOD = 'recovered-from-published-marked-copy'
WORK = 900              # the long side of the small copy the boxes are looked for on; their edges are then read at full size
MOST = 40               # more box shaped differences than this is two different pictures, not one page with boxes painted on


class Refused(Exception):
    pass


def load(path):
    try:
        from PIL import Image
    except ImportError:
        raise Refused('This needs Pillow, which is not installed. Install it with: python3 -m pip install pillow')
    try:
        im = Image.open(path)
        im.load()
    except (OSError, ValueError) as e:
        raise Refused('%s could not be read as a picture: %s' % (path, e))
    return im.convert('RGB')


def difference(baked, clean, threshold):
    """A black and white picture of where the two differ by more than the threshold in any colour, speckle taken out.
    A marked copy saved again as a JPEG differs a little everywhere; a painted box differs a lot where it is."""
    from PIL import ImageChops, ImageFilter
    d = ImageChops.difference(baked, clean)
    r, g, b = d.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mask = worst.point(lambda v: 255 if v > threshold else 0)
    return mask.filter(ImageFilter.MedianFilter(3))


def components(small):
    """The connected groups of marked cells of a small black and white picture: [(cells, x0, y0, x1, y1)]."""
    w, h = small.size
    px = small.load()
    seen = [[False] * w for _ in range(h)]
    out = []
    for sy in range(h):
        for sx in range(w):
            if seen[sy][sx] or not px[sx, sy]: continue
            stack, cells = [(sx, sy)], []
            seen[sy][sx] = True
            while stack:
                x, y = stack.pop()
                cells.append((x, y))
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1), (x + 1, y + 1), (x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and px[nx, ny]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            xs, ys = [c[0] for c in cells], [c[1] for c in cells]
            out.append((cells, min(xs), min(ys), max(xs), max(ys)))
    return out


def box_shaped(cells, x0, y0, x1, y1):
    """True when a group of marked cells is a rectangle: filled (a tint), or hollow with all four sides drawn (an outline)."""
    w, h = x1 - x0 + 1, y1 - y0 + 1
    if len(cells) >= 0.8 * w * h: return True                       # a filled box
    band = max(1, int(round(min(w, h) * 0.12)))
    have = set(cells)
    def covered(line):
        line = list(line)
        return sum(1 for c in line if any((c[0] + dx, c[1] + dy) in have for dx in range(-band, band + 1) for dy in range(-band, band + 1)
                                          if x0 <= c[0] + dx <= x1 and y0 <= c[1] + dy <= y1)) / float(len(line) or 1)
    sides = [covered((x, y0) for x in range(x0, x1 + 1)), covered((x, y1) for x in range(x0, x1 + 1)),
             covered((x0, y) for y in range(y0, y1 + 1)), covered((x1, y) for y in range(y0, y1 + 1))]
    if min(sides) < 0.8: return False                                # a side is missing: an underline, a tick, an arrow, a stain
    inner = sum(1 for (x, y) in cells if x0 + band < x < x1 - band and y0 + band < y < y1 - band)
    room = max(1, (w - 2 * band - 2) * (h - 2 * band - 2))
    return inner <= 0.5 * room or len(cells) >= 0.6 * w * h          # hollow, or near enough filled: not a scribble inside a frame


def recover(baked_path, clean_path, threshold=48, limit=media.HIGHLIGHT_MAX_AREA):
    """(regions, notes, size). Each region is {'type': 'rect', x, y, w, h} in fractions of the clean file. Raises Refused."""
    from PIL import Image, ImageFilter
    baked, clean = load(baked_path), load(clean_path)
    if baked.size != clean.size:
        raise Refused('The two pictures are not the same size: the marked copy is %d by %d and the clean one %d by %d. '
                      'A region measured on one would not sit on the other. This needs the clean original of the same capture, at the same pixel size; '
                      'a different scan or a resized copy will not do.' % (baked.size + clean.size))
    W, H = clean.size
    mask = difference(baked, clean, threshold)
    share = mask.histogram()[255] / float(W * H)
    if share == 0:
        raise Refused('The two pictures do not differ: no box was found. Is the "marked" copy really the one with boxes, and the "clean" one without?')
    if share > 0.35:
        raise Refused('The two pictures differ over %d%% of their area, which is not what a few painted boxes look like. '
                      'They are probably not the same capture (another scan, another crop, or a copy that was re-processed).' % round(share * 100))
    k = max(1, int(round(max(W, H) / float(WORK))))
    small = mask.resize((max(1, W // k), max(1, H // k)), Image.BOX).point(lambda v: 255 if v >= 48 else 0)
    thin = max(8, 0.005 * min(W, H))            # full size pixels: anything thinner is a line (an underline, a stroke), not a box

    def look(picture):
        regions, others, pages = [], [], []
        sw, sh = picture.size
        for cells, x0, y0, x1, y1 in components(picture):
            if (x1 - x0 + 1) * k < thin and (y1 - y0 + 1) * k < thin: continue            # speckle
            where = 'about %d%% across and %d%% down' % (round(100.0 * x0 / sw), round(100.0 * y0 / sh))
            if min(x1 - x0 + 1, y1 - y0 + 1) * k < thin or not box_shaped(cells, x0, y0, x1, y1):
                others.append(where); continue
            # the edges, read on the full size difference inside the place the small copy found
            pad = 2 * k
            area = (max(0, x0 * k - pad), max(0, y0 * k - pad), min(W, (x1 + 1) * k + pad), min(H, (y1 + 1) * k + pad))
            bb = mask.crop(area).getbbox()
            if not bb: continue
            fx0, fy0, fx1, fy1 = area[0] + bb[0], area[1] + bb[1], area[0] + bb[2], area[1] + bb[3]
            if min(fx1 - fx0, fy1 - fy0) < thin:
                others.append(where); continue                    # a line, measured at full size
            rg = {'type': 'rect', 'x': round(fx0 / float(W), 4), 'y': round(fy0 / float(H), 4), 'w': round((fx1 - fx0) / float(W), 4), 'h': round((fy1 - fy0) / float(H), 4)}
            rg['w'], rg['h'] = min(rg['w'], round(1 - rg['x'], 4)), min(rg['h'], round(1 - rg['y'], 4))
            if media.region_problem(rg): continue
            if media.too_large(rg, limit): pages.append(media.region_area(rg))
            else: regions.append(rg)
        return regions, others, pages

    # as painted first, so two boxes on neighbouring lines stay two; only when that finds no box, with the gaps of a
    # dashed or broken outline closed
    regions, others, pages = look(small)
    if not regions:
        regions, others, pages = look(small.filter(ImageFilter.MaxFilter(3)))
    notes = []
    for a in pages:
        notes.append('a box covering %d%% of the picture marks the whole page, not the evidence: never recovered (the limit is %d%%)' % (round(100 * a), round(100 * limit)))
    if others:
        notes.append('%d mark%s not box shaped (a line, a tick, or not all four sides of a rectangle) and %s left out: %s%s' % (
            len(others), ' is' if len(others) == 1 else 's are', 'is' if len(others) == 1 else 'are', '; '.join(others[:5]), '; and more' if len(others) > 5 else ''))
    if len(regions) > MOST:
        raise Refused('The two pictures differ in %d box shaped places. No one paints that many boxes on one page: '
                      'the pictures are probably not the same capture (another scan, another page, or a copy that was changed in other ways). Nothing is written.' % len(regions))
    if len(others) > max(3, 2 * len(regions)):
        raise Refused('The two pictures differ in %d places that are not boxes, and only %d that are. That is not a clean page with a few boxes painted on it: '
                      'the pictures are probably not the same capture (another scan, another page, or a copy that was changed in other ways). Nothing is written.' % (len(others), len(regions)))
    if not regions:
        raise Refused('No box could be recovered: %s. The difference between the two pictures is not box shaped, so nothing is written. '
                      'Place the regions by reading the clean page instead (docs/archival-media.md).' % ('; '.join(notes) if notes else 'nothing large enough to be a box'))
    regions.sort(key=lambda r: (round(r['y'], 2), r['x']))
    return regions, notes, (W, H)


def document(baked, clean, regions, size, notes, verified_by=None, located_by='stuart'):
    hs = []
    for i, rg in enumerate(regions):
        h = {'id': 'recovered-%d' % (i + 1), 'label': '', 'region': rg, 'supports': {}, 'transcription': '',
             'verification': 'verified' if verified_by else 'unchecked', 'locatedBy': located_by, 'method': METHOD,
             'note': 'Recovered by comparing the marked copy with the clean file: the box that was already published, in the same place.'}
        if verified_by: h['verifiedBy'] = verified_by
        hs.append(h)
    return {'$comment': 'Written by tools/regions-from-baked.py for a person to read. Fill in label, transcription and supports.personId for each region, '
                        'check each with tools/check-highlights.py, then copy them into the asset in data/assets.json. This file is never published.',
            'file': clean, 'recoveredFrom': baked, 'size': list(size), 'notes': notes, 'highlights': hs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--baked', required=True, help='the picture with the boxes painted in')
    ap.add_argument('--clean', required=True, help='the clean original of the same capture, at the same pixel size')
    ap.add_argument('--out', help='write the regions to this file (default: print them)')
    ap.add_argument('--verified-by', help="the owner's name. With it the regions are marked verified, method %s; without it they are unchecked" % METHOD)
    ap.add_argument('--located-by', default='stuart', choices=['stuart', 'owner', 'suggestion'])
    ap.add_argument('--threshold', type=int, default=48, help='how different a pixel must be to count as painted, 0 to 255 (default 48)')
    args = ap.parse_args(argv)
    try:
        regions, notes, size = recover(args.baked, args.clean, args.threshold)
    except Refused as e:
        print('Refused. %s' % e, file=sys.stderr)
        return 2
    doc = document(args.baked, args.clean, regions, size, notes, args.verified_by, args.located_by)
    text = json.dumps(doc, indent=1, ensure_ascii=False) + '\n'
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f: f.write(text)
        print('%d region%s recovered from %s, written to %s (%s)' % (len(regions), '' if len(regions) == 1 else 's', os.path.basename(args.baked), args.out,
                                                                     'verified, by %s' % args.verified_by if args.verified_by else 'unchecked: the owner approves each'))
        for n in notes: print('note: ' + n)
    else:
        sys.stdout.write(text)
        for n in notes: print('note: ' + n, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
