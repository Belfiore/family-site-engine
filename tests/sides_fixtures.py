#!/usr/bin/env python3
"""Made-up sites for the "Show side" tests, built from the sample family (sample/). Nothing here is a real person.

    python3 tests/sides_fixtures.py DEST [--off] [--own-list] [--no-visitor] [--timeline]

Makes a copy of sample/ in DEST with sides.enabled on and "Who are you?" on (anyone on the tree can be chosen, so the
tests can stand in the place of any of the made-up people).

  --off         the sides block is there but enabled is false: the build must be the same as the sample's own
  --own-list    the site names its own sides (sides.list) instead of leaving them to map.families:
                  hartley  William Hartley's family: Arthur's father's side
                  moreau   Margot's family
                  sitter   only the unnamed woman in the old photograph (include, no root): a side that shares
                           nothing with the map's Family filter
  --timeline    DEST gets v1 ... v7, the seven publications of tests/timeline_fixtures.py, each with sides on,
                so the Discovery Timeline has findings to filter

The sample family, as "Show side" sees it (22 people once the hidden regions are taken out):
  Arthur's family   15: Arthur, his parents and grandparents, everyone descended from them, and who married in
  Margot's family   12
  on both            7: Arthur, Margot, Peter, Susan, Daniel, Kate, and Janet (who married in)
  on neither         2: the unnamed sitter, and Pierre Moreau (a possible cousin nobody has placed)
"""
import argparse, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

OWN_LIST = [
    {'id': 'hartley', 'label': "William's family", 'roots': ['william-hartley']},
    {'id': 'moreau', 'label': "Margot's family", 'label_de': 'Margots Familie', 'roots': ['marguerite-moreau'], 'include': [], 'exclude': []},
    {'id': 'sitter', 'label': 'The studio portrait', 'include': ['unknown-sitter']},
]


def settings(enabled=True, own_list=False, married_in=None, pages=None):
    s = {'enabled': bool(enabled)}
    if own_list: s['list'] = json.loads(json.dumps(OWN_LIST))
    if married_in is not None: s['marriedIn'] = married_in
    if pages is not None: s['pages'] = pages
    return s


def patch(dest, sides=None, visitor=True):
    """Write the sides block (and "Who are you?") into the site's settings."""
    path = os.path.join(dest, 'site.config.json')
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    if sides is not None: cfg['sides'] = sides
    if visitor: cfg['visitor'] = {'enabled': True, 'scope': 'all', 'welcome': False}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)


def make(dest, enabled=True, own_list=False, married_in=None, pages=None, visitor=True, sides=True):
    """One site folder. sides=False leaves the sides block out altogether."""
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    patch(dest, settings(enabled, own_list, married_in, pages) if sides else None, visitor)
    return dest


def make_timeline(dest, **kw):
    """The seven publications of timeline_fixtures.py, each with the sides block. Returns [(name, folder, now)]."""
    import timeline_fixtures
    if os.path.exists(dest):
        shutil.rmtree(dest)
    made = timeline_fixtures.build_all(dest)
    visitor = kw.pop('visitor', True)
    for _name, folder, _now in made:
        patch(folder, settings(**kw), visitor)
    return made


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dest')
    ap.add_argument('--off', action='store_true')
    ap.add_argument('--own-list', action='store_true')
    ap.add_argument('--no-visitor', action='store_true')
    ap.add_argument('--timeline', action='store_true')
    a = ap.parse_args()
    if a.timeline:
        print(json.dumps(make_timeline(a.dest, enabled=not a.off, own_list=a.own_list, visitor=not a.no_visitor)))
    else:
        make(a.dest, enabled=not a.off, own_list=a.own_list, visitor=not a.no_visitor)
