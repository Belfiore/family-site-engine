# Archival media: follow-ups (proposals)

Two things the engine cannot do by itself, written down for the maintainer and the research bot (Stuart). Nothing here changes a site; each site repository stays as it is until its own owner acts.

## Crosby: the records column

On Crosby's branch pages each `section.with-record` has the story on the left and every record for it stacked on the right. A section with five records is far taller on the right than the words on the left, so the page has long empty space beside the narrative. That is the site's own `styles.css`, not the engine.

The proposal is [`proposals/crosby-with-record.patch`](proposals/crosby-with-record.patch), for Crosby's `styles.css` only. On a screen 800 pixels wide or more, the first record keeps the full width of the column and the others sit two to a row, cropped from the top, with their captions held to three lines. Every record still opens whole, with its full caption, in the engine's viewer. Phones are unchanged. It applies cleanly to Crosby's `main` (`git apply --check`).

**Brief for Crosby's bot.** Apply the patch on a branch of `Belfiore/crosby-heritage`, build the site with the engine (`build/build_site.py --site . --out /tmp/crosby`), check the six branch pages at 1440, 1024 and 800 pixels for the empty space beside the story and at 390 pixels for no change, run the site's own tests with `DIST`, and open a pull request with before and after screenshots. Do not change the pages or the images.

## Images with boxes in their pixels

These files have their highlight boxes drawn into the pixels (the build marks every file whose name contains `highlight`; the table counts what the data attaches, which is more than the pages show). The viewer shows them as they are, with the Highlights toggle switched off and a note. To give a record overlay highlights, Stuart needs the clean page:

1. Fetch the clean page again from the record's own source, as a new file (`...-clean.jpg` or the page name without `-highlighted`). Never overwrite or edit the baked file; it stays until the clean one is live.
2. Point the media entry (and the asset in `data/assets.json`) at the clean file; keep the baked file as `original` only if the owner wants it kept.
3. Locate each region on the clean page by reading it, write it to `highlights` with `"verification": "unchecked"` and `"locatedBy": "stuart"`, and list it for the owner, who checks it against the page and marks it `verified` with `verifiedBy` and `method`.
4. A record that is only on a subscription site is not bought. Look for a free copy (FamilySearch, the archive itself); if there is none, leave the baked image as it is and say so.

Order: the records attached to the most people on the tree first, then by file name. The region to locate is the entry the baked box marks today: the line or lines of the person or people in the "People on the tree" count.

| Site | Baked files in the data | Free to fetch again | On a subscription site (find a free copy, never pay) | No address recorded |
| --- | --- | --- | --- | --- |
| Crosby | 45 | 22 | 22 | 1 |
| Vigliotti | 34 | 14 | 18 | 2 |
| Belfiore & Circelli | 1 | 0 | 0 | 1 |

The list file by file, in order, with each record's citation and where to fetch it, is kept outside this repository: its file names and citations carry people's names, and some of the people in the most recent records may be living (rule 3). The maintainer has it; Stuart works from the site's own `sources.json`, which holds the same citations and addresses.

## Other things the audit found (not engine work)

- **Kohlmann, `weickert-eifler.html`:** one picture is 940 pixels wide on a phone and the page scrolls sideways (550 pixels at 390). It is the same on the current release; the fix is in the site's own styles (`max-width: 100%` on that picture).
- **FitzMaurice, the tree test:** `tests/verify-canvas.js` reports one person's card as 37 pixels tall where 25 are allowed, on the current release too. The site has a branch for it (`fix/eileen-card-overflow`).
