#!/usr/bin/env python3
"""Suggest occupations that a site's existing research already mentions but does not list as an occupation.

    python3 tools/backfill-occupations.py --site path/to/site [--out occupations.suggestions.json]

A site's research often says what someone did for a living in a place other than `occupations`: a fact labelled
"Occupation", a timeline line "Works as a clerk", a census transcription with a "Profession" line. This script reads
those places and writes down each mention it finds, word for word, with where it was found and which sources that
item cites. It also lists the occupations that name a source but carry no transcription yet.

It changes nothing. It writes one file, which a researcher reads through. It does not guess an occupation from a
life story, a surname, a place or a date, and it makes up no source: a suggestion cites only what the item it came
from already cites, and every suggestion says "unverified" until a person has looked at the record.

To use a suggestion, open the record it names, check the wording, then add it to the person's `occupations` in
data/people.json (title in plain words, `recorded` as the record wrote it, `sourceIds`, and `evidence` with the
transcription). The next build shows it on the tree and the map and the Discovery Timeline lists it once.

Rules it keeps:
  * people who are living, placeholders, and people in a hidden region (tree.hiddenRegions) are left out;
  * an occupation the person already has (same words) is not suggested again;
  * the file never goes to the published site (the build skips occupations.suggestions.json);
  * no network, no model: the same data always gives the same suggestions.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ENGINE_ROOT, 'build'))
import occupations as O  # noqa: E402
import sitecfg  # noqa: E402

LABEL = re.compile(r'^\s*(occupation|profession|trade|job|employment|work|rank(?:,)? (?:or )?profession(?: or occupation)?|calling)\s*$', re.I)
LINE = re.compile(r'(?im)^\s*(?:occupation|profession|trade|rank(?:,)? (?:or )?profession(?: or occupation)?|calling)\s*[:=]\s*(.{2,80}?)\s*$')
WORKED = re.compile(r'\b(?:works?|worked|employed|employed|apprenticed|working)\s+(?:as|a|an)\s+((?:an?\s+)?[A-Za-z][A-Za-z\' -]{2,50}?)(?=[.,;:()]|\s+(?:at|in|for|with|from|until|and|when|after|before|on|by)\b|$)', re.I)
STOP = {'a', 'an', 'the', 'well', 'hard', 'part', 'there', 'home', 'here', 'together'}


def norm(s):
    return re.sub(r'[^a-z0-9 ]', '', str(s or '').lower()).strip()


def strip_article(s):
    return re.sub(r'^(an?|the)\s+', '', s.strip(), flags=re.I)


def candidates(p):
    """[(where, excerpt, title, sourceIds)] for one person, in the order found."""
    out = []
    for i, f in enumerate(p.get('facts') or []):
        if isinstance(f, dict) and LABEL.match(f.get('label') or '') and (f.get('value') or '').strip():
            out.append(('facts[%d]' % i, '%s: %s' % (f['label'], f['value']), f['value'].strip(), f.get('sourceIds') or []))
    for i, t in enumerate(p.get('timeline') or []):
        if not isinstance(t, dict) or t.get('kind') == 'context':
            continue
        m = WORKED.search(t.get('event') or '')
        if m and norm(strip_article(m.group(1))) not in STOP:
            out.append(('timeline[%d]' % i, '%s: %s' % (t.get('label') or t.get('date') or '', t.get('event')), strip_article(m.group(1)), t.get('sourceIds') or []))
    for i, m in enumerate(p.get('media') or []):
        if not isinstance(m, dict):
            continue
        for field in ('transcription', 'summary'):
            for hit in LINE.finditer(m.get(field) or ''):
                out.append(('media[%d].%s' % (i, field), hit.group(0).strip(), hit.group(1).strip(), [m['sourceId']] if m.get('sourceId') else []))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--site', default='.', help='the site folder (with site.config.json)')
    ap.add_argument('--out', help='where to write the suggestions (default: occupations.suggestions.json in the site)')
    a = ap.parse_args(argv)
    site = os.path.abspath(a.site)
    cfg = sitecfg.load(site)
    ddir = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data')
    people = json.load(open(os.path.join(ddir, 'people.json'), encoding='utf-8')).get('people') or []
    sources = {s.get('id') for s in json.load(open(os.path.join(ddir, 'sources.json'), encoding='utf-8')).get('sources') or []}
    hidden = set((cfg.get('tree') or {}).get('hiddenRegions') or [])

    suggestions, no_evidence, found_ev, skipped, scanned = [], [], [], 0, 0
    for p in people:
        if p.get('isLiving') or p.get('living') or p.get('placeholder') or (p.get('region') and p['region'] in hidden):
            skipped += 1
            continue
        scanned += 1
        have = {norm(o.get('title')) for o in p.get('occupations') or [] if isinstance(o, dict)} | \
               {norm(o.get('recorded')) for o in p.get('occupations') or [] if isinstance(o, dict) and o.get('recorded')}
        seen = set()
        for where, excerpt, title, sids in candidates(p):
            k = norm(strip_article(title))
            if not k or k in have or k in seen:
                continue
            seen.add(k)
            suggestions.append({'personId': p['id'], 'name': p.get('displayName'), 'found': where, 'excerpt': excerpt,
                                'suggest': {'title': title[:1].upper() + title[1:], 'recorded': title, 'confidence': 'unverified', 'verification': 'unchecked',
                                            'sourceIds': [s for s in sids if s in sources]},
                                'review': 'Open the record, check the wording and the date, then add it to this person\'s occupations. Delete this note.'})
        for i, o in enumerate(p.get('occupations') or []):
            if isinstance(o, dict) and O.source_ids(o) and not any(e.get('transcription') for e in O.evidence_of(o) if not e.get('implicit')):
                # the site may already hold the record's words: a picture of that source on this person with a transcription that names the job
                for m in p.get('media') or []:
                    if not isinstance(m, dict) or m.get('sourceId') not in O.source_ids(o) or not (m.get('transcription') or '').strip():
                        continue
                    words = [w for w in norm(o.get('recorded') or o.get('title')).split() if len(w) > 3] or norm(o.get('title')).split()
                    lines = [ln.strip() for ln in m['transcription'].splitlines() if ln.strip() and words and all(w in norm(ln).split() for w in words)]
                    if lines:
                        found_ev.append({'personId': p['id'], 'name': p.get('displayName'), 'occupation': '%s.occupations[%d]' % (p['id'], i), 'title': o.get('title'),
                                         'evidence': {'sourceId': m['sourceId'], 'transcription': '\n'.join(lines[:3]), **({'image': {'file': m['file']}} if m.get('file') else {})},
                                         'review': 'These are lines of a transcription the site already holds for this record. Check them against the picture, then add this to the occupation\'s `evidence`.'})
                        break
                no_evidence.append({'personId': p['id'], 'name': p.get('displayName'), 'occupation': '%s.occupations[%d]' % (p['id'], i), 'title': o.get('title'),
                                    'sourceIds': O.source_ids(o), 'review': 'Add `evidence` with the transcription (and a highlight if the place on the picture is certain).'})
    doc = {'note': 'Suggestions only. Nothing here is in the site. Read each against its record before adding it to people.json.',
           'scanned': scanned, 'skipped': skipped, 'suggestions': suggestions, 'evidenceFromSiteTranscriptions': found_ev, 'citeButNoTranscription': no_evidence}
    out = a.out or os.path.join(site, 'occupations.suggestions.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d people read, %d left out (living, placeholders, hidden regions): %d new mentions, %d occupations the site\'s own transcriptions can evidence, '
          '%d with a source and no transcription -> %s' % (scanned, skipped, len(suggestions), len(found_ev), len(no_evidence), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
