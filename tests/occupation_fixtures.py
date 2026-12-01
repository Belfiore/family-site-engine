#!/usr/bin/env python3
"""A made-up site for the occupation tests, built from the sample family (sample/).

    python3 tests/occupation_fixtures.py DEST [--language] [--none] [--off]

It adds one example of every case the occupation feature has to handle, on top of what the sample already has:

  one occupation, with a picture and a highlighted box ........ thomas-hartley (the sample)
  several occupations in different periods, written out of order  william-hartley (apprentice, journeyman and master printer)
  none ....................................................... ellen-hartley
  a trade nobody does now, with its meaning .................. pierre-moreau (chandler), from a web page with no picture
  two records that disagree .................................. alice-turner (dressmaker or seamstress)
  an occupation already in the person's subtitle ............. george-turner (nothing more to say, so no field)
  family tradition, no record ................................ arthur-hartley (the sample)
  a record with a picture but no highlight ................... henri-moreau (the sample)
  a record with no picture, read from an index ............... jean-baptiste-moreau (the sample)
  two people at one map pin, each with their own job ......... soho (jean-baptiste-moreau and henri-moreau)

--language makes the site English and German, with German words for the chandler. --none removes every occupation (a site
that must build exactly as before). --off sets occupations.enabled to false. Nothing here is a real person.
"""
import argparse, json, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

NEW_SOURCES = [
    {'id': 'census-1891-leeds', 'title': '1891 census, Kirkgate, Leeds', 'type': 'census', 'repository': 'Sample archive', 'date': '1891'},
    {'id': 'census-1911-leeds', 'title': '1911 census, Kirkgate, Leeds', 'type': 'census', 'repository': 'Sample archive', 'date': '1911'},
    {'id': 'directory-1905', 'title': 'Trade directory of London, 1905', 'type': 'trade directory', 'repository': 'Sample library', 'date': '1905',
     'url': 'https://example.org/sample-directory-1905'},
]


def make(dest, language=False, none=False, off=False):
    if os.path.exists(dest): shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, 'sample'), dest)
    pp = os.path.join(dest, 'data', 'people.json')
    doc = json.load(open(pp, encoding='utf-8'))
    by = {p['id']: p for p in doc['people']}
    sp = os.path.join(dest, 'data', 'sources.json')
    sdoc = json.load(open(sp, encoding='utf-8'))
    sdoc['sources'] += NEW_SOURCES
    json.dump(sdoc, open(sp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

    by['william-hartley']['occupations'] = [
        {'title': 'Master printer', 'recorded': 'Printer and Stationer (Master)', 'place': 'Leeds', 'placeId': 'leeds', 'years': '1911', 'date': '1911',
         'confidence': 'confirmed', 'verification': 'verified', 'sourceIds': ['census-1911-leeds'],
         'evidence': [{'sourceId': 'census-1911-leeds', 'recordedAs': 'Printer and Stationer (Master)', 'date': '1911',
                       'transcription': 'William Hartley, Head, 35, Printer and Stationer (Master), Employer'}]},
        {'title': 'Apprentice printer', 'recorded': "Printer's Apprentice", 'place': 'Leeds', 'placeId': 'leeds', 'years': '1891', 'date': '1891',
         'confidence': 'confirmed', 'sourceIds': ['census-1891-leeds'],
         'evidence': [{'sourceId': 'census-1891-leeds', 'recordedAs': "Printer's Apprentice", 'date': '1891',
                       'transcription': "William Hartley, Son, 15, Printer's Apprentice"}]},
        {'title': 'Journeyman printer', 'employer': 'George Turner', 'place': 'Leeds', 'placeId': 'leeds', 'years': '1901 to 1905', 'date': '1901', 'dateEnd': '1905',
         'confidence': 'confirmed', 'sourceIds': ['census-1901-leeds'],
         'evidence': [{'sourceId': 'census-1901-leeds', 'recordedAs': 'Printer (Compositor)', 'date': '1901', 'transcription': 'William Hartley, Head, 25, Printer (Compositor)'}]},
    ]
    by['pierre-moreau']['occupations'] = [
        {'title': 'Chandler', 'title_de': 'Kerzenmacher und Krämer',
         'explanation': 'A chandler made and sold candles, and usually lamp oil, soap and other goods for the home.',
         'explanation_de': 'Ein Chandler stellte Kerzen her und verkaufte sie, meist auch Lampenöl, Seife und andere Waren für den Haushalt.',
         'years': '1905', 'date': '1905', 'place': 'Soho, London', 'confidence': 'probable', 'verification': 'unchecked',
         'sourceIds': ['directory-1905'],
         'evidence': [{'sourceId': 'directory-1905', 'recordedAs': 'Chandler', 'date': '1905', 'reference': 'Page 412',
                       'transcription': 'Moreau, P., chandler, Old Compton Street', 'url': 'https://example.org/sample-directory-1905#p412'}]}]
    by['alice-turner']['occupations'] = [
        {'title': 'Dressmaker', 'place': 'Leeds', 'placeId': 'leeds', 'years': '1891', 'date': '1891', 'confidence': 'probable', 'verification': 'disputed',
         'uncertainty': 'The 1891 census calls her a dressmaker. Her marriage record of 1900 calls her a seamstress. They may be the same work under two names, but the records have not been matched.',
         'evidence': [{'sourceId': 'census-1891-leeds', 'recordedAs': 'Dressmaker', 'date': '1891', 'transcription': 'Alice Turner, Daughter, 15, Dressmaker'},
                      {'sourceId': 'marriage-hartley-turner', 'stance': 'conflicts', 'recordedAs': 'Seamstress', 'date': '1900',
                       'transcription': 'Alice Turner, 24, Spinster, Seamstress', 'note': 'Read from the register entry.'}]}]
    by['george-turner']['occupations'] = [{'title': 'Printer', 'place': 'Leeds', 'placeId': 'leeds', 'years': '1881', 'confidence': 'unverified'}]
    # the one in the subtitle, with nothing more to say about it
    by['george-turner']['occupations'][0].pop('place'); by['george-turner']['occupations'][0].pop('placeId'); by['george-turner']['occupations'][0].pop('years')
    if none:
        for p in doc['people']: p['occupations'] = []
    json.dump(doc, open(pp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

    cfgp = os.path.join(dest, 'site.config.json')
    cfg = json.load(open(cfgp, encoding='utf-8'))
    if language: cfg['language'] = {'default': 'en', 'available': ['en', 'de']}
    if off: cfg['occupations'] = {'enabled': False}
    json.dump(cfg, open(cfgp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return dest


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('dest')
    ap.add_argument('--language', action='store_true')
    ap.add_argument('--none', action='store_true')
    ap.add_argument('--off', action='store_true')
    a = ap.parse_args()
    make(a.dest, a.language, a.none, a.off)
    print(a.dest)
