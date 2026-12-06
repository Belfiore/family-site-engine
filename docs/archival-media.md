# Archival media

Every archival picture on a family site (a census page, a certificate, a passenger list, a clipping, a letter, a map, a portrait) opens in one viewer, the same on every page and every site. The viewer says what the item is, shows where the evidence sits on it, and lets a visitor zoom into small handwriting. The pictures themselves are never changed.

What the five sites show today, and where, is in [the audit](archival-media-audit.md). Work for the site owners and for Stuart is in [the follow-ups](archival-media-followups.md).

## The rules

1. Every meaningful archival picture is wired to the one viewer through the shared selector list (`engine/media-selectors.json`); a page generator may not bypass it.
2. Highlights come from data, only verified ones show, coordinates are fractions of the clean file, and the original scan is never modified. Every document gets regions or a reason, and a region marks the evidence, never the page ([the rules for the researcher](#highlights-the-rules-for-the-researcher)).
3. Every document image is the clean, unmarked original. Boxes are never painted into a file; highlights exist only as regions so a visitor can switch them off and see the original. A picture that already has boxes in its pixels (a file whose name contains `highlight` or `boxed`) is kept until a clean one exists, listed as needing a clean original, and gets no overlay until then. A new painted image is a warning, never an error.
4. Every viewer string exists in English and German.
5. Living people are never more exposed in the viewer than on the tree.
6. Locating a region is research work done when the asset is prepared, never guessed in the browser or the build.
7. `tests/check-archival-wiring.js` must pass for every site build.

## Turning it on

```json
"media": { "viewer": true }
```

Off unless set. With it off, the site builds as before: no asset table, no `media` key in `site-config.js`, no extra tag on any page but the family tree's. The family tree uses the viewer for every site either way (its documents and photographs open in it, with previous and next, the count and the panel), because the viewer replaced the tree's own lightbox.

With it on, the build also:

- writes `media-assets.json`, the asset table for the browser (below), and its address in `site-config.js` (`media.assets`), with the selector list (`media.selectors`);
- adds `media-viewer.css` and `media-viewer.js` to every page: the engine's pages (map, timeline, stories, Research Archive, Ask Stuart) and the site's own pages, in the same place it adds the bar and Stuart's button;
- marks each picture whose file is an asset with `data-asset="<id>"` on the site's own pages.

## What the viewer shows

The picture in the middle, "About this item" on the right (a sheet at the bottom on a phone, folded away with one button, remembered for the visit), and along the foot the previous and next buttons with a filmstrip between them and a count ("3 of 12"). It stops at the first and the last item; it does not wrap round.

The panel shows only what the data holds, in this order: what it shows, the people (each linked to the tree where the tree shows them; a living person by name only, with no years), the date, the place, what it establishes, why it matters, the language, the findings (the verified highlights, below), the transcription, translation and summary tabs, the record (from `sources.json`: title, repository, date, note, linked to the source's address), and the links: "Open the original record" (the asset's `originalUrl`, else the source's address, else an outside archive the page linked to), the PDF, and "Open the full scan". An empty field makes no row. Nothing is invented.

**Zoom and pan.** The wheel and a trackpad pinch zoom toward the pointer; two fingers pinch on a touch screen; a double click or a double tap goes from fit to twice, to four times, and back to fit; the buttons zoom in and out, fit, and show the original size (1:1, when the picture is larger than the screen), with the percentage. Drag to pan when zoomed in; a swipe moves to the next item when not. The keyboard: + and - to zoom, 0 to fit, the arrows for previous and next, H to turn the highlights on and off, Escape to close. The picture can never be dragged out of view: when it is smaller than the screen it stays in the middle, and when it is larger no edge comes more than 48 pixels inside.

**Loading.** The full picture loads only when it is opened, with its thumbnail shown softly while it comes. Only the next and the previous are fetched ahead. A page with 215 records does not load 215 scans. No tiles are made; if a scan proves too heavy, the proposal is a smaller display copy beside the original, never in its place.

**Accessibility.** A modal dialog (`role="dialog"`, `aria-modal`), labelled controls, the focus kept inside, Escape returns the focus to what opened it and the page to where it was scrolled. Visible focus rings, 44 pixel controls on a phone, no sideways scroll at 390 pixels. With less motion asked for (by the device, or in a site's settings), nothing glides or fades. Opening and closing changes nothing on the tree (the person chosen, the pan, the zoom) or the map (its position).

The markup keeps `#lightbox`, `#lbImg` and `.lb-text` from the tree's earlier viewer; the sites' own tests read them.

## Which pictures are archival

One list, `engine/media-selectors.json`, read by the build and handed to the browser:

| | |
| --- | --- |
| Containers | `a.record-link`, `figure.record`, `.document-image`, `figure.figure`, `.gallery-link`, `.tl-thumb-link`, `.cp-text` (a Markdown story's text) |
| Pictures | `img[data-archival]` |
| By data | any picture whose file (or the full picture its link points to) is an asset in the table |
| Never | the navigation bar, a button, the family tree page (it opens its own documents), Stuart's button, a picture in a link to another page of the site, a picture with `width` or `height` under 96, an SVG or icon outside a container, and anything marked `data-archival="false"` |

On a page, an archival picture gets a zoom cursor, a soft change on hover, a focus ring, and while the pointer is on it a magnifier in its corner with its caption and source along its foot. All of this is drawn over the picture, so nothing on the page moves (`tests/check-media.js` compares every picture's position with the viewer on and off). Verified highlights show on the picture in the page too.

A plain click opens the viewer with the pictures of the same part of the page (the nearest `section`, `article`, story text, map panel or map event; `data-collection` on any element makes its own collection). A click on a picture that links to an outside archive opens the viewer; the archive becomes "Open the original record". A click with a modifier key, or a middle click, keeps its usual meaning, and without JavaScript every link works as before. A picture the data does not know still opens, with what the page says (its alt text and caption); the wiring check lists it as "needs data".

## The asset table

The build (`build/media.py`) makes one table of the site's archival pictures, keyed by file path, from:

- `people.json`: each person's `media` (the same file on several people is one asset, with each of them in `personIds`), each voyage's `recordCrops`, and the pictures of occupation evidence (their file only; an occupation's `image.highlight` stays with the occupation and keeps showing in its own panel as before);
- `sources.json`: a source's `file`;
- `data/assets.json`, optional, which wins over what is derived.

A picture with no entry in `data/assets.json` still has an asset, made from what exists: the media entry's caption as its title, its summary as what it shows, its transcription and translation, its source. Nothing has to be migrated.

`media-assets.json`, what the browser receives, holds only what may be shown: the people the tree shows (a living person by id and name only), the first source's citation, and only the highlights that are verified, are not on a photograph, are not on a picture with boxes in its pixels, and do not support a living person or one the tree does not show.

## data/assets.json

Optional. One entry per asset; every field but `id` and `file` is optional, and `_de` beside a text field gives the German.

```json
{
  "assets": [{
    "id": "census-1881-leeds",
    "file": "images/census-1881-leeds.jpg",
    "thumb": "images/thumbs/census-1881-leeds.jpg",
    "type": "document",
    "title": "1881 census, Leeds", "title_de": "Volkszählung 1881, Leeds",
    "description": "What it shows, plainly.",
    "date": "1881-04-03", "dateDisplay": "April 1881", "place": "Leeds, Yorkshire", "placeId": "leeds",
    "language": "en", "transcription": "...", "translation": "...",
    "sourceIds": ["census-1881-leeds"], "originalUrl": "https://...",
    "personIds": ["thomas-hartley"],
    "establishes": "What this record proves, in words Stuart can defend.", "significance": "...",
    "bakedHighlight": false,
    "recordType": "census",
    "collections": ["immigration"],
    "highlights": [{
      "id": "h1",
      "label": "Thomas Hartley, line 12",
      "region": { "type": "rect", "x": 0.12, "y": 0.31, "w": 0.62, "h": 0.035 },
      "supports": { "personId": "thomas-hartley", "field": "name", "claim": "immigration.date", "sourceId": "census-1881-leeds" },
      "transcription": "as written on the line",
      "verification": "verified", "locatedBy": "stuart", "verifiedBy": "the site owner", "method": "read against the page", "note": ""
    }]
  }]
}
```

The full list of fields is in [the data format](data-format.md#dataassetsjson). A region is a `rect` (`x`, `y`, `w`, `h`) or a `polygon` (`points`, at least three `[x, y]`), every number a fraction from 0 to 1 of `file`, measured from its top left. `bakedHighlight` says the pixels already have boxes drawn on them; a file whose name contains `highlight` or `boxed` (in any case) is taken to be baked unless the entry says `false`.

**The size cap.** A region marks the evidence, never the page. A region whose bounding box covers 85% of the picture or more is never drawn: not in the viewer, not on the picture in a page, and not as the box on an occupation's evidence. The build warns, naming the asset, the region and the share it measured, and carries on. A region that is missing or not usable draws nothing; there is no fallback to a box round the whole picture. When such a region was the passage a finding asked to be shown, the picture opens fitted, with no box and no zoom. The rule is written once for the build (`too_large` in `build/media.py`, beside `region_problem`) and once for the browser (`FamilyHighlights` in `engine/media-viewer.js`), and a test holds the two numbers together. A site can set its own share in [`media.highlightMaxArea`](site-config.md#media).

**What the build checks** (`build/validate.py`, `media.check`). On every site, with or without `data/assets.json`: the size cap, on the asset table as derived and on the box of each occupation's evidence (`image.highlight`). Also on every site, as warnings: a region that marks a person (it names a `field` or `claim`, or its words hold the surname of someone the picture is attached to) with no `supports.personId`; more than 8 regions on one picture; regions on a photograph; regions on a record attached to a living person; an asset that says `highlightsNeeded: false` and has regions all the same. Every message names ids, never people. For a site with `data/assets.json`, also: `highlightsNeeded: false` needs a `highlightNote` (the build stops without it); the schema; ids unique; a file used by one entry only; a file that is not in the site is a warning, and an error when the entry has highlights; every region inside the picture; `personIds`, `sourceIds` and `supports` name people and sources that exist; `verified` needs `verifiedBy` and `method`; overlay highlights on a baked picture are a warning (they are not drawn); a baked image that was not already on the merge base is a warning ("new painted image, clean original required"), never an error (existing baked images keep working and are listed as needing a clean original).

**The highlights report.** Every build, on every site with or without `data/assets.json`, prints where each document picture stands. A document picture is an asset that is a picture (not a PDF) and not a photograph. Each one is in exactly one of five places:

| | |
| --- | --- |
| With verified regions | at least one region that is `verified`, usable and under the size cap |
| Flagged as needing none | `"highlightsNeeded": false` with a `highlightNote` |
| With boxes in the pixels | a baked file; listed as "clean original needed". It needs a clean file before anything else |
| About a living person | attached to a living person and with no verified regions: no region is added, and none is asked for |
| With neither regions nor a reason | everything else. This is the list to work through |

The counts come first, then the last list grouped by kind of record (`recordType`, or the build's guess: census, manifest, register, certificate, service, directory, newspaper, memorial, papers, other), then the baked files, then the regions that are in the data and not drawn: awaiting review (`unchecked` and `disputed`), and verified ones held back because they support a living or hidden person. The lines are in the build log as `note:` lines, and the same report is printed by:

```sh
python3 build/media.py --site path/to/site
```

A site with at least one document in the last list also gets one `warning:` line with the count. It is a warning and a report line, never an error: the build never stops because a document has no regions. A baked image that is new on the branch (not already present on `main` at the pull request's merge base) gets its own warning, naming the asset as a "new painted image, clean original required". Existing baked images are only listed in the report, as "clean original needed". The build never stops for either. The engine has no other report output (no admin or review page takes build reports), so the build log and this command are where it lives.

**No names.** The report and every warning about regions use asset ids, highlight ids, person ids and file names only. A highlight's label is the site's own words and may hold a name, so it is never printed. A record may be about someone living, and a build log is read by more people than the site.

## Highlights: the rules for the researcher

These are the same in spirit as the rules for occupations ([occupations](occupations.md)). The same five paragraphs are in the engine's `CLAUDE.md`; a test keeps the two copies word for word the same.

<!-- the rule: start -->
**Every document gets regions or a reason.** When a record with an image is added, its entry in `data/assets.json` must have either `highlights` (one region for each line, entry or field that the site cites from it) or `"highlightsNeeded": false` with a `highlightNote` saying why (for example "single entry certificate", "letter, the whole page is relevant", "photograph"). The build lists every document that has neither, by type, as a warning. It never fails the build for this.

**Box the evidence, never the page.** A region marks only the line, row group, entry, stamp or article that the site cites from that record, never the whole document. A region covering most of the picture is not drawn. A single entry record is flagged `highlightsNeeded: false` rather than boxed.

**Clean file, regions in data.** Every document image must be stored as the clean, unmarked original. `file` is that clean image exactly as fetched. Highlights exist only as regions (fractions of that file), so a visitor can always switch them off and see the original. No box, tint or mark is ever drawn into an image that goes on a site. A researcher who only has a marked copy must fetch the clean original. If that is impossible, the image stays flagged as baked (a file whose name contains `highlight` or `boxed` is treated as baked), with a note listing it as needing a clean original, and it gets no overlay until a clean file replaces it.

**Placed, checked, then approved.** Every region is placed by reading the page, anchored to something countable (the line number, the first and last row of the household, the column headers), with the words it should contain in `transcription`. It is crop checked with `tools/check-highlights.py`, and the contact sheet goes in the PR. It is drawn only once the owner has marked it `verified` with `verifiedBy` and `method`. A region that cannot be placed with certainty is left out and noted. No box is better than a wrong box.

**People.** A region that marks a person names them in `supports.personId`. No region is added on a record about a living person.
<!-- the rule: end -->

What each of them means in practice:

- **Regions or a reason.** The reason is for a record where a box would add nothing: a certificate with one entry, a letter, a memorial card. `recordType` may say what kind of record it is where the engine's guess is wrong ([the data format](data-format.md)). The build's highlights report (above) is the list of what is still to do; `python3 build/media.py --site <site>` prints it on its own.
- **The evidence, never the page.** The size cap is 85% of the picture (`media.highlightMaxArea`); more than eight regions on one picture is a warning too, because a wall of boxes marks nothing.
- **Clean file.** Every document image is stored as the clean, unmarked original, so the Highlights button can always show the document without the red lines. The file is never recompressed, overwritten or marked. A researcher who only has a marked copy must fetch the clean original. If that is impossible, the picture stays flagged as baked and the build lists it as needing a clean original; the viewer shows it with the Highlights button switched off and a note. A new painted image, one that was not already on the site's merge base, is a warning ("new painted image, clean original required"), never an error. A file that only has such a word in its name can say `"bakedHighlight": false`.
- **Only verified highlights are drawn.** `unchecked` and `disputed` draw nothing. A highlight is `verified` when a person has looked at the region on the page and agrees it shows what the label says; `verifiedBy` says who and `method` how ("read against the page", "compared with the index"). A new region arrives `unchecked`. The one exception is a region recovered exactly from a marked copy the site already published (`tools/regions-from-baked.py`, below): the owner approved that box when the marked copy went live, so it may arrive `verified` with `"method": "recovered-from-published-marked-copy"` and the owner as `verifiedBy`. A box round the whole page is never recovered.
- **Left out and noted.** What could not be placed is said in the asset's `highlightNote`, a highlight's `note` or the research notes, never guessed.
- **Never on an ordinary photograph** with no documentary evidence. A photograph's type is `photo`; it has no regions and needs no reason.
- **Living people.** No region is added on a record about a living person, and the build warns when one is. As a second safeguard, a highlight that supports a living or hidden person is never drawn, whatever its verification. Their name may appear in the people list, as on the tree; nothing else.

**The Highlights button.** One button floating over the bottom right corner of the picture (engine 2.9.0; before that it sat in the tools at the top), with the word "Highlights" and its state beside it ("On" or "Off"), on a phone too. It is on by default and works at once. The H key does the same, and the change is announced to a screen reader ("Highlights on", "Highlights off"). It is shown only where there is something to turn off: a picture with no regions has no button, and on a baked picture it is switched off with a short note.

The choice is the visitor's, and there is one of it for the whole site. It is kept with the site's other visitor settings (`engine/prefs.js`: the `highlights` value in `localStorage` under `fse-prefs.v1:<path of the site>`, so two sites at one address keep their own), which means it holds across previous and next, across pages and across visits, and the boxes on a picture in an ordinary page follow it too. A site with no Settings page keeps the same value under the same key. `FamilyHighlights` in `engine/media-viewer.js` is the one place that reads and writes it (`on()`, `set()`, `onChange()`); on the page it is the class `fse-hl-off` on `<html>`. Before engine 2.6.0 the choice lasted only for the visit.

![The viewer with highlights on: one household's three rows marked on the sample's made-up census page](images/highlights/after-desktop-on.png)

On a phone the button keeps its word and its state:

![The viewer on a phone with highlights on](images/highlights/after-phone-on.png)

The pictures in `docs/images/highlights/` show the sample's made-up census page before engine 2.6.0 and after it, on a computer and on a phone 390 pixels wide, with highlights on and off.

**The Settings page** has the same choice, "Highlights on records: On / Off" under Appearance ([settings](settings.md)), on a site that draws at least one highlight. It is the same value, so the button and the page never disagree.

**The owner's switch.** `"media": { "highlights": false }` in `site.config.json` switches every highlight off for the site: no region is drawn in the viewer, on a picture in a page or on an occupation's evidence; there is no Highlights button and no row on the Settings page; and the build prints one note instead of the highlights report and does not warn about documents without regions. The findings of a record stay in "About this item" as words, and choosing one still goes to the passage. A picture with boxes in its pixels still says so. Missing or `true` is the default: highlights are drawn, and each visitor chooses for themselves. The owner's `/admin/` page has no control for it yet.

**The box on an occupation's evidence** (`image.highlight`, [occupations](occupations.md)) follows all of this: the same look, the same size cap, the visitor's same choice and the owner's same switch.

**Where a box is drawn, and where it never is.** A region is drawn in two places: in the viewer, and over the record where a page shows it whole (the asset's own `file`, not cropped). Everywhere else the picture is clean:

- **Thumbnails.** The viewer's filmstrip, the Discovery Timeline's thumbs, the family tree's cards, portraits and galleries, story cards, and every picture in a panel of the map (a place's picture, an event's record crops, the then-and-now picture). They all still open the viewer, where the boxes are.
- **The source preview**, its card and its drawer, and the picture on an occupation's evidence (which has its own box from `people.json`, nothing from the asset table).
- **A picture that is not the asset's own file**: its `thumb`, or another copy of it. A region is a fraction of the clean file and would mark the wrong words on anything else.
- **A picture the page crops or letterboxes** (`object-fit`, a fixed height): the overlay is hidden whenever the picture's shape on the page is not the shape of the file.
- **Anything inside an element a site marks `data-mv-clean`**, for a layout of its own where a box is not wanted.
- **"Open the full scan"** and "Open the original record" are links to the file and to the archive. Nothing is ever drawn into a file, so there is nothing to keep off them.
- **Print.** A printed page has no boxes.
- **Previews made from a picture** (a link preview, a card image) use the file, so they are clean for the same reason. Nothing in the engine renders a picture with its regions into a new image, and nothing may.

`tests/check-media.js` holds each of these.

**The look.** `media.highlightStyle` in `site.config.json` chooses it: `"marker"` (the default) is a red line with a soft yellow tint, the way a researcher marks a photocopy; `"gold"` is the antique gold the engine drew before. Either way the tint is light enough to read the words through, the chosen region has a thicker line, the line stays the same thickness at every zoom, and two regions that lie over each other are drawn as lines only, so their tints never pile up. A heritage style may give its own two colours by setting `--mv-hl-line` and `--mv-hl-fill` on `:root`; they win over both looks, in the viewer and on the page.

## The handoff: what Stuart prepares for each new record

Locating regions (reading the handwriting, the layout, OCR) is not done in the browser or in the build. It is part of preparing the asset, done by the research bot in the family's own site repository. For each new record Stuart produces:

1. **The clean image** (`file`), as fetched, never marked up, and a thumbnail (`thumb`). A PDF (`pdf`) where the archive gives one.
2. **The transcription** (as written) and, for a record in another language, **the translation**.
3. **`personIds`** for everyone the record names who is on the tree, and **`sourceIds`** for its citation in `sources.json`.
4. **What it shows, what it establishes, and why it matters**, in words he can defend from the record itself.
5. **Regions or a reason**, in the record's entry in `data/assets.json`. Either the regions: a `rect` or `polygon` for each line, entry or field the site cites from the record, each anchored to something countable on the page (the line number, the first and last row of the household, the column headers), each with the words it should contain in `transcription`, the person it marks in `supports.personId`, `"verification": "unchecked"` and `"locatedBy": "stuart"`. Or, for a record with one entry or one where the whole page is the evidence, `"highlightsNeeded": false` with a short `highlightNote` saying why. Never a box round the page, and no region on a record about a living person.
6. **The crop check**: `python3 tools/check-highlights.py --site .`, with every row of the contact sheet read against its words, and the sheet attached to the pull request. The owner checks each region against the page and marks it `verified` with `verifiedBy` and `method`; only then is it drawn.
7. **What he could not place**, noted, and left out of `highlights`. No box is better than a wrong box.

A record that arrives with neither regions nor a reason is not an error: the build lists it in the highlights report, by kind of record, until it has one or the other.

### The tools

Three scripts in `tools/` help with the regions. They are for the researcher, in the family's own site repository. None of them edits a picture or a data file, none of them marks anything verified by its own judgment, and what they write is never published (the build leaves out `highlights.suggestions.json`, `highlights.check.html` and any `*.regions.json`). Two of them open pictures and need Pillow, which the site build does not:

```sh
python3 -m pip install pillow
```

**Recover the boxes of a marked copy.** When a record's picture has its boxes painted in (a baked file) and the clean original of the same capture exists at the same pixel size, the boxes do not have to be placed again by eye:

```sh
python3 path/to/engine/tools/regions-from-baked.py --baked images/records/page-highlighted.jpg --clean images/records/page.jpg --out page.regions.json
python3 path/to/engine/tools/regions-from-baked.py --baked images/records/page-highlighted.jpg --clean images/records/page.jpg --out page.regions.json --verified-by "The owner's name"
```

It compares the two pictures and writes each painted box as a region in fractions of the clean file. Without `--verified-by` the regions are `unchecked`, like any new region. With it they are `verified` with `"method": "recovered-from-published-marked-copy"`: the one case where a region may arrive verified, because the box was already on the published site in exactly this place. `label`, `transcription` and `supports.personId` are left for the researcher to fill in. It refuses, and says why, when the two pictures are not the same size, when they do not differ or differ all over (another scan, another crop, a re-processed copy), and when the difference is not box shaped. A box that covers 85% of the page or more is never recovered. It exits 0 when it recovered at least one box and 2 when it refused.

**Check every region against its words.** Before a pull request that adds or changes regions:

```sh
python3 path/to/engine/tools/check-highlights.py --site . --out highlights.check.html
python3 path/to/engine/tools/check-highlights.py --site . --asset census-1881-leeds --out highlights.check.html
python3 path/to/engine/tools/check-highlights.py --site . --regions page.regions.json --out highlights.check.html
python3 path/to/engine/tools/check-highlights.py --site . --ocr --out highlights.check.html
```

It crops each region out of its clean picture, with one line of the page above and below and the band of column headings when it finds one, and writes a single HTML contact sheet: the crop with the region outlined (on the crop, never on the site's picture), the words it should contain (`transcription`), the person it supports (by id), the region's id and the share of the picture it covers. It flags a region that is not usable or over the size cap, one with no transcription, and one that marks a person without `supports.personId`. A region that supports a living person, or one the tree does not show, is listed by id with no crop and no words, because the sheet is shared in a pull request. `--regions` checks the output of the recovery tool before it is in the data. `--ocr` adds a second opinion from `tesseract` when it is installed: it can cross-check printed text, it cannot read handwriting, and it never places or moves a box. The script reports and never decides: its exit code is always 0, and the owner reads the sheet. Attach the sheet to the pull request.

**Suggestions.** `tools/suggest-highlights.py --site <site>` lists, for each document, the people to look for, and when OCR (`tesseract`) is installed it suggests a box where a surname appears. The surname is matched loosely, as the contact sheet's OCR is: upper and lower case are the same, accents are folded, and a name of five letters or more may be a letter out (one of nine or more, two). It writes `highlights.suggestions.json` only (never published), marks every suggestion `unchecked`, skips living people, photographs, baked pictures and records flagged `"highlightsNeeded": false`, and never edits a data file. Without OCR it suggests no boxes.

## For other scripts

```js
FamilyMediaViewer.open(items, index, { opener, label })   // items: { file, thumb, title, ... } (see the top of media-viewer.js)
FamilyMediaViewer.close()
FamilyMediaViewer.isOpen()
FamilyMediaViewer.asset(path)     // a promise of the asset the build made for a file, or null
```

`engine/records.js` keeps the `a.record-link` contract (the link's `href` is the full picture, the `img` inside is the thumbnail). On a site with the viewer on, the viewer takes the click; on any other site `records.js` opens its plain lightbox as before.

## Files and tests

`build/media.py` (the table, the checks, what the browser gets), `engine/media-selectors.json` (the one list), `engine/media-viewer.js` and `.css`, `schema/family-data.schema.json` (`asset`, `highlight`, `assetsFile`), `tools/suggest-highlights.py`.

- `python3 tests/test_highlight_tools.py`: the recovery tool on a made-up pair of pictures (the boxes come back where they were painted, and each case it must refuse), the contact sheet, the looser name match, and the sample's census page. The tests that open a picture need Pillow and are skipped without it.
- `python3 tests/test_media.py`: the table, the checks, the size cap, the new asset fields, what is published, privacy, the highlights report, the suggestion tool, the words, and off means unchanged.
- `node tests/check-media.js`: the viewer from the tree, the map, the timeline, a Markdown story and a page of the site's own; highlights, the toggle, alignment at 1, 2 and 4 times and after a pan, zoom at the pointer, the pan limit, previous and next, the keys, a swipe, the panel, Escape, a phone, less motion, German, a living person; the Highlights choice kept across previous and next, a reload, another page and another tab, the H key, the button's words on a phone, the marker and gold looks, a heritage style's own colours, regions that overlap, the row on the Settings page, a site with highlights switched off, and that a thumbnail, a crop and a printed page never carry a box. Made-up data only (`tests/media_fixtures.py`).
- `DIST=path node tests/check-archival-wiring.js`: every archival picture on a built site is wired (fails otherwise), and the ones that need data are listed. Without `DIST` it checks the made-up site.
