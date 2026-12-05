"""Occupations: one place that says what an occupation record means.

A person's `occupations` list in people.json is the only store. The tree, the map, the Ask Stuart index and the
Discovery Timeline all read it, and this module is how the build reads it, so they agree. The same rules are
written in engine/occupations.js for the browser (state, order); tests/test_occupations.py checks that the two
give the same answers on the same data.

What the rules are:

  state     'conflicting' when the record is marked disputed or any evidence conflicts;
            'uncertain'   when the confidence is "family tradition" or "unverified", or nothing cites a source;
            'documented'  otherwise (confirmed or probable, with at least one source).
  order     by `date`, else by the first year in `years`, else by the year of its earliest evidence; undated last,
            in the order they were written.

Nothing here makes up an occupation, a date or a source. A record that gives less than the schema allows stays as it is.
No dependencies.
"""
import os
import re

YEAR = re.compile(r'(?<!\d)(\d{4})(?!\d)')
DATE = re.compile(r'^\d{4}(-\d{2}(-\d{2})?)?$')


def clean(v):
    return v.strip() if isinstance(v, str) else ''


def first_year(*values):
    """The first four-digit year in the first value that has one, or None."""
    for v in values:
        m = YEAR.search(str(v)) if v not in (None, '') else None
        if m:
            return int(m.group(1))
    return None


def evidence_of(o):
    """Every record behind an occupation: the `evidence` entries, then any source in `sourceIds` that has no entry of its own
    (these show the source's own title, type and link, and nothing else)."""
    out = []
    seen = set()
    for e in o.get('evidence') or []:
        if isinstance(e, dict) and e.get('sourceId'):
            out.append(dict(e, stance=e.get('stance') or 'supports', implicit=False))
            seen.add(e['sourceId'])
    for sid in o.get('sourceIds') or []:
        if sid and sid not in seen:
            out.append({'sourceId': sid, 'stance': 'supports', 'implicit': True})
            seen.add(sid)
    return out


def source_ids(o):
    """Every source an occupation cites, supporting or not, once each, in order."""
    return [e['sourceId'] for e in evidence_of(o)]


def state(o):
    ev = evidence_of(o)
    if o.get('verification') == 'disputed' or any(e['stance'] == 'conflicts' for e in ev):
        return 'conflicting'
    if o.get('confidence') in ('family tradition', 'unverified') or not any(e['stance'] == 'supports' for e in ev):
        return 'uncertain'
    return 'documented'


def sort_year(o, sources=None):
    y = first_year(o.get('date'), o.get('years'))
    if y is None:
        ys = [first_year((sources or {}).get(e['sourceId'], {}).get('date'), e.get('date')) for e in evidence_of(o)]
        ys = [v for v in ys if v]
        y = min(ys) if ys else None
    return y


def ordered(person, sources=None):
    """A person's occupations, earliest first; undated ones last in their written order."""
    occ = [o for o in person.get('occupations') or [] if isinstance(o, dict) and clean(o.get('title'))]
    keyed = [((sort_year(o, sources) if sort_year(o, sources) is not None else 10 ** 6), i, o) for i, o in enumerate(occ)]
    return [o for _, _, o in sorted(keyed, key=lambda t: (t[0], t[1]))]


def check(pid, person, sources, places, site):
    """(errors, warnings) for one person's occupations. `sources` and `places` are dicts by id (places may be None)."""
    errors, warnings = [], []
    for i, o in enumerate(person.get('occupations') or []):
        if not isinstance(o, dict):
            continue
        where = '%s.occupations[%d]' % (pid, i)
        name = clean(o.get('title'))
        if not name:
            warnings.append('%s: has no title, so it is not shown' % where)
        d1, d2 = o.get('date'), o.get('dateEnd')
        if d1 and d2 and DATE.match(str(d1)) and DATE.match(str(d2)) and str(d2) < str(d1):
            errors.append('%s: dateEnd (%s) is before date (%s)' % (where, d2, d1))
        death = (person.get('death') or {}).get('date')
        if d1 and death and DATE.match(str(d1)) and DATE.match(str(death)) and str(d1)[:4] > str(death)[:4]:
            warnings.append('%s: date %s is after the death date %s' % (where, d1, death))
        ev = o.get('evidence') or []
        for j, e in enumerate(ev):
            if not isinstance(e, dict):
                continue
            ew = '%s.evidence[%d]' % (where, j)
            img = e.get('image') or {}
            f = img.get('file')
            if f and not re.match(r'^(https?:)?//', f) and not os.path.exists(os.path.join(site, f)):
                warnings.append('%s.image.file: %s is not in the site' % (ew, f))
            hl = img.get('highlight')
            if hl and not f:
                errors.append('%s: a highlight needs the picture it sits on (image.file)' % ew)
            if hl and (hl.get('x', 0) + hl.get('w', 0) > 1.0001 or hl.get('y', 0) + hl.get('h', 0) > 1.0001):
                errors.append('%s.image.highlight: runs off the picture (x + w and y + h must be 1 or less)' % ew)
            if e.get('transcription') and not clean(e.get('transcription')):
                warnings.append('%s: the transcription is empty' % ew)
        cited = source_ids(o)
        if o.get('confidence') in ('confirmed', 'probable') and not cited:
            warnings.append('%s: "%s" is marked %s but cites no source' % (where, name, o.get('confidence')))
        if o.get('verification') == 'verified' and not cited:
            warnings.append('%s: "%s" is marked verified but cites no source' % (where, name))
        if o.get('verification') == 'disputed' and not clean(o.get('uncertainty')) and not any(e['stance'] == 'conflicts' for e in evidence_of(o)):
            warnings.append('%s: "%s" is marked disputed but says neither why nor which record disagrees' % (where, name))
        if any(e['stance'] == 'conflicts' for e in evidence_of(o)) and not clean(o.get('uncertainty')):
            warnings.append('%s: "%s" has a conflicting record but no `uncertainty` to explain it' % (where, name))
        if clean(o.get('recorded')) and clean(o.get('recorded')).lower() == name.lower():
            warnings.append('%s: `recorded` is the same as `title`; leave it out' % where)
    seen = {}
    for i, o in enumerate(person.get('occupations') or []):
        if not isinstance(o, dict) or not clean(o.get('title')):
            continue
        k = (clean(o['title']).lower(), clean(o.get('employer')).lower(), str(o.get('years') or o.get('date') or '').lower(), o.get('placeId') or '')
        if k in seen:
            warnings.append('%s.occupations[%d]: the same occupation, years and place as occupations[%d]; merge them and list both records under `evidence`' % (pid, i, seen[k]))
        seen[k] = i
    return errors, warnings


def wanted(site, cfg):
    """True when the tree and the map should carry the occupation scripts: the site has not turned them off
    (`occupations.enabled`) and at least one person has an occupation with a title. A site with none builds as it did."""
    import json
    if (cfg.get('occupations') or {}).get('enabled') is False:
        return False
    path = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', 'people.json')
    try:
        with open(path, encoding='utf-8') as f:
            people = (json.load(f) or {}).get('people') or []
    except (OSError, ValueError):
        return False
    for p in people:
        if isinstance(p, dict) and any(isinstance(o, dict) and clean(o.get('title')) for o in p.get('occupations') or []):
            return True
    return False


def boxes(site, cfg):
    """True when the site shows occupations and the evidence of at least one has a box on its picture (image.highlight).
    Only such a site's map page loads the script that holds the rule for a box (FamilyHighlights, in media-viewer.js)."""
    import json
    if not wanted(site, cfg):
        return False
    path = os.path.join(site, (cfg.get('data') or {}).get('dir') or 'data', 'people.json')
    try:
        with open(path, encoding='utf-8') as f:
            people = (json.load(f) or {}).get('people') or []
    except (OSError, ValueError):
        return False
    for p in people:
        for o in (p.get('occupations') or []) if isinstance(p, dict) else []:
            for e in (o.get('evidence') or []) if isinstance(o, dict) else []:
                im = e.get('image') if isinstance(e, dict) else None
                if isinstance(im, dict) and im.get('file') and isinstance(im.get('highlight'), dict):
                    return True
    return False
