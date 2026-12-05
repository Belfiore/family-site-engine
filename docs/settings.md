# Settings

Every site has a Settings page for its visitors (`settings.html`), behind a gear at the far right of the navigation bar. It gathers the visitor's own preferences in one place instead of a row of small controls in the bar. It is not the owner's settings page at `/admin/` ([the settings page for the site's owner](admin.md)); nothing here changes the site for anyone else.

## The gear

- A gear icon at the far right of the bar, on every page. A site can ask for a round portrait with a small gear badge instead (see [The portrait](#the-portrait)). Resting the pointer on it, or reaching it with the keyboard, shows the word "Settings"; screen readers hear "Settings". It is a link to the page, not a menu.
- In the menu on a narrow bar it is the last entry, with its name: Settings.
- On the Settings page it is lit.

## The portrait

By default the Settings link is the plain gear icon. A site can show a small round portrait in its place, in a ring the colour of the bar's links, with a gear badge at its corner: Edward (the same photograph and crop as Stuart's portrait, `engine/img/stuart-portrait.webp`) or a picture of its own. The words "Settings" are in the link either way, so screen readers say them and the tooltip shows them. In the menu on a narrow bar the entry is the portrait, the badge and the word.

Engine 2.2 showed Edward's portrait by default. The default is the gear again now, because a portrait of Stuart next to Stuart's own button read as a second Stuart. A site that wants the portrait asks for it with `"edward"`.

`pages.settings.avatar` in `site.config.json` changes it:

| `avatar` | The link shows |
| --- | --- |
| missing, `false`, `"gear"` or `"none"` | the plain gear icon |
| `"edward"` or `true` | Edward's portrait (the engine's own file) with the gear badge |
| `"images/me.jpg"` or an `https` address | that picture, round, with the gear badge. Give a square picture of at least 64 pixels; it is shown 32 pixels wide and cropped to a circle |

```json
"pages": { "settings": { "avatar": "images/grandma.jpg" } }
```

A picture that is not in the site, or an address with spaces or quotes, is a warning at build time and the plain gear is shown. The ring and the badge take their colours from the bar (the ring from the link colour, the badge gold with an ink outline), so the link reads on a dark bar and on a light one.

## What can be set

A section appears only when there is something real to choose.

| Section | Shown | What it does |
| --- | --- | --- |
| Who are you? | on a site with [visitor identity](visitor.md) | Shows who the family is being shown as, with "Choose someone else" (or "Choose who you are") and "Forget me on this device". The picker is the same one as on the first visit. |
| Language and region | on a site with more than one [language](languages.md) | The languages the site offers. Choosing one loads the page again in it. Dates and numbers follow the language ("12 March 1891", "12. März 1891"); there is no separate regional setting, because the engine has none to offer. |
| Appearance: Text size | always | Standard, Large (112.5 percent) or Larger (125 percent). The root size of every page of the site, so everything measured in `rem` grows with it, as the browser's own text size would. |
| Appearance: Motion | always | "Follow this device" or "Reduce motion". Reduce motion does what the device's own setting does, for this site only: the tree does not glide, the map does not fly, fades and glints stop. When the device already asks for less motion, the page says so. |
| Appearance: Highlights on records | on a site that draws at least one highlight (engine 2.6.0) | On or Off. A highlight is the box that marks, on a record's scan, the line or entry the site cites ([archival media](archival-media.md)). This is the same value as the Highlights button beside a record in the viewer: change it in either place and the other follows. It covers the viewer, pictures in ordinary pages and the box on an occupation's evidence. A site with no verified region and no occupation box has no such row, and neither has one whose owner has switched highlights off (`media.highlights: false`). |
| Privacy and data | always | What is kept and where. "Lock this device" on a protected site ([private access](access.md)). "Reset all settings", which asks first, then puts text size, motion, highlights and language back and forgets who the visitor is. |

There is no dark mode: the heritage styles are light only, and a setting with nothing behind it is not shown.

Each change is saved the moment it is made. A small "Saved" appears at the foot of the screen and is read out by screen readers (`role="status"`). There is no Save button.

## Where it is kept

Only in the visitor's browser, for this site. Nothing is sent anywhere, there is no account and no cookie for it.

| Key in `localStorage` | Holds |
| --- | --- |
| `fse-prefs.v1:<path of the site>` | Text size, motion and highlights, only when they differ from the defaults |
| `fse-language:<path of the site>` | The language chosen. A choice saved under the older key `fse-language` (before engine 2.0.0) is still honoured until the visitor chooses again |
| `fs.visitor.v1:<path of the site>` | Who the visitor is ([visitor identity](visitor.md)), unchanged from before |

The path is part of each key because several sites can share one address (`belfiore.github.io/<site>`).

## For other scripts

`engine/prefs.js` is loaded in the head of every page, so the page is drawn with the text size and motion from the start. It sets `data-fse-text` and the classes `fse-reduce-motion` and `fse-hl-off` on `<html>` (the rules are in `nav.css`, and in `media-viewer.css` and `occupations.css` for the highlights) and offers:

```js
FamilyPrefs.get('textSize')       // 'standard', 'large' or 'larger'
FamilyPrefs.get('motion')         // 'device' or 'reduce'
FamilyPrefs.get('highlights')     // 'on' or 'off' (engine 2.6.0); FamilyHighlights in media-viewer.js is the one that reads and writes it
FamilyPrefs.reduceMotion()        // true when the device asks for less motion, or the visitor chose it here
FamilyPrefs.on(fn)                // fn(name, value) after a change
```

An engine script that animates asks `FamilyPrefs.reduceMotion()` (falling back to the media query where there is no `FamilyPrefs`). The language is read through `FamilyI18n` and the visitor through `FamilyVisitor`, as before.

## Turning it off

`"pages": { "settings": false }` removes the page, the gear and `prefs.js` from a site. A file name or an object (`file`, `title`, `description`) renames it.

## Files

`build/settings_page.py` (the page, with every control in place), `templates/settings.html`, `engine/settings.js` (makes the controls work), `engine/settings.css` (classes start with `stg-`), `engine/prefs.js`. The words are in `engine/i18n/*.json` under `settings.` Tests: `tests/test_pages.py` (`TestSettingsPage`) and `tests/check-stories.js`.
