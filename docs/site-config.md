# Site settings: site.config.json

Each site has one settings file, `site.config.json`, at the top of its folder. It says which engine the site takes, what the site is called, which of the engine's pages it has, what is in the navigation bar, and how the tree, the map and Stuart behave for this family. The family itself is in the data files ([the data format](data-format.md)); nothing about how the site looks belongs there.

The settings are checked against `schema/site-config.schema.json` on every build. Pointing an editor at the schema gives completion and checking as you type:

```json
{ "$schema": "https://raw.githubusercontent.com/Belfiore/family-site-engine/main/schema/site-config.schema.json", "schemaVersion": 1 }
```

Only `schemaVersion`, `site` and `nav` are required. Everything else has a default. `sample/site.config.json` uses almost every setting and is the best starting point.

## engine

```json
"engine": { "channel": "stable" }
```

- `channel`: which releases the site takes: `stable` (most sites), `beta` or `canary`. See [releases](releasing.md).
- `version`: pins the site to one engine version (`"1.0.0"`), whatever its channel says. For a site that must not change while something is checked, or to roll one site back. Remove the pin to follow the channel again.

## site

```json
"site": { "name": "Hartley & Moreau", "familyName": "the Hartley and Moreau families", "lang": "en-GB", "description": "..." }
```

- `name`: the short name, used as the logo in the navigation bar and at the end of page titles.
- `familyName`: how Stuart names the family in a sentence ("I look after the records of the Hartley and Moreau families").
- `lang`: the language of the pages.

## pages

The site's home page, and which of the standard pages it has. Every page can be turned on or off from here (or from the [settings page](admin.md) at `/admin/`):

```json
"pages": {
  "home": "index.html",
  "stories": true,
  "tree": { "file": "family-tree.html", "title": "Family Tree Canvas | Hartley & Moreau", "description": "...", "stylesheets": ["styles.css"] },
  "map": "map.html",
  "records": true,
  "discoveries": true,
  "ask": false
}
```

| Page | Made when | What it is |
| --- | --- | --- |
| `home` | always | The site's own home page (a file name, default `index.html`). It cannot be turned off, and `"home": false` is an error. |
| `stories` | not switched off, and the site has a story: a Markdown file in `content/stories/`, or one of its own pages marked `"section": "stories"` in `nav` (or `stories` is `true`) | Family Stories: one page with every story, oldest events first, and a dropdown in the bar. See [Family Stories](stories.md). |
| `tree` | `true`, a file name, or an object | The Family Tree Canvas. |
| `map` | `true`, a file name, or an object | The family map. Needs `data/places.json`. |
| `records` | `true`, or an object | Research Archive: every record in `data/sources.json`, and the open questions on people the site shows. |
| `discoveries` | `true`, or (when `discoveries` is not there) `timeline.enabled` is `true` | The [Discovery Timeline](discovery-timeline.md). |
| `photos` | `true`, or an object. Needs `media.viewer` | Photos: every picture on the site on one page, with a search. See [the Photos page](photos.md). |
| `ask` | `true`, a file name, or an object | Stuart's page. |
| `settings` | always, unless `false` | The visitor's Settings page (`settings.html`) and the gear at the far right of the bar: text size, motion, language, who they are. See [Settings](settings.md). |

Each of these can be `true` (on, with the engine's file name and wording), `false` (off), or an object with `file`, `title`, `description`, `heading`, `stylesheets` and `enabled` (`stories` also takes `lead`, the line under its heading; `photos` takes `exclude`, `documents` and `same`; `settings` takes `file`, `title`, `description`, `avatar` and `enabled`). `tree`, `map` and `ask` can also be a file name, and `null` (or leaving the key out) means the site has no such page. `heading` replaces the engine's heading at the top of the page ("Family Tree Canvas"). `stylesheets` are the site's own stylesheets for that page; without them the page uses `head.stylesheets`. An object with `"enabled": false` is off but keeps its other settings, so switching the page back on brings its title and file name with it.

**A key that is not there.** `photos` is off until a site turns it on. For the three pages that are new (`stories`, `records`, `discoveries`) a missing key means "not switched off", so a site that says nothing gets what it already had: no Stories page until the site has a story, no Research Archive page (every site has sources, and some already have a page for them), and the Discovery Timeline only if `timeline.enabled` is on. For `tree`, `map` and `ask`, a missing key (or `null`) has always meant "this site has no such page", and still does, so a site that did not have a tree does not suddenly get one.

**What turning a page off does.** The page is not built, so its address does not exist. The navigation bar is made without it, on every page. A link to it in a page's own words is shown as plain text, and the build prints a warning naming the page and the link. The engine's own pages leave out every link to it (the tree's "Show on the family map", Stuart's button), Stuart's index does not point to it, and a `sitemap.xml` the site keeps itself loses the entry. A navigation entry that links to a page that was never there (`null`, or a key left out) is still an error, as it was; `false` is the way to say "off, and take the link out".

**The navigation bar adds the new pages by itself.** A page the build adds (Research Archive, Discoveries, Photos) gets an entry at the end of the bar unless `nav` already links to its file. To put it somewhere else, add the entry to `nav` yourself. The Research Archive and the Discovery Timeline are shown together as the [Research & Discoveries](#research--discoveries) group. Family Stories is a [dropdown](#family-stories-and-branches) where the first story was (or just before Ask Stuart, for a site whose stories are all Markdown), and Settings is the gear at the far right.

**The older timeline setting.** `timeline.enabled` is still read, and still works when `pages.discoveries` is not there. When `pages.discoveries` is there, it decides: `true` turns the page on even if `timeline.enabled` is false, and `false` turns it off even if `timeline.enabled` is true.

The pages block is described by `schema/pages.schema.json`, which the build and CI check every site against.

## admin

Optional. The settings page at `/admin/`: a static page where people with write access to the site's repository switch pages on and off, hide living relatives, and change the site's title, tagline and engine channel. Off unless turned on; a site that leaves it off builds exactly as before. See [the settings page](admin.md).

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Make the page at `/admin/` |
| `repo` | the repository the build runs in | The site's GitHub repository, `owner/name` |
| `branch` | the repository's default branch | Where saved settings are committed |
| `configPath` | `site.config.json` | Where the settings file is, for a site in a sub-folder |

```json
"admin": { "enabled": true }
```

## privacy

Optional. Off unless set; a site that leaves it off builds exactly as before.

| Setting | Default | |
| --- | --- | --- |
| `hideLiving` | `false` | Show every living person (`isLiving`) only as a relationship, on every page |

```json
"privacy": { "hideLiving": true }
```

When it is on, the build works on a copy of the site in which each living person is anonymous before anything reads the data, so the tree, the map, Stuart, the timeline, the media viewer, the stories, the site chat and the site's own pages all get the same person:

- the name becomes their relationship to `tree.rootPersonId`: Son, Daughter, Brother, Sister, Mother, Father, Wife, Husband, Grandson, Great-granddaughter, Niece, Nephew, Aunt, Uncle, Cousin, Son-in-law, Sister-in-law, Mother-in-law (in German on a site whose default language is German). Anyone further off, and the tree's own person, is "Living relative";
- the id becomes `living-1`, `living-2` and so on, in every file;
- dates, places, photographs, media, stories, notes, facts and occupations are left out, a marriage keeps only the link, and they are taken off events at places;
- their full name, and any other recorded name, is replaced by the relationship in every text file, and so is their first name on its own when no one else on the tree has it and it is not also an ordinary word (May, Rose, Will). Where a first name could not be replaced, the build warns, naming the file and the new id only.

After the build, every text file written is read again. If any living person's full name or old id is still there, the build stops and nothing is published. The site's own files are never changed. The settings page has a switch for it.

## nav

The pages in the navigation bar. It is the same on every page, built by the engine, and replaces whatever bar a page had. Unless the site turns it off, the engine lays these pages out as [the standard bar](#the-standard-bar), the same on every site, whatever order `nav` gives them in:

```json
"nav": [
  { "href": "index.html", "label": "Home" },
  { "href": "family-tree.html", "label": "Family Tree Canvas", "match": ["family-tree-classic.html"] },
  { "href": "branches.html", "label": "Branches", "match": ["falcke.html", "bennett.html"] },
  { "comment": "Family Crest is switched off for now." }
]
```

- The link for the page being read is lit. `match` lists other pages that light the same link (each branch page lights "Branches").
- A `comment` entry is written into the bar as an HTML comment: a way to keep a switched-off link where someone will find it.
- A page can choose its lit link itself with `data-active="branches.html"` on its own `<nav class="main-nav">`. A page that has its own entry in `nav` (a story or a branch, say) always lights that entry.
- `section` puts a page in one of the bar's dropdowns: `"stories"` (Family Stories) or `"branches"` (Branches). See below.
- `group` puts a page in a dropdown the site names itself (`"group": "Explore"`). See [Your own dropdowns](#your-own-dropdowns).

Below 1,180 pixels the links fold into a menu button, and so they do on a wider bar that still cannot hold them in one row (a long name, a wide heritage font, the visitor's larger text): the script measures the bar and sets `data-nav-fit="menu"`.

### Family Stories and Branches

Two dropdowns made from `nav`. Each takes the place of its first page in the bar, and the pages under it keep their file names and addresses.

```json
"nav": [
  { "href": "index.html", "label": "Home" },
  { "href": "branches.html", "label": "Branches", "section": "branches", "overview": true },
  { "href": "falcke.html", "label": "Falcke and FitzMaurice", "section": "branches" },
  { "href": "bennett.html", "label": "The Bennetts of Bodmin", "section": "branches" },
  { "href": "immigration.html", "label": "The Immigration", "section": "stories",
    "story": { "from": "1890", "to": "1930", "places": ["San Bartolomeo in Galdo", "New Rochelle"],
               "summary": "Two or three sentences for the card." } },
  { "href": "golfing-brothers.html", "label": "The Golfing Brothers", "section": "stories" }
]
```

**Family Stories** (`"section": "stories"`). The name links to the Family Stories page (`stories.html`, made by the build) and a small chevron beside it opens the list: All Stories first, then every story in the order of the events it tells, with its dates under its title. The page and the dropdown use the same list, so they never disagree. Markdown stories (`content/stories/`) join it with nothing to set. A site with no story has no Family Stories entry. A story's card on the page shows what the site wrote in `story`, and reads the rest from the page itself:

| `story` | What it is | Without it |
| --- | --- | --- |
| `from`, `to` | `1890`, `1890-12` or `1890-12-24`. The order of the stories; shown as "1890 to 1930" | No date shown; the story goes after the dated ones |
| `places` | A list of place names, shown as written | No place shown |
| `cover`, `coverAlt` | A picture in the site, or an `https` address | The page's first picture (not one in the bar, not an icon), with its own `alt` |
| `summary` | Two or three sentences | The first two or three sentences of the page's first real paragraph (not a caption or a credit); a long dash in them becomes a comma |
| `order` | A number: stories with one come first, in that order, for when a telling order makes more sense than the dates | The order of the dates |

Reading time is counted from the page's words (230 a minute), leaving out the bar, scripts and the footer. Nothing is made up: a field with nothing to show is left off the card, never filled with a placeholder. `summary_de` in `story` and `label_de` on the entry give the German. A bad date stops the build; a cover that is not in the site is a warning.

**Branches** (`"section": "branches"`). The pages of the family's lines. With `"overview": true` on one of them, the name Branches links to that page and it is first in the list as All Branches; without one, the name opens the list. The pages are listed in the order of `nav`.

### The standard bar

Every site's bar has the same places, in the same order and the same words:

**Home · Family Tree · Family Map · Branches ▾ · Family Stories ▾ · Research & Discoveries ▾ · Ask Stuart · ⚙**

- The engine says the words for Home, the tree, the map and Ask Stuart (`nav.home`, `nav.familyTree`, `nav.map`, `nav.ask`, in every language it has: in German Startseite, Stammbaum, Familienkarte, Stuart fragen), whatever `label` says. The tree page keeps its own heading (`pages.tree.heading`, "Family Tree Canvas" on most sites) and the line under it on how to move about.
- The tree and the map are never inside a dropdown: a `group` on them is ignored.
- Branches and Family Stories appear only when the site has them. With one story, Family Stories is a plain link to the stories page, and the story's page lights it.
- Research & Discoveries holds the Discovery Timeline and the research page (whatever its label: Research, Records, Sources, Research & Records). With only one of them it is a plain link.
- Where an entry goes is worked out from the page it links to (the files in `pages`, `section`, the research and timeline pages), and for any other page from its words (`pages.nav_slot()` in `build/pages.py`). A page that fits none of the places (a page about one family line that is not marked as a branch, say) stays a plain link, after the map.
- `comment` entries stay just before the entry they were before.

`"navigation": { "standard": false }` turns it off: the bar then follows `nav` exactly, in its order and its words, as it did before engine 2.5.

### Your own dropdowns

With the standard bar on, a `group` works for pages that are not Home, the tree, the map, Ask Stuart or research.

A bar that is too long for a laptop folds into the menu button, and the Settings gear goes with it. To keep it short, give two or more entries the same `group`: they become one dropdown with that name, standing where the first of them was. The pages keep their file names and addresses.

```json
"nav": [
  { "href": "index.html", "label": "Home" },
  { "href": "family-tree.html", "label": "Family Tree Canvas", "group": "Explore", "group_de": "Entdecken" },
  { "href": "map.html", "label": "Family Map", "group": "Explore" },
  { "href": "ask.html", "label": "Ask Stuart" }
]
```

This example needs `"navigation": { "standard": false }`: the standard bar keeps the tree and the map as plain links.

- The name opens the list (there is no overview page; use Branches for that). The page being read lights its own entry and the dropdown, and `match` works as it does for a plain link.
- A name used once stays a plain link. Use `group_de` (and so on) beside `group` on the first entry for other languages.
- A page with a `section` stays in Family Stories or Branches, and a dropdown cannot hold another dropdown. Research & Discoveries is made by the engine and cannot be grouped.

The words are in `engine/i18n/*.json` (`nav.familyStories`, `nav.allStories`, `nav.branches`, `nav.allBranches`, and the labels of the chevrons).

### Research & Discoveries

The Discovery Timeline and the research page are one entry in the bar, **Research & Discoveries**, that opens a small panel:

| Link | Words under it |
| --- | --- |
| Discovery Timeline | Follow the latest family discoveries. |
| Research Archive | Explore historical documents, sources and records. |

Nothing is set for it. The bar is worked out from `nav` when the page is built, and the files and addresses do not change:

- The Discovery Timeline is the page the build makes (`discoveries.html`, or `timeline.file`).
- The research page is the page the build makes for `pages.records`, or else the entry in `nav` whose file is `research.html`, `records.html`, `sources.html`, `research-archive.html`, `research-and-records.html` or `records-and-research.html`. Whatever label the site gave that entry, the bar says Research Archive. A `match` list on it still lights it.
- The entry sits where the first of the two was, and the two original entries are not shown again. A site that has only one of the two pages gets that page as a plain link (Research Archive, or Discovery Timeline), not a one-item dropdown. A site with neither has the bar it always had.
- The page you are on is lit in the panel and the group is lit too. On a wide bar the panel opens when the pointer rests on the button or the keyboard reaches it, stays open while the pointer crosses the gap, closes a moment after the pointer leaves, and closes with Escape (the focus goes back to the button). A click holds it open. It stays inside the bar and the window, and opening it moves nothing. In the menu on a narrow bar a tap expands the group in place. With less motion asked for there is no animation. Without JavaScript the bar still opens it on hover and focus.
- The words are in `engine/i18n/*.json` (`nav.researchDiscoveries`, `nav.discoveryTimeline`, `nav.researchArchive` and their descriptions), so a site with more than one language gets them in each.

The research page's own heading, `<title>` and breadcrumbs are the site's words when the site wrote the page itself (`research.html`), so the engine leaves them alone. The page the build makes (`pages.records`) is called Research Archive.

## head and theme

```json
"head": { "fonts": "https://fonts.googleapis.com/css2?family=...", "stylesheets": ["styles.css"] },
"theme": { "--pc-accent": "#7b1f1f", "--gold": "#c9a227" }
```

- `head.fonts`: a stylesheet for web fonts, added to the engine's pages. Stuart's page allows that host and nothing else in its content security policy.
- `head.stylesheets`: the site's own stylesheets for the engine's pages.
- `theme`: colours and fonts for the engine's parts, written into `site-theme.css`, which loads after the engine's styles so it wins. Any of the engine's custom properties can be set:

| Properties | What they colour |
| --- | --- |
| `--gold`, `--gold-dark`, `--cream`, `--ink`, `--font-display`, `--font-body`, `--font-accent` | Shared: the navigation bar, and the defaults for the rest |
| `--pc-bg`, `--pc-paper`, `--pc-ink`, `--pc-muted`, `--pc-accent`, `--pc-accent-deep`, `--pc-accent-light`, `--pc-accent-rgb`, `--pc-title`, `--pc-gold`, `--pc-rule`, `--pc-line`, `--pc-line-direct`, `--pc-focus`, and the rest at the top of `engine/tree-canvas.css` (badges for living people, tooltips, hovers, the confidence badges, the document viewer) | The family tree. The Belfiore & Circelli site's `theme` turns the whole tree green this way |
| `--fm-bg`, `--fm-paper`, `--fm-ink`, `--fm-muted`, `--fm-accent`, `--fm-accent-deep`, `--fm-gold`, `--fm-rule`, `--fm-assoc`, `--fm-assoc-bg` | The family map |
| `--st-ink`, `--st-paper`, `--st-cream`, `--st-wine`, `--st-gold`, `--st-sepia`, `--st-line`, `--st-display`, `--st-text` | Stuart |

## data

`data.dir` is the folder that holds `people.json`, `sources.json` and `places.json` (default `data`).

## tree

The family tree. Any key here also overrides the same key in `people.json` meta, which is where older data kept them.

| Setting | What it does |
| --- | --- |
| `rootPersonId` | Whose tree it is: the default viewpoint for "how are they related" |
| `familyLabel`, `directLineLabel` | Names used in the tree's headings and key ("Daniel's direct line") |
| `generations` | Names for the rows: `{ "generation": 2, "label": "III", "title": "Arthur and Margot", "range": "1902 to 1905" }` |
| `rootOrder` | The oldest people across the top, left to right |
| `sides` | `{ "left": "arthur-hartley", "right": "marguerite-moreau", "leftLabel": "...", "rightLabel": "..." }`: one partner's family on the left and the other's on the right, so their lines never cross. Their children are drawn on the right |
| `hiddenRegions` | Regions (from each person's `region`) that are not drawn on the tree or the map, and that Stuart does not know. The people stay in the data |
| `showConfidence` | `true` shows the confidence badges in a person's panel: "Overall", the Confidence column of the facts table, and the note on uncertain timeline entries. Default `false`: they are not drawn, and the data keeps them. The cards' dotted outline for unproven people and the key are not affected |
| `suspectedRelatives` | `{ "pierre-moreau": "jean-baptiste-moreau" }`: someone kept from a hidden region and drawn beside another person, with no proven link |
| `regions`, `regionKicker` | Framed groups on the tree whose link to the family is unproven |
| `kinAnchor`, `kinLabel` | The kin box: relatives whose exact link is not known, drawn beside this person |
| `initialView` | Where the tree opens: `{ "ids": [...], "fromGen": 16, "toGen": 19 }` |
| `cardPhotos` | `set` (default): a card shows the person's `photo` only. `best`: a card with no `photo` uses the best picture in their media |
| `coupleBlocks` | `explicit` (default): a couple who both have parents on the tree are drawn together only where the data says so (`layoutJoin`). `auto`: always, in the family of the partner on the direct line, else the husband |
| `legendNote` | A sentence added to the tree's key, in the site's own words; HTML allowed |
| `noscript` | What the tree page says to visitors without JavaScript, in the site's own words; HTML allowed. The default points to the home page |
| `showClassic` | The older illustrated family tree is hidden for now. The file stays in the repository (`family-tree-classic.html`, or `family-tree.html` when the canvas is at another file). The build does not publish it, drops it from the navigation bar, and shows links to it as plain text. Set `true` to publish and link it again |

## map

| Setting | What it does |
| --- | --- |
| `home` | The region the map frames first: `{ "name": "England", "bounds": [[-6.4, 49.85], [1.9, 55.9]] }` (west, south, east, north). Places outside it are listed as "Beyond England" |
| `historicMaps` | `uk-os` or `vintage` (the same switch; `uk-os` is the original name) for Then where a vintage sheet covers the place, or `null` for no Then style. Great Britain: National Library of Scotland Ordnance Survey, the edition follows the year, needs `maptilerKey`. Ireland: Bartholomew's 1940 map, also through MapTiler. United States: USGS historical topographic maps, no key. A sheet from 1890 to 1910 closest to 1900 when one exists, otherwise the oldest historical sheet, with that year named. Then stays off where that service has no historical sheet. A place in Italy, Canada or anywhere else with no vintage sheet does not offer Then |
| `maptilerKey`, `googleEmbedKey` | Browser keys for the satellite and historic maps and for Street View inside the page. Both are optional. Restrict each to the site's address; see [map keys](map-keys.md) |
| `branches` | Groups of places for the map's branch filter: `{ "id": "moreau", "label": "The Moreaus", "pages": ["moreau.html"], "people": [...], "regions": [...] }`. One has `"default": true` |
| `kinAnchors` | People the timeline relates others to ("Margot's father"): `[{ "id": "marguerite-moreau", "name": "Margot" }]` |
| `families` | The Family filter's choices: `{ "id": "margot", "label": "Margot's family", "option": "Margot's family (Moreau)", "roots": ["marguerite-moreau"] }`. Without any, the filter is hidden |
| `associates` | People who are not family but belong to the story, such as a business partner: `{ "label": "Business associate", "note": "Not family", "people": { "edwin-pratt": "arthur-hartley" } }`. Each associate is in a hidden region (`tree.hiddenRegions`), so the tree leaves them off; the map draws their places in slate green with a "Business associate. Not family" badge, never as "no proven link". The second id is the family member they are tied to, so a Family filter that includes that person keeps the associate's places |
| `followBar` | `true` makes following someone the map's front door: a bar at the bottom of the map to search the family or find someone in a simple family tree, a pill and a sheet with a family walk on a phone, and a simpler Timeline (no options, no key, each place's card as it plays, the old map following the year where there is one; "View as list" is kept for the keyboard only). Default `false`: the search stays in the key and the page is sent as before. See [the follow bar](map.md#the-follow-bar) |
| `emptyNote` | What the map says while `places.json` has no places, in the site's own words (default: "No places are on the map yet."). Add `emptyNote_de` for German. Until there are places the map shows this over the home region, and leaves out the years, Timeline, "View as list" and the person search. A site that has places is unchanged |
| `noscript` | Extra words for visitors without JavaScript; HTML allowed |

## stuart

Stuart answers from the data and from the story pages listed here. See [Stuart](stuart.md).

| Setting | What it does |
| --- | --- |
| `anchors` | The couple at the heart of the site, left-hand side first: `[{ "key": "arthur", "id": "arthur-hartley", "title": "Grandpa Arthur", "short": "Arthur" }, ...]`. Stuart describes people by them ("Grandma Margot and Grandpa Arthur's grandson") |
| `homeCountry` | The country that counts as home, for "who was born abroad?" |
| `pages` | The story pages Stuart reads, in reading order. Give their headings `id`s so answers can link to them |
| `generalPages` | Pages about many people (the home page, an index of branches), which are not taken to be about one person |
| `examples` | Starter questions: `{ "kind": "genealogy", "q": "...", "needs": ["person-id"] }`. A question whose `needs` are not on the tree is dropped |
| `helpExample` | The example in Stuart's help text |
| `overviewSections`, `overviewFallback`, `overviewFollowups` | What "Tell me about this family" answers from: page sections (`pg:index#h-start`), a sentence when there are none, and follow-up questions |
| `warFollowups` | Follow-up questions after a question about war service |
| `stories` | `{ "page": "index.html", "anchors": [...] }`: sections of one page that hold the family's stories |
| `photos` | The answer to "where are the photographs?": `{ "text": "...", "links": [{ "title": "...", "url": "..." }] }` |
| `wordlikeNames` | Surnames that are also everyday words (Field, Cousins), which are only read as names when they look like one |
| `familyNames` | Plural family names for "who were the Moreaus?" |
| `nicknames` | Short forms of given names, added to the engine's own list (Reg for Reginald, Bob for Robert): `{ "margaret": ["Peggy", "Meg"] }` |
| `synonyms` | The site's own words for things, added to the words Stuart treats as alike when searching: `{ "earl": ["orkney"] }` |
| `skipClasses` | Classes of page furniture Stuart should not read |

## widget

Stuart's button on the site's own pages (the engine's pages place it themselves):

```json
"widget": { "enabled": true, "exclude": ["family-tree-classic.html"], "pages": { "gallery.html": { "compact": true, "avoid": ".gallery-controls" } } }
```

`compact` shows only Stuart's portrait, as a round button; `avoid` lists controls the button must keep clear of. There is no button when the site has no Stuart page.

## chat

Optional. A button that answers questions from the pages and records on this site. Off unless turned on; a site that leaves it off builds exactly as before. It is separate from Ask Stuart. See [the site chat](chat.md).

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Add the button, the stylesheet and `chat/index.json` |
| `name` | `Guide` | The name on the button and in the window. Add `name_de` for German |
| `greeting` | the engine's sentence, in the visitor's language | The first message. Add `greeting_de` when the site writes its own |
| `placeholder` | the engine's hint | The hint in the question box. Add `placeholder_de` for German |
| `endpoint` | none, and required when `enabled` is true | The site's own answer service, an `https` address. The key stays there |
| `pages` | every HTML page at the top of the site, and the published stories | Story pages to read. An empty list reads none of them |
| `skipClasses` | none extra | Classes of page furniture to leave out |

```json
"chat": {
  "enabled": true,
  "name": "Guide",
  "greeting": "Ask a question about this family. I answer only from the pages and records on this site.",
  "endpoint": "https://answers.example.com/chat"
}
```

When `privacy.hideLiving` is also on, the index is made from that anonymous copy, so a living person appears only as the relationship the rest of the site shows. See [the site chat](chat.md).

## media

```json
"media": { "viewer": true, "highlights": true, "highlightStyle": "marker", "highlightMaxArea": 0.85 }
```

Optional. `viewer: true` wires every archival picture on every page (the map, the timeline, stories, the Research Archive and the site's own pages) to the engine's archival viewer, with the details and verified highlights from the site's asset table. Missing or `false`: the site builds as before; only the family tree uses the viewer, for its own documents. See [archival media](archival-media.md).

`highlights` (engine 2.6.0) is the owner's switch. Missing or `true`: verified regions are drawn, and each visitor can turn them off for themselves (the Highlights button in the viewer, or the Settings page). `false`: no region is drawn anywhere on the site (the viewer, a picture in a page, the box on an occupation's evidence), the Highlights button and the row on the Settings page are not shown, and the build does not ask for regions. The findings of a record are still listed in words in "About this item". There is no control for it on the owner's `/admin/` page yet; it is set in `site.config.json`.

`highlightMaxArea` (engine 2.6.0) is the size cap for a region: one whose bounding box covers this share of the picture or more is never drawn, and the build warns. A number above 0 and up to 1; missing, it is 0.85. It applies to the highlights in `data/assets.json` and to the box on an occupation's evidence, with the viewer on or off.

`highlightStyle` (engine 2.6.0) is how a highlight looks: `"marker"`, a red line with a soft yellow tint, or `"gold"`, the antique gold the engine drew before. Missing, it is `marker`; a name the engine does not have is a warning and `marker` is used. A heritage style may set its own two colours instead, as the CSS variables `--mv-hl-line` and `--mv-hl-fill`, and those win over both.

## occupations

```json
"occupations": { "enabled": false }
```

Optional. Occupations (the Occupation line on the tree, the work on a map pin, and the evidence panel behind them) appear on any site whose people have `occupations` with a title. `enabled: false` turns that off and the site builds as it did before. A site with no occupations needs nothing. See [occupations](occupations.md).

## timeline

Optional. The Discovery Timeline: a page of what the family has newly learned, newest first. Off unless turned on; a site that leaves it off builds exactly as before. See [the Discovery Timeline](discovery-timeline.md) for how it works, what a site has to do to turn it on, and what it keeps.

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Make the page and its "Discoveries" navigation entry, and keep the history of finds between publications. `pages.discoveries`, when it is there, decides instead |
| `file` | `discoveries.html` | The page's file name |

```json
"timeline": { "enabled": true }
```

Other settings, all optional:

| Key | Meaning |
| --- | --- |
| `showRegions` | Hidden regions (`tree.hiddenRegions`) whose deceased people may be finds on the page, with no link to the tree or the map. Living people stay withheld. Default none. See [the Discovery Timeline](discovery-timeline.md#showing-some-hidden-regions-on-the-timeline) |
| `showConfidence` | `true` shows each find's confidence label (Confirmed, Probable, Family tradition, Unverified). Default `false`: the data keeps it, the page does not draw it |
The same switch is `"pages": { "discoveries": true }`, which is the one the [settings page](admin.md) changes; `timeline.enabled` is still read when `pages.discoveries` is missing. `timeline.file` still sets the page's file name.

A site that turns it on needs an engine release that has the timeline, `build-site.yml` from the same release in its `deploy.yml` and `check.yml`, and `pages: write` for the deploy job. The site must not already have a `discoveries.html` or a `discoveries/` folder (the build stops if it does).

## access

Optional. A family password in front of the whole site. Off unless turned on; a site that leaves it off builds exactly as before. It needs a private repository and Cloudflare Pages instead of GitHub Pages, and the password is the `SITE_PASSWORD` secret, never a setting. See [private access](access.md) for what it needs and what it does not protect against.

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Make the gate (`_worker.js`) and publish to Cloudflare Pages |
| `project` | none (required) | The Cloudflare Pages project name: lower case letters, digits and hyphens |
| `kicker` | `A private family archive` | The line above the name on the entrance page |
| `wordmark` | `site.name` | The name shown on the entrance page |
| `prompt` | `Family password` | The label of the password field |
| `button` | `Enter` | The label of the button |
| `hint` | none | A line under the field, such as who to ask. Everyone can read it, so never put the password in it |
| `cookieDays` | `90` | How long a device stays let in (1 to 365) |
| `entranceImage` | none | A picture inside the site, shown to everyone before the password. Use only a picture that is fine to make public |

```json
"access": { "enabled": true, "project": "smith-family-archive", "hint": "Ask Grandma for it." }
```

A key called `password`, `secret`, `token` or the like is an error, and so is any setting that is not in the table (a misspelt `enabled` would quietly leave the site open).

## visitor

Optional. "Who are you?": the visitor says who they are, the device remembers it, and the family tree opens from their place. A preference kept in the browser, never a login. Off unless turned on; a site that leaves it off builds exactly as before. See [visitor identity](visitor.md).

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Ask visitors who they are, once |
| `question` | `Who are you?` | The question |
| `lead` | `Find yourself in the family, and the tree will open from where you sit in it.` | The line under the question |
| `skipLabel` | `Continue without choosing` | The quiet way to carry on without saying |
| `welcome` | `true` | Show the short welcome after a choice. Skipped anyway for visitors who ask their device for reduced motion |
| `livingPhotos` | `false` | Show a living person's photograph beside their name in the list |
| `scope` | `living` | `living`: people marked `isLiving`. `all`: everyone on the tree. Placeholders and hidden regions are never offered |

```json
"visitor": { "enabled": true }
```

## sides

Optional. "Show side": one choice on the family tree, the family map and the Discovery Timeline that shows only one side of the family. Off unless turned on; a site that leaves it off builds exactly as before. See [Show side](sides.md).

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Offer the choice |
| `pages` | `["tree", "map", "timeline"]` | The pages that get it. A page the site does not have is skipped |
| `list` | none | The site's own sides: `id`, `label`, `roots`, and optionally `include` and `exclude` (person ids). Left out or empty, the entries of `map.families` with exactly one root are used |
| `marriedIn` | `true` | Husbands, wives and partners of people on a side are on it too |

```json
"sides": {
  "enabled": true,
  "pages": ["tree", "map", "timeline"],
  "list": [
    { "id": "arthur", "label": "Arthur's family", "roots": ["arthur-hartley"], "include": [], "exclude": [] },
    { "id": "margot", "label": "Margot's family", "roots": ["marguerite-moreau"] }
  ],
  "marriedIn": true
}
```

A side is worked out from parents, children and partners: each root, all their ancestors, all descendants of any of them, and (unless `marriedIn` is false) the people who married in. It is not the same thing as `tree.sides`, which only says which family the tree draws on the left and which on the right.

## language

```json
"language": { "default": "en", "available": ["en", "de"] }
```

Optional. Without it the site is English only and builds exactly as before.

- `default`: the language of the site until a visitor chooses another: `en` (the default) or `de`.
- `available`: the languages a visitor can choose from (default: only `default`). With more than one, the [Settings](settings.md) page offers them (behind the gear in the bar); the choice is kept in the visitor's browser for this site and sets `<html lang>`.

Words a site writes itself take a language ending (`label_de`, `title_de`, `name_de`) and so does research text in the data (`story_de`); the original is used where the German is missing. See [languages](languages.md) for what is translated, what stays English and how to add a language.

## style

```json
"style": { "heritage": "german", "options": { "texture": false } }
```

Optional. A heritage style for the whole site: fonts, colours, ornaments and the map's colours on every page the engine makes. Without it, or with `"classic"`, the site looks as it always did.

- `heritage`: `classic` (the default), `english`, `german`, `italian`, `irish`, `scottish`, `french`, `spanish`, `polish`, `scandinavian` or `jewish`.
- `options.texture`: `false` turns the paper texture off for the styles that have one (default `true`).

The settings page can try a style on the live site and saves this block when a person applies it. See [heritage styles](themes.md).

## publish and process

- `publish.exclude`: files and folders not to publish (globs from the site folder: `"drafts/"`, `"*.psd"`). `.git`, `.github`, `node_modules`, `_site` and `site.config.json` are never published.
- `process.exclude`: pages the build copies exactly as they are, without the engine's bar, files or button.

## What the build does to the site's own pages

For every `.html` file at the top of the site folder, unless it is in `process.exclude`:

- the `<nav class="main-nav">` block is replaced by the bar from `nav`;
- references to engine files the page may still carry from before the engine (`nav.css`, `stuart.js`, `tree-canvas.js`, `config.js` and so on) are removed, and `records.css` and `records.js` are pointed at the engine's copies;
- Stuart's stylesheet, the theme and `nav.css` are added at the end of the head (so nothing overrides the bar), and the site settings, the menu script and Stuart's button at the end of the body.

Everything else on the page is left exactly as the site wrote it.
