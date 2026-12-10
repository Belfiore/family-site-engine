#!/usr/bin/env python3
"""A made-up site for the story candidate tests, built from the sample family (sample/).

    python3 tests/story_fixtures.py DEST [--covered]

On top of what the sample already has, it adds one example of every story shape tools/story-candidates.py looks for,
and the privacy cases it must hold to:

  crossing ............................. jean-baptiste-moreau (the sample: born in Lyon, a passenger list, Soho)
  war service .......................... william-hartley (a made-up service record); george-turner (a draft card only, cited
                                         by two of his records); sarah-turner (the same card cited once, for her address: no candidate)
  one rich document .................... the 1881 census of Park Row (the sample); thomas-hartley's occupation also cites his
                                         marriage record, whose picture is not a picture of the census
  household over time .................. 14 Park Row, Leeds in 1871, 1881 and 1891 (thomas-hartley, mary-ann-briggs)
  records that disagree ................ claire-moreau (the sample: two birth years)
  name change or variants .............. mary-ann-briggs and marguerite-moreau (the sample)
  occupation over decades .............. thomas-hartley (the sample: wool merchant, 1871 to 1911)
  children lost young .................. james-hartley (the sample) and agnes-hartley (added), within five years
  brick wall broken .................... edith-clarke tied to her father robert-clarke (added) by a connection finding;
                                         her birth (the sample) and a made-up baptism record are part of the evidence
  living people ........................ susan-hartley is given a crossing, a service record and a name variant, and a
                                         deceased person's fact names her: none of it may appear. janet-hartley is
                                         a living relative: name and relationship only. Short forms are withheld too:
                                         Clara Jo (Shaw) Young as "Clara Young" and "Clara B.", Helen "Nell" Porter as
                                         "Nell" (quoted, no knownAs) and as the variant "Helena Porter", Ruth Keene as
                                         knownAs "Ruthie", and a first name that no one else uses ("Susan", "Janet",
                                         "Pierre"). William (Porter) Keene shares "William" with William Hartley, so
                                         "William" alone stays and "William Keene" does not. May Keene: "May 1891" stays
                                         (a month) and "May Keene" does not
  hidden regions ....................... pierre-moreau (legend) is given a service record and a finding; daniel-hartley,
                                         living, is put in the associates region: neither may appear at all. "Pierre"
                                         alone is withheld too
  long dashes .......................... a source title with an em dash and a fact with an en dash

--covered adds a Markdown story about jean-baptiste-moreau and marks moreau.html as a story page in the bar.

make_sums() is a second, smaller made-up family (Quill and Reed) whose dates are chosen so that every sum the tool works
out ("what the dates add up to") has one known answer: ages, a father dead before a birth, a mother dead after one, both
parents gone, a couple dead within months, a widow with young children, a child lost, a namesake, two of one family
marrying two of another, distances, a move bounded by where a child was born, trades, homes and a gap in the records.
nora-reed there is living: she is never counted, dated or named in a sum.
Nothing here is a real person.
"""
import argparse, json, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EM, EN = chr(0x2014), chr(0x2013)

NEW_SOURCES = [
    {'id': 'service-record-1916', 'title': 'Service record ' + EM + ' made-up regiment, 1916', 'type': 'military record', 'repository': 'Sample archive'},
    {'id': 'census-1871-leeds', 'title': '1871 census, Park Row, Leeds', 'type': 'census', 'repository': 'Sample archive', 'date': '1871'},
    {'id': 'census-1891-park-row', 'title': '1891 census, Park Row, Leeds', 'type': 'census', 'repository': 'Sample archive', 'date': '1891'},
    {'id': 'burial-register-1886', 'title': 'Burial register, made-up parish, 1886', 'type': 'parish register', 'repository': 'Sample archive'},
    {'id': 'pension-susan', 'title': 'Military record, a living person', 'type': 'military record', 'repository': 'Sample archive'},
    {'id': 'legend-roll', 'title': 'Muster roll of a legend', 'type': 'military record', 'repository': 'Sample archive'},
    {'id': 'baptism-register-1883', 'title': 'Made-up parish baptism register, 1883', 'type': 'parish register', 'repository': 'Sample archive'},
    {'id': 'draft-card-1917', 'title': 'World War I Draft Registration Card, made-up county, 1917', 'type': 'military record', 'repository': 'Sample archive'},
]

LIVING = 'susan-hartley'
LIVING_RELATIVE = 'janet-hartley'
HIDDEN = ['auguste-de-moreau', 'pierre-moreau', 'edwin-pratt']
HIDDEN_LIVING = 'daniel-hartley'
NAMES_LIVING_TEXT = 'Shared a house with Susan Hartley in 1965'


def save(path, doc):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write('\n')


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def make(dest, covered=False):
    if os.path.exists(dest): shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    pp, sp = os.path.join(dest, 'data', 'people.json'), os.path.join(dest, 'data', 'sources.json')
    doc, sdoc = load(pp), load(sp)
    sdoc['sources'] += NEW_SOURCES
    save(sp, sdoc)
    by = {p['id']: p for p in doc['people']}

    # war service
    by['william-hartley'].setdefault('facts', []).append(
        {'label': 'Military service', 'value': 'Served 1916 ' + EN + ' 1918 in a made-up regiment', 'confidence': 'confirmed', 'sourceIds': ['service-record-1916']})
    # a draft registration, and a relative named on it
    by['george-turner'].setdefault('residences', []).append(
        {'place': 'Leeds', 'placeId': 'leeds', 'address': '3 Mill Lane, Leeds', 'years': '1917', 'confidence': 'confirmed', 'sourceIds': ['draft-card-1917']})
    by['george-turner'].setdefault('facts', []).append({'label': 'Height', 'value': 'Medium', 'confidence': 'confirmed', 'sourceIds': ['draft-card-1917']})
    by['sarah-turner'].setdefault('residences', []).append(
        {'place': 'Leeds', 'placeId': 'leeds', 'address': '3 Mill Lane, Leeds', 'years': '1917', 'confidence': 'probable', 'sourceIds': ['draft-card-1917']})
    # household over time
    by['thomas-hartley']['residences'] += [
        {'place': 'Leeds', 'placeId': 'leeds', 'address': '14 Park Row, Leeds', 'years': '1871', 'confidence': 'confirmed', 'sourceIds': ['census-1871-leeds']},
        {'place': 'Leeds', 'placeId': 'leeds', 'address': '14 Park Row, Leeds', 'years': '1891', 'confidence': 'probable', 'sourceIds': ['census-1891-park-row']}]
    by['mary-ann-briggs'].setdefault('residences', []).append(
        {'place': 'Leeds', 'placeId': 'leeds', 'address': '14 Park Row, Leeds', 'years': '1891', 'confidence': 'probable', 'sourceIds': ['census-1891-park-row']})
    # children lost young: james-hartley (1880 to 1881) is in the sample; agnes is added
    doc['people'].append({'id': 'agnes-hartley', 'displayName': 'Agnes Hartley', 'givenNames': 'Agnes', 'surname': 'Hartley', 'sex': 'F',
                          'generation': 2, 'isLiving': False, 'parents': ['thomas-hartley', 'mary-ann-briggs'], 'children': [], 'spouses': [],
                          'birth': {'date': '1883', 'place': 'Leeds, Yorkshire', 'placeId': 'leeds', 'confidence': 'confirmed', 'sourceIds': ['census-1891-park-row']},
                          'death': {'date': '1886', 'place': 'Leeds, Yorkshire', 'placeId': 'leeds', 'confidence': 'confirmed', 'sourceIds': ['burial-register-1886']}})
    for p in ('thomas-hartley', 'mary-ann-briggs'): by[p]['children'].append('agnes-hartley')
    # brick wall: edith-clarke's father, found by a connection finding
    doc['people'].append({'id': 'robert-clarke', 'displayName': 'Robert Clarke', 'givenNames': 'Robert', 'surname': 'Clarke', 'sex': 'M',
                          'generation': 0, 'isLiving': False, 'parents': [], 'children': ['edith-clarke'], 'spouses': [],
                          'birth': {'date': '1850', 'place': 'Leeds, Yorkshire', 'placeId': 'leeds', 'confidence': 'probable'}})
    by['edith-clarke']['parents'] = ['robert-clarke']
    by['edith-clarke']['parentLinkConfidence'] = 'probable'
    by['edith-clarke'].setdefault('facts', []).append({'label': 'Baptism', 'value': '1883, a made-up parish', 'confidence': 'probable',
                                                       'sourceIds': ['baptism-register-1883']})
    # one rich document: a fact the census is behind also cites another record, with a picture of its own
    for o in by['thomas-hartley'].get('occupations') or []:
        if 'census-1881-leeds' in (o.get('sourceIds') or []): o['sourceIds'] = o['sourceIds'] + ['marriage-hartley-briggs']
    # living: a crossing, a service record and a name variant that must not appear; a deceased person's fact that names her
    s = by[LIVING]
    s['immigration'] = {'date': '1960', 'port': 'Calais', 'ship': 'Made-up ferry', 'confidence': 'confirmed', 'sourceIds': ['pension-susan']}
    s['facts'] = (s.get('facts') or []) + [{'label': 'Military service', 'value': 'Army nurse', 'sourceIds': ['pension-susan']}]
    s['nameVariants'] = (s.get('nameVariants') or []) + [{'name': 'Suzanne Hartley'}]
    by['peter-hartley'].setdefault('facts', []).append({'label': 'Household', 'value': NAMES_LIVING_TEXT, 'confidence': 'confirmed'})
    # short forms of a withheld name. Clara is a living relative (the family line keeps her display name). The others
    # are withheld and are not relatives of a candidate, so none of their names may appear at all.
    by['peter-hartley']['spouses'].append({'id': 'clara-shaw-young', 'order': 2, 'confidence': 'probable'})
    doc['people'] += [
        {'id': 'clara-shaw-young', 'displayName': 'Clara Jo (Shaw) Young', 'givenNames': 'Clara Jo', 'surname': 'Young', 'sex': 'F',
         'generation': 3, 'isLiving': True, 'parents': [], 'children': [], 'spouses': [{'id': 'peter-hartley', 'order': 1, 'confidence': 'probable'}]},
        {'id': 'helen-porter', 'displayName': 'Helen "Nell" Porter', 'givenNames': 'Helen', 'surname': 'Porter', 'sex': 'F',
         'generation': 3, 'isLiving': True, 'parents': [], 'children': [], 'spouses': [],
         'nameVariants': [{'name': 'Helena Porter'}]},
        {'id': 'ruth-keene', 'displayName': 'Ruth Keene', 'givenNames': 'Ruth', 'surname': 'Keene', 'sex': 'F',
         'generation': 3, 'isLiving': True, 'parents': [], 'children': [], 'spouses': [], 'knownAs': 'Ruthie'},
        {'id': 'william-keene', 'displayName': 'William (Porter) Keene', 'givenNames': 'William', 'surname': 'Keene', 'sex': 'M',
         'generation': 3, 'isLiving': True, 'parents': [], 'children': [], 'spouses': []},
        {'id': 'may-keene', 'displayName': 'May Keene', 'givenNames': 'May', 'surname': 'Keene', 'sex': 'F',
         'generation': 3, 'isLiving': True, 'parents': [], 'children': [], 'spouses': []},
    ]
    # on William Hartley, who is deceased and a candidate: the claims the door must drop, and the one date it must keep
    by['william-hartley'].setdefault('facts', []).extend([
        {'label': 'Census line', 'value': 'Clara B. is named as a daughter', 'confidence': 'probable'},
        {'label': 'Letter', 'value': 'Susan wrote from Leeds in 1961', 'confidence': 'probable'},
        {'label': 'Note', 'value': 'Recorded in May 1891 at Leeds', 'confidence': 'probable'},
    ])
    # hidden regions: a deceased person with military records and a finding, and a living relative of a candidate
    pm = by['pierre-moreau']
    pm['facts'] = (pm.get('facts') or []) + [{'label': 'Military service', 'value': 'A soldier of legend', 'sourceIds': ['legend-roll']}]
    pm['nameVariants'] = (pm.get('nameVariants') or []) + [{'name': 'Pierre de Moreau'}]
    by[HIDDEN_LIVING]['region'] = 'associates'
    save(pp, doc)

    notes = {'discoveries': [
        # a finding about one dated claim: on a timeline it sits under that claim
        {'id': 'found-thomas-death', 'covers': ['death:thomas-hartley'], 'personIds': ['thomas-hartley'], 'findType': 'record', 'found': '2026-01-08',
         'confidence': 'confirmed', 'headline': 'A made-up death index gives 2 March 1912 for the death of Thomas Hartley',
         'source': {'text': 'Death index, made-up'}},
        {'id': 'found-edith-father', 'covers': ['parent:edith-clarke:robert-clarke'], 'personIds': ['edith-clarke', 'robert-clarke'],
         'findType': 'connection', 'found': '2026-01-05', 'confidence': 'confirmed',
         'headline': 'A made-up baptism register names Robert Clarke as the father of Edith Clarke',
         'source': {'text': 'Baptism register, made-up parish, 1883'}},
        {'id': 'found-pierre', 'personIds': ['pierre-moreau'], 'findType': 'record', 'found': '2026-01-06', 'confidence': 'probable',
         'headline': 'Pierre Moreau was a soldier of legend', 'source': {'text': 'Muster roll of a legend'}},
        {'id': 'found-susan', 'personIds': ['susan-hartley'], 'findType': 'record', 'found': '2026-01-07', 'confidence': 'confirmed',
         'headline': 'Susan Hartley crossed to France', 'source': {'text': 'A living person\'s passport'}},
        {'id': 'found-clara-young', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-01', 'confidence': 'probable',
         'headline': 'Clara Young kept the house', 'source': {'text': 'A made-up census, not a real record'}},
        {'id': 'found-nell', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-02', 'confidence': 'probable',
         'headline': 'Nell came to Leeds in 1962, and Helen Porter of Leeds signed, also recorded as Helena Porter',
         'source': {'text': 'A made-up card, not a real record'}},
        {'id': 'found-ruthie', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-03', 'confidence': 'probable',
         'headline': 'Ruthie signed the card in 1963', 'source': {'text': 'A made-up signature, not a real record'}},
        {'id': 'found-william-keene', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-04', 'confidence': 'probable',
         'headline': 'William Keene wrote from Leeds in 1964', 'source': {'text': 'A made-up note about a living man'}},
        {'id': 'found-may-keene', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-05', 'confidence': 'probable',
         'headline': 'May Keene of Leeds wrote in 1965', 'source': {'text': 'A made-up note about a living woman'}},
        {'id': 'found-janet-short', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-06', 'confidence': 'probable',
         'headline': 'Janet wrote from Leeds in 1960', 'source': {'text': 'A made-up note about a living wife'}},
        {'id': 'found-pierre-short', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-07', 'confidence': 'probable',
         'headline': 'Pierre wrote a private letter', 'source': {'text': 'A made-up letter, not a real record'}},
        {'id': 'found-william-bare', 'personIds': ['william-hartley'], 'findType': 'record', 'found': '2026-02-08', 'confidence': 'probable',
         'headline': 'William wrote from Leeds in 1962', 'source': {'text': 'Made-up note with no person named'}},
    ]}
    save(os.path.join(dest, 'data', 'discoveries.json'), notes)

    if covered:
        os.makedirs(os.path.join(dest, 'content', 'stories'), exist_ok=True)
        with open(os.path.join(dest, 'content', 'stories', 'the-crossing.md'), 'w', encoding='utf-8') as f:
            f.write('---\ntitle: The crossing\ndate: 1878\npeople: [jean-baptiste-moreau]\n---\nA made-up story.\n')
        cp = os.path.join(dest, 'site.config.json')
        cfg = load(cp)
        for item in cfg['nav']:
            if item.get('href') == 'moreau.html': item['section'] = 'stories'
        save(cp, cfg)
    return dest


SUMS_PLACES = [
    # one degree of latitude is 111.19 km: Oldtown to Nearby is 5.6 km, Oldtown to Farport 556 km
    {'id': 'oldtown', 'name': 'Oldtown, Northland', 'country': 'Northland', 'precision': 'town', 'lat': 50.0, 'lng': 0.0},
    {'id': 'nearby', 'name': 'Nearby, Northland', 'country': 'Northland', 'precision': 'village', 'lat': 50.05, 'lng': 0.0},
    {'id': 'farport', 'name': 'Farport, Southland', 'country': 'Southland', 'precision': 'town', 'lat': 45.0, 'lng': 0.0},
    {'id': 'southland', 'name': 'Southland', 'country': 'Southland', 'precision': 'country', 'lat': 44.0, 'lng': 1.0},
]
SUMS_LIVING = 'nora-reed'


def make_sums(dest):
    if os.path.exists(dest): shutil.rmtree(dest)
    os.makedirs(os.path.join(dest, 'data'))
    shutil.copy(os.path.join(ROOT, 'sample', 'site.config.json'), dest)
    src = ['parish-book']

    def when(date, place=None, **kw):
        names = {x['id']: x['name'] for x in SUMS_PLACES}
        return dict({'date': date, 'confidence': 'confirmed', 'sourceIds': src}, **({'place': names[place], 'placeId': place} if place else {}), **kw)

    def person(pid, name, sex, born=None, died=None, parents=(), children=(), spouses=(), **kw):
        given, _, surname = name.partition(' ')
        return dict({'id': pid, 'displayName': kw.pop('display', name), 'givenNames': given, 'surname': surname, 'sex': sex, 'isLiving': False,
                     'parents': list(parents), 'children': list(children),
                     'spouses': [{'id': s, 'order': i + 1, 'marriageDate': d, 'place': {x['id']: x['name'] for x in SUMS_PLACES}[pl], 'placeId': pl,
                                  'confidence': 'confirmed', 'sourceIds': src} for i, (s, d, pl) in enumerate(spouses)]},
                    **({'birth': born} if born else {}), **({'death': died} if died else {}), **kw)

    def home(place, address, years):
        return dict({'address': address, 'years': years, 'confidence': 'confirmed', 'sourceIds': src}, place={x['id']: x['name'] for x in SUMS_PLACES}[place], placeId=place)
    people = [
        person('enoch-reed', 'Enoch Reed', 'M', when('1800', 'oldtown'), children=['silas-reed', 'dinah-reed']),
        # born 5.6 km apart, married 556 km away; he died at 30, she ten days after their last child was born
        person('walter-quill', 'Walter Quill', 'M', when('1820-03-10', 'oldtown'), when('1851-01-05', 'oldtown'),
               children=['amos-quill', 'amos-quill-ii', 'clara-quill'], spouses=[('hester-quill', '1840-05-01', 'farport')]),
        person('hester-quill', 'Hester Quill', 'F', when('1822-06-01', 'nearby'), when('1851-06-15', 'oldtown'),
               children=['amos-quill', 'amos-quill-ii', 'clara-quill'], spouses=[('walter-quill', '1840-05-01', 'farport')]),
        person('amos-quill', 'Amos Quill', 'M', when('1841-02-02', 'oldtown'), when('1843-03-03', 'oldtown'), parents=['walter-quill', 'hester-quill']),
        person('amos-quill-ii', 'Amos Quill', 'M', when('1845-04-04', 'oldtown'), when('1900', 'oldtown'), parents=['walter-quill', 'hester-quill'],
               spouses=[('dinah-reed', '1866-01-01', 'oldtown')], display='Amos Quill (born 1845)'),
        # born 151 days after her father died; married at 17 a man 21 years older; widowed at 23; died at 89, 556 km from home
        person('clara-quill', 'Clara Quill', 'F', when('1851-06-05', 'oldtown'), when('1940-08-08', 'farport'), parents=['walter-quill', 'hester-quill'],
               children=['ruth-reed', 'walter-reed', SUMS_LIVING], spouses=[('silas-reed', '1868-07-07', 'oldtown')],
               residences=[home('farport', '1 Quay Street, Farport', '1935')], nameVariants=[{'name': 'Clara Reed', 'sourceIds': src}]),
        person('silas-reed', 'Silas Reed', 'M', when('1830-01-01', 'oldtown'), when('1875-02-02', 'farport'), parents=['enoch-reed'],
               children=['ruth-reed', 'walter-reed', SUMS_LIVING], spouses=[('clara-quill', '1868-07-07', 'oldtown')],
               occupations=[{'title': 'Carter', 'years': '1860', 'confidence': 'confirmed', 'sourceIds': src},
                            {'title': 'Innkeeper', 'years': '1870', 'confidence': 'confirmed', 'sourceIds': src}],
               residences=[home('oldtown', '2 Mill Lane, Oldtown', '1860'), home('oldtown', '9 High Street, Oldtown', '1865'),
                           home('farport', '1 Quay Street, Farport', '1870')]),
        # a full date the data calls approximate counts as a year: "about 20" at her wedding, never "19"
        person('dinah-reed', 'Dinah Reed', 'F', when('1846-05-05', 'oldtown', display='about May 1846'), when('1899', 'oldtown'), parents=['enoch-reed'],
               spouses=[('amos-quill-ii', '1866-01-01', 'oldtown')]),
        person('ruth-reed', 'Ruth Reed', 'F', when('1870', 'farport', dateQualifier='about', display='about 1870'), when('1950', 'southland'),
               parents=['silas-reed', 'clara-quill']),
        person('walter-reed', 'Walter Reed', 'M', when('1873-09-09', 'farport'), when('before 1960', display='before 1960'), parents=['silas-reed', 'clara-quill']),
        dict(person(SUMS_LIVING, 'Nora Reed', 'F', when('1874-12-12', 'farport'), parents=['silas-reed', 'clara-quill']), isLiving=True),
    ]
    people[9]['death']['date'] = '1960'                      # "before 1960": no one date, so never used in a sum
    save(os.path.join(dest, 'data', 'people.json'), {'meta': {'schemaVersion': 1, 'title': 'Quill and Reed'}, 'people': people})
    save(os.path.join(dest, 'data', 'places.json'), {'meta': {'schemaVersion': 1}, 'places': SUMS_PLACES})
    save(os.path.join(dest, 'data', 'sources.json'), {'meta': {'schemaVersion': 1}, 'sources': [
        {'id': 'parish-book', 'title': 'Made-up parish book of Oldtown', 'type': 'parish register', 'repository': 'Sample archive'}]})
    # a brick wall broken: with her mother found, Ruth's line goes back two generations
    save(os.path.join(dest, 'data', 'discoveries.json'), {'discoveries': [
        {'id': 'found-ruth-mother', 'covers': ['parent:ruth-reed:clara-quill'], 'personIds': ['ruth-reed', 'clara-quill'], 'findType': 'connection',
         'found': '2026-02-01', 'confidence': 'confirmed', 'headline': 'A made-up letter names Clara Reed as the mother of Ruth Reed',
         'source': {'text': 'A made-up letter of 1890'}}]})
    return dest


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('dest')
    ap.add_argument('--covered', action='store_true')
    a = ap.parse_args()
    print(make(a.dest, covered=a.covered))
