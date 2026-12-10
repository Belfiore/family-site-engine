# Story candidates

`tools/story-candidates.py` reads one site and suggests family stories that its research already holds the evidence for. For each suggestion it gathers an evidence pack: the facts in date order, the sources, the record pictures, what disagrees, what is missing, and whether a story on the site already covers it.

It suggests and never edits. It reads the site's data and writes two files in a folder of its own, which the build never publishes. Nothing it writes is on the site until a person has read it, checked it against the records and written a story.

## Where it fits

It is step 1 of the story pipeline:

1. **Story candidates** (this tool): what stories the data can support, ranked, each with its evidence.
2. **Story Scout**: picks candidates and checks the evidence against the records themselves.
3. **Story Writer**: writes the story from the checked evidence, as a Markdown file in `content/stories/` (see [Family Stories](stories.md)).
4. **Check**: the facts, the sources, the privacy rules and the site style.
5. **The maintainer approves** before anything is published.

## Running it

```sh
python3 tools/story-candidates.py --site path/to/site [--out DIR] [--top N] [--force]
```

| Option | What it does |
| --- | --- |
| `--site` | The site folder, the one with `site.config.json`. For a site kept in a subfolder of its repository (the Italian site's `Italian-Family-History/`), that subfolder. Required |
| `--out` | Where to write. Default: `story-candidates/` in the site folder. A folder anywhere else inside the site folder is refused, because the build would publish it |
| `--top` | How many candidates in the summary of `story-candidates.md` get a full evidence pack. Default: all. `story-candidates.json` always has every pack |
| `--force` | Write over `story-candidates.json` and `story-candidates.md` if the folder is already there. Without it the tool refuses. It never deletes the folder or anything else in it |

Standard library Python only. No network, no model, no keys. The same data always gives the same two files, byte for byte (they carry no time).

To try it on a real site, run it on a temporary copy, never on the site's own checkout:

```sh
git clone <the site's repository> /tmp/site-copy
python3 tools/story-candidates.py --site /tmp/site-copy
```

## What it reads

Read only, never written:

| Input | Used for |
| --- | --- |
| `data/people.json` | Every claim about a person: birth, death, burial, parents, partners, homes, occupations, immigration, voyages, facts, timeline items, documents, `nameVariants`, `knownAs`, `openQuestions` (gaps), `note` fields (disagreements), `relatedPages` (story pages) |
| `data/sources.json` | Source titles, types and addresses; a source's `note` (disagreements) |
| `data/places.json` | Place names and countries; place events such as `lived` and `served` |
| `data/assets.json` | Record pictures, through the engine's asset table (`build/media.py`) |
| `data/discoveries.json` | The researcher's findings, read as the Discovery Timeline reads them (`discoveries.overlay`) |
| `site.config.json` | The site's name, `tree.hiddenRegions`, and nav entries marked `"section": "stories"` |
| `content/stories/*.md` | The front matter `people:` of the stories the site already has, drafts included |

Any of these may be missing or unreadable. The tool says so in `inputs` and carries on with what it has. Only a missing `site.config.json` stops it.

Research pages written as HTML (a site's `research.html`) are not read: picking facts out of free text would be guessing. The research notes it does read are `openQuestions`, the `note` fields and `data/discoveries.json`.

## Facts

A fact is either a claim the data makes, as the engine reads it for the Discovery Timeline (`discoveries.build_snapshot`), or a finding the researcher wrote in `data/discoveries.json`. Facts are quoted as the data gives them, with only connecting words added ("Thomas Hartley: born about 1848, Leeds, Yorkshire"). A finding that covers a claim lends it its `discoveryId`. A finding that covers no dated claim has no date: no year is taken out of its headline.

Which facts come from one document is decided by `build/findings.py`, as everywhere in the engine: the source id, then the record an address names, then the citation's words.

## The detectors

Each detector is one function with one rule. Every number and word list they use is in one block at the top of the tool. Each candidate says which detector found it and why, in a plain sentence with the numbers.

| Shape | Rule | Strong when |
| --- | --- | --- |
| Crossing | Born in one country (the place's `country`, or the last part of the place words when that is exactly a country the site's places use), with a later record in another; or an immigration or voyage record | An immigration or voyage record, or a source whose type or title says passenger, manifest, naturalization, immigration, emigration, arrival, border crossing or ship |
| War service | A military source cited by the person's own records, a `served` place event, or a fact, occupation, timeline item or finding about the person in military words. A draft card counts for a person when at least 2 of their own records cite it, so a parent named on a son's card for their address is not a candidate | There is evidence of service. A draft registration alone is a candidate, titled "draft registration", with the gap "no record of service" |
| One rich document | One source behind 8 or more facts about 2 or more people, or 4 or more facts about 4 or more people. Pictures of the record are not counted as facts. Compiled genealogies, family trees, websites and indexes are skipped: they gather many documents. Its record pictures are pictures of this document only (tied to its source, or shown by its own facts), not of the other sources its facts cite | The site has a picture of the record |
| Household over time | One address (or a place exact to the address, building or street, or of kind `home`) in 3 or more residences or `lived` events with different years, spanning 10 or more years | 3 or more separate sources |
| Records that disagree | Alternate dates on a birth, death or burial; an occupation whose records conflict (`occupations.state`); a correction finding; a note on a claim or a source with a word like conflict, disagree, discrepancy, contradict, differs | Two or more values, each with its own source |
| Name change or variants | 1 or more other names in `nameVariants` or `knownAs`. A name that only writes out or shortens the display name ("Thomas H. Hartley" for "Thomas Henry Hartley") is not another name; words in brackets in the display name, such as a maiden name, are left out of that comparison | 2 or more other names, or a variant with a source |
| Occupation over decades | One occupation title or employer held across 20 or more years by one person, or by people linked as parent and child | A parent and a child |
| Children lost young | 2 or more children of one couple dying under 12, within 10 years | 3 or more children |
| Brick wall broken | A connection finding that ties a person to a parent (it covers a parent link, or names a child and a parent), or a correction finding about a person or a parent link. The evidence is the findings, the person's links to their parents, and the person's own birth or baptism record when the data has one with a source: the birth, a `baptised` place event, or a fact or timeline item labelled baptism or christening. Read from those fields only, never from the words of a finding. Without one, the gaps say so | A confirmed finding |

People who are placeholders are never the subject of a candidate.

## The score

Every signal is shown on its own, then the total. The score reads only the evidence, the facts that made the candidate (for a name, the names and their sources), not the context added for the writer. So a large family does not outscore a well documented story.

| Signal | Points |
| --- | --- |
| Separate sources (documents, as `findings.py` decides) | 3 each, at most 30 |
| Years covered by the evidence | 1 for every 5 years, at most 20 |
| Record pictures (documents, not photographs) | 2 each, at most 20. For one rich document, only pictures of that document |
| Confidence | 2 for each confirmed fact, 1 for each probable one, 0 for family tradition, unverified or none; at most 20. The counts are shown |
| Strong | 10 when the detector's strong rule holds |
| Already covered | When a story on the site names every person in the candidate (a Markdown story's `people:`, or a nav story page listed in their `relatedPages`), the total is halved; when it names some of them, three quarters. The candidate is marked, never dropped |

Candidates are ranked by total, highest first; a tie goes by candidate id.

## What it writes

Both files start with the same note: suggestions only, not published, review before use. The default folder also gets a `.gitignore` of `*`, so the folder is never committed to the site's repository by accident. The build never copies `story-candidates/` (`build/build_site.py`), whatever is in it.

`story-candidates.json`:

| Key | What it holds |
| --- | --- |
| `note`, `schemaVersion` (1), `engine` | The note, the format and the engine version |
| `site` | `name`, and `commit`: the site's git commit, or null outside git |
| `inputs` | Each file and whether it was `read`, `missing` or `unreadable` |
| `leftOut` | Counts only: living people, people in hidden regions, findings, facts, sources and pictures left out for privacy |
| `detectors` | Each shape: its id, name, rule and how many candidates it found |
| `scoring` | The points and caps above |
| `candidates` | Every candidate, ranked, each with its full evidence pack |

An evidence pack:

| Key | What it holds |
| --- | --- |
| `rank`, `id`, `shape`, `title` | The id is the shape and its subject (`crossing-jean-baptiste-moreau`). The title is a plain, factual suggestion |
| `people` | The candidate's people: `id`, `name` |
| `family` | Their parents, partners and children who are not in the candidate: `id`, `name`, `relationship` ("daughter of Arthur Hartley"). A living relative has `name`, `relationship` and `living: true`, and nothing else |
| `dateRange`, `places` | The years and the places of every fact in the pack |
| `reason` | Why the detector chose it |
| `score` | Each signal (`sources`, `years`, `images`, `confidence`, `strong`, `alreadyCovered`), its `basis` and the `total` |
| `facts` | Each fact: `key`, `kind`, `role` (`evidence`, or `context` for the writer), `text`, `personIds`, `sourceIds` (or `sourceText` for a finding with no source id), `url`, `confidence`, `date`, `place`, `discoveryId`, `findType` |
| `sources` | Every source the facts cite: `id`, `title`, `type`, `url` |
| `recordImages` | `file` and `assetId` of each record picture the facts cite or show. For one rich document, only the pictures of that document |
| `conflicts` | What disagrees, and which source says what |
| `gaps` | What is missing: a birth or death record, sources, records the shape needs, open questions (with the record that would answer them), findings with no date, a parent link that is only probable |
| `storyCoverage` | The stories on the site that name these people |
| `timeline` | The facts in date order, the undated ones last |
| `related` | Other candidates about the same people |

`story-candidates.md` has the detectors and their counts, then a summary: a ranked table (rank, shape, people, span, score, already covered) and one section for each candidate in it (the first `--top` of them), with why, the score, the people, the timeline with sources, the record pictures, what disagrees, the gaps, and the stories that already cover it. The summary has at most 3 "one rich document" candidates (`SUMMARY_MAX_PER_SHAPE`), so the other shapes show up; it says how many it held back. At the end, the full list: every candidate, ranked. Ranks are the same everywhere, and `story-candidates.json` has every candidate with its pack.

The data's own long dashes are written as plain hyphens; the tool's own words use none.

## Privacy

Who is withheld is the Discovery Timeline's decision (`build/discoveries.py`: `is_living`, hidden regions, `public_ok`). The tool does not change `public_ok`, because that is what a published timeline matches, and a site that never runs this tool must keep the page it has. `public_ok` matches the full display name only. A finding that writes the same person a shorter way would still get into the suggestions, so the tool matches those forms as well, and leaves the fact out.

- **Living people** (`discoveries.is_living`) are never the subject of a candidate and have no facts in any pack. A living parent, partner or child of someone in a candidate appears only in `family`, as a name and a relationship, with no id (an id can carry a year), dates, places, pictures, occupations or record details. That line keeps the display name, and it is the one place a withheld name is written out.
- **People in a hidden region** (`tree.hiddenRegions`) are left out entirely, living or not, even when `timeline.showRegions` lets the timeline name them.
- **Words that name a withheld person.** A fact, a finding, a source or a picture whose words name a living person or a person in a hidden region is left out, and counted in `leftOut`. The full display name is matched by `public_ok`. The same person's shorter forms are matched by the tool, from the name fields only:
  - the display name with a maiden name in brackets removed (`Clara (Shaw) Young` as `Clara Young`, and as `Clara Shaw`)
  - a middle name or an initial left out (`Clara Jo Young` as `Clara Young`)
  - `knownAs`, and a nickname in quotes in the display name (`Helen "Nell" Porter` as `Nell`, including `Nell Porter`)
  - each `nameVariant`, the same way
  - a first name on its own when no person who may be shown uses that word
- A record picture tied to a withheld person, or whose title names one, is left out.

A first name that someone on the page also uses is not matched on its own. A deceased William Hartley stays in the suggestions when a living William Keene is withheld; `William Keene` is still matched. The same goes for a phrase that is the other person's name too (`Mary Briggs` is both a living Mary, born Briggs, and Mary Ann Hartley). A month (`May`, and the German month names) is not matched on its own, because a date is not a person; `May Keene` is still matched. A surname on its own is not matched, and neither is a two-letter name (`Jo`).

The tool can only check the names the data holds. A citation that names a living family member who is not in `people.json` cannot be recognised: read the output before sharing it.

## Tests

`python3 tests/test_story_candidates.py`, with made-up data from `tests/story_fixtures.py` (the sample family plus one case for each shape, a living person, the short forms of a withheld name, hidden regions, a story that covers a candidate, and long dashes). It checks each detector, the score, living and hidden people, coverage, missing and broken files, that two runs give the same bytes, that the site's files are unchanged, the output folder's refusals, and that a build never publishes the folder.
