#!/usr/bin/env python3
"""Made-up sites for the navigation checks, built from the sample family (sample/).

    python3 tests/nav_fixtures.py DEST [--items N] [--name TEXT] [--visitor] [--german] [--style ID]

Makes a copy of sample/ in DEST whose navigation has N entries (the sample's five, then more entries that lead to
the sample's own pages under other names), a family name of any length, and optionally "Who are you?", the
language switcher with long German words, and a heritage style. Nothing here is a real person or a real site.
"""
import argparse, json, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# (English label, German label): deliberately long, the way translated labels are
EXTRA = [('Immigration', 'Einwanderung und Auswanderung'), ('Records and Research', 'Urkunden und Forschungsquellen'),
         ('Discoveries', 'Neueste Entdeckungen'), ('Photographs', 'Fotografien und Dokumente'), ('Stories', 'Familiengeschichten'),
         ('Places', 'Orte und Herkunftsregionen'), ('Timeline', 'Zeitleiste der Familie'), ('Military Service', 'Militärdienst im Ersten Weltkrieg'),
         ('Occupations', 'Berufe und Handwerk'), ('Contact', 'Kontakt aufnehmen')]
TARGETS = ['moreau.html', 'index.html', 'family-tree.html', 'map.html', 'ask.html']


def make(dest, items=5, name=None, visitor=False, german=False, style=None):
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    path = os.path.join(dest, 'site.config.json')
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    nav = cfg['nav'][:items]
    for n in range(len(nav), items):
        en, de = EXTRA[(n - 5) % len(EXTRA)]
        nav.append({'href': TARGETS[n % len(TARGETS)] + '#more-%d' % n, 'label': en + ('' if n - 5 < len(EXTRA) else ' %d' % n), 'label_de': de})
    for it in nav:
        if german and 'label_de' not in it:
            it['label_de'] = {'Home': 'Startseite', 'Family Tree': 'Stammbaum und Verwandtschaft', 'Family Map': 'Familienkarte', 'The Moreaus': 'Die Familie Moreau', 'Ask Stuart': 'Stuart fragen'}.get(it['label'], it['label'])
    cfg['nav'] = nav
    if name:
        cfg['site']['name'] = name
    if visitor:
        cfg['visitor'] = {'enabled': True}
    if german:
        cfg['language'] = {'default': 'en', 'available': ['en', 'de']}
    if style:
        cfg['style'] = {'heritage': style}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('dest')
    ap.add_argument('--items', type=int, default=5)
    ap.add_argument('--name')
    ap.add_argument('--visitor', action='store_true')
    ap.add_argument('--german', action='store_true')
    ap.add_argument('--style')
    a = ap.parse_args(argv)
    make(a.dest, a.items, a.name, a.visitor, a.german, a.style)
    print(a.dest)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
