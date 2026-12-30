#!/usr/bin/env python3
"""Make the thumbnails the Photos page is missing, and note them in data/assets.json.

    python3 tools/make-thumbs.py --site path/to/site [--dry-run]

It builds the site into a temporary folder, asks the Photos page (build/photos.py) which pictures it shows, and for each
one with no usable thumbnail writes a small JPEG, about 480 pixels on its long edge, into a thumbs folder beside the
picture. A thumbnail is not usable when it is missing, when it is a cropped piece of the picture, or when it is heavy.
What it made is noted under "thumbs" in data/assets.json:

    "thumbs": { "images/records/1881-census.jpg": "images/records/thumbs/1881-census.jpg" }

Rules it keeps:
  * an original is only ever read. It is never changed, recompressed, moved or renamed;
  * a file that is there already is never written over. A thumbnail that fits is noted, and any other name is stepped past;
  * a small picture is not made bigger;
  * the camera's data (place, time, owner) is not copied into the thumbnail, and a picture taken sideways is turned;
  * only the Photos page reads "thumbs", so no other page of the site changes;
  * run again, it makes nothing.

It needs Pillow (python3 -m pip install pillow). The site build itself does not.
"""
import argparse, contextlib, io, json, os, posixpath, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ENGINE_ROOT, 'build'))
import build_site  # noqa: E402
import media  # noqa: E402
import photos  # noqa: E402
import sitecfg  # noqa: E402

WIDE_EDGE = 720              # a strip (one row of a register) is given more, or its writing would be a few pixels tall


def missing(site):
    """[(file, why)] for the pictures of the Photos page that have no usable thumbnail, as a build finds them."""
    found, real = [], photos.collect

    def keep(*a, **kw):
        tiles, report = real(*a, **kw)
        found.append(report['noThumb'])
        return tiles, report
    log = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        photos.collect = keep
        try:
            with contextlib.redirect_stdout(log): code = build_site.main(['--site', site, '--out', os.path.join(tmp, 'site'), '--previous', 'none'])
        finally:
            photos.collect = real
    if code or not found:
        sys.stderr.write(log.getvalue())
        raise SystemExit('The site did not build, so nothing was made.')
    return found[-1]


def edge_for(w, h):
    r = max(w, h) / min(w, h)
    return photos.THUMB_EDGE if r <= 2 else int(min(WIDE_EDGE, photos.THUMB_EDGE * r / 2))


def flat(im):
    """The picture upright, in plain colour, on white where it is see-through."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(im)
    if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info:
        im = im.convert('RGBA')
        paper = Image.new('RGB', im.size, 'white')
        paper.paste(im, mask=im.getchannel('A'))
        return paper
    return im.convert('RGB')


def small(path):
    """The bytes of a thumbnail, and the picture it was made from, made small."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None            # the site's own scans, not somebody else's upload
    with Image.open(path) as src:
        im = flat(src)
    e = edge_for(*im.size)
    if max(im.size) > e:
        k = e / max(im.size)
        im = im.resize((max(1, round(im.size[0] * k)), max(1, round(im.size[1] * k))), Image.LANCZOS)
    for quality in (80, 70, 60, 45):
        b = io.BytesIO()
        im.save(b, 'JPEG', quality=quality, optimize=True, progressive=True)
        if len(b.getvalue()) <= photos.THUMB_HEAVY / 2: break
    return b.getvalue(), im


def same_picture(path, im):
    """True when a file that is there already is this picture, whole and light: somebody made its thumbnail before."""
    from PIL import Image
    size = photos._measure(path)
    if photos.usable_thumb(path, size, im.size + (0,)): return False
    try:
        with Image.open(path) as there: a = flat(there).convert('L').resize((16, 16))
    except OSError:
        return False
    b = im.convert('L').resize((16, 16))
    return sum(abs(x - y) for x, y in zip(a.tobytes(), b.tobytes())) / 256 < 12


def place(site, f, im, taken):
    """(path, whether it is there already) for the thumbnail of f."""
    folder, name = posixpath.split(f)
    folder = posixpath.join(folder, 'thumbs')
    stem, n = posixpath.splitext(name)[0], 1
    while True:
        p = posixpath.join(folder, '%s%s.jpg' % (stem, '' if n == 1 else '-%d' % n))
        full = os.path.join(site, p)
        if p not in taken:
            if not os.path.lexists(full): return p, False
            if same_picture(full, im): return p, True
        n += 1


def written_as(text, doc):
    """The way data/assets.json is laid out, so that a change to it is a small one."""
    for indent in (1, 2, 4, None):
        for ascii_ in (False, True):
            for end in ('\n', ''):
                if json.dumps(doc, ensure_ascii=ascii_, indent=indent) + end == text: return indent, ascii_, end
    return 1, False, '\n'


def note(site, cfg, made):
    path = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', 'assets.json')
    doc, how = {'assets': []}, (1, False, '\n')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f: text = f.read()
        doc = json.loads(text)
        how = written_as(text, doc)
    doc['thumbs'] = dict(sorted(dict(doc.get('thumbs') or {}, **made).items()))
    with open(path, 'w', encoding='utf-8') as f: f.write(json.dumps(doc, ensure_ascii=how[1], indent=how[0]) + how[2])
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description='Make the thumbnails the Photos page is missing.')
    ap.add_argument('--site', default='.', help='the site folder (with site.config.json)')
    ap.add_argument('--dry-run', action='store_true', help='only list what would be made')
    args = ap.parse_args(argv)
    site = os.path.abspath(args.site)
    cfg = sitecfg.load(site)
    if not cfg['pages'].get('photos'): raise SystemExit('This site has no Photos page. Turn it on first: "pages": { "photos": true } in site.config.json (docs/photos.md).')
    todo = [(f, why) for f, why in missing(site) if not f.lower().endswith('.svg')]
    if args.dry_run:
        for f, why in todo: print('%s (%s)' % (f, why))
        print('%d thumbnail%s to make' % (len(todo), '' if len(todo) == 1 else 's'))
        return 0
    try: import PIL  # noqa: F401
    except ImportError: raise SystemExit('This tool needs Pillow: python3 -m pip install pillow')
    made, new, weight, failed = {}, 0, 0, []
    for f, _ in todo:
        try: data, im = small(os.path.join(site, f))
        except OSError as e:
            failed.append('%s: %s' % (f, e))
            continue
        p, there = place(site, f, im, set(made.values()))
        if not there:
            os.makedirs(os.path.join(site, posixpath.dirname(p)), exist_ok=True)
            with open(os.path.join(site, p), 'xb') as out: out.write(data)          # x: never over a file
            new += 1
            weight += len(data)
        made[f] = p
    if made: note(site, cfg, made)
    print('%d thumbnail%s made (%.1f MB), %d there already and now noted' % (new, '' if new == 1 else 's', weight / 1e6, len(made) - new))
    for x in failed: print('could not be read, so it has none: ' + x)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
