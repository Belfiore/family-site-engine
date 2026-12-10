# Story candidates

`tools/story-candidates.py` reads one site and suggests family stories that its research already holds the evidence for. For each suggestion it gathers an evidence pack: a few plain sentences on what the story is, what the dates add up to (ages, a widowhood, children lost, the distance from home), a timeline with ages and the family's events beside the person's own, the sources, the record pictures, what disagrees, what is missing, and whether a story on the site already covers it.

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

| A life in several threads | A person who is at the centre of candidates of 2 or more of the shapes above. They are joined into one candidate, with all their evidence, so one person's story is not told as four. The threads stay candidates of their own, each marked as part of the life | 3 or more shapes, or one of its threads is strong |

People who are placeholders are never the subject of a candidate.

"At the centre" means the person the candidate is about (`about` in the pack): the person who crossed, served or was found, the people at an address, the parents of the children, the holders of an occupation. A rich document is about nobody in particular, so it is never a thread.

## What the dates add up to

A list of dates is not yet a story. So for the people a candidate is about, the tool does the sums a reader would do: how old someone was, who died first, how far they ended from where they began. These are kept apart from the facts (`insights` in the pack, "What the dates add up to" in the Markdown) and are always marked as worked out, never as something a record says.

What keeps them honest:

- **Dated claims only.** A sum uses the structured dates of claims (births, deaths, burials, marriages, homes, occupations) and the coordinates of places. Nothing is read out of a note, a headline or any other free text.
- **Exact or about.** A full date (year, month and day) that the data does not call approximate gives an exact figure ("at 17"). Anything else gives "about" ("at about 22"): a year alone, a date marked about, or one whose words say about, circa, probably and the like. A date given as before, after, between or "or" is not used at all.
- **Each sum lists the claims it came from** (`from`), and every one of those claims is a fact in the same pack, so each can be checked.
- **Only people the site may show.** Nobody living and nobody in a hidden region is counted, dated or named, in a sum, in the sentences in brief or on a timeline. The privacy rules below decide who that is, and a sum whose words would name a withheld person is dropped. A count of children that leaves out someone living says so ("not counting anyone living"), whatever that child's dates are, and then nothing is said about who was the first, the last or the only child.
- **Distances** are between the coordinates in `places.json`, rounded to two figures. A place no more exact than a country, state, province, region or county is not measured from.

| Sum | Told when | Weight |
| --- | --- | --- |
| `parent-died`, `born-after-father-died`, `orphaned` | A parent died while the person was under 16; the person was born within 300 days after the father's death; both parents were gone | 3 |
| `children-lost` | A child died before the parent did (or under 12, when the parent's death is not on record) | 3 |
| `died-after-a-birth` | A mother died within 60 days of a child's birth, or in the year of it | 3 |
| `widowed-with-children`, `widowed` | The partner died first: the age, the years lived after, the children under 14, a later marriage | 3, 2 |
| `named-after-sibling` | The same first name as a brother or sister who died before the person was born | 3 |
| `married-far-from-home` | Born within 40 km of each other, married 300 km or more from both birthplaces | 3 |
| `died-close-together` | A couple who died within a year of each other | 2 |
| `long-life`, `short-life` | Lived to 85 or more; died under 45 | 2 |
| `far-from-home` | Died, or was buried, 300 km or more from the birthplace | 2 |
| `born-abroad-first` | Born in a country where no parent on record was born | 2 |
| `marriage-of-note`, `marriage` | The ages at a marriage; of note under 18, at 40 or over, or with 10 or more years between the two | 2, 1 |
| `siblings-married-siblings` | Two of one family married two of another | 2 |
| `many-children`, `children` | How many children on record, over which years, and the parent's age at the first and the last; many is 8 or more | 2, 1 |
| `crossing-age` | Crossing: the age at the move. With no dated record of it, the move is put between the last dated record at home and the first one away, and the birth of a child in either country counts as such a record. A record abroad between records at home is not called a move | 2 |
| `service-age` | War service: the age in the year of the first dated military record, the marriage then, and the children under 14 | 2 |
| `household-children` | Household: the children born and lost in the years at the address | 2 |
| `parents-at-loss`, `children-survived` | Children lost young: the parents' ages at the first death; how many children there were in all | 2, 1 |
| `line-pushed-back` | Brick wall: how far back the line on the site now goes, when that is further than the parents found | 2 |
| `only-source`, `generations` | One rich document: the facts it is the only source for (3 or more); 3 or more generations named in it | 2, 1 |
| `eldest-or-youngest`, `birth-order` | The person's place among the children of the same parents, when every birth is dated | 1, 0 |
| `named-after-grandparent` | The same first name as a grandparent | 1 |
| `trades`, `homes` | Two or more occupation titles in date order; 3 or more different homes | 1 |
| `record-gap` | 25 years or more with nothing dated between two records of the person | 1 |

A candidate shows at most 10 sums, the weightiest first. A weight of 3 is something that changes a life, 2 a turn in it, 1 colour, 0 only told. The thresholds and weights are in the block at the top of the tool (`INSIGHT_WEIGHT`).

A marriage whose `note` in the data says it ended (a word like divorce, separation or annulment) is given no widowhood and no length. The note is read only to hold a sum back; it is never quoted or turned into a fact.

Every sum has a test with a known answer: `Sums` in `tests/test_story_candidates.py`, on a second made-up family (`story_fixtures.make_sums`) whose dates are chosen for it. `Telling` checks the sentences in brief, the life that joins a person's threads, the ages, family events and researcher's notes on a timeline, and that no sum counts or names anyone withheld. Two runs in separate processes must give the same bytes.

A sum can be wrong where the data is thin: "only child on record" means on record, and a marriage that ended in a divorce the data does not mention will still read as a widowhood. That is why each is marked "check before using".

## In brief

Each candidate opens with a few plain sentences (`inBrief`): the birth and the death of the person it follows, in the data's own date words; what its shape found (for a life, one sentence for each thread); then the weightiest sums. It is put together from the same facts and sums that are listed under it, with only connecting words added, so that a reader can tell in ten seconds whether the story is worth opening.

## Across the family

Before the candidates, `acrossTheFamily` gives a few sums over everyone the site may show, each with the claims it came from: the longest line of parent and child (3 or more generations), the earliest birth, the longest life (70 or more), the longest marriage (20 years or more, from the wedding to the first death of the two, for a couple with no other marriage in between), the largest family (4 or more children), the person who ended furthest from where they began, and the place where most people were born (3 or more). A tie goes to the id that sorts first.

## The score

Every signal is shown on its own, then the total. The score reads only the evidence, the facts that made the candidate (for a name, the names and their sources), not the context added for the writer. So a large family does not outscore a well documented story.

| Signal | Points |
| --- | --- |
| Separate sources (documents, as `findings.py` decides) | 3 each, at most 30 |
| Years covered by the evidence | 1 for every 5 years, at most 20 |
| Record pictures (documents, not photographs) | 2 each, at most 20. For one rich document, only pictures of that document |
| Confidence | 2 for each confirmed fact, 1 for each probable one, 0 for family tradition, unverified or none; at most 20. The counts are shown |
| Strong | 10 when the detector's strong rule holds |
| Story interest | 2 for each point of weight of the sums shown with the candidate (see "What the dates add up to"), at most 20. The count and the weight are shown |
| Already covered | When a story on the site names every person in the candidate (a Markdown story's `people:`, or a nav story page listed in their `relatedPages`), the total is halved; when it names some of them, three quarters. The candidate is marked, never dropped |

Candidates are ranked by total, highest first; on a tie a life comes first, then it goes by candidate id. The highest possible total is 120 (`scoring.highestPossible`).

A life is scored like any candidate, on the evidence of all its threads together, so it does not rank below one of its own threads. Story interest is the one signal that reads beyond the evidence: it is what tells a well documented life with a turn in it from a well documented list.

## What it writes

Both files start with the same note: suggestions only, not published, review before use. The default folder also gets a `.gitignore` of `*`, so the folder is never committed to the site's repository by accident. The build never copies `story-candidates/` (`build/build_site.py`), whatever is in it.

`story-candidates.json`:

| Key | What it holds |
| --- | --- |
| `note`, `schemaVersion` (2), `engine` | The note, the format and the engine version. Format 2 added the sums, the sentences in brief, lives and `acrossTheFamily`, and changed `timeline`: it now holds dated facts only, and the undated ones are in `undated` (in format 1 they were at the end of `timeline`) |
| `site` | `name`, and `commit`: the site's git commit, or null outside git |
| `inputs` | Each file and whether it was `read`, `missing` or `unreadable` |
| `leftOut` | Counts only: living people, people in hidden regions, findings, facts, sources and pictures left out for privacy |
| `detectors` | Each shape: its id, name, rule and how many candidates it found |
| `scoring` | The points and caps above, and the weight of each kind of sum |
| `acrossTheFamily` | Sums over the whole family: `kind`, `text`, `personIds`, `from` |
| `candidates` | Every candidate, ranked, each with its full evidence pack |

An evidence pack:

| Key | What it holds |
| --- | --- |
| `rank`, `id`, `shape`, `title` | The id is the shape and its subject (`crossing-jean-baptiste-moreau`). The title is a plain, factual suggestion |
| `inBrief` | A few plain sentences on what the story is |
| `people` | The candidate's people: `id`, `name` |
| `about` | The ids of the people the story is about. For a crossing, war service, a disagreement, a name, a brick wall or a life that is one person, and the timeline follows that person |
| `family` | Their parents, partners and children who are not in the candidate: `id`, `name`, `relationship` ("daughter of Arthur Hartley"). A living relative has `name`, `relationship` and `living: true`, and nothing else |
| `dateRange`, `places` | The years and the places of the facts in the pack. For a candidate about one person, of that person's own facts |
| `reason` | Why the detector chose it |
| `score` | Each signal (`sources`, `years`, `images`, `confidence`, `strong`, `interest`, `alreadyCovered`), its `basis` and the `total` |
| `insights` | What the dates add up to, the weightiest first: `kind`, `weight`, `text`, `personIds`, and `from`, the keys of the claims it was worked out from |
| `threads`, `partOf` | For a life, the ids of the candidates it joins. For a candidate, the ids of the lives it is a thread of |
| `facts` | Each fact: `key`, `kind`, `role`, `text`, `personIds`, `sourceIds` (or `sourceText` for a finding with no source id), `url`, `confidence`, `date`, `place`, `discoveryId`, `findType`. The role is `evidence` (what made the candidate), `context` (the person's other facts, and the claims a sum was worked out from) or `family` (a parent's or partner's death, a child's birth or death, in the lifetime of the person the story follows). A fact about that person's parent, partner or child has `relation` ("mother", "son") |
| `sources` | Every source the facts cite: `id`, `title`, `type`, `url` |
| `recordImages` | `file`, `assetId` and, when the data has one, the `caption` of each record picture the facts cite or show. For one rich document, only the pictures of that document |
| `conflicts` | What disagrees, and which source says what |
| `gaps` | What is missing: a birth or death record, sources, records the shape needs, open questions (with the record that would answer them), findings with no date, a parent link that is only probable |
| `storyCoverage` | The stories on the site that name these people |
| `timeline` | The dated facts in date order: `date`, `text`, `key`, `role`, `relation`. `age` is how old a person was then (`personId`, `years`, `exact`): the person the story follows, or, in a candidate about several people, the one person the fact is about. A researcher's finding that covers a dated claim is not an entry of its own: it sits in that claim's `notes`. Pictures are in `recordImages`, not here |
| `undated` | The facts with no date: a finding that covers no dated claim, a fact with a label and a value, a burial with a place only |
| `related` | Other candidates about the same people |

`story-candidates.md` is laid out to be read from the top:

1. **The short list**: the first 5 candidates of the summary, each as its title and its few sentences in brief.
2. **Across the family**: the sums over the whole family.
3. **Detectors**: each shape, its rule and its count.
4. **Summary**: a ranked table (rank, shape, story, span, score, already covered), then one section for each candidate in it (the first `--top` of them). A candidate that is part of a life has no row and no section here: it is told under that life, as one of its threads. The summary also has at most 3 "one rich document" candidates (`SUMMARY_MAX_PER_SHAPE`), so the other shapes show up. It says how many it held back for each reason.
5. **Full list**: every candidate, ranked.

A candidate's section has the sentences in brief, why it was picked, the score with every signal, the people and their family, the threads (for a life), what the dates add up to, the timeline, what the researcher found that is tied to no one date, what is on record with no date, the names, the sources, the record pictures with their captions, what disagrees, the gaps, and the stories that already cover it. On the timeline of a candidate about one person, each line has that person's age, a relative's event says who they were ("husband Thomas Hartley: died 2 March 1912"), and a marriage is told from the person's side. Ranks are the same everywhere, and `story-candidates.json` has every pack.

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
