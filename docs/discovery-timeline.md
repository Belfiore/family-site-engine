# The Discovery Timeline

A page that lists what a family has newly learned, newest first, so a relative who comes back to the site can see what is new since their last visit. It is off unless a site turns it on. A site that leaves it off builds exactly as it did before.

```json
"timeline": { "enabled": true }
```

The same switch is `"pages": { "discoveries": true }`, which is the one the [settings page](admin.md) changes. When `pages.discoveries` is there it decides (`false` turns the page off even if `timeline.enabled` is true); when it is not there, `timeline.enabled` decides, as before.

The page is `discoveries.html` (set another name with `timeline.file`), with a "Discovery Timeline" link in the Research & Discoveries group of the navigation bar (a plain link when the site has no research page). It works without JavaScript: the build writes the whole page. JavaScript adds the "new since your last visit" banner, the filters and the folding of busy days.

## What counts as a discovery

The engine compares the **meaning** of the site's data with the data it published last time. It does not compare files or text, so reordering a file, reformatting it or renaming an id's wording is not a discovery. It uses no network and no model: the same two versions of the data always give the same finds and the same headlines.

Each publication, the data is reduced to **claims** (the build's word is "atoms"): one small, normalised statement each. A person, a parent link, a marriage, a birth, a death, a burial, a residence, an occupation, a voyage, an immigration record, a fact, an item in a person's timeline, a photograph or document, a place, an event at a place, and a source. Each claim has a key that stays the same whatever file it sits in, in whatever order. Two lists are compared, last time's and this time's:

| Change | Is it a find? | Shown as |
| --- | --- | --- |
| A claim that was not there before | Yes | New person, New record, New photo, New connection or New place, by what it is |
| A claim whose value changed (a date, a place) | Yes | Correction, with the previous and the updated value both kept |
| A date made more exact (1876 became 10 June 1876) | Yes | Record ("Found the exact date of ...") |
| Confidence raised | Yes | New connection or New record |
| Confidence lowered | Yes | Correction |
| A source that now backs a claim that already existed | Yes | Record |
| A claim removed | **No.** It is not a discovery. If a find was published about that claim, the find says "This find has since been withdrawn." (or "Part of this find has since been withdrawn.") instead of staying up as fact | |
| A picture file renamed or moved | No. Pictures are known by their content, not their file name | |
| A clean picture swapped in for a marked one, with `replaces` in `data/assets.json` | No. The new file takes the old file's identity, so it is the same document (see below) | |
| Story text, summaries and other prose edited | No. The engine reads facts, not paragraphs | |
| Capital letters, punctuation, accents or a one-letter spelling variant changed | No. Digits are never ignored: a changed year is a change | |

### Swapping a picture for a clean copy

Because pictures are known by their content, a clean copy of a marked picture is a different file and would look like a new document, and the finds about the old one would be marked revised. To say "this file takes the place of that one", name the old file in `replaces` on the new file's entry in `data/assets.json` (see [the data format](data-format.md#dataassetsjson)):

```json
{ "id": "census-1950-farr", "file": "images/records/census-1950-farr.jpg", "replaces": "images/records/census-1950-farr-highlighted.jpg" }
```

The timeline then uses the old file's content as the identity of the new one: no "New record" find is added and no existing find changes. Keep the old file in the site while the entry is there. If you want to delete it, put its 10 character content hash in `replaces` instead (the first 10 characters of the file's SHA-256, for example from `sha256sum`), and the identity holds without the file. The build warns when `replaces` names a file that is not in the site and is not a hash, and stops if a file replaces itself. A site with no `replaces` builds exactly as before.

### Grouping and headlines

A person added with their parents, birth, home and a census record is **one** find, not twelve. Changes that come from the same source are grouped into one find; people who were each given exactly the same new detail (a couple at one address) share one find; a publication that puts more than three new places on the map at once is one find.

Within a find the headline is written from the data and a short fixed set of connecting words, in English, for example:

- "Found Thomas Hartley and Mary Ann Hartley in the 1891 census, 3 Kirkgate, Leeds: recorded as a wool broker, with their daughter Hannah."
- "Corrected William Hartley's birth date from 1876 to 10 June 1876 after finding ..."
- "New evidence confirms Ruth Hartley as the daughter of James Hartley."

Headlines never use long dashes and never contain markup.

Grouping into finds is about what one publication detected. How finds are shown, one card for each source with its findings under it, is the next section.

Occupations: a new occupation is one find, keyed as before. A record added to an occupation the history already holds is a new source on it, not a second find. When the record wrote something other than the plain title, the headline says so (`recorded as "Silk Wvr"`), and an occupation that is only a family account or whose records disagree is worded as such. See [occupations](occupations.md).

## Findings grouped by source

**One source, one parent discovery. Multiple facts, multiple subordinate findings. Never sacrifice evidence detail for visual simplicity.**

When a researcher reads one document and writes down twelve facts from it, the page shows **one card for the document** with the twelve findings under it, not twelve cards that each repeat the citation, the picture and who found it. Every finding is still its own entry in `state.json` and `history.json`, with its own headline, type, evidence, confidence, dates and people: grouping is how findings are shown, never how they are stored. The rules are in `build/findings.py`, and every place that shows findings uses them.

### Which findings come from one source

`build/findings.py` decides, in this order:

1. **`sourceId`**: the id of the source in `sources.json`. The engine writes it on every find it detects, and a note can give it. Two entries in `sources.json` that point at the same record (the same Ancestry record, FamilySearch ark, Find a Grave memorial, Newspapers.com clipping or Internet Archive page) are one source.
2. **The web address, reduced to the record it names.** `ancestry.com/search/collections/60454/records/7050`, `ancestry.co.uk/discoveryui-content/view/7050:60454`, `search.ancestry.com/cgi-bin/sse.dll?dbid=60454&h=7050` and the image viewer opened on that record are one record. For any other address, tracking parameters, the order of parameters, a trailing slash and `www.` do not matter; a page number in the fragment (`#page=5`) does. An address that matches exactly one source in `sources.json` is that source.
3. **The citation's words**, without case, accents or punctuation. Words that match exactly one source's title are that source.
4. A finding with **no source at all** is grouped only with other findings without a source that show the same picture.

Findings that share an address or the same citation are one group, even when other findings in it cite the document differently. What is **never** merged:

- two records of one collection or publication: a different record number, page or volume is a different address or different words;
- two sources in `sources.json` with the same title: the words cannot say which one is meant, so findings citing only those words stay apart;
- a citation that is only a repository or website name ("Ancestry", "FamilySearch", "Find a Grave"), or only the address of a whole website or one section of it (`https://1950census.archives.gov/`): it says nothing about which document;
- two photographs, even when a site files them under one source ("The family photographs"): a photograph finding with a picture of its own goes with that picture.

**Duplicates.** A finding that repeats another of the same source word for word, of the same type and about the same people, is shown once (the earlier one). Both stay in the data: the copy carries `duplicateOf`, the one shown carries `copies`, and a link to the copy (`#find-<id>`) lands on the one shown.

**Chronology.** A source's findings are listed newest first, as the page reads. When later research adds findings from a source already on the page, they join its card, and the card moves to the day of its newest finding. Each finding then says when it was found, and the card says "Found 27 November 2026 to 1 December 2026". Nothing is renumbered or re-dated: every finding keeps its own found and published dates.

### On the page

- **A source with two or more findings is one card.** The card has the source's title (a link to the original record when there is one, opening in a new tab), its kind (`sources.json` type), how many findings came from it ("12 findings from this source"), who found them, when, one link to the person most of it is about, and **one** picture. A source's `date` is not shown, because it is sometimes the document's date and sometimes the day it was read.
- **Its findings are stacked under it** on a thin rail, each with its own type (New connection, New record, Correction...), its own words, why it matters, what it replaced, whether it still stands, and its own link to a different person in the tree. What the card already says (the citation, the picture, who found it) is not repeated. With `timeline.showConfidence` each finding shows its own confidence.
- **A big group folds.** Up to 5 findings show whole; a bigger group shows the first 3 and keeps the rest behind "Show all N findings" (a `<details>`, so it opens without JavaScript).
- **A finding's own passage.** A finding whose note names a `highlight` has "Show the passage": it opens the document in the archival viewer with that highlight selected and zoomed to, so two findings from one page show two different places on it. A finding with a picture of its own (not the card's) has "View this record". Clicking the finding itself does the same. The card's picture opens the whole document. Highlights are drawn only when the data has them verified (see [archival media](archival-media.md)); without the viewer the picture opens in the plain lightbox.
- **A finding alone, or with no source, is a card of its own**, exactly as before.
- **Counts tell findings and sources apart.** A day says "15 new findings across 6 sources." (or "5 new findings, 3 of them from 1 source." when some have none), and counts what was found that day: a source's card can also hold its earlier findings, which are counted on their own day. The banner says "7 new findings from 3 sources since your last visit on 12 Nov.", a source's card says how many of its findings are new, and each new finding says "New". Filters work on each finding: a source's card shows only the findings that match.

### Everywhere else findings are shown

The same cards, written by the same code, appear in:

- **Each profile in the family tree**: a "Discoveries" section with that person's findings by source ("29 findings from 10 sources"), each card holding only the findings about them, with a link to the card on the timeline. It is built into `discoveries/people.json`.
- **A site's own pages** (research summaries, story pages, Stuart's research notes): a block the build fills in.

  ```html
  <div data-findings="person:john-herbert-fitzmaurice"></div>    <!-- one person's findings, by source -->
  <div data-findings="source:de-ruvigny-vol5-p59-jhf"></div>     <!-- one source and its findings (a sources.json id) -->
  <section data-findings="recent" data-limit="5"></section>        <!-- the newest cards -->
  ```

  Whatever the block holds is kept when the timeline is off or there is nothing to show, so it can say "nothing yet". On a site with more than one language the block comes in each, and the visitor's is shown.

A site should not list findings any other way. When Stuart writes a research page, it uses a block rather than writing out the findings again.

### In the data

`history.json` keeps every finding in `entries`, each with `group` (the id of its source group), and `duplicateOf` or `copies` where they apply. `groups` lists the source groups: `id`, `sourceId`, `title`, `url`, `meta`, `image`, `imageAlt`, `foundBy`, `first`, `last`, `day`, `published`, `findings` (ids, newest first), `duplicates`, `count`, `personIds`, `lines`, `types`, `focus` and `focusName`. Existing histories are grouped on the next build: nothing is lost or changed in `state.json`, and no find is listed again.

## Where the history lives

The engine keeps no database and the build is stateless. The memory of what was published is **inside the published site**, in two files that every publication writes:

| File | What it holds | Who reads it |
| --- | --- | --- |
| `discoveries/state.json` | The claims of the last publication, the finds so far (with the claims each is made of), hashed marks for withheld people, and the date the timeline began | The next build |
| `discoveries/history.json` | The finds as the page shows them: nothing the page does not already show | Anyone; the page's own data |

Before each build, `build-site.yml` reads the **live** `state.json` from the site's GitHub Pages address (`build/previous_site.py`) and passes it to the build as `--previous`. So "the previous version" always means "what is live", and a failed build, which publishes nothing, cannot move it.

What follows from that:

- **First activation.** The live site has no `state.json` yet. The first build records the current data as the baseline and lists nothing from it: turning the timeline on does not flood the page with the whole family. The page says when the timeline began.
- **A failed build or check changes nothing.** The site stays as it was and the next build compares with the same baseline.
- **A rebuild of the same data finds nothing new,** and a build that is rerun gives the same entries with the same ids and dates. No find is listed twice.
- **Each site is independent.** Every site keeps its own history inside its own published files.
- **Missing history is an error, not a reset.** If the live site once had the timeline (its `engine-build.json` has a `timeline` entry) but `state.json` cannot be read, the build stops rather than start the history again. A server error, a page that is not JSON, or a history from a different format version also stop the build. A build that is not given `--previous` at all stops too.
- **A new way of reading the data** (a change to how claims are derived, `ATOM_SCHEMA`) rebuilds the baseline silently: the finds already listed stay, and nothing new is listed for that publication.

### Dates

A find has two dates. **Published** is when the build that first listed it ran. **Found** is the date shown on the page: by default the same day, or the day a researcher gives in a `discovery` note (see below). "New since your last visit" always uses the published date, so a find a researcher dates last month still counts as new to a visitor who last came a week ago.

## Privacy

Living people are never part of the timeline. The engine has one definition of a living person (`isLiving`, or the older `living` flag), and people in `tree.hiddenRegions` are treated the same way. For all of them:

- they never become claims, so nothing about them is a find and nothing is counted;
- they never appear in a headline, a link, a filter, a picture, a source line, `state.json` or `history.json`;
- their ids are stored only as one-way hashes, so the file does not name them, and a person who stops being living (or is added already deceased) joins the timeline without flooding it;
- **every build checks the kept finds again.** If someone is marked living after a find about them was published, that find disappears from the page and from both files on the next build. So does any find whose personIds, or whose words, include a withheld person's full name. A find about a deceased person that says "a daughter of James Hartley" goes too if James is now living;
- a researcher's note on a living person's record is ignored, with a warning;
- a find is never linked to a place that only withheld people were at.

### Showing some hidden regions on the timeline

A hidden region can hold people the site wants to talk about without drawing them on the tree: a lead that is not yet proven, a business associate. `timeline.showRegions` names the hidden regions whose **deceased** people may be finds on the page:

```json
"tree": { "hiddenRegions": ["legend", "associates"] },
"timeline": { "enabled": true, "showRegions": ["associates"] }
```

- Only the named regions change. Any other hidden region stays withheld exactly as above.
- A living person is withheld in every region, named or not.
- The tree, the map and Stuart are untouched. The setting does not bring anyone back onto them.
- A find about a person in a shown region has no "See it in the tree" or "Show on the map" link, because there is nothing for it to open. Its picture, source and words are shown like any other find.
- Turning a region on does not flood the page. The people already in the data become the baseline, as when someone stops being living. Finds made after that appear as usual. Taking the setting off again withholds them and removes their finds on the next build.
- **This publishes names, headlines and sources of those people** on the page and in `state.json` and `history.json`. Name a region only when the site is happy for that to be public. `build/validate.py` warns if a named region is not in `tree.hiddenRegions` or has nobody in it.

The page links to the family tree and the map only for a person or place that is public. It does not load pictures of withheld people, because their claims never exist.

The engine publishes `people.json` as it always has (the tree and the map read it). The timeline neither changes that nor makes it worse; see "Limits" below.

## The page

- **Days, newest first.** Each day has a header (`Thursday, 26 November 2026`) and a computed summary (`15 new findings across 6 sources, in The Hartleys and The Moreaus.`, or `15 new findings across 6 sources.` on a site with one family line). The summary is written again for what is showing when a filter is on.
- **Cards.** A source with several findings is one card with its findings under it (see Findings grouped by source, above). A finding alone has a type label and icon (New person, New record, New photo, Correction, New place, New connection), the headline, who found it and the source and confidence when they are known, and a thumbnail only if the find has a picture. A correction shows both the previous and the updated value. A find that was later corrected or withdrawn says so ("This find has since been corrected.").
- **The headline is never a link.** A card has at most one link into the site, to one specific person or place: "See it in the tree" or "Show on the map". A find about someone in a shown region (see Privacy) has none.
- **Sources and pictures.** A web address in a find's source is a link that opens in a new tab (`target="_blank"`, `rel="noopener"`). If the note gives a `source.url`, the whole source text links to it; otherwise each `http` or `https` address inside the text does, without trailing punctuation. Anything else stays plain text. A thumbnail opens the full-size image in the engine's lightbox (Escape or a click closes it; a modified click opens the file in its own tab). Where the record has a separate full-size file, that is what opens.
- **Confidence is not shown.** The Confirmed, Probable, Family tradition and Unverified labels are kept in `history.json` but not drawn. Set `timeline.showConfidence` to `true` to show them.
- **Busy days fold.** A day with more than 6 cards shows the first 5 with "Show all N findings". The banner's jump button and a link to one finding (`#find-<id>`, or `#src-<group id>` for a source's card) open a folded day and a folded source.
- **Filters** by family line (the site's `map.branches`, assigned the way the map assigns people) and by type, in a collapsed bar that says when one is on.
- **Since your last visit.** The browser remembers the last visit in `localStorage` (no cookie, nothing is sent anywhere). A returning visitor sees "7 new findings from 3 sources since your last visit on 12 Nov." with a button that jumps to the first one; new findings are marked "New" and stay marked for the whole visit, including a reload. A first-time visitor sees no banner. Blocking `localStorage` just turns the banner off.
- **On a phone** the date headers stay under the navigation bar while their day scrolls, and every button is at least 40 pixels tall.
- The look comes from the site's own theme (`--var` tokens); the page needs no theme of its own.

## Writing your own notes

The engine writes a plain headline from the data. A researcher can say it better, and say who found it, where, and how sure. Every field is optional. Put a `discovery` object on the record it is about, or list notes in `data/discoveries.json`.

| Field | Meaning |
| --- | --- |
| `found` | The date it was found, `YYYY-MM-DD`. Without it, the day it was first published |
| `headline` | A plain-English sentence. Replaces the engine's wording |
| `findType` | `person`, `record`, `photo`, `correction`, `place` or `connection` |
| `foundBy` | Who found it, in the site's own words ("Sebastian", "Stuart - Italian") |
| `source` | The citation: a string, or `{ "text": "...", "url": "..." }` |
| `sourceId` | The id of the source in `sources.json` the finding comes from. Give every note from one document the same `sourceId`, so they are shown as one source with its findings under it |
| `highlight` | The id of the highlight in `data/assets.json` that marks this finding's passage on the picture ("Show the passage") |
| `confidence` | `confirmed`, `probable`, `family tradition` or `unverified` |
| `image` | A picture of the find (a path in the site), with `imageAlt` to say what it shows |
| `changeNote` | One sentence on what changed ("The household was thought to have left Soho in 1885") |

```json
{
  "id": "henri-moreau",
  "residences": [{
    "place": "Soho", "placeId": "soho", "address": "22 Greek Street, Soho", "years": "1891",
    "discovery": {
      "found": "2026-11-18",
      "headline": "Henri Moreau was lodging at 22 Greek Street in Soho by 1891.",
      "foundBy": "Sebastian",
      "source": { "text": "1891 census, Soho", "url": "https://example.org/census-1891" },
      "confidence": "probable"
    }
  }]
}
```

`discovery` is allowed on a person, an event, a place, a placeEvent, and on a person's spouses, residences, occupations, voyages, facts, timeline items and media.

A note in `data/discoveries.json` is for something with no record of its own, or one note about several claims:

```json
{ "discoveries": [
  { "id": "album", "personIds": ["mary-ann-briggs"], "covers": ["person:hannah-hartley"],
    "headline": "Mary Ann Hartley appears in a family photograph album held by a cousin.",
    "findType": "photo", "foundBy": "Sebastian", "found": "2026-11-21", "source": "Family photograph album" }
] }
```

How notes combine with what the engine finds:

- A note **overrides** the engine's fields for the same find. `covers` lists the claim keys it is about (the backfill script writes them), and when the engine also finds those claims it uses the note's wording and writes one find, not two.
- A note with nothing the engine detected stands alone. **Notes show up even on the first activation:** a researcher who wrote one meant it to be listed. They are always checked for privacy.
- Taking a note away brings the engine's own wording back on the next build. The engine remembers what it wrote.
- A `found` date in the future, a missing `image`, long dashes in note text or a note on a living person is reported as a warning; a note of the wrong shape stops the build.
- `data/discoveries.json` and `discoveries.suggestions.json` are read, never published as they are.

## Starting with a history: the backfill

Turning the timeline on starts it empty. If the site's data is in git, `tools/backfill-discoveries.py` can work out what the timeline would have found over the site's past, for a researcher to read and approve.

```sh
python3 tools/backfill-discoveries.py --site path/to/site [--since 2026-11-01] [--out file] [--force]
```

It replays each commit that changed `people.json`, `sources.json` or `places.json`, one after another, with the same code as the live build, and writes `discoveries.suggestions.json` in the same shape as `data/discoveries.json`. It **never changes the data, the history or the settings**, and will not replace an existing suggestions file without `--force`.

- The first commit it reads is the starting point, not a find.
- Each suggestion is dated by the commit that added it, which is not always the day the research was done. Every suggestion carries a `review` note saying so. A commit that adds more than 25 finds is flagged as a possible bulk import.
- Living people and hidden regions are judged by the site as it stands now, whatever the old data said.
- Finds that a later commit corrected or withdrew are left out, and sources that nothing cited at the time are not suggested when a later find uses them.
- To use suggestions: delete the ones you do not want, check the dates, and move the rest into `data/discoveries.json`. The `review` notes are ignored by the build and can stay or go.

On the FitzMaurice and Andrews site's real history (23 data commits) the script suggests about 130 finds, most of them from two large days of research, which is why the review step is there.

## Publishing: what a site has to do

1. Take an engine release that has the timeline, and move `build-site.yml@vX.Y.Z` to that release in `deploy.yml` and `check.yml`.
2. The deploy workflow must give its job `pages: write` (the build reads the live site's address from the Pages API). A check-only run falls back to `https://<owner>.github.io/<repo>/`.
3. Set `"timeline": { "enabled": true }` (or `"pages": { "discoveries": true }`) in `site.config.json`. A site that pins an older `build-site.yml` tag needs the bump in step 1 before it uses `pages.discoveries`; `timeline.enabled` works with every release that has the timeline.
4. Publish. That publication is the baseline. Optionally run the backfill and add what you approve.

A site with a custom domain is read at the address the Pages API reports. If it cannot be found on a deploy run, the build stops rather than start again.

## For local builds

```sh
python3 build/build_site.py --site path/to/site --out _site --previous none      # first publication, or a trial
python3 build/build_site.py --site path/to/site --out _next --previous _site      # the next one, against the last
```

`--previous` takes a folder (a copy of the last published site, or just its `discoveries/` folder), a `state.json` file, or `none`. `--now 2026-11-26T10:00:00Z` sets the clock, for tests. A site with the timeline on needs `--previous` every time; without it the build stops.

## Tests

- `python3 tests/test_discoveries.py` (Python only): detection, backward compatibility, privacy, history kept across publications, the page, the live-history fetch and the backfill, on `tests/timeline_fixtures.py`, a made-up family (the sample's Hartley and Moreau people) in seven successive versions.
- `node tests/check-timeline.js`: the page in a browser. `SHOTS=dir` saves screenshots; `DIST=path` checks a real site's build.

## Limits

- Only what the data says is read. A story paragraph rewritten is not a discovery.
- A find about a person who is later marked living, or one whose words name such a person, disappears. That is deliberate.
- A photograph of a living person attached to a deceased person's record cannot be recognised as such.
- Wording and dates are English.
- `people.json`, `sources.json` and `places.json` are still published raw by the engine, as they have always been, because the tree, the map and Stuart read them. A living person in those files is visible there. That is separate from, and unchanged by, the timeline.
- If a build succeeds but the deploy step fails, the history was not published, so the same finds are found again next time with a later published date.
- Two publications running at once could both read the same baseline. Each site's deploy workflow should keep a single run at a time.
- The history starts the day the timeline is turned on. Earlier research is only listed if a researcher approves backfill suggestions.
