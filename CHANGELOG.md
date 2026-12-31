# Changes

Each release, newest first. A major version says what a site has to change.

## 2.17.0

- Photos page: arranged by person, with a timeline as the other choice (#80) by @Belfiore

## 2.16.1

- Photos: do not show a thumbnail as a picture of its own (#79) by @Belfiore

## 2.16.0

- Add an optional Photos page: every picture on one wall, with a search (#78) by @Belfiore

## 2.15.5

- Use the oldest USGS sheet when 1890 to 1910 has none (#77) by @Belfiore

## 2.15.4

- Offer Then where a vintage sheet covers the place (#76) by @Belfiore

## 2.15.3

- Require a streetView object on every map pin (#75) by @Belfiore

## 2.15.2

- Keep View as list off the pointer until it has focus (#74) by @Belfiore

## 2.15.1

- Timeline fixes found by the sites' own checks after v2.15.0 (#73) by @Belfiore

## 2.15.0

- Follow bar: a simpler Timeline, and every map picture says what it is (#71) by @Belfiore

## 2.14.3

- Kinship: the tree's relationship panel opens for a parent link that is not confirmed (#70) by @Belfiore

## 2.14.2

- Kinship: keep work between questions, so every-pair checks take seconds (#67) by @Belfiore

## 2.14.1

- Follow bar: the x closes the list instead of reopening it over the map (#69) by @Belfiore

## 2.14.0

- Wait up to 75 minutes for each site after a release (#66) by @Belfiore
- Add an optional follow bar to the Family Map (map.followBar) (#64) by @Belfiore

## 2.13.1

- Add an optional site chat that answers from each site's own pages (#57) by @Belfiore
- Keep story text at least half the column beside a picture (#62) by @Belfiore
- Run the checks on Ubuntu 24.04 (#63) by @Belfiore

## 2.13.0

- A map with no places yet says so (#56) by @Belfiore
- Hide living relatives: show them only as a relationship (privacy.hideLiving) (#58) by @Belfiore

## 2.12.0

- Story candidates: what the dates add up to, a life that joins threads, timelines with ages (#61) by @Belfiore

## 2.11.0

- Add tools/story-candidates.py: story candidates with evidence packs (#59) by @Belfiore
- Keep short forms of withheld names out of story candidates (#60) by @Belfiore

## 2.10.1

- Check early that the release token can push to main (#15) by @Belfiore
- Drop the checkout Authorization header before the release token dry run (#55) by @Belfiore

## 2.10.0

- Show side: one side of the family on the tree, the map and the timeline (#51) by @Belfiore

## 2.9.0

- Viewer: a floating Highlights button, and findings in translation and as written (#54) by @Belfiore

## 2.8.0

- Assets: replaces keeps a picture's timeline identity when a clean copy takes its place (#53) by @Belfiore

## 2.7.0

- Highlights: keep the clean original so boxes can always be turned off (#52) by @Belfiore

## 2.6.0

- Record highlights: one rule, a real toggle, and the tools to roll it out (#50) by @Belfiore

## 2.5.0

- The standard bar: the same menu on every site (#49) by @Belfiore

## 2.4.0

- Plain gear for Settings, the whole name list, and Stuart starters from your own family (#48) by @Belfiore

## 2.3.0

- Findings grouped by source: one source, one parent discovery (#46) by @Belfiore

## 2.2.0

- Settings gear as Edward's portrait, and dropdowns a site names itself (#45) by @Belfiore

## 2.1.0

- Stuart's new portrait everywhere, with the sparkle only where he can be summoned (#44) by @Belfiore

## 2.0.1

- Fit the bar as soon as a style is chosen (#39) by @Belfiore
- Move the canary, beta and stable channels to 2.0.0 (#41) by @Belfiore
- Heritage test: leave out the timeline build time (#42) by @Belfiore
- Release guide: say what happens when a channel move lands during a release run (#43) by @Belfiore

## 2.0.0

- Family Stories, Branches and a Settings page (major) (#37) by @Belfiore

## 1.11.1

- Publish the sample site as a GitHub Pages demo (#36) by @Belfiore

## 1.11.0

- Archival media viewer: one viewer, an asset table, highlights from data (#38) by @Belfiore

## 1.10.1

- Changes pushed directly to main. See the commit history.

## 1.10.0

- Point the channels back at v1.9.0 after the Vigliotti canvas test fix (#32) by @Belfiore
- Navigation: Research & Discoveries dropdown, research page is the Research Archive (#30) by @Belfiore

## 1.9.0

- Hide the older family tree for now and call the canvas Family Tree Canvas (#29) by @Belfiore

## 1.8.2

- Map: following a person shows only the followed people's pins (#28) by @Belfiore

## 1.8.1

- Occupation line, portrait and Read more fixes, clearer person menu (#27) by @Belfiore

## 1.8.0

- Occupations: discovery, display and source attribution (#26) by @Belfiore

## 1.7.0

- Add an Ask Stuart switch to the settings page (#24) by @Belfiore

## 1.6.0

- Heritage styles: ten themes, a suggestion from the family's data, and Site style and Language on the settings page (#23) by @Belfiore

## 1.5.0

- Map: Relationships to, no Street View message, source preview and drawer (#22) by @Belfiore

## 1.4.0

- Discoveries: hidden-region finds, source links, full-size pictures, confidence off by default (#17) by @Belfiore
- Add English and German: language setting, EN | DE switcher, translated interface (#18) by @Belfiore

## 1.3.1

- Add the Crosby site to sites.json (#20) by @Belfiore

## 1.3.0

- Add optional private site access and visitor identity (#16) by @Belfiore

## 1.2.2

- Show Stuart and the live sites on the GitHub landing page (#13) by @Belfiore

## 1.2.1

- Register the Vigliotti site on the stable channel (#9) by @Belfiore
- Release automatically when a pull request is merged to main (#11) by @Belfiore
- Find a site folder in the release test build (#14) by @Belfiore

## 1.2.0

- **Discovery Timeline, optional and off by default.** `"timeline": { "enabled": true }` adds `discoveries.html`, a page of what the family has newly learned, newest first, with a "new since your last visit" banner. The build compares the meaning of the data with what was published last time. No network and no model. A correction keeps the previous value and the updated value. A removal is not a discovery. A site that leaves the timeline off builds byte for byte as before.
- **The history lives in the published site.** `discoveries/state.json` is the next build's baseline and `discoveries/history.json` is what the page shows. `build-site.yml` fetches the live history before the build, so a failed build cannot move the baseline, a rebuild does not list a find twice, and the first publication with the timeline on is a baseline rather than a flood. A missing or unreadable history stops the build.
- **Privacy.** Living people and people in `tree.hiddenRegions` never become claims and are stored only as hashes. Every kept find is checked again on every build, so a person marked living later takes their finds with them.
- **Researcher notes.** A `discovery` object on a record, or `data/discoveries.json`, can give `found`, `headline`, `findType`, `foundBy`, `source`, `confidence`, `image` and `changeNote`. `tools/backfill-discoveries.py` replays a site's git history into a suggestions file for review. It never changes the data. The history starts empty until a researcher approves those suggestions.
- **Turning it on.** Move `build-site.yml` to `v1.2.0` in the site's `deploy.yml` and `check.yml`, grant `pages: write` to the deploy job, then set `timeline.enabled`. A site still on an older workflow that turns the timeline on gets a build error, not a page that forgets its history.
- **Working rules.** `CLAUDE.md` at the root of the repo: how a site is built, how to preview a change, how a release is made, and the rules for engine work.

## 1.1.0

- **Business associates on the map.** `map.associates` lists people who are not family but belong to the story, such as a firm's co-founder: `{ "label": "Business associate", "note": "Not family", "people": { associateId: familyPersonId } }`. They stay in a hidden region, so the tree leaves them off, and the map draws their places in slate green with a "Business associate. Not family" badge on the pin, the place panel, the person panel and the timeline cards. They are never drawn as family or as "no proven link". A Family filter keeps an associate's places when it includes the family member they are tied to. Two new colours, `--fm-assoc` and `--fm-assoc-bg`.
- **Known-as names.** A person may have `knownAs`, the name they went by when it is not their first given name (a German call name such as Bruno for Max Bruno, or a nickname). Map pin labels, cards, timeline tips and sentences use it; without it they use the first given name as before, so no site has to change.
- **New checks:** the data checker refuses an associate who is not in a hidden region, or who is also a suspected relative; the sample family has a made-up associate, and the browser checks that his print shop is on the map with the badge and that he is not on the tree; the sample associate is John Edwin Pratt, known as Edwin, and the map must call him Edwin Pratt; a blank `knownAs` is an error.

## 1.0.1

- **Stuart takes a site's own words.** `stuart.synonyms` in a site's settings adds words Stuart treats as alike when he searches the story pages (`{ "earl": ["orkney"] }`). The two words that only made sense for the FitzMaurice and Andrews family (Orkney, the Evening News) moved out of the engine into that site's settings.
- **A fix in Stuart's search:** a question containing a word such as "constructor" could break the search, because the table of alike words was looked up without checking the word was really in it.
- **Publishing uses configure-pages 6 and upload-pages-artifact 5,** which run on Node 24, as GitHub now expects. Sites take this by moving their workflows to `build-site.yml@v1.0.1`.
- **New checks:** a site's theme loads after the engine's own colours on every engine page, and the sample's theme really changes them; Stuart's passage search with a site's own words.

## 1.0.0

The first release: the family tree, the family map, Stuart and the navigation bar, taken from the FitzMaurice and Andrews site and made to work for any family from its settings.

- **One engine for every site.** The site keeps its data, pictures, pages and `site.config.json`; the engine is copied into the build under `engine/<version>/`. Sites take releases through a channel (canary, beta, stable) or pin a version.
- **A build that checks first.** `build/build_site.py` checks the settings and the data against the schemas and against themselves, builds the tree, map and Stuart pages from templates, brings the site's own pages in line (one navigation bar, the engine's files, Stuart's button) and writes Stuart's index. A site whose data has an error is not published.
- **A documented data format**, version 1 (`schema/family-data.schema.json`), with `build/migrate.py` to bring older data up to date.
- **Living people are shown like anyone else.** The rule that reduced living people to their name and relationship is gone from the tree, the map and Stuart. The tree marks them as living, and Stuart answers about them in the present tense, from whatever their record holds.
- **New settings** for what used to be fixed to one family: the two sides of the tree, the kin box, hidden regions and suspected relatives, the page headings, the map's home region, branches and families, historic maps, Stuart's anchors, pages and starter questions, and the theme.
- **Every colour on the tree is a setting.** A site's `theme` can give the tree its own palette (the Belfiore & Circelli site keeps its green), down to the badges, tooltips, confidence labels, the document viewer and the minimap, which used to draw the direct line in green on every site.
- **From the Italian site**: pictures on cards from a person's media (`tree.cardPhotos: "best"`) and couples drawn together automatically (`tree.coupleBlocks: "auto"`). Both are off unless a site turns them on.
- **A made-up sample family** with checks for the build, the data checker, the migration, and every page in a browser.
- **`build/convert_family_data.py`** turns a `family-data.js` (the format some of the first sites used) into the engine's format, reading it as data rather than running it.
