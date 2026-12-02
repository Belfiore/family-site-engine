# Archival media: audit

Every place an archival image (a census page, a certificate, a passenger list, a clipping, a letter, a map, a portrait) is drawn today, on the five sites and in the engine. Built on 2 December 2026 from the site repositories at their `main`, by reading every HTML page with a script and by building each site with the engine at 1.10.1. This page is the evidence for the design in [archival media](archival-media.md); it changes nothing.

## The engine

| Where | How an image is shown today | Viewer |
| --- | --- | --- |
| Family tree, a person's profile (`tree-canvas.js`, `templates/tree.html`) | `person.media[]` as a gallery of buttons | The tree's own lightbox: zoom, pinch, fit, a filmstrip, tabs for transcription, translation and summary. No previous or next buttons, no count, no highlights, and the picture can be dragged out of view |
| Family map, a pin's panel and a step of a journey (`map-ui.js`, `map-steps.js`) | `a.record-link` around a picture from `media` or a voyage's `recordCrops` | `records.js`: one picture, no zoom, any click closes |
| Discovery Timeline (`timeline_page.py`) | `a.record-link.tl-thumb-link` on a find with a picture | `records.js` |
| Occupations (`occupations.js`) | The evidence panel, with `image.highlight` boxes from the data | Its own panel. The only highlight data in the engine |
| Sources (`source-preview.js`) | A hover card and a drawer for `sources.json` `file` or `url` | Its own drawer |
| Markdown stories (`markdown.py`) | `<img>` in the story text | None. No site has a Markdown story yet |
| Research Archive (`records_page.py`) | Text only, no pictures | None |

## The five sites

The table counts `<img>` elements in each site's own pages, leaving out the navigation bar. "Pattern" is the nearest archival container around the image. "Matches data" counts images whose path is a `file`, `thumb` or `original` in `people.json` media, a `file` in `sources.json`, an occupation evidence image or a voyage crop. "Baked highlight" counts files whose name contains `highlight`: the boxes are drawn into the pixels.

| Site | Page | Pattern | Images | Files | Linked | Baked highlight | Matches data | Over 2 MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Belfiore & Circelli | golfing-brothers.html | `.document-image` | 21 | 19 | no 21 | 0 | 21 | 4 |
| Belfiore & Circelli | immigration.html | `.document-image` | 23 | 23 | no 23 | 1 | 20 | 0 |
| Belfiore & Circelli | index.html | `.document-image` | 16 | 16 | no 16 | 1 | 16 | 3 |
| Belfiore & Circelli | research.html | `.document-image` | 93 | 93 | no 5, to image 88 | 0 | 79 | 3 |
| FitzMaurice & Andrews | andrews-roots.html | `a.record-link` | 36 | 36 | to image 36 | 0 | 0 | 0 |
| FitzMaurice & Andrews | bennett.html | `a.record-link` | 5 | 5 | to image 5 | 0 | 0 | 0 |
| FitzMaurice & Andrews | cousins.html | `a.record-link` | 14 | 14 | to image 14 | 0 | 1 | 0 |
| FitzMaurice & Andrews | falcke.html | `a.record-link` | 44 | 44 | to image 44 | 0 | 1 | 0 |
| FitzMaurice & Andrews | family-crest.html | none of the patterns | 11 | 11 | no 11 | 0 | 4 | 4 |
| FitzMaurice & Andrews | family-crest.html | `a.record-link` | 4 | 2 | to image 4 | 0 | 4 | 4 |
| FitzMaurice & Andrews | family-tree-classic.html | none of the patterns | 1 | 1 | no 1 | 0 | 0 | 0 |
| FitzMaurice & Andrews | index.html | none of the patterns | 26 | 25 | no 26 | 0 | 17 | 8 |
| FitzMaurice & Andrews | index.html | `a.record-link` | 1 | 1 | to image 1 | 0 | 0 | 0 |
| FitzMaurice & Andrews | quarry.html | `a.record-link` | 12 | 12 | to image 12 | 0 | 1 | 0 |
| FitzMaurice & Andrews | reg-sisters.html | `a.record-link` | 19 | 19 | to image 19 | 0 | 3 | 0 |
| FitzMaurice & Andrews | research-notes.html | `a.record-link` | 215 | 215 | to image 215 | 0 | 14 | 0 |
| FitzMaurice & Andrews | ron-egypt.html | none of the patterns | 25 | 22 | no 25 | 0 | 12 | 11 |
| FitzMaurice & Andrews | wedding.html | none of the patterns | 2 | 2 | no 2 | 0 | 1 | 0 |
| FitzMaurice & Andrews | wedding.html | `.gallery-link` | 10 | 10 | to image 10 | 0 | 10 | 9 |
| Kohlmann | index.html | none of the patterns | 13 | 11 | no 13 | 0 | 9 | 2 |
| Kohlmann | weickert-eifler.html | none of the patterns | 1 | 1 | no 1 | 0 | 1 | 0 |
| Kohlmann | weickert-eifler.html | `.document-image` | 6 | 6 | no 6 | 0 | 5 | 2 |
| Vigliotti | family-stories.html | none of the patterns | 4 | 4 | to page 4 | 0 | 1 | 0 |
| Vigliotti | immigration.html | `figure.figure` | 13 | 13 | no 8, to image 5 | 2 | 2 | 0 |
| Vigliotti | story-four-sons.html | `figure.figure` | 3 | 3 | no 2, to image 1 | 2 | 2 | 0 |
| Vigliotti | story-hudson.html | `figure.figure` | 11 | 11 | no 9, to image 2 | 2 | 8 | 0 |
| Vigliotti | story-name-on-the-stone.html | `figure.figure` | 6 | 6 | no 5, to image 1 | 3 | 2 | 0 |
| Crosby | crosby.html | `figure.record` | 11 | 11 | external 11 | 11 | 8 | 2 |
| Crosby | farr.html | `figure.record` | 11 | 11 | external 11 | 11 | 11 | 1 |
| Crosby | magwire.html | `figure.record` | 11 | 11 | external 11 | 11 | 11 | 1 |
| Crosby | pratt.html | `figure.record` | 6 | 6 | external 6 | 6 | 6 | 0 |
| Crosby | richardson.html | `figure.record` | 3 | 3 | external 2, no 1 | 3 | 3 | 0 |
| Crosby | spaulding.html | `figure.record` | 2 | 2 | external 2 | 2 | 2 | 0 |

### What the table shows

- **Belfiore & Circelli.** Every record sits in `div.document-image` with no link (immigration, golfing brothers, the home page), except on `research.html`, where 88 of 93 link to the image itself. One baked image (`michele-salvatore-ship-list-highlighted.png`). Ten of the images on the pages are over 2 MB; the largest scan is 3.8 MB.
- **FitzMaurice & Andrews.** Records are `a.record-link` (350 across eight pages, 215 on `research-notes.html` alone), so `records.js` already catches them on pages that load it. The wedding album is `.gallery-link`. The home page, `ron-egypt.html` and `family-crest.html` show 65 pictures in no pattern at all; 34 of them are in `people.json` media, so the asset table finds them by path. The rest are the home page's tiles (`photos/home/*.jpg`), heraldry SVGs and historical context photographs: decorative or not the family's evidence. 21 media files are over 2 MB, up to 4.3 MB.
- **Kohlmann.** Six records in `div.document-image` on `weickert-eifler.html`; thirteen on the home page in no pattern, nine of them in media. The largest scan is 6.7 MB.
- **Vigliotti.** `figure.figure` on `immigration.html` and the three story pages; some link to the image, the SVG maps link to themselves. Nine of the 33 are baked highlight files. `family-stories.html` has four thumbnails linking to story pages: links to pages, not records.
- **Crosby.** `figure.record > a[href]` on six branch pages. 43 of the 44 go to an outside archive, so a click leaves the site. All 44 are baked highlight files (`*-highlighted.jpg`). 44 of the 81 media files in `people.json` are highlighted files; the matching `*-zoom.jpg` files are crops at other sizes, not clean pages.

### The data behind them

| Site | Media entries | Distinct files | Photo / document / clipping / map | With a transcription | Baked | `sources.json` with a file / a url | Voyage crops | Over 2 MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Belfiore & Circelli | 210 | 127 | 12 / 184 / 13 / 1 | 21 | 1 | 117 / 152 | 0 | 3 |
| FitzMaurice & Andrews | 92 | 64 | 74 / 14 / 4 / 0 | 39 | 0 | 40 / 93 | 0 | 21 |
| Kohlmann | 64 | 50 | 1 / 63 / 0 / 0 | 0 | 0 | 22 / 49 | 0 | 2 |
| Vigliotti | 29 | 23 | 1 / 28 / 0 / 0 | 0 | 17 | 35 / 68 | 0 | 0 |
| Crosby | 98 | 81 | 0 / 98 / 0 / 0 | 0 | 44 | 32 / 87 | 0 | 5 |

No site has a `data/assets.json`, an occupation evidence image or a highlight region in data. Every highlight shown today is baked into pixels. The same file is attached to several people on every site (Crosby: 98 entries, 81 files), so the asset table must be keyed by file.

## Open design questions

1. **Clean pages for baked images.** 80 baked files in the data (Crosby 45, Vigliotti 34, Belfiore 1; the pages show 54 of them) cannot carry overlay highlights until a clean page is fetched. Until then the viewer shows them as they are, with the Highlights toggle switched off and a note. Re-fetching is research work for Stuart; see [the follow-ups](archival-media-followups.md).
2. **Very large scans.** The biggest files are 8.2 MB (Crosby), 6.7 MB (Kohlmann) and 4.3 MB (FitzMaurice). They load only when opened, with the thumbnail shown first. Tiles are not built; if a scan proves too slow on a phone, the proposal is to add a `display` copy (a 3000 pixel JPEG) beside the original, never to replace it.
3. **Pictures with no pattern and no data.** FitzMaurice's home page tiles and `ron-egypt.html`'s historical photographs are not the family's evidence. The rule leaves them alone unless a page marks them `data-archival` or the data lists them.
4. **External links on Crosby.** A plain click opens the viewer; the outside archive becomes "Open the original record" in the panel and stays in the caption. A modifier or middle click still goes to the archive.
5. **FitzMaurice's `build-site.yml@v1.2.0`.** The site's workflow is pinned to an old tag; the viewer is engine code reached through the channel, so it needs no workflow change.
6. **Default on.** The first release keeps `media.viewer` off. Turning it on for every site waits for the maintainer.
