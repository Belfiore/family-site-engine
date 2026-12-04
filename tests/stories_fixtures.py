#!/usr/bin/env python3
"""Made-up sites for the Family Stories, Branches and Settings checks, built from the sample family.

    python3 tests/stories_fixtures.py DEST [--stories N] [--branches] [--german] [--visitor] [--markdown] [--explore]

Copies sample/ to DEST and adds N made-up story pages of the site's own (story-page-1.html and so on), each marked
"section": "stories" in nav, with dates from 1780 to 1990 so that a long list spans more than one century. Every
story is about the made-up Hartley and Moreau family and uses the sample's own pictures. --branches adds an overview
page and three branch pages; --german offers German beside English; --visitor turns "Who are you?" on; --markdown adds
one Markdown story as well, so both kinds are in one list; --explore puts the tree and the map in a dropdown the site names itself ("group": "Explore", with the standard bar off). Nothing here is about a real person.
"""
import argparse, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PICTURES = ['images/records/census-1881-leeds.png', 'images/records/passenger-list-1899.png', 'images/records/marriage-1874.png',
            'images/people/thomas-hartley.png', 'images/people/arthur-hartley.png', 'images/people/marguerite-moreau.png']
TITLES = ['The Weavers of Leeds', 'A Marriage at St Peter\'s', 'The Census Taker Calls', 'Crossing to Calais', 'The Silk Room',
          'Letters from Lyon', 'The Mill Fire', 'A House on Briggate', 'The Apprentice', 'Two Brothers at Sea',
          'The Tailor of Soho', 'A Christening in Spring', 'The Long Winter', 'Moving South', 'The Shop on Dean Street',
          'News from France', 'The Last Loom', 'A Photograph in the Attic', 'The Reunion', 'Finding Marguerite']
PLACES = [['Leeds'], ['Leeds', 'Wakefield'], ['Soho, London'], ['Calais', 'Dover'], ['Lyon']]
PAGE = """<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{title}</title>
<link rel="stylesheet" href="styles.css"></head>
<body>
<nav class="main-nav"><div class="nav-inner"><a href="index.html" class="nav-logo">Hartley &amp; Moreau</a></div></nav>
<main class="page">
<header><p class="kicker">A family story</p><h1>{title}</h1></header>
<figure class="hero"><img src="{picture}" alt="{alt}"><figcaption class="image-caption">A record from the family's papers, made up for this sample.</figcaption></figure>
<p>{lead}</p>
<p>{more}</p>
<p>{more}</p>
</main>
</body>
</html>
"""


def page(n, title, year):
    lead = ('In %d the Hartleys of Leeds were weavers, as their parents had been. This is the story of what changed for them that year, '
            'told from the records the family kept. Some of it is certain and some of it is not, and the page says which.' % year)
    more = ' '.join(['The family worked the looms from first light, and the records show the same street year after year.'] * 6)
    return PAGE.format(title=title, picture=PICTURES[n % len(PICTURES)], alt='A record from the made-up family papers', lead=lead, more=more)


def make(dest, stories=2, branches=False, german=False, visitor=False, markdown=False, explore=False, avatar=None):
    if os.path.exists(dest): shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    with open(os.path.join(dest, 'site.config.json'), encoding='utf-8') as f: cfg = json.load(f)
    nav = [i for i in cfg['nav'] if i.get('href') != 'ask.html']
    ask = [i for i in cfg['nav'] if i.get('href') == 'ask.html']
    for n in range(stories):
        title = TITLES[n % len(TITLES)] + ('' if n < len(TITLES) else ' (%d)' % (n // len(TITLES) + 1))
        year = 1780 + n * (210 // max(1, stories - 1)) if stories > 1 else 1890
        name = 'story-page-%d.html' % (n + 1)
        with open(os.path.join(dest, name), 'w', encoding='utf-8') as f: f.write(page(n, title, year))
        story = {'from': str(year), 'places': PLACES[n % len(PLACES)]}
        if n % 3 == 0: story['to'] = str(year + 12)
        item = {'href': name, 'label': title, 'section': 'stories', 'story': story}
        if german: item['label_de'] = 'Geschichte %d' % (n + 1)
        nav.append(item)
    # the order in nav is not the order of the events: the build puts them right
    st = [i for i in nav if i.get('section') == 'stories']
    nav = [i for i in nav if i.get('section') != 'stories'] + st[::-1]
    if branches:
        items = []
        for name, label in (('branches.html', 'Branches'), ('branch-hartley.html', 'The Hartleys of Leeds'),
                            ('branch-moreau.html', 'The Moreaus of Lyon'), ('branch-briggs.html', 'The Briggs family')):
            with open(os.path.join(dest, name), 'w', encoding='utf-8') as f: f.write(page(0, label, 1850))
            item = {'href': name, 'label': label, 'section': 'branches'}
            if name == 'branches.html': item['overview'] = True
            items.append(item)
        at = next(n for n, i in enumerate(nav) if i.get('href') == 'map.html') + 1
        nav[at:at] = items
    if markdown:
        os.makedirs(os.path.join(dest, 'content', 'stories'), exist_ok=True)
        with open(os.path.join(dest, 'content', 'stories', 'the-crossing.md'), 'w', encoding='utf-8') as f:
            f.write('---\ntitle: The Crossing\ndate: 1899-04\nplaces: [Calais, Dover]\ncover: images/records/passenger-list-1899.png\n'
                    'coverAlt: A made-up passenger list\n---\nArthur crossed to Dover in April 1899, with one trunk and a letter of introduction. '
                    'The passenger list, made up for this sample, has him in the second class.\n')
    if explore:
        # a dropdown around the tree and the map is only for the site's own bar: the standard bar keeps them as plain links
        cfg['navigation'] = {'standard': False}
        for i in nav:
            if i.get('href') in ('family-tree.html', 'map.html'): i['group'] = 'Explore'
            if german and i.get('group'): i['group_de'] = 'Entdecken'
    cfg['nav'] = nav + ask
    if german: cfg['language'] = {'default': 'en', 'available': ['en', 'de']}
    if visitor: cfg['visitor'] = {'enabled': True}
    if avatar: cfg.setdefault('pages', {})['settings'] = {'avatar': avatar}
    with open(os.path.join(dest, 'site.config.json'), 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1, ensure_ascii=False)
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dest')
    ap.add_argument('--stories', type=int, default=2)
    ap.add_argument('--branches', action='store_true')
    ap.add_argument('--german', action='store_true')
    ap.add_argument('--visitor', action='store_true')
    ap.add_argument('--markdown', action='store_true')
    ap.add_argument('--explore', action='store_true')
    ap.add_argument('--avatar', help='pages.settings.avatar, for example edward')
    a = ap.parse_args(argv)
    make(a.dest, a.stories, a.branches, a.german, a.visitor, a.markdown, a.explore, a.avatar)
    return 0


if __name__ == '__main__':
    sys.exit(main())
