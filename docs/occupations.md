# Occupations

What a person did for a living, and how the family knows. Every occupation is one object in the person's `occupations` list in `people.json`. The family tree, the family map, the full profile, Ask Stuart and the Discovery Timeline all read that list, so a finding is written once and appears everywhere.

Nothing here is made up by the engine. A field that a record does not have is not shown, a box on a picture is drawn only where the data gives one, and an occupation with no record behind it says so.

## What an occupation holds

| Field | What it is |
| --- | --- |
| `title` | The plain, readable title ("Wool merchant"). Required |
| `recorded` | The wording of the record, exactly as written ("Silk Wvr"). Leave it out when it is the same as `title` |
| `explanation` | A short account of a trade nobody does now. Shown only when it is there. Never use it to guess: explain the trade, not the person |
| `employer`, `place`, `placeId` | Who for and where. `placeId` ties the occupation to a map place |
| `years` | The period as the site words it ("1881", "about 1890 to 1895") |
| `date`, `dateEnd` | The same as `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, used to put occupations in order. `dateEnd` may not be before `date` |
| `confidence` | `confirmed`, `probable`, `possible`, `family tradition` or `unverified` (the site's usual words) |
| `verification` | `verified` (a person has checked the record), `unchecked` (the default) or `disputed` |
| `uncertainty` | In words: what is not known, or why the records disagree |
| `sourceIds` | The sources behind it (as before) |
| `evidence` | One entry for each record. See below |
| `note` | A researcher's note (as before) |

Any of these may carry a German form (`title_de`, `explanation_de`, `uncertainty_de`, ...) on a site with two languages. The original shows when the German is missing.

### `evidence`

One entry for each record that mentions this occupation. A source named in `sourceIds` with no entry of its own still shows, with its own title, type and link and nothing else.

| Field | What it is |
| --- | --- |
| `sourceId` | The source (required, and it must exist in `sources.json`) |
| `stance` | `supports` (the default) or `conflicts` |
| `recordedAs` | What this record calls the occupation |
| `date` | When the record was made, if it differs from the source's own date |
| `reference` | Where in the source: a piece and folio, a page, a schedule number, a line |
| `transcription` | The words of the record, copied as written |
| `image` | `file` (a picture of the record in the site), `alt`, and `highlight` |
| `url` | A link to this entry in an online index (http or https only) |
| `note` | What a reader should know about this record ("read from an index; the page has not been seen") |

`image.highlight` is `{ "x", "y", "w", "h" }`, each a fraction of the picture from 0 to 1, measured from the top left. Give it only when the place on the picture is certain. A highlight with no `image.file`, or one that runs off the picture, stops the build. A box that covers 85% of the picture or more marks the page and not the line: it is not drawn, and the build warns ([the size cap](archival-media.md#dataassetsjson)). With no highlight the picture shows without a box, and nothing in the engine guesses where a line is.

From engine 2.6.0 the box is a highlight like any other. It has the same look as a region in the viewer (`media.highlightStyle`, or a heritage style's own `--mv-hl-line` and `--mv-hl-fill`), it goes when the visitor turns highlights off (the viewer's Highlights button, or the Settings page) together with the line of words that points at it, and it is not drawn on a site whose owner has switched highlights off (`media.highlights: false`). The picture itself is always shown. Before 2.6.0 the box had the occupation panel's own colour, dimmed the rest of the picture, and could not be turned off.

```json
{
  "title": "Silk weaver",
  "recorded": "Silk Wvr",
  "explanation": "A silk weaver wove silk cloth by hand on a loom, often in a workroom at the top of the house.",
  "place": "Soho, London", "placeId": "soho", "years": "1881", "date": "1881",
  "confidence": "confirmed", "verification": "unchecked",
  "sourceIds": ["census-1881-soho"],
  "evidence": [{
    "sourceId": "census-1881-soho", "recordedAs": "Silk Wvr", "date": "1881",
    "transcription": "Jean B. Moreau, Head, 31, Silk Wvr, born France",
    "note": "Read from an online index; the page itself has not been seen."
  }]
}
```

## How it is judged

One rule, written twice (`build/occupations.py` and `engine/occupations.js`; `tests/test_occupations.py` checks that they agree):

- **Records disagree** when `verification` is `disputed` or any evidence has `stance: conflicts`.
- **Uncertain** when `confidence` is `family tradition` or `unverified`, or no record supports it.
- **Documented** otherwise: confirmed or probable, with at least one supporting source.

Occupations are shown earliest first, by `date`, else by the first year in `years`, else by the year of the earliest record. Those with no date come last, in the order written. A person with several occupations keeps all of them: nothing replaces an earlier one.

## Where it shows

- **Family tree, summary and profile header.** An "Occupation" line in the summary (with Born, Died and Lived) and under the dates in the full profile. It lists every distinct title once, in date order, written out in full (identical titles recorded in several years are shown once). A title that is only uncertain or in conflict carries that mark. Each title is a link: it opens the full profile when the summary is showing and goes to "Work and trade". A person with none gets no line and no empty label.
- **Family tree, full profile.** A "Work and trade" section for everyone who has an occupation: each record in date order with its period, place, what the record wrote, the meaning of the trade, the uncertainty and a "View source" control.
- **Family map.** When a pin is open, the people there are listed one by one, each with the occupation that fits that place and period best (the same place first, then the same years, then documented ones). At most two are shown for each person, with "N more in the full profile" for the rest. Opening a person's panel shows their occupations too.
- **The evidence panel.** Every occupation with a record has a "View source" control. It opens a panel (a small card by the control on a computer, a sheet along the bottom on a phone) with the record's name and type, its date, the transcription, the picture with the highlighted box when the data gives one, a plain note when there is no picture, a link to the full record (the site's source drawer, or the outside address), the reason when the records disagree, and every other record behind the same occupation. It opens on a click or a tap, closes with Escape, the close button or a click elsewhere, and returns focus to where it came from. Nothing depends on hovering.
- **Ask Stuart.** The index carries each occupation with what was recorded, the meaning, the uncertainty and the sources, and marks those that are uncertain or disputed, so an answer can say "a family account, not yet found in a record".
- **The Discovery Timeline** (when the site has it). A new occupation is one find. A new record added to an existing occupation is a source on it, not a second find. The find names what the record wrote when that differs from the title.

## Settings

```json
"occupations": { "enabled": false }
```

Optional, and almost never needed. The tree and the map carry the occupation script and styles whenever at least one person has an occupation with a title. `enabled: false` turns that off, and the site builds as it did before this feature. A site with no occupations at all is unaffected either way.

## Data checks

The build stops on: a `dateEnd` before `date`, a bad date, an unknown `verification` or `stance`, a highlight with no picture, a highlight off the edge of the picture. It warns of: a picture file that is not in the site, a box that covers 85% of its picture or more (not drawn), an occupation marked confirmed, probable or verified that cites no source, `disputed` with no reason, a conflicting record with no `uncertainty`, `recorded` that repeats `title`, the same occupation twice, a date after the person's death and an occupation with no title.

## Finding occupations in research already done

```sh
python3 tools/backfill-occupations.py --site path/to/site
```

Writes `occupations.suggestions.json` and changes nothing else. It reads the places where a site's research already says what someone did (a fact labelled "Occupation", a timeline line "Worked as a clerk", a "Profession" line in a transcription) and lists each mention word for word with where it was found and the sources that item already cites. It also lists the occupations that cite a source but carry no transcription, and those whose transcription the site already holds on a picture of the same record. It leaves out living people, placeholders and people in a hidden region, never guesses an occupation from a life story, a surname, a place or a date, and makes up no source. Every suggestion says `unverified` until a person has opened the record. The file is never published.

A researcher reads each suggestion against the record, then adds the occupation to `people.json`. The next build shows it everywhere.

## Rules for the researcher (Stuart's extraction and verification)

These are the instructions to give the research assistant that reads records and proposes data for a site. They are written here so every site gets the same ones.

1. **Read every kind of record for work.** Censuses, birth, marriage and death certificates (the father's, groom's, bride's and informant's occupation, and the deceased's), passenger lists and immigration papers, military and service records, trade and street directories, newspapers, probate, apprenticeship indentures, school and church registers, and family papers.
2. **One occupation for each person, period and record, never an overwrite.** A person who was an apprentice, a journeyman and then a master has three occupations. A later record never replaces an earlier one. Two records for the same occupation are one occupation with two entries under `evidence`.
3. **Copy the wording first.** Put the record's words in `recorded` and in `evidence.transcription`, exactly as written, spelling and abbreviations included. Then give a plain `title`.
4. **Keep the historical term.** Do not modernise a trade in `recorded`. If the term is unfamiliar ("chandler", "cordwainer", "journeyman compositor"), add a short `explanation` of what it meant. The explanation describes the trade. It does not say anything about the person.
5. **No occupation without a record.** Do not infer a job from a surname, a place, a house, a neighbour or a spouse's trade. If only a family account says it, record it with `confidence: family tradition` and say so in `uncertainty`.
6. **Say how sure.** Use `confirmed` only when a record names this person and the occupation. Use `probable` when the person is identified with good reason. Use `unverified` when it comes from an index or a transcription nobody has checked against the page, and say so in the evidence `note`.
7. **Verification is a person's decision.** Leave `verification` at `unchecked` until someone has opened the original and compared the words. Set `verified` only then.
8. **Conflicts are findings.** When two records name different occupations for the same person and period, keep both. Mark the later or weaker one `stance: conflicts`, set `verification: disputed` if the question is open, and write the reason in `uncertainty`.
9. **Place it.** Give the place and period where the record does, so the map can put it in the right place and time. Do not give a place the record does not.
10. **Locate on the picture only when certain.** Give `image.highlight` only for a line you can place on the picture. Otherwise give the picture and the transcription, and say in `note` that the line is not boxed.
11. **Living people.** Follow the site's own rule for living people. The backfill tool never suggests anything for them.

## Adding to the engine later

Read a person's occupations through `FamilyOccupations` (`items`, `titles`, `lineHTML`, `fieldHTML`, `sectionHTML`, `mapHTML`, `open`) in the browser, or `build/occupations.py` in the build. Do not read `person.occupations` and work out the state or the order again.
