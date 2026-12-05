#!/usr/bin/env python3
"""Suggest where on a record the evidence might be, for a researcher to check.

    python3 tools/suggest-highlights.py --site path/to/site [--out highlights.suggestions.json]

For each document in the site's asset table (build/media.py) that has a transcription and names people, this script
lists the people it could look for on the page. When an OCR program (tesseract) is installed, it also reads the clean
image and suggests a box around each line where a person's surname appears, as fractions of the picture, the same
form as `highlights` in data/assets.json. The surname is matched loosely, because OCR and clerks both misread: upper
and lower case are the same, accents are folded, and a longer name may be a letter or two out (Hartley, HARTLY). Without OCR it suggests no boxes at all: a region is never guessed.

It changes nothing. It writes one file, which a researcher reads through. Every suggestion is "unchecked" and
"locatedBy": "suggestion". To use one, open the record, look at the box on the page, correct it, and copy it into the
asset's `highlights` in data/assets.json with "verification": "verified", "verifiedBy" and "method". Only then is it
drawn for visitors.

Rules it keeps:
  * people who are living, placeholders, and people in a hidden region (tree.hiddenRegions) are left out;
  * photographs are skipped (highlights are for documents), and so are images whose boxes are already in the pixels
    and records the site has flagged as needing no regions ("highlightsNeeded": false);
  * an asset that already has a highlight for a person is not suggested again for that person;
  * the file never goes to the published site (the build skips highlights.suggestions.json);
  * no network and no model; OCR only if it is already installed.
"""
import argparse, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ENGINE_ROOT, 'build'))
import media  # noqa: E402
import sitecfg  # noqa: E402


def ocr_words(path):
    """[(text, x, y, w, h, width, height)] from tesseract's TSV output, or None when tesseract is not installed."""
    exe = shutil.which('tesseract')
    if not exe: return None
    try:
        out = subprocess.run([exe, path, 'stdout', 'tsv'], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    rows = [r.split('\t') for r in out.splitlines()[1:]]
    words, W, H = [], 0, 0
    for r in rows:
        if len(r) < 12: continue
        try: lvl, x, y, w, h = int(r[0]), int(r[6]), int(r[7]), int(r[8]), int(r[9])
        except ValueError: continue
        if lvl == 1: W, H = w, h
        if lvl == 5 and r[11].strip(): words.append((r[11].strip(), x, y, w, h))
    return [(t, x, y, w, h, W, H) for t, x, y, w, h in words] if W and H else []


def suggest(site, cfg, use_ocr=True):
    people = {p['id']: p for p in ((media._load(site, cfg, 'people.json') or {}).get('people') or []) if isinstance(p, dict) and p.get('id')}
    table = media.derive(site, cfg)
    out = []
    for key, a in table.items():
        if a.get('type') == 'photo' or a.get('bakedHighlight'): continue
        if a.get('highlightsNeeded') is False: continue          # the site says this record needs no regions, and why
        have = {(h.get('supports') or {}).get('personId') for h in a.get('highlights') or [] if isinstance(h, dict)}
        who = [people[i] for i in a.get('personIds') or [] if i in people and i not in have]
        who = [p for p in who if not p.get('isLiving') and media._shown(p, cfg)]
        if not who: continue
        entry = {'asset': a.get('id'), 'file': key, 'people': [p['id'] for p in who], 'highlights': [],
                 'note': 'Look for each person on the page. Boxes below are only where OCR read the surname; check every one.'}
        words = ocr_words(os.path.join(site, key)) if use_ocr and os.path.exists(os.path.join(site, key)) else None
        if words is None:
            entry['note'] = 'No OCR installed, so no boxes are suggested. Find each person on the page by eye.'
        for p in who:
            sur = (p.get('surname') or str(p.get('displayName') or '').split(' ')[-1] or '').strip()
            if not sur or not words: continue
            hits = [w for w in words if media.loosely(w[0], sur)]        # case and accents do not count, and a letter or two may be out (media.loosely)
            for n, (t, x, y, w, h, W, H) in enumerate(hits[:3]):
                pad = h * 0.6
                entry['highlights'].append({
                    'id': 'suggested-%s-%d' % (p['id'], n + 1), 'label': p.get('displayName') or p['id'],
                    'region': {'type': 'rect', 'x': round(max(0, (x - pad)) / W, 4), 'y': round(max(0, (y - pad)) / H, 4),
                               'w': round(min(W, w + 2 * pad) / W, 4), 'h': round(min(H, h + 2 * pad) / H, 4)},
                    'supports': {'personId': p['id']}, 'transcription': t,
                    'verification': 'unchecked', 'locatedBy': 'suggestion'})
        out.append(entry)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--site', default='.')
    ap.add_argument('--out', default=None, help='where to write (default: highlights.suggestions.json in the site)')
    ap.add_argument('--no-ocr', action='store_true', help='do not run OCR even if it is installed')
    a = ap.parse_args(argv)
    cfg = sitecfg.load(a.site)
    items = suggest(a.site, cfg, not a.no_ocr)
    path = a.out or os.path.join(a.site, 'highlights.suggestions.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'$comment': 'Suggestions only, for a researcher to check. Nothing here is drawn on the site. See docs/archival-media.md.',
                   'suggestions': items}, f, indent=1, ensure_ascii=False)
    boxes = sum(len(i['highlights']) for i in items)
    print('%d document%s to look through, %d box%s suggested: %s' % (len(items), '' if len(items) == 1 else 's', boxes, '' if boxes == 1 else 'es', path))
    return 0


if __name__ == '__main__':
    sys.exit(main())
