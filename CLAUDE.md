# CLAUDE.md: family-site-engine

The shared engine behind three public family history sites. Each site keeps its own data, photos, pages and `site.config.json` in its own repo. This repo holds the code they all run and the build that combines the two. Read `README.md` and `docs/` for detail; this file is the working rules.

## Rules for all engine work

1. **Never push to main and never tag or publish a release by hand.** Work on a branch, open a PR, stop. The maintainer merges, and the automatic release (`auto-release.yml`) does the rest. Do not edit `VERSION`, `CHANGELOG.md` or `channels.json` in a PR.
2. **Every change must be backward compatible.** A release reaches all three sites at once. A site that does not use a new feature must build and look exactly as it does today. New settings must be optional, with a default that reproduces current behavior. Do not rename or remove settings, data fields, CSS custom properties, file names or page structure in a minor or patch release. If a site has to change something, that is a major version and needs the maintainer's decision.
3. **Never put living people's details on any public page or map.** The engine does not redact living people by itself (since 1.0.0 they are shown like anyone else, marked as living on the tree), unless a site turns on `privacy.hideLiving` (`build/privacy.py`), which shows them only by relationship. So never add output, example data, tests, fixtures or docs that contain a real living person's name, dates, places or photos. Use the made-up `sample/` family for anything new.
4. **Never commit secrets or API keys.** That includes MapTiler and Google keys, `SITES_DISPATCH_TOKEN`, and tokens in test output. Keys belong in a site's own settings and in GitHub secrets, never here.
5. **No em dashes in any site text.** That covers templates, engine UI strings, Stuart's answers, docs and CHANGELOG entries. Use commas, colons, parentheses or full stops.
6. **Private access and visitor identity stay optional and separate.** Both are off by default, and a site with them off must build byte for byte as before. The family password is never a setting, a build input or a file: only the `SITE_PASSWORD` secret. See [Private access and visitor identity](#private-access-and-visitor-identity).

## Layout

| Path | What it is |
| --- | --- |
| `engine/` | Everything the browser runs (the words are in `engine/i18n/en.json` and `de.json`): `heritage.js` and `themes/` (the heritage styles: `base.css`, `registry.json`, one css file for each style, self-hosted `fonts/`), tree, map, Stuart, nav (`nav.js` and `nav.css`: the bar, the menu button and the Research & Discoveries, Family Stories and Branches dropdowns, the gear), `prefs.js` (the visitor's text size and motion, read in the head of every page), `settings.js` and `settings.css` (the visitor's Settings page), `findings.js` (a finding's own passage in the viewer, wherever source cards are shown), the archival viewer (`media-viewer.js`, `media-viewer.css`, `media-selectors.json`; `records.js` is the plain lightbox for a site without it), default tokens, MapLibre, fonts, `kinship.js` (how two people are related: the only code that works it out), `map-viewpoint.js`, `source-preview.js` and `.css`, `occupations.js` and `.css` (the Occupation line, the map pin's work and the evidence panel; sent only when a person has an occupation), and `visitor.js`, `visitor-match.js`, `visitor.css` ("Who are you?", copied only when `visitor.enabled`) |
| `templates/` | `tree.html`, `map.html`, `ask.html`, `timeline.html`, filled in from a site's settings; `gate-worker.js`, `gate.html`, `gate.js` (the password gate, built into `_worker.js` only when `access.enabled`) |
| `build/` | `build_site.py` (the build), `i18n.py` (languages: the dictionaries written into the scripts, dates, plurals), `validate.py`, `migrate.py`, `archive.py`, `pages.py`, `sitecfg.py`, and the Discovery Timeline: `discoveries.py` (detection), `timeline.py` (history between builds), `timeline_page.py` (the page), `previous_site.py` (fetches the live history), and private access: `access.py` (settings checks for `access` and `visitor`, and the gate build), occupations: `occupations.py` (the one place that says what an occupation record means, and its data checks), archival media: `media.py` (the asset table, `data/assets.json` checks, what the browser is given), and heritage styles: `heritage.py` (the setting, the files a site is sent, the suggestion from a family's data), `admin_page.py` (the settings page's data), `stories.py` (Family Stories: Markdown stories, the site's own story pages, the one ordered list and the overview page), `settings_page.py` (the visitor's Settings page), `findings.py` (findings grouped by source: the one place that decides which findings come from one document) |
| `schema/` | `family-data.schema.json` and `site-config.schema.json` |
| `sample/` | Made-up family used by tests and as a starter site |
| `tests/` | `test_build.py` and `test_discoveries.py` (Python), `test_access.py` (Python), `test_i18n.py` (Python), `check-i18n.js` (Playwright, with `i18n_fixtures.py`), `check-sample.js`, `check-timeline.js`, `check-gate.js`, `check-visitor.js`, `check-access.js`, `check-map-relations.js`, `check-map-follow.js` and `check-map-follow-bar.js` (Playwright and Node), `check-kinship.js` (Node: how people are related, against the frozen copies in `kinship_reference/`), `timeline_fixtures.py` (seven made-up versions of a family), `access_fixtures.py` (the sample with access and visitor on, plus extra made-up people), `gate-server.js` (runs the real `_worker.js` locally), `helpers.js`, `test_themes.py` (heritage styles, with `themes_fixtures.py`), `check-themes.js`, `test_occupations.py`, `check-occupations.js` (with `occupation_fixtures.py`), `check-stories.js` (Family Stories, Branches and Settings, with `stories_fixtures.py`), `test_findings.py` and `check-findings.js` (findings grouped by source, with `findings_fixtures.py`), `test_story_candidates.py` (story candidates, with `story_fixtures.py`) |
| `tools/` | Map fonts and styles, Street View viewpoints, `backfill-discoveries.py`, `build-theme-fonts.py` (copies the heritage styles' free fonts from `@fontsource`), `backfill-occupations.py` (suggestions only), and the highlight tools: `suggest-highlights.py` (suggestions only), `regions-from-baked.py` (recovers painted boxes as regions), `check-highlights.py` (the contact sheet; reports, never decides), `make-sample-census.py` (the sample's made-up census page), and `story-candidates.py` (suggests family stories from a site's research; suggestions only, see `docs/story-candidates.md`) |
| `channels.json` | Which engine version each channel (canary, beta, stable) builds with |
| `sites.json` | Sites to notify when `channels.json` changes |
| `VERSION`, `CHANGELOG.md` | Current version and release notes |
| `.github/workflows/` | `ci.yml`, `build-site.yml`, `auto-release.yml`, `release.yml`, `notify-sites.yml` |

## How a site is built

Each site's `deploy.yml` calls `build-site.yml@vX.Y.Z` (a reusable workflow, pinned by tag). That workflow:

1. Checks out the site, and `channels.json` from this repo's `main`.
2. Picks the engine version: the `engine-version` input for that run, else `engine.version` in `site.config.json`, else the version its `engine.channel` points to (default `stable`).
3. Checks out this repo at tag `v<version>`.
4. Runs `build/build_site.py --site <site> --out _site`. This validates settings and data against the schemas and runs cross-checks, copies the site, copies `engine/` to `_site/engine/<version>/`, builds the tree, map and Stuart pages from templates, normalizes the site's pages (one nav bar, engine files, Stuart button) and writes Stuart's index. Any error stops the build.
4b. When the Discovery Timeline is on (`pages.discoveries`, or `timeline.enabled` when that is not set), first reads the live site's `discoveries/state.json` (`build/previous_site.py`) and passes it as `--previous previous`. Without that history the build stops.
5. Runs the site's own checks (`site-tests`, with `DIST` set to the build).
6. Publishes to GitHub Pages only if all of that passed. On pull requests it runs with `deploy: false`.

Because the workflow is pinned by tag in each site's `deploy.yml` and `check.yml`, a change to `build-site.yml` does not reach sites through a channel. After such a release, each site's two workflows need a PR to bump the tag. Keep changes to that file rare.

## Site settings

`site.config.json` is validated against `schema/site-config.schema.json` (`additionalProperties: false` nearly everywhere). Required: `schemaVersion` (const 1), `site` (with `name`), `nav`. Top-level sections: `engine` (`channel` of stable, beta or canary, or `version` pin which overrides the channel), `site`, `pages` (home, stories, tree, map, records, discoveries, ask; see Page toggles below), `admin`, `style`, `nav`, `head`, `theme` (CSS custom properties written to `site-theme.css`), `data`, `tree`, `map`, `stuart`, `widget`, `publish`, `process`. Document every new key in `docs/site-config.md` and add it to the schema. A new key must be optional.

## Releases

Versions: patch is a fix, minor is something new that needs no site change, major needs site changes (spelled out in the PR description, which becomes the release note). Full process in `docs/releasing.md`.

A merge to `main` releases by itself (`auto-release.yml`, logic in `tools/autorelease.py`, tests in `tests/test_autorelease.py`):

1. Full checks and a test build of every site in `sites.json`. Any failure stops everything.
2. `VERSION` is bumped (patch by default; the PR label `minor` or `major` raises it; the label `no-release` skips the release), `CHANGELOG.md` gets the merged PRs, tag `vX.Y.Z` and a GitHub release are made.
3. `canary`, `beta` and `stable` in `channels.json` move to the new version. A major release is published but holds the channels and opens an issue.
4. Every site in `sites.json` gets the `engine-release` dispatch.
5. Each site's build and live URL (`200`) are checked, waiting up to 75 minutes for each build (`TIMEOUT` in the workflow). On any failure the channels go back to the previous versions, the sites are dispatched again and an issue lists the failures.

The workflow's own commits carry `[auto-release] [skip ci]` and the workflow ignores them, so it cannot loop. It needs the `RELEASE_TOKEN` secret (a fine-grained token that can push to `main` and read and dispatch the sites); without it the first step fails with a message and nothing changes. Do not remove the `[auto-release]` guard, the `concurrency` block or the stale-main check from the workflow: `tests/test_autorelease.py` reads the file to make sure they stay.

Sites today: English-Family-History (FitzMaurice) is on canary; italian-belfiore-hertiage-lineage (Belfiore) and kohlmann-heritage (Kohlmann) are on stable. A release in use is never deleted or re-tagged; a fix is a new release. Rollback is a channel move in `channels.json` (done automatically after a failed release), a per-run `engine-version` input, or an `engine.version` pin in one site.

Claude's part ends at the PR. If `gh` is not signed in, push nothing: leave the commits on the branch and give the maintainer a bundle and the exact commands. Do not edit `channels.json`, `sites.json`, `CHANGELOG.md` or `VERSION` in a feature PR; the release does that.

## Checks

```sh
python3 tests/test_build.py
python3 tests/test_discoveries.py       # the backfill tests need git
python3 tests/test_autorelease.py
python3 tests/test_access.py            # private access and visitor identity
python3 tests/test_privacy.py           # hiding living relatives (privacy.hideLiving)
python3 tests/test_i18n.py              # languages: the dictionaries, the templates, a site without `language` unchanged
python3 build/validate.py --site sample
npm ci && npx playwright install chromium
node tests/check-sample.js
node tests/check-timeline.js            # SHOTS=dir saves screenshots; DIST=path checks a real site's build
node tests/check-gate.js                # the gate worker: every way in without the password
node tests/check-visitor.js             # SHOTS=dir saves screenshots
node tests/check-access.js              # SHOTS=dir for screenshots, VIDEO=dir for recordings of the first visit
node tests/check-i18n.js                # the switcher, German dates, translated fields; SHOTS=dir for screenshots
node tests/check-map-relations.js       # the map's Relationships to, no Street View message, source card and drawer; SHOTS=dir
node tests/check-streetview.js          # every map pin has a streetView object; the viewpoint tool fills a pin that has none
python3 tests/test_historic_maps.py     # which vintage sheet covers a place; off means the file is not sent
node tests/check-historic-maps.js       # Then for Britain, Ireland and a covered US place; off for Italy, Canada and France; SHOTS=dir
node tests/check-kinship.js             # kinship.js and archive-kin.js give the same answers as before for every pair; SIZE=400 adds a bigger made-up family
node tests/check-map-follow.js          # the map's Follow a person: only the followed people's pins, chips and counts; SHOTS=dir
node tests/check-map-follow-bar.js      # the follow bar (map.followBar): the bar, the tree overlay, the phone sheet, privacy, reduced motion; SHOTS=dir
python3 tests/test_pages.py
node tests/check-admin-edit.js
node tests/check-admin.js               # SHOTS=dir saves screenshots of /admin and a nav with pages off
python3 tests/test_themes.py            # heritage styles: files, tokens, WCAG AA, the suggestion and its privacy cases
node tests/check-themes.js              # every page in every style, desktop and phone; SHOTS=dir for screenshots
python3 tests/test_occupations.py       # occupations: the rules, the data checks, the browser script against the build, off means unchanged, Stuart, the timeline, the backfill
node tests/check-occupations.js         # the Occupation line, the evidence panel, the map pin, German; SHOTS=dir for screenshots
python3 tests/test_media.py             # archival media: the asset table, assets.json checks, highlights, privacy, off means unchanged
python3 tests/test_highlight_tools.py   # the highlight tools: recovering painted boxes, the contact sheet (needs Pillow: pip install pillow)
node tests/check-media.js               # the archival viewer from every page; SHOTS=dir for screenshots
node tests/check-archival-wiring.js     # every archival picture wired; DIST=path for a real site built with media.viewer on
node tests/check-stories.js             # Family Stories at 1, 2, 6 and 20 stories, Branches, the gear and Settings; SHOTS=dir for screenshots
python3 tests/test_findings.py          # findings grouped by source: which document, 1, 3, 10 and 25 findings, duplicates, later findings, profiles, site pages, privacy
node tests/check-findings.js            # source cards in a browser: the fold, each finding's own passage, counts, links, a profile, a site's page; SHOTS=dir
python3 tests/test_sides.py             # Show side: who is on a side, which sides are offered, the settings checks, off means unchanged
python3 tests/test_story_candidates.py  # story candidates: each detector, every sum against a known answer, living and hidden people, coverage, same bytes twice, the site untouched
node tests/check-sides.js               # Show side on the tree, the map and the timeline, desktop and phone; SHOTS=dir for screenshots
node tests/check-chat.js                # the optional site chat: the button, a question the site can answer, one it cannot; SHOTS=dir
```

## Previewing an engine change against a real site

`build_site.py` uses the `VERSION` file and the `engine/` folder of the checkout it lives in. It does not read `channels.json`. So running it from the local engine checkout builds a site with your uncommitted engine code. Layout assumed: engine and site checkouts side by side.

```sh
# from the folder that holds both checkouts
python3 family-site-engine/build/build_site.py \
  --site English-Family-History --out preview/fitzmaurice
python3 -m http.server -d preview/fitzmaurice 8000      # open http://localhost:8000
```

Run the site's own checks against that build (from the site folder, with `DIST` pointing at it):

```sh
cd English-Family-History
npm install --no-save --no-package-lock playwright@1.63.0 && npx playwright install chromium
DIST=../preview/fitzmaurice node tests/verify-canvas.js
DIST=../preview/fitzmaurice node tests/verify-map.js
DIST=../preview/fitzmaurice node tests/verify-archive.js
```

A site that has turned the Discovery Timeline on also needs `--previous`: `--previous none` for a first build or a trial, or the folder of an earlier build (`--previous preview/old`) to see what the next publication would add. The build stops without it, on purpose.

Keep `--out` outside the site repo, and never commit to or push from a site repo. Site repos are read-only test beds.

### Backward compatibility check (do this before every PR)

Build each site twice, once with the last release and once with the branch, and compare. With `VERSION` unchanged, the output should be identical for any site that does not use the new feature.

```sh
git -C family-site-engine worktree add ../engine-baseline v$(cat family-site-engine/VERSION)
python3 engine-baseline/build/build_site.py --site English-Family-History --out preview/base
python3 family-site-engine/build/build_site.py --site English-Family-History --out preview/new
diff -r preview/base preview/new
```

Repeat for the Italian and Kohlmann sites when they are checked out. Any difference on a site that did not opt in is a bug. A version bump changes the `engine/<version>/` path, so compare before bumping `VERSION`.

## The Discovery Timeline

Optional (`pages.discoveries`, or the older `timeline.enabled`; default off). Full design in `docs/discovery-timeline.md`. What to keep true when changing it:

- **A site that has it off must build byte for byte as before.** The page, the navigation entry, `timeline.css` and `timeline.js`, the `timeline` key of `engine-build.json` and the `discoveries/` files exist only when it is on. `tests/test_discoveries.py` compares a build with and without the engine's change. Do the same `diff -r` on a real site (see the backward compatibility check above).
- **The history is the published site.** `discoveries/state.json` (internal) and `discoveries/history.json` (the page's view) are written by every publication and fetched from the live site by the next one. Do not add a second store. A failed build publishes nothing, so it cannot move the baseline.
- **Fail loudly, never reset.** A missing `--previous`, an unreadable live history or a history from a newer format stops the build. Only a 404 from a live site that never had the timeline is a first activation.
- **Privacy has one door.** `discoveries.is_living` plus `tree.hiddenRegions` decide who is withheld, except that `timeline.showRegions` can release the deceased people of the hidden regions it names (living people are withheld whatever it says, and those finds carry no tree or map link). Withheld people never become claims, are stored only as hashes, and `public_ok` is re-run on every kept find on every build. Anything new that puts a name, a link, a count, a filter value, a picture or a place on the page goes through it. Add the case to `TestPrivacy`.
- **Changing how claims are derived** means bumping `ATOM_SCHEMA`. Sites then rebaseline silently, with no flood.
- **Notes (`discovery` objects, `data/discoveries.json`) override generated finds.** `data/discoveries.json` and `discoveries.suggestions.json` are never copied to the published site.
- **`tools/backfill-discoveries.py` only writes its suggestions file.** Never make it edit data.
- **No dependencies, no network, no model** in detection or headlines. Headlines must be deterministic and contain no long dashes.
- **Tests use made-up data only** (`tests/timeline_fixtures.py`, built from `sample/`). To check real data, build a temporary copy of a site in `/tmp`; never write to a site repo.

## Findings grouped by source

**One source, one parent discovery. Multiple facts, multiple subordinate findings. Never sacrifice evidence detail for visual simplicity.** Full design in `docs/discovery-timeline.md` (Findings grouped by source). What to keep true:

- **One door.** `build/findings.py` is the only place that decides which findings come from one document, and how they are grouped, ordered, deduplicated and counted. The Discovery Timeline, `history.json`, a profile's Discoveries in the tree (`discoveries/people.json`) and `data-findings` blocks in a site's own pages all read it, and the cards are written by one renderer (`group_card` and `card` in `build/timeline_page.py`). Do not list findings any other way, and do not group them anywhere else.
- **Grouping is how findings are shown, never how they are stored.** Every finding stays its own entry in `state.json` and `history.json` with its own headline, type, evidence, confidence, dates and people. A group only lists ids. A duplicate is shown once and kept in the data (`duplicateOf`, `copies`), and a link to it still lands.
- **Same document, not same collection.** `sourceId`, then the record an address names (`url_identity`), then the citation's words. A different record number, page or volume is a different document. A bare repository name groups nothing. Two `sources.json` entries with one title are not merged by their title. Two photographs are two artifacts. Add a case to `tests/test_findings.py` (`Identity`) when changing this.
- **Nothing on a card that a finding did not already make public.** A group's title, address, kind and picture come from its findings or from `sources.json`, and every word goes through the withheld names. A living person's finding is never in a group, a count or a profile.
- **A finding's passage comes from data.** `highlight` on a note names a highlight in `data/assets.json`; the viewer draws it only when it is verified (the archival media rules). Never box a region the data does not give.
- **New research.** When writing notes, give every finding from one document the same `sourceId` (add the source to `sources.json` first), one note per fact, and a `highlight` where the passage has one. A research page uses a `data-findings` block rather than listing findings again.
- **Off means unchanged.** A site without the timeline has no `findings.js`, no `discoveries/` and no change to its tree page; a `data-findings` block keeps what the page put in it.

## Private access and visitor identity

Two optional, independent features. Full design in `docs/access.md` and `docs/visitor.md`. What to keep true:

- **Off means unchanged.** With `access` and `visitor` absent or not enabled, the build has no `_worker.js`, no `robots.txt` the site did not have, no visitor files, no `access` or `visitor` key in `site-config.js` or `engine-build.json`, and no extra tags in any page. `tests/test_access.py` compares builds; also `diff -r` a real site (see the backward compatibility check). Neither feature switches the other on.
- **A password screen in the browser is not security, and the engine does not offer one.** Genuine protection is the Cloudflare Pages worker (`templates/gate-worker.js`, built to `_worker.js`) that checks a signed cookie before serving any file, with `env.ASSETS.fetch` behind it. GitHub Pages cannot do this and the repository of a protected site must be private. Do not add a client-side check, an encrypted-page scheme or anything that sends the files first and hides them after.
- **The password has one home: the `SITE_PASSWORD` secret.** Never in `site.config.json` (`access.check` rejects keys called password, secret, token or key), the schema defaults, the build output, `engine-build.json`, a test that prints it, a log, a cookie or browser storage. The cookie holds an expiry and an HMAC only, signed with a key derived from the password, so a password change ends every session. `tests/check-gate.js` greps the build for the password.
- **The gate fails closed.** No `SITE_PASSWORD`, no content (503). Every response before the cookie check is the entrance page or a refusal. Changes to the worker need a case in `tests/check-gate.js` (and a quick mutation: break the check, see the test fail). The entrance page carries no family names and no picture unless `access.entranceImage` is named, and that picture is public.
- **Access, identity and visibility stay three things.** The password decides who reaches the site. Visitor identity is a preference (where the tree starts), never authentication, never sent anywhere, never in a URL or cookie, stored as one person id in `localStorage`. Which people appear is `isLiving`, `tree.hiddenRegions` and the rest of the site's own rules. Do not let one feed another. The picker offers nobody a page does not already show: living only by default (`visitor.scope`), never placeholders or hidden regions, no living photographs unless `visitor.livingPhotos`.
- **Future features read the visitor through `window.FamilyVisitor`** (see `docs/visitor.md`), after checking it exists. Do not read the storage key directly, and do not use identity to restrict anything.
- **Workflow changes.** `build-site.yml` has the Cloudflare steps. A site that is not protected must run exactly as before. After a release that changes the workflow, each site's `deploy.yml` and `check.yml` tags need a PR. A protected site in `sites.json` carries `"protected": true` and a `"url"`; `tools/autorelease.py` then checks the gate answers 401 instead of expecting 200. Do not edit `sites.json` in a feature PR.
- **Not done, on purpose:** per-person passwords, lockout counters (the free Workers plan keeps no state), the Discovery Timeline on a protected site (it reads the live site's history).
- **Tests use made-up data only** (`tests/access_fixtures.py`, built from `sample/`). To check a real site, build a temporary copy in `/tmp` with names and photographs of living people replaced; never write to a site repo, never print its private data.

## The Photos page

Optional (`pages.photos`, off by default). Full design in `docs/photos.md`. What to keep true:

- **Off means unchanged.** A site without it has no `photos.html`, `photos-index.json`, `photos.js` or `photos.css`, and no other file changes.
- **The pictures come from the asset table as the browser may see it** (`media.public()`), then from the published pages. Never read `people.json` directly for a picture: the privacy rules are in the table.
- **One picture, one tile**, and the build log says what it left out and what it put together. Nothing is dated by a guess.
- **One viewer.** The page hands its pictures to `FamilyMediaViewer`. Do not add a lightbox. Its names are matched with `archive-search.js`.
- **`tools/make-thumbs.py` never changes an original** and never writes over a file. Pillow is for the tool only, not the build.

## Languages

Optional (`language`, default English only). Full design in `docs/languages.md`. What to keep true:

- **A site without `language` builds the same as before.** Its pages and `site-config.js` are byte for byte unchanged (no `language` key, no `data-i18n*` markers, no switcher). Only `engine/<version>/*` differ, because the scripts carry the English words. `tests/test_i18n.py` compares builds; also `diff -r` a real site against the branch base.
- **Every piece of interface text lives in `engine/i18n/en.json` and `de.json`**, with the same keys. A script asks for its words on its first line (`/* @i18n tree kin */`); the build writes them in. Never hard-code English in a script or a template without a key, and never edit one dictionary without the other: `tests/test_i18n.py` fails on any gap.
- **English text in a template equals the English dictionary value**, so an English site gets the same page. Change both together.
- **Research content is never translated by the engine.** A site adds `story_de` style fields; the original shows when the German is missing.
- **Dictionary keys with `_one` and `_other` are plurals**; do not use those endings for anything else. German addresses the reader as Sie. No long dashes in either file.

## The map's relationships and sources

- **One relationship calculation.** `engine/kinship.js` is the only code that works out how two people are related. The tree page and the map both call it, on the same people (`FamilyKinship.pruneHidden`). Do not add a second algorithm, and do not extend the map's older `kinOf` (it serves `map.kinAnchors` only). `tests/check-map-relations.js` compares the map's words with the tree page's for every person, in English and German.
- **Kinship keeps its work, and the answers never change.** `FamilyKinship.create(D)` and `ArchiveKin.create(list)` keep each person's ancestors and the search out from each person, so a site's check over every pair takes seconds. When several chains are equally short, the one chosen is fixed (nearest first, then the order of the people, then parents, children, spouses). A change to how they work out an answer must keep `node tests/check-kinship.js` passing, which compares them with the frozen copies in `tests/kinship_reference/` for every pair; change those copies only when an answer is meant to change, and say so in the PR.
- **One choice.** "Relationships to" is one person id in `localStorage` `tc_viewpoint`, read and written through `FamilyKinship.viewpoint`. A visitor's own answer (`visitor.enabled`) overrides it and is never written to it. Nothing chosen means the map adds nothing.
- **Sources show only what they hold.** `source-preview.js` makes no link, thumbnail or summary the source does not have. A source with neither `file` nor `url` is plain text. See `docs/source-preview.md`.
- **Every map pin has Street View data.** A place with coordinates (`lat` and `lng`) is drawn on the map, and it must have a `streetView` object. `build/validate.py` stops the build if that object is missing or null. A place with no coordinates may leave it null. `tools/streetview-viewpoints.mjs` writes the object for a pin that has none, from the pin's coordinates, and looks up a panorama when the key is in the environment. See `docs/map.md`.
- **A place without Street View says nothing.** No message, no empty button. If Google has no imagery, the object stays and the page does not announce the gap.

## Page toggles, Stories and the settings page

Docs: `docs/site-config.md#pages`, `docs/stories.md`, `docs/admin.md`. What to keep true when changing them:

- **One door for "is this page on".** `build/sitecfg.py` (`page_state`, `load`) decides, and everything else (nav, sitemap, Stuart's index, the tree's map link, validation, the settings page) reads `cfg['_pages']`, `cfg['_off_files']` and `cfg['_toggles']`. Do not test `pages.x` anywhere else.
- **A missing key keeps its old meaning.** `tree`, `map` and `ask` are made only when set; `stories` appears only when the site has a story (`content/stories/*.md`, or a nav entry with `"section": "stories"`) or the key is `true`; `settings` is on unless `false`; `records` is opt-in; `discoveries` follows `timeline.enabled` unless `pages.discoveries` is a boolean. A site that changes nothing must build byte for byte as before. New engine files (`content-pages.css`, `admin.js`, `admin.css`, the timeline files) are copied only when the page is on. Do the `diff -r` on the real sites (see above) after touching any of this.
- **Off means gone.** Not built, not in the nav, not in the sitemap, not in Stuart's index, not linked from the engine's pages; links in the site's own pages become plain text with a warning. `home` cannot be off.
- **`content/stories/` is never published** (the Markdown and drafts stay in the repo). The Markdown renderer (`build/markdown.py`) escapes everything and allows only http, https, mailto, relative and `#` links. Do not add raw HTML.
- **Story tags go through the privacy rule.** Living people and people in a hidden region get no tag (`stories.taggable`). Add the case to `tests/test_pages.py` when changing it.
- **The settings page is static and opt-in** (`admin.enabled`). `noindex`, no nav, no sitemap, no Stuart. The token lives only in `sessionStorage` and goes only to `api.github.com` in an `Authorization` header; never log it, never put it in a URL, never commit one. The CSP in `templates/admin.html` allows no other host. Saving edits `site.config.json` in place and `verify()` refuses any change outside the settings the page owns.
- **The switch rules exist twice** (`build/sitecfg.py`, `engine/admin.js`). `tests/fixtures/pages-cases.json` is the shared set of cases; add a case there whenever the rules change, and both test suites must pass.
- **The pages block has a schema** (`schema/pages.schema.json`, also inlined in `site-config.schema.json`); keep them in step. CI runs the page tests.

## Family Stories, Branches and Settings

Docs: `docs/stories.md`, `docs/settings.md`, `docs/site-config.md#family-stories-and-branches`. What to keep true:

- **One list of stories.** `stories.collect()` is the only place the stories are gathered and ordered (Markdown files plus nav entries marked `"section": "stories"`). The Family Stories page, the dropdown and the earlier and later links all read it. Order: `order` first, then the start date, then undated, ties in the order the site gave.
- **Nothing is made up on a card.** Dates and places come only from what the site wrote (`story` in nav, front matter in Markdown). The picture, summary and reading time are read from the story itself (`PageReader`: not the bar, a caption, a credit or an icon). A missing value is left off, never shown as a placeholder. No model, no network.
- **New stories go under Family Stories.** When writing a new story for a site, mark it `"section": "stories"` (or write it in `content/stories/`). Make it a separate entry in the bar only when the maintainer asks. Pages about a family line are `"section": "branches"`.
- **Settings shows only what works.** A section appears only when the site has the feature (visitor identity, more than one language, the password gate). No dark mode until the styles have one.
- **Preferences stay in the browser, scoped to the site.** `fse-prefs.v1:<root>`, `fse-language:<root>` (the bare `fse-language` is still read), `fs.visitor.v1:<root>`. Never a cookie, a URL or a request. Engine scripts that animate ask `FamilyPrefs.reduceMotion()`.
- **The bar never runs off the side.** Below 1180 pixels it is a menu; above, `nav.js` measures it and sets `data-nav-fit="menu"` when the links do not fit. The menu rules exist twice in `nav.css` (the container query and the `data-nav-fit` copy); change both.

## Heritage styles

Optional (`style.heritage`, default none, which is the Classic Archive). Full design in `docs/themes.md`. What to keep true:

- **Off means unchanged.** A site with no `style` (or `classic`) and no settings page has no `data-heritage` attribute, no `themes/` folder, no `heritage.js` and no extra tag in any page. Its pages, data and `site-config.js` build byte for byte as before. Only `engine/<version>/*.css` and `map-ui.js` differ, because they now read tokens: `diff -r` a real site against the base, and compare screenshots.
- **The engine's CSS reads tokens with the old value as fallback**: `var(--h-accent, #8b0000)`. Never write a bare colour into engine CSS for something a style should change, and never change a fallback.
- **A style is data, not code.** One `engine/themes/<id>.css` of values plus an entry in `registry.json` (and the schema's list). No per-style component rules, no per-style JavaScript. Shared rules live in `themes/base.css`.
- **Every style passes WCAG AA** (`tests/test_themes.py` computes it from the files). Change a colour, run it.
- **Classic is no attribute at all.** The aliases in `base.css` would otherwise override a site's own colours.
- **The suggestion only suggests.** It never writes a setting, reads no living person, no hidden region and no placeholder, returns no name, and never suggests the Jewish and Ashkenazi style (nothing in the data can say it). Add a case to `Suggestion` in `tests/test_themes.py` when changing it.
- **Ornaments and textures are small inline SVG or CSS**, off for reduced data and Save-Data. No flags, no stereotype imagery, no raster images, no fonts from another host.
- **The settings page owns `language.*` and `style.*` too.** `verify()` in `engine/admin.js` refuses a change to any other member.

## Occupations

Full design in `docs/occupations.md`. What to keep true:

- **One store, one rule.** `person.occupations[]` in `people.json` is the only place an occupation lives. `build/occupations.py` and `engine/occupations.js` hold the same rules (state, order); `tests/test_occupations.py` checks they agree. Do not work the state or the order out anywhere else. The tree, the map, Stuart's index and the Discovery Timeline all read it.
- **Nothing is made up.** No occupation inferred from a name, place or spouse, no source invented, no box drawn on a picture unless the data gives `image.highlight`, no explanation of a trade shown unless the data holds it. A record without a picture says so.
- **Off means unchanged.** `occupations.js` and `.css` (and the source preview files they use) go to the tree and the map only when some person has an occupation with a title and `occupations.enabled` is not `false`. A site with none builds without any extra tag or file; `tests/test_occupations.py` compares builds. Sites that do have occupations change visibly on purpose: say so in the PR.
- **The panel is not hover only.** It opens on click, tap or Enter, closes with Escape, returns focus, is a bottom sheet on a phone and keeps 44 pixel targets. It reuses `FamilySourcePreview` for the full record.
- **Backfill suggests, never edits.** `tools/backfill-occupations.py` writes `occupations.suggestions.json` (never published), skips living people, placeholders and hidden regions, and marks every suggestion `unverified`.
- **Tests use made-up data only** (`tests/occupation_fixtures.py`, built from `sample/`).

## Archival media

Optional (`media.viewer`, default off; the family tree uses the viewer either way). Full design in `docs/archival-media.md`, what the sites show in `docs/archival-media-audit.md`. The rules, the same as in the doc:

1. **Every meaningful archival image is wired to the one viewer through the shared selector list** (`engine/media-selectors.json`, read by `build/media.py` and passed to `engine/media-viewer.js`); a page generator may not bypass it.
2. **Highlights come from data, only verified ones show, coordinates are fractions of the clean file, and the original scan is never modified.** `build/media.py` (`public`) is the one door: verified, not on a photo, not on a baked image, not supporting a living or hidden person, not covering the page (the size cap, `HIGHLIGHT_MAX_AREA`, the same number as `FamilyHighlights.MAX_AREA` in `engine/media-viewer.js`).
3. **Every document image is the clean, unmarked original.** Boxes are never painted into a file; highlights exist only as regions so a visitor can switch them off and see the original. A baked image already on a site is kept until a clean one exists (never remove the boxes from a picture, never recompress or overwrite one). A file whose name contains `highlight` or `boxed` is baked (`BAKED_NAME`). A baked image that was not already on the merge base is a warning ("new painted image, clean original required"); existing ones are listed as needing a clean original. The build never fails for this.
4. **Every viewer string exists in English and German** (`media.*` in `engine/i18n/*.json`).
5. **Living people are never more exposed in the viewer than in the tree**: by name only, no years, no highlight.
6. **Locating a region is research work done in asset prep, never guessed in the browser or the build.** `tools/suggest-highlights.py` only writes its suggestions file, marks everything unchecked, and boxes nothing without OCR.
7. **`tests/check-archival-wiring.js` must pass for every site build** (with `DIST=` a build made with the viewer on).

### Highlights: the rule

The same five paragraphs as "Highlights: the rules for the researcher" in `docs/archival-media.md` (`tests/test_media.py` keeps the two copies word for word the same; change both or neither):

**Every document gets regions or a reason.** When a record with an image is added, its entry in `data/assets.json` must have either `highlights` (one region for each line, entry or field that the site cites from it) or `"highlightsNeeded": false` with a `highlightNote` saying why (for example "single entry certificate", "letter, the whole page is relevant", "photograph"). The build lists every document that has neither, by type, as a warning. It never fails the build for this.

**Box the evidence, never the page.** A region marks only the line, row group, entry, stamp or article that the site cites from that record, never the whole document. A region covering most of the picture is not drawn. A single entry record is flagged `highlightsNeeded: false` rather than boxed.

**Clean file, regions in data.** Every document image must be stored as the clean, unmarked original. `file` is that clean image exactly as fetched. Highlights exist only as regions (fractions of that file), so a visitor can always switch them off and see the original. No box, tint or mark is ever drawn into an image that goes on a site. A researcher who only has a marked copy must fetch the clean original. If that is impossible, the image stays flagged as baked (a file whose name contains `highlight` or `boxed` is treated as baked), with a note listing it as needing a clean original, and it gets no overlay until a clean file replaces it.

**Placed, checked, then approved.** Every region is placed by reading the page, anchored to something countable (the line number, the first and last row of the household, the column headers), with the words it should contain in `transcription`. It is crop checked with `tools/check-highlights.py`, and the contact sheet goes in the PR. It is drawn only once the owner has marked it `verified` with `verifiedBy` and `method`. A region that cannot be placed with certainty is left out and noted. No box is better than a wrong box.

**People.** A region that marks a person names them in `supports.personId`. No region is added on a record about a living person.

How the engine holds to it:

- **One rule for a region in the browser, one in the build.** `FamilyHighlights` (the first part of `engine/media-viewer.js`) decides what is drawable, whether highlights are on, and how they look; the viewer, a picture in a page and the box on an occupation's evidence (`engine/occupations.js`) all ask it. `build/media.py` has the same rules for the build (`too_large`, `region_warnings`, `public`). Do not test a region anywhere else.
- **Missing regions are a warning and a report line, never an error.** `media.check` runs on every site, with or without `data/assets.json`. The report (`report_lines`, and `python3 build/media.py --site <site>`) uses asset ids, highlight ids, person ids and file names only: never a label or a name, because a record may be about someone living.
- **A new painted image is a warning, never an error.** `baked_warnings` compares each baked file with the site's merge base (`main`, or `GITHUB_BASE_REF` in a pull request). A file not already on that base is named as a "new painted image, clean original required". Existing baked images keep working and are listed in the report as "clean original needed". If git cannot say what the base is, there is no new-file warning, so a build of a live site on main, or a fixture with no git, stays quiet.
- **The visitor's choice is one value.** `highlights` in `engine/prefs.js` (on by default, kept per site under `fse-prefs.v1:<path>`), read and written only through `FamilyHighlights.on/set/onChange`, shown as `html.fse-hl-off`. The viewer's Highlights button, the H key and the row on the Settings page all change that one value. The owner's switch is `media.highlights: false`.
- **The look is two CSS variables.** `media.highlightStyle` (`marker` by default, or `gold`) sets the engine's own defaults; a heritage style may set `--mv-hl-line` and `--mv-hl-fill`. `engine/occupations.css` carries the same two rules as `engine/media-viewer.css`.
- **A thumbnail is always clean.** A box is drawn in the viewer and over a record shown whole in a page, nowhere else (`whole` and `CLEAN` in `engine/media-viewer.js`). Nothing in the engine may render a picture with its regions into a new image.
- **Nothing here is family data.** Engine code, tests and docs examples use the sample site only (`sample/`, `tools/make-sample-census.py`, `tests/media_fixtures.py`).

Off means unchanged: with `media.viewer` off there is no `media-assets.json`, no `media` key in `site-config.js`, no viewer tag and no `data-asset` on any page but the tree page. `tests/test_media.py` checks it; also `diff -r` the real sites. Keep `#lightbox`, `#lbImg` and `.lb-text`: the sites' own tests read them. Tests use made-up data only (`tests/media_fixtures.py`).

## Show side

Optional (`sides.enabled`, off by default). One choice on the family tree, the family map and the Discovery Timeline that shows one side of the family. Full design in `docs/sides.md`. What to keep true:

- **Off means unchanged.** With `sides` absent or not enabled there is no `sides.js` or `sides.css` in the build, no `sides` key in `site-config.js`, and no extra tag in any page. The choice and its chip are put into the page by the script, so the templates are the same either way. `tests/test_sides.py` compares builds.
- **One place decides.** `engine/sides.js` says who is on a side (blood, married in, `include`, `exclude`), which sides are offered and what is chosen. The tree, the map and the timeline ask it and draw their own way. It reads the visitor through `FamilyKinship.viewpoint` and never writes a person's id to the address or to storage. `engine/kinship.js` is still the only code that works out a relationship.
- **Sides come from relationships.** Never from surnames, regions or `map.branches`. `tree.sides` is a layout and has nothing to do with it.
- **It is a way of looking, not privacy.** Search finds everyone the site shows, and a link to a hidden person shows everyone and says so. It shows nothing a page did not already show.
- **The same people everywhere.** Counts are people after `FamilyKinship.pruneHidden`. The map narrows events in `eventPasses`, where the Family filter does. The timeline reads a finding's people from the public `discoveries/history.json`.
- Checks: `python3 tests/test_sides.py`, `node tests/check-sides.js` (`SHOTS=dir` saves screenshots), with `tests/sides_fixtures.py`.

## Site chat

Optional (`chat.enabled`, off by default). A second button beside Ask Stuart that answers from the site's own pages through an endpoint the site runs. Full design in `docs/chat.md`. What to keep true:

- **Off means unchanged.** With `chat` absent or not enabled there is no `chat.js` or `chat.css`, no `chat/index.json`, no chat tag in any page, and no `chat` key in `engine-build.json` or `site-config.js`. `tests/test_build.py` (`TestChat`) checks it.
- **Ask Stuart stays as he is.** `pages.ask` and `engine/stuart.js` are the archivist in the browser. The chat does not replace him, and it does not turn him on.
- **One index.** `build/chat_index.py` is the only place that decides which passages the chat may send. Living people are a name and their relationships (parents, spouse, children). People in `tree.hiddenRegions` are left out, except a suspected relative the tree already shows. A sentence that names someone withheld, or that adds a year or a home to someone living, is left out. When `privacy.hideLiving` is on, the index is built from the anonymous copy the rest of the build uses, so a living person is only the relationship the site shows, and the same sentence rule applies to that relationship. `privacy.check` reads `chat/index.json` with every other file.
- **The key stays on the service.** `chat.endpoint` is an https address with no user, password, query or fragment. `tools/chat-proxy.py` reads `CHAT_API_KEY` from the environment. Nothing in the repository is a key.
- **The words are in both dictionaries** (`chat.*` in `engine/i18n/en.json` and `de.json`). The site's own name and greeting can add `_de`.
- Checks: the chat cases in `python3 tests/test_build.py`, and `node tests/check-chat.js` (`SHOTS=dir` saves screenshots).

## Story candidates

`tools/story-candidates.py` suggests family stories a site's research can support, each with an evidence pack. Step 1 of the story pipeline (candidates, Story Scout, Story Writer, check, the maintainer approves). Full design in `docs/story-candidates.md`. What to keep true:

- **It suggests, never edits.** It reads `data/`, `content/stories/` and `site.config.json` and writes only `story-candidates.json` and `story-candidates.md` (and a `.gitignore` of `*` in its default folder). It refuses an output folder inside the site other than `story-candidates/`, and `build/build_site.py` never copies that folder. A site that never runs it builds exactly as before.
- **Privacy has the timeline's door, and a wider match for the name.** `discoveries.build_snapshot`, `is_living` and `public_ok` decide who is withheld. `public_ok` matches the full display name; the tool also matches a short form of that same person (no maiden name in brackets, a middle name left out, `knownAs`, a quoted nickname, a name variant, and a first name no one else uses). A shared first name, a month, a surname alone and a two-letter name are not matched on their own. Do not put that wider match in `public_ok`: it would change the published timeline. A living relative is a name and a relationship, with no id; people in a hidden region are left out entirely, `timeline.showRegions` or not. Add the case to `Privacy` in `tests/test_story_candidates.py` when changing it.
- **One document is what `build/findings.py` says.** Facts are the engine's claims and the researcher's findings as the timeline reads them (`discoveries.overlay`); nothing is inferred from free text, and what is missing is a gap.
- **A sum is not a fact.** "What the dates add up to" (ages, a widowhood, children lost, distances), the sentences in brief, the life that joins a person's threads and "across the family" are worked out from dated claims only, kept apart from the facts, marked as worked out, and each lists the claims it came from. Exact only from a full date the data does not call approximate, "about" otherwise, and a "before", "after" or "between" date is not used. Nobody living or hidden is counted, dated or named in one. Add the case to `Sums` in the tests, with a known answer, when adding or changing one.
- **No dependencies, no network, no model.** Thresholds and weights are in one block at the top of the tool. The same data gives the same bytes. No long dashes in what it writes.
- **Tests use made-up data only** (`tests/story_fixtures.py`, built from `sample/`). To try a real site, run it on a temporary copy; never write into a site repo.

## Style

Plain words, no em dashes, no marketing tone. Match the existing docs and comments.
