# The family map

The family map (`pages.map`, usually `map.html`) shows where the family was born, lived, married, worked, sailed, died and was buried, on a map, in a timeline and in a list. Everything it shows comes from the site's three data files, so new research appears on the map the next time the site is built. A site turns the map on with `pages.map`, needs `data/places.json`, and sets it up in `map` in [the settings](site-config.md).

## The files

| File | What it does |
| --- | --- |
| `templates/map.html` | The page: header, mode switcher, map stage, key, panels, timeline dock, Street View overlay, list and tray |
| `engine/map.css` | The map's styling |
| `engine/vendor/maplibre-gl-5.24.1/` | MapLibre GL JS, pinned and shipped with the engine so the page never depends on a CDN |
| `engine/map-glyphs.js` | `FM.glyph(type)`: the line symbols for each kind of event |
| `engine/map-data.js` | `FM.data`: loads the data files and builds the event index. Date rules, sentences, branches, hidden regions |
| `engine/map-player.js` | `FM.Player` (the step player), `FM.Camera` (camera movement) and `FM.geo` |
| `engine/map-ui.js` | Explore mode and everything shared: map styles, markers, peek, panels, key and filters, person search, Street View, list and tray, URL state, modes and keys |
| `engine/kinship.js` | `FamilyKinship`: how two people are related, in words. The only place that works it out; the family tree page and the map both ask it |
| `engine/map-viewpoint.js` | `FM.rel`: the map's "Relationships to" choice and the words it adds next to names |
| `engine/source-preview.js`, `source-preview.css` | The source title link, its preview card and its drawer (see [source preview](source-preview.md)) |
| `engine/map-steps.js` | `FM.eventCard` and `FM.stepStage`, shared by Timeline now and a guided tour later. A card's picture always says what it is: under it ("The record: The 1881 census", the source's own title when it names the record), in its alt, and in the viewer's "About this item" (what it shows, who, when, where, the source) |
| `engine/map-timeline.js` | Timeline mode |
| `engine/map-follow.js`, `map-follow.css` | The follow bar, its family tree overlay and its phone sheet. Sent only to a site with `map.followBar` on (see [the follow bar](#the-follow-bar)) |
| `engine/map-styles/` | `atlas.json` (the engine's own style over OpenFreeMap tiles) and `fallback.json` with its GeoJSON (a plain map from the engine's own files, used when the tiles do not load) |
| `engine/fonts/` | Cormorant Garamond glyphs for map labels |

Scripts load in this order, and each one only uses what loaded before it: the site settings, MapLibre, `records.js` (the lightbox), `map-glyphs.js`, `map-data.js`, `kinship.js`, `map-player.js`, `map-viewpoint.js`, `source-preview.js`, then `historic-maps.js` only when historic maps are on, then `map-ui.js`, `map-steps.js`, `map-timeline.js`, and last, only with `map.followBar`, `map-follow.js`.

## The event index

`FM.data.build()` turns the three files into one list of events. Every marker, card, list row and timeline beat is drawn from it.

- An event in `places.json` that mirrors a fact in `people.json` (its `factRef`) takes its date, wording and confidence from `people.json`, so the map never says more than the tree.
- An event that only a page records (`factRef` empty) comes from `places.json` as written.
- Any placed fact in `people.json` that `places.json` does not list yet is added by itself.
- Voyages come from each person's `voyages`.
- A sentence from a person's timeline is borrowed when it fits the event.
- A dated fact with no place yet goes to the "Not yet on the map" tray. While `places.json` has no places at all, a dated fact that already names a place waits there too, until that place is in the file. A site that already has places keeps the old rule: a place id the file does not know is left off the map.
- People in the tree's hidden regions are left out, except suspected relatives.

Living people are on the map like anyone else, with whatever their record holds.

Dates: an exact day or month is kept as it is; a season becomes its quarter; "about", "probably" and "likely" mark a date as approximate; ranges and decades keep both ends. The timeline plays an approximate or ranged date at its earliest possible point and lights its range bar while the playhead is inside it.

## A map with no places yet

A site can turn the map on before its places are collected, with `{ "places": [] }` in `places.json`. The map then opens on the home region with a short note in the site's own words (`map.emptyNote`, default "No places are on the map yet.", or `emptyNote_de` when German is chosen), keeps the key and the "Not yet on the map" list, and leaves out the years, Timeline, "View as list" and the person search, which have nothing to work on. A link that asks for Timeline, a place or a person opens plain Explore. If the map tiles fail to load, the usual line that the family's places are all here is left off, since there are none yet. A person whose facts already name a place (`placeId`) is fine: the build warns once that `places.json` does not have those places yet, and the dated facts wait in "Not yet on the map". A site that already has places is drawn as before, with no note.

## Drawing places

Each place's `drawAs`:

- `pin`: a known address or building; a teardrop pin, which can open Street View;
- `halo`: a place known only roughly; a dashed pin, with a soft circle of uncertainty while it is in focus;
- `area`: a district, parish, county or country; a dashed pin in the middle, with a dashed circle while in focus.

Every marker is named by who and what ("Arthur Hartley's birth"). Markers cluster in screen space and are ordered by first date, so Tab walks the family's places in date order. Places outside `map.home` are counted on the "Beyond" chip.

## Map styles

- **Today** (default): OpenFreeMap's Liberty style.
- **Atlas**: `atlas.json` over OpenFreeMap vector tiles, with Cormorant labels.
- **Then**: historic maps, when `map.historicMaps` is `uk-os` or `vintage` (the same switch; `uk-os` is the original name). The sheet is chosen from the place, and only where one actually covers it. Great Britain uses the National Library of Scotland's Ordnance Survey maps through MapTiler, the edition chosen by year. Ireland uses Bartholomew's quarter-inch map of 1940, also through MapTiler. The United States uses USGS historical topographic maps, which need no key. A sheet from 1890 to 1910 is preferred, the one closest to 1900. When that window has none, the oldest historical sheet for the place is used and its year is shown. Then stays off only when that service has no historical sheet. Italy, Canada and anywhere else with no vintage sheet keep Then off: a modern map is never shown as an old one. Great Britain and Ireland need `map.maptilerKey`.
- **Satellite**: MapTiler's aerial photographs under Today or Atlas, with `map.maptilerKey`.
- If the tiles fail or take more than eight seconds, the page switches to the fallback map and says so.

## Filters

- **Family**: Everyone, or the families in `map.families`, back a chosen number of generations, with or without brothers and sisters. The URL keeps `family`, `gen` and `siblings`.
- The key (kinds of event), the year range and a person with a scope (just them, with partner, parents and children, ancestors, descendants) work on top of the family.

## Modes

A mode is registered with `FM.registerMode(name, { label, enter, leave, urlState, applyState })`. The switcher, the URL and the keyboard read the registry, so a new mode needs no changes elsewhere. A URL naming a mode that is not registered opens Explore.

## The step player

`FM.Player` plays an ordered list of steps and emits `enter`, `transition`, `state` and `end`; a mode decides what to draw. A step:

```json
{
  "id": "soho-1930",
  "places": ["soho"],
  "events": ["pe-soho-married-arthur"],
  "camera": { "center": [-0.1316, 51.5136], "zoom": 16 },
  "card": { "title": "Soho, 7 June 1930", "text": "A short narration for this stop." },
  "dwell": 8000,
  "waitForNext": true
}
```

`camera` and `card` are optional; without a camera, `FM.Camera` frames the step's places for their precision. `FM.stepStage.run(steps)` plays a hand-made list with the shared card, Previous, Next, Finish and Esc. It is all a guided tour needs: a `data/tours.json` of stops in this shape, and a small `map-tour.js` that registers a `tour` mode. Neither is built yet.

## Street View

Every place the map draws must have Street View data. The map draws a place that has coordinates (`lat` and `lng`), whether `drawAs` is `pin`, `halo` or `area`. That place's `streetView` must be an object. The build stops if a drawn place has coordinates but the object is missing or null (`build/validate.py`). A place with no coordinates is not drawn, and may leave `streetView` null.

The object is the viewpoint. When it is added from the pin, before anyone has looked up a panorama, `targetLat` and `targetLng` are the pin's own coordinates, `panoLat`, `panoLng` and `heading` are null, `pitch` is 5, `fov` is 80, and `checked` is false. `checked` stays false until someone has looked at the view.

A place with no Street View says nothing about it: no message, no empty button. (The Then and Today buttons beside it switch the map style, not Street View, so they stay.) A site's `streetViewReason` is for the site's own notes and is not shown. If Google has no imagery, the object stays and the panorama fields stay empty. The page does not announce the gap, and no picture is invented.

Without a key, the Street View button opens Google Maps in a new tab at the place's viewpoint. With `map.googleEmbedKey`, it opens Street View inside the page beside the place's old photograph or record.

No Google imagery is ever saved. `tools/streetview-viewpoints.mjs` writes a `streetView` object for every pin that does not have one, then fills in `panoLat`, `panoLng`, `heading` and `captureDate` from Google's metadata endpoint when a panorama is within range. The key is read from the environment and never written down:

```sh
GOOGLE_STREETVIEW_KEY=... node path/to/engine/tools/streetview-viewpoints.mjs --site . --dry   # shows what would change
GOOGLE_STREETVIEW_KEY=... node path/to/engine/tools/streetview-viewpoints.mjs --site .         # writes data/places.json
```

Every viewpoint stays `checked: false` until someone has looked at the view. See [map keys](map-keys.md) for the keys.

## Rebuilding the fonts and styles

```sh
python3 tools/build-glyphs.py /path/to/cormorant-garamond-ttf-files    # writes engine/fonts/
python3 tools/build-styles.py /path/to/positron.json                   # writes engine/map-styles/
```

## Relationships to

**Follow a person.** Pick a person in the left panel and the map shows only the places of the people in the scope you choose: "Just them", "With spouse", "Parents and children", "All ancestors" or "All descendants". Other people's pins are not drawn. The "Beyond" and "Not yet on the map" chips, the cluster counts and "View as list" count the same set, and every other filter (the family, the key rows, the years, Explore or Timeline) still applies on top. The x clears the person and brings every pin back. With `map.followBar` on, the search, the scopes and the x move out of the left panel into a bar at the bottom of the map: see [the follow bar](#the-follow-bar).

## The follow bar

Following someone through their life is the heart of the map, and in the left panel it is easy to miss. A site that sets `map.followBar` to `true` gets it as the map's front door instead. Off (the default), the page is sent exactly as before.

**On a computer**, a bar floats at the bottom of the map: "Follow someone through their life…", with `/` to start typing and a "Find in family tree" button.

- The list grows upward from the bar. A name that starts with what was typed comes first, with the letters marked, and with nothing typed the last three people followed come first ("Recently followed", kept in the visitor's browser for this site only).
- Once someone is followed, the bar shows who, their years, the scope chips, "Play their life" and an x to stop following. Clicking the name searches again. Closing their panel keeps them followed: the bar holds that, and the x is the one way to stop.
- The bar keeps clear of the key and the panel, and the map's camera leaves room for it, so a pin never sits under it. "Clear filters" in the key clears the filters and keeps the person.
- In Timeline, the same bar floats just above the player, without "Play their life" (the timeline is already playing).
- "View as list" is not shown. It stays for the keyboard: the page's skip link and Tab still reach it, and it appears while it has focus, floating so the page does not move. Until it has focus a pointer does not land on it. A site's own checks that open the list do it the same way, `await page.focus('#listOpen'); await page.keyboard.press('Enter');`: `page.click('#listOpen')` waits for a button that is not shown and times out.

**Find in family tree** opens a large overlay with a simple tree of everyone: drag to move around (it glides on when let go), scroll or pinch to zoom at the pointer, the arrow keys to walk to relatives, and a search that flies to a person and pulses their card. One click follows that person and closes it. Someone with no places yet is shown faded and says so instead of opening an empty map. Esc closes it, Tab stays inside it, and it is laid out while the page is idle, so it opens at once. It does not load the family tree page's own script.

**On a phone** the bar is a pill, "Follow someone's life", between the key's icon and Stuart. It opens a sheet with the search, "Recently followed" and "Start with" (the tree's own person, their parents and grandparents). There is no tree on a phone: the family icon beside a name opens a family walk instead, with their parents, partner and children, each of which opens their family in turn, a back arrow, and "Follow" at the top. Back, a drag down, the x or a tap outside closes the sheet, and only one sheet is open at a time. In Timeline the bar floats above the card under the map and says "Following".

**Timeline, simpler.** With the follow bar on, Timeline is a plain player. Everything it used to offer as an option is set instead:

- No "Options": real pace is off, trails are on, only what has happened so far is shown, and the camera follows. A link that asked for another camera or for the real pace plays the same way.
- The camera stands a little further back than before (0.8 of a zoom level), and when it arrives at a place, that place's card opens on the map by itself. On a phone the card under the map says what is happening instead, and the map stays clear.
- Where the site has old maps (`map.historicMaps`), Timeline switches to "Then" and the old map follows the year where a sheet covers that place. A place with no vintage sheet keeps the ordinary map for that beat. The style chosen before comes back on leaving Timeline. A site with historic maps off stays as it is.
- The key steps aside. The player is one short row: Restart, Previous, Play, Next, the year with "Event 3 of 24" under it, the track and the speed. On a phone it is two rows (Previous, Play, Next and the year; then the track), without Restart, the speed or the map styles.
- A tick's hover is dark words on paper, and opens at once. The current event's tick sits above the playhead, so it can be hovered and picked too.

**One state.** The bar reads and writes the same person and scope as the rest of the map, and the URL still keeps `person` and `scope`, so links, Back and Forward work as before. With `privacy.hideLiving`, living relatives are shown by relationship everywhere in the bar, the overlay and the sheet, as they are on the rest of the map. Every movement is a transform or an opacity, between 120 and 340 milliseconds, and can be interrupted; with reduced motion (the visitor's system setting or the site's own Settings) nothing slides, glides or pulses.

`tests/check-map-follow-bar.js` checks all of this in a browser, on a computer and on a phone.

The key has a "Relationships to" list at the top, the same choice the family tree page has ("Relationships to" in its header). Choose a person and every name on the map is followed by what that person is to the one chosen ("your great-grandaunt"): the name chips in a place's panel, the cards in Timeline mode, the hover card on a pin, the pin's label for screen readers, and "View as list". Choose "No one" and the page is as it was.

- **One calculation.** `engine/kinship.js` works out the words. The tree page and the map call it with the same people (including the tree's rule for hidden regions), so the same pair gets the same words on both pages, in English and in German. Nothing else in the engine works out a relationship. Do not write a second one.
- **One choice.** It is kept as one person id in `localStorage` under `tc_viewpoint`, the key the tree page uses, so a choice made on one page is the choice on the other. A visitor who has said who they are (`visitor.enabled`) overrides it on both pages and is never written over it.
- **Nothing is guessed.** Someone the tree page does not draw (a hidden region, an associate), or whom the data does not connect to the chosen person, gets no words.
- **German.** The words are the tree page's ("Urgroßvater"). The map shows them without "your", because the German possessive has to agree with the grammatical gender of the word, which the engine cannot tell.
- The map's older `map.kinAnchors` labels (close family of named people, in Timeline mode) are a separate setting and are unchanged.

## Sources

Every source with a `file` or a `url` in `data/sources.json` has its title as a link in a place's sources list. Hover over it (after about 300 ms) or tab to it and a card shows the document; click or press Enter and it opens in a drawer from the right (a full-height sheet from the bottom on a phone), with the map exactly where it was. A footnote marker next to a statement scrolls to its source, highlights it and moves focus there. A source with neither a `file` nor a `url` stays plain text. Details, and where else the component could go, are in [source preview](source-preview.md).
