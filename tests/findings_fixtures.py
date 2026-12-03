"""Made-up sites for the tests of findings grouped by source (build/findings.py, tests/test_findings.py,
tests/check-findings.js).

Everything here is invented. It starts from the archival media fixture (the engine's sample family, with a made-up
1881 census page that has two verified highlights, Thomas's line and Mary Ann's, and one on Susan, who is living) and
adds researchers' notes, the way Stuart writes them after reading a document:

  publication 1 (2026-11-20)
    the 1881 census page        3 findings (Thomas, Mary Ann, the household), two with their own highlight; one more
                                note about Susan, who is living, which is never shown
    a family Bible              1 finding
    an obituary column          10 findings, cited with four different addresses for one Ancestry record
    a parish register           25 findings, about several people
    two records of one Ancestry collection, a finding each: two sources, not one
    "Ancestry" and nothing else, twice: says nothing about which document, so grouped with nothing
    one note written twice, word for word: shown once
  publication 2 (2026-11-27)
    the 1881 census page        2 more findings, added to the same source

    python3 tests/findings_fixtures.py OUTDIR      writes OUTDIR/v1 and OUTDIR/v2, each a complete site folder
"""
import json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import media_fixtures  # noqa: E402

DAY1, DAY2 = '2026-11-20', '2026-11-27'
NOW1, NOW2 = DAY1 + 'T10:00:00Z', DAY2 + 'T10:00:00Z'
PAGE = 'images/records/census-1881-leeds-large.png'
BY = 'Stuart - Made-up Research'
OBIT_URLS = [
    'https://www.ancestry.com/search/collections/9999/records/4242',
    'https://www.ancestry.co.uk/discoveryui-content/view/4242:9999?tid=&pid=&queryId=abc',
    'https://search.ancestry.com/cgi-bin/sse.dll?dbid=9999&h=4242&indiv=try&utm_source=email',
    'https://www.ancestry.com/imageviewer/collections/9999/images/obit-004?pId=4242',
]
PEOPLE_25 = ['thomas-hartley', 'mary-ann-briggs', 'william-hartley', 'ellen-hartley', 'james-hartley']


def note(id_, people, headline, src, kind='record', found=DAY1, **kw):
    d = {'id': id_, 'personIds': people, 'headline': headline, 'findType': kind, 'found': found, 'foundBy': BY, 'source': src, 'confidence': 'probable'}
    d.update(kw)
    return d


def notes_v1():
    census = {'sourceId': 'census-1881-leeds'}
    out = [
        note('c-thomas', ['thomas-hartley'], 'The 1881 census lists Thomas Hartley as head of the household, a wool merchant aged 30.', '1881 census, Leeds (made up)',
             image=PAGE, imageAlt='The made-up 1881 census page', highlight='h-thomas', changeNote='His age fits a birth in 1851.', **census),
        note('c-mary', ['mary-ann-briggs'], 'The 1881 census lists Mary Ann Hartley as his wife, aged 28.', '1881 census, Leeds (made up)', 'connection',
             image=PAGE, imageAlt='The made-up 1881 census page', highlight='h-mary', **census),
        note('c-house', ['thomas-hartley', 'mary-ann-briggs'], 'The household was in Leeds on census night, 3 April 1881.', '1881 census, Leeds (made up)',
             image=PAGE, imageAlt='The made-up 1881 census page', **census),
        note('c-susan', ['susan-hartley'], 'The census page also shows Susan, who is living.', '1881 census, Leeds (made up)', image=PAGE, **census),
        note('bible', ['james-hartley'], 'The family Bible gives James Hartley a birthday in May.', 'The Hartley family Bible (made up)'),
        note('two-a', ['william-hartley'], 'A made-up Ancestry record gives William a trade.', {'text': 'Made-up trade index, record 1', 'url': 'https://www.ancestry.com/search/collections/7777/records/1'}),
        note('two-b', ['ellen-hartley'], 'Another record of the same made-up collection gives Ellen a trade.', {'text': 'Made-up trade index, record 2', 'url': 'https://www.ancestry.com/search/collections/7777/records/2'}),
        note('bare-1', ['william-hartley'], 'A record found on Ancestry, with no more said about it.', 'Ancestry'),
        note('bare-2', ['ellen-hartley'], 'Another record found on Ancestry, with no more said about it.', 'Ancestry'),
        note('dup-1', ['james-hartley'], 'James Hartley was a member of the made-up Leeds Choral Society.', 'Made-up Leeds Choral Society minute book'),
        note('dup-2', ['james-hartley'], 'James Hartley was a member of the made-up Leeds Choral Society.', 'Made-up Leeds Choral Society minute book'),
    ]
    for i in range(10):
        out.append(note('obit-%02d' % (i + 1), [PEOPLE_25[i % 5]], 'Obituary column, item %d, names %s (made up).' % (i + 1, PEOPLE_25[i % 5].replace('-', ' ').title()),
                        {'text': 'Leeds Mercury obituaries, 12 March 1902, page 4 (made up)', 'url': OBIT_URLS[i % 4]}))
    for i in range(25):
        who = [PEOPLE_25[i % 5]] + ([PEOPLE_25[(i + 1) % 5]] if i % 3 == 0 else [])
        out.append(note('reg-%02d' % (i + 1), who, 'Parish register entry %d, made up, about %s.' % (i + 1, ' and '.join(p.replace('-', ' ').title() for p in who)),
                        {'text': "St Peter's, Leeds, register of baptisms 1850 to 1880 (made up)", 'url': 'https://example.org/st-peters-leeds/register?utm_source=x'},
                        kind=('connection' if i % 4 == 0 else 'record')))
    return out


def notes_v2():
    census = {'sourceId': 'census-1881-leeds', 'image': PAGE, 'imageAlt': 'The made-up 1881 census page'}
    return notes_v1() + [
        note('c-trade', ['thomas-hartley'], 'Read again, the 1881 census gives Thomas a second trade, wool stapler.', '1881 census, Leeds (made up)', found=DAY2, **census),
        note('c-street', ['thomas-hartley', 'mary-ann-briggs'], 'The census page names the street, Kirkgate.', '1881 census, Leeds (made up)', found=DAY2, **census),
    ]


EMBED_PAGE = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Research notes (made up)</title><link rel="stylesheet" href="styles.css"></head>
<body>
<nav class="main-nav"></nav>
<main>
<h1>Research notes</h1>
<h2>Thomas Hartley</h2>
<div data-findings="person:thomas-hartley"><p>The findings about Thomas appear here.</p></div>
<h2>The 1881 census</h2>
<div data-findings="source:census-1881-leeds"></div>
<h2>Lately</h2>
<section data-findings="recent" data-limit="3"></section>
<h2>Nobody</h2>
<div data-findings="person:nobody-at-all"><p>Nothing yet.</p></div>
</main>
</body>
</html>
"""


def make(dest, version=2):
    if os.path.exists(dest): shutil.rmtree(dest)
    media_fixtures.make(dest, on=True, assets=True)
    with open(os.path.join(dest, 'data', 'discoveries.json'), 'w', encoding='utf-8') as f:
        json.dump({'discoveries': notes_v1() if version == 1 else notes_v2()}, f, indent=1, ensure_ascii=False)
    with open(os.path.join(dest, 'research-notes.html'), 'w', encoding='utf-8') as f:
        f.write(EMBED_PAGE)
    cp = os.path.join(dest, 'site.config.json')
    with open(cp, encoding='utf-8') as f: cfg = json.load(f)
    cfg['timeline'] = {'enabled': True}
    with open(cp, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=1, ensure_ascii=False)
    return dest


def main(argv=None):
    out = (argv or sys.argv[1:] or ['findings-fixtures'])[0]
    for v in (1, 2):
        print(make(os.path.join(out, 'v%d' % v), v))


if __name__ == '__main__':
    main()
