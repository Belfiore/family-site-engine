# The Photos page

Optional, off unless a site turns it on. Every picture on the site on one page (`photos.html`): photographs, documents and newspaper cuttings, under the names of the people in them, in rows that keep their true shape, with a search at the top. A button turns the page into a timeline of the same pictures. A site that leaves it off builds exactly as before, and none of its files are sent.

```json
"media": { "viewer": true },
"pages": { "photos": true },
"nav": [ { "href": "photos.html", "label": "Photos", "label_de": "Fotos" } ]
```

It opens pictures in the [archival viewer](archival-media.md), so `media.viewer` has to be on; the build stops with a message when it is not. Without an entry in `nav` the page is added at the end of the bar.

| Setting in `pages.photos` | |
| --- | --- |
| `enabled`, `file`, `title`, `heading`, `description`, `stylesheets` | As on every [engine page](site-config.md#pages). `title_de`, `heading_de` and `description_de` for German. |
| `exclude` | Pictures to leave out: file paths, with `*` for any letters (`"images/home/*"`). |
| `documents` | Documents of many pages: `[{ "match": ["images/notebook/*"], "title": "The mill notebook", "title_de": "...", "date": "1888" }]`. |
| `same` | The same picture under names nothing connects: `[["images/a.jpg", "images/b.jpg"]]`. The first keeps its place, the words of the others are added to it. |

## Which pictures

1. The [asset table](archival-media.md#dataassetsjson): what the people, the sources and `data/assets.json` say, as the browser may see it. The privacy rules have already been applied: a living person is a name and nothing else, a person in a hidden region is not there, and with `privacy.hideLiving` a living person's pictures are not there at all.
2. Pictures shown on the site's published pages, with the alt text and the caption the page gives them.
3. Records shown with an event on the family map.

One picture, one tile. A thumbnail, an original scan, a crop and a highlighted copy (`X-crop`, `X-highlighted` beside `X`), two files with the same bytes, and the files of one `same` list are one picture. The clean whole page is the one shown; the links and words of the others still find it. Files named `X-p1`, `X-p2` are one document with a page count, and so are the files of an entry in `documents`, except one that is tied to a person or a source, which keeps a tile of its own.

Left out: files nothing shows, thumbnails, files in a folder named `review`, `check`, `tests`, `docs` or the like, pages that are not published, pictures shown only with a person the site does not show, PDFs, and whatever `exclude` names. **The build prints what it left out and what it put together**, so read that part of the log after turning the page on.

## People and Timeline

The page opens by **People**: everyone who is on a picture, by family name and then by age, with their years and how many pictures they have. A picture of two people is under both. Pictures tied to nobody come last, under "Other pictures". "All people" opens the whole list of names, and the row beside it goes to a family.

A picture is somebody's when the data says so: it is in their `media`, in an asset's `personIds`, on their record or event. A name in a title is not enough, because two people can have the same one. The build says how many pictures are tied to nobody; to put one under a person, give it `personIds` in `data/assets.json`. A living person's heading is the name alone.

**Timeline** has every picture once, by decade, the undated last. When no picture on the site has a person, the page is the timeline and there is nothing to turn.

A name typed in the search shows that person's pictures, and not everyone they were pictured with.

## The year

A picture is dated by, in this order: its own date in the data, a file name that starts with a year, one year clearly written in its title or file name, the date of the map event it is shown with, the date of its source. A number after "page", "act" or "image", a birth or death year, a decade, two years, and a date from 2020 on (when papers were gathered for the site) are not its year. Nothing is guessed: everything else is under "Undated" in the timeline, and after the dated ones under a person. To date a picture, give it a `date` in `data/assets.json`.

## Search, keys and links

Every typed word has to match, as the beginning of a word, whatever its case or accents, in English or German: titles, captions, alt text, descriptions, transcriptions, translations, people and every other name they had, sources, places and years. Names are also matched the way the Research Archive matches them (`engine/archive-search.js`), so a small slip still finds the family.

| Key | |
| --- | --- |
| Left, right, up, down | The next picture, or the row above or below |
| Enter or Space | Open it |
| `/` | Go to the search |
| Escape | Clear the search; in the viewer, close it |

The address keeps the view: `#q=leeds&kind=document`, `#person=<person id>`, `#view=timeline`, `#photo=<picture id>` and `&page=4` in a document. Back closes the viewer. A picture's id is its id in the asset table, so a link keeps working as long as the asset keeps its id. The id of a `documents` entry is made from its title.

## Thumbnails

The page shows small files only. The build warns when a picture has none, or one that is a crop or heavy. To make the missing ones:

```sh
python3 -m pip install pillow
python3 tools/make-thumbs.py --site path/to/site --dry-run
python3 tools/make-thumbs.py --site path/to/site
```

It writes `thumbs/<name>.jpg` beside the picture, 480 pixels on the long edge, and notes it under `thumbs` in `data/assets.json`. An original is only read, a file that is there is never written over, and a second run makes nothing. Only this page reads `thumbs`; the rest of the site does not change. A thumbnail named by a person's `media` or by an asset is used when it has the picture's shape.

## How it is made

`build/photos.py` chooses the pictures and writes the page and `photos-index.json`, the words to search, loaded once. `engine/photos.js` does the search, the keys and the links and hands the viewer the pictures on show, in their order; there is no second viewer. `engine/photos.css` uses the theme's variables only. Pictures load as they are neared, their size is in the page so nothing moves, and groups off the screen are not laid out.

Checks: `python3 tests/test_photos.py` and `node tests/check-photos.js`, on made-up data (`tests/photos_fixtures.py`).
