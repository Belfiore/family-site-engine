#!/usr/bin/env python3
"""Draw the sample site's made-up census page, and print where each row of one household sits on it.

    python3 tools/make-sample-census.py                      draws sample/images/records/census-1881-park-row.png
    python3 tools/make-sample-census.py --regions            only prints the regions, as data/assets.json holds them
    python3 tools/make-sample-census.py --check              compares the regions in sample/data/assets.json with the page

The page is not a real record. Every name on it is invented, like the rest of the sample family, and no one on it is
living. It is there so the sample build shows what the engine does with a record that has several entries: one
household's rows are marked, the others are left alone.

The regions are worked out from the same numbers the page is drawn with, so they sit on their rows exactly. That is
what "anchored to something countable" means in the rules for the researcher (docs/archival-media.md): here the rows
are counted from the first line under the column headers.

Drawing needs Pillow (python3 -m pip install pillow). The site build does not: it only reads the finished picture.
Printing and checking the regions need nothing.
"""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'sample', 'images', 'records', 'census-1881-park-row.png')
ASSETS = os.path.join(ROOT, 'sample', 'data', 'assets.json')
FILE = 'images/records/census-1881-park-row.png'

W, H = 1800, 1240
LEFT, RIGHT = 60, 1740
HEAD_TOP, ROWS_TOP, ROW_H = 168, 252, 56
# the columns: where each starts, and the printed heading over it
COLS = [(60, 'No. of\nSchedule'), (150, 'ROAD, STREET, &c.,\nand No. or NAME of HOUSE'), (470, 'NAME and Surname of\neach Person'),
        (860, 'RELATION\nto Head of Family'), (1030, 'CONDITION\nas to Marriage'), (1150, 'AGE last\nBirthday'),
        (1240, 'Rank, Profession,\nor OCCUPATION'), (1490, 'WHERE BORN')]
# schedule, house, name, relation, condition, age, occupation, born. A new schedule number starts a household.
ROWS = [
    ('41', '12 Park Row', 'Josiah Pickles', 'Head', 'Mar.', '52', 'Cloth Dresser', 'Yorks. Leeds'),
    ('', '', 'Hannah   do.', 'Wife', 'Mar.', '49', '', 'Yorks. Pudsey'),
    ('', '', 'Abel   do.', 'Son', 'Unm.', '19', 'Warehouseman', 'Yorks. Leeds'),
    ('42', '14 Park Row', 'Thomas Hartley', 'Head', 'Mar.', '33', 'Wool Merchant', 'Yorks. Leeds'),
    ('', '', 'Mary Ann   do.', 'Wife', 'Mar.', '31', '', 'Yorks. Bradford'),
    ('', '', 'Ellen   do.', 'Daur.', '', '3', '', 'Yorks. Leeds'),
    ('43', '16 Park Row', 'Enoch Sugden', 'Head', 'Widr.', '61', 'Book Keeper', 'Yorks. Halifax'),
    ('', '', 'Martha   do.', 'Daur.', 'Unm.', '27', 'Dressmaker', 'Yorks. Leeds'),
    ('', '', 'Ruth Ackroyd', 'Servant', 'Unm.', '17', 'Gen. Servant (Dom.)', 'Yorks. Otley'),
    ('44', '18 Park Row', 'Samuel Lister', 'Head', 'Mar.', '40', 'Ironmonger', 'Yorks. Wakefield'),
    ('', '', 'Eliza   do.', 'Wife', 'Mar.', '38', '', 'Yorks. Leeds'),
    ('', '', 'Fred   do.', 'Son', '', '11', 'Scholar', 'Yorks. Leeds'),
    ('', '', 'Ada   do.', 'Daur.', '', '8', 'Scholar', 'Yorks. Leeds'),
    ('45', '20 Park Row', 'Walter Dyson', 'Head', 'Unm.', '29', "Solicitor's Clerk", 'Yorks. York'),
    ('', '', 'Jane   do.', 'Sister', 'Unm.', '24', 'Milliner', 'Yorks. York'),
]
# the household the sample site cites: schedule 42, rows 4 to 6 counted from the first line under the headings
HOUSEHOLD = [(3, 'row-thomas', 'thomas-hartley', 'Thomas Hartley, head, line 4', 'Thomas Hartley, Head, Mar., 33, Wool Merchant, Yorks. Leeds'),
             (4, 'row-mary-ann', 'mary-ann-briggs', 'Mary Ann Hartley, wife, line 5', 'Mary Ann do., Wife, Mar., 31, Yorks. Bradford'),
             (5, 'row-ellen', 'ellen-hartley', 'Ellen Hartley, daughter, line 6', 'Ellen do., Daur., 3, Yorks. Leeds')]


def regions():
    """One rect for each row of the household, in fractions of the page, kept a little inside the ruled lines."""
    out = []
    for row, rid, pid, label, words in HOUSEHOLD:
        y = ROWS_TOP + row * ROW_H
        out.append({'id': rid, 'label': label, 'personId': pid, 'transcription': words,
                    'region': {'type': 'rect', 'x': round((LEFT + 4) / W, 4), 'y': round((y + 3) / H, 4),
                               'w': round((RIGHT - LEFT - 8) / W, 4), 'h': round((ROW_H - 6) / H, 4)}})
    return out


def font(names, size):
    from PIL import ImageFont
    for folder in ('/System/Library/Fonts/Supplemental', '/Library/Fonts', '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts/truetype/liberation', 'C:\\Windows\\Fonts'):
        for n in names:
            p = os.path.join(folder, n)
            if os.path.exists(p):
                try: return ImageFont.truetype(p, size)
                except OSError: pass
    return ImageFont.load_default()


def draw(dest):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print('Drawing the page needs Pillow: python3 -m pip install pillow')
        return 1
    paper, ink, rule, faint = (243, 236, 221), (38, 30, 24), (120, 108, 92), (188, 176, 156)
    im = Image.new('RGB', (W, H), paper)
    d = ImageDraw.Draw(im)
    printed = font(['Times New Roman.ttf', 'DejaVuSerif.ttf', 'LiberationSerif-Regular.ttf', 'times.ttf'], 22)
    small = font(['Times New Roman.ttf', 'DejaVuSerif.ttf', 'LiberationSerif-Regular.ttf', 'times.ttf'], 17)
    title = font(['Times New Roman Bold.ttf', 'DejaVuSerif-Bold.ttf', 'LiberationSerif-Bold.ttf', 'timesbd.ttf'], 30)
    hand = font(['SnellRoundhand.ttc', 'Apple Chancery.ttf', 'Georgia Italic.ttf', 'DejaVuSerif-Italic.ttf', 'LiberationSerif-Italic.ttf', 'timesi.ttf'], 30)
    d.text((LEFT, 34), 'CENSUS OF ENGLAND AND WALES, 1881.', font=title, fill=ink)
    d.text((RIGHT, 40), 'Page 7', font=printed, fill=ink, anchor='ra')
    d.text((LEFT, 82), 'The undermentioned Houses are situate within the Boundaries of the', font=printed, fill=ink)
    d.text((LEFT, 116), 'Civil Parish of  Leeds          Municipal Borough of  Leeds          Ecclesiastical District of  St. Peter', font=small, fill=ink)
    d.text((RIGHT, 116), 'A sample page. Not a real record: every name is made up.', font=small, fill=rule, anchor='ra')
    bottom = ROWS_TOP + len(ROWS) * ROW_H
    d.rectangle((LEFT, HEAD_TOP, RIGHT, bottom), outline=ink, width=2)
    d.line((LEFT, ROWS_TOP, RIGHT, ROWS_TOP), fill=ink, width=2)
    for x, heading in COLS:
        if x != LEFT: d.line((x, HEAD_TOP, x, bottom), fill=rule, width=1)
        lines = heading.split('\n')
        for i, line in enumerate(lines):
            d.text((x + 8, HEAD_TOP + 14 + i * 24 + (12 if len(lines) == 1 else 0)), line, font=small, fill=ink)
    for i, row in enumerate(ROWS):
        y = ROWS_TOP + i * ROW_H
        if i: d.line((LEFT, y, RIGHT, y), fill=ink if row[0] else faint, width=2 if row[0] else 1)      # a heavier line where a new household begins
        for (x, _), text in zip(COLS, row):
            if text: d.text((x + 12, y + ROW_H // 2 + 2), text, font=hand, fill=ink, anchor='lm')
    d.text((LEFT, bottom + 22), 'Total of Houses  5', font=small, fill=ink)
    d.text((RIGHT, bottom + 22), 'Total of Males and of Females  7  8', font=small, fill=ink, anchor='ra')
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    im.quantize(64, dither=0).save(dest, optimize=True)        # a few colours are enough for ink on paper, and keep the file small
    print('wrote %s (%d by %d)' % (os.path.relpath(dest, ROOT), W, H))
    return 0


def check():
    """The regions in the sample's data against the page as drawn: 0 when they agree."""
    with open(ASSETS, encoding='utf-8') as f:
        doc = json.load(f)
    asset = [a for a in doc.get('assets') or [] if a.get('file') == FILE]
    if not asset:
        print('%s has no entry for %s' % (os.path.relpath(ASSETS, ROOT), FILE)); return 1
    have = {h['id']: h for h in asset[0].get('highlights') or []}
    bad = 0
    for r in regions():
        h = have.get(r['id'])
        if not h or h.get('region') != r['region'] or (h.get('supports') or {}).get('personId') != r['personId'] or h.get('transcription') != r['transcription']:
            print('%s: the data and the page disagree' % r['id']); bad += 1
    print('the %d regions agree with the page' % len(regions()) if not bad else '%d of %d regions disagree' % (bad, len(regions())))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=OUT, help='where to write the picture')
    ap.add_argument('--regions', action='store_true', help='print the regions and draw nothing')
    ap.add_argument('--check', action='store_true', help='compare the regions in sample/data/assets.json with the page')
    args = ap.parse_args(argv)
    if args.regions:
        print(json.dumps(regions(), indent=1, ensure_ascii=False)); return 0
    if args.check: return check()
    return draw(args.out)


if __name__ == '__main__':
    sys.exit(main())
