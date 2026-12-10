# Family Stories

Every story about the family in one place: a page called Family Stories (`stories.html`) and a dropdown of the same name in the navigation bar. A story is either a Markdown file in the site's repository (`content/stories/`), or one of the site's own HTML pages marked as a story in `nav`. Both kinds are in one list, in the order of the events they tell, and the page and the dropdown read that one list (`stories.collect` in `build/stories.py`), so they never disagree.

## Adding a story

This is how a new story gets onto the site, and it is the rule for anyone (or any assistant) writing one:

- **A new story goes under Family Stories.** Write it as a Markdown file in `content/stories/`, or as a page of the site's own with an entry in `nav` that says `"section": "stories"`. Nothing else is needed: the dropdown, the card on the Family Stories page and its place in the order are made by the build.
- **A separate page only when asked for.** A page that should stand on its own in the bar is an ordinary `nav` entry without `section`.
- **A family line is a branch, not a story.** Pages about one line of the family (the Crosbys, the Falckes) are marked `"section": "branches"` and go under [Branches](site-config.md#family-stories-and-branches).

## Writing a story

Put a file in `content/stories/`, named for the story (`the-crossing.md`). It starts with a block of settings between `---` lines, then the story:

```
---
title: The Crossing
date: 1923-04-02
cover: images/crossing.jpg
coverAlt: The ship at the dock in Liverpool
people: [arthur-hartley, marguerite-moreau]
summary: How Arthur left Leeds, one March morning.
---
Arthur left Leeds on a grey morning in March.

## The docks

Markdown works as you would expect: **bold**, *italic*, [links](https://example.org), lists, quotes and pictures.
```

| Setting | |
| --- | --- |
| `title` | Required. |
| `date` | Optional: `1923`, `1923-04` or `1923-04-02`. When the events of the story begin. The stories are in this order, earliest first; a story with no date goes last. |
| `dateEnd` | Optional: when they end. The card then says "1923 to 1931". |
| `places` | Optional: where the story happens, `[Leeds, Soho]`, shown as written. |
| `order` | Optional: a number. Stories with one come first, in that order, for when a telling order makes more sense than the dates. |
| `cover` | Optional: a picture in the site (`images/crossing.jpg`) or an `https` address. Shown on the list and at the top of the story. |
| `coverAlt` | A short description of the cover for people who cannot see it. |
| `people` | Optional: ids from `people.json`. Each becomes a tag that links to that person on the family tree. |
| `summary` | Optional: two or three sentences for the card. Without it, the first two or three sentences of the first paragraph. |
| `draft` | `true` keeps the story off the site while you write it. |

The Markdown the page understands is headings, paragraphs, bold, italic, links, pictures, lists, quotes, rules and code. A `#` heading in a story becomes a second-level heading, because the story's title is the page's main heading. Anything that looks like HTML is shown as text and never runs, and a link can only go to `http`, `https`, `mailto`, another page of the site, or a place on the same page. Pictures are paths from the top of the site (`images/crossing.jpg`).

## A story that is a page of the site's own

A story the site wrote as its own HTML page (`immigration.html`, say) keeps its file name and its look. Mark its entry in `nav`:

```json
{ "href": "immigration.html", "label": "The Immigration", "section": "stories",
  "story": { "from": "1890", "to": "1930", "places": ["San Bartolomeo in Galdo", "New Rochelle"],
             "summary": "Two or three sentences for the card." } }
```

`story` takes `from`, `to`, `places`, `cover`, `coverAlt`, `summary` and `order`, all optional, with `summary_de` for German (and `label_de` on the entry for the title). What it leaves out is read from the page: the first picture in the story (not one in the bar, not an icon or a logo), the first two or three sentences of the first real paragraph (not a caption, a credit or a note), and the reading time from the page's words. Dates and places are shown only when the site gives them; nothing is guessed and nothing is shown as a placeholder. See [the nav settings](site-config.md#family-stories-and-branches).

## What the build makes

- `stories.html`: Family Stories. One to three stories are told large, picture beside the words, each half the row, the side changing from one to the next. From four on the cards form a grid; from eight, when the dates span more than one century, there is a section for each century. Each card has the picture, the dates and places, the title, the summary and the reading time, and the whole card is one link. On hover the picture grows a little and the arrow moves; with less motion asked for (on the device or in [Settings](settings.md)) nothing moves.
- `story-<file name>.html`: one page for each Markdown story, with links to the earlier and the later story. `the-crossing.md` becomes `story-the-crossing.html`.
- Family Stories in the navigation bar: the name opens `stories.html`; the chevron beside it (and resting the pointer on it) opens the list of stories. It takes the place of the first story page in `nav`; for a site whose stories are all Markdown it sits just before Ask Stuart. Story pages are not entries of their own in the bar. A site with no story has no Family Stories entry.

The Markdown files themselves are never published; only the pages made from them. Two files that would make the same page, a missing title, a date that is not a date, or a person who is not in `people.json` stop the build with the file named. A cover or picture that is missing from the site is a warning.

## People tags and living people

A tag links to the person on the family tree, so a story never shows anyone the tree does not. People who are living, and people in a group the tree hides (`tree.hiddenRegions`), get no tag, and the build says so. If the family tree page is turned off, the names are shown as plain text.

## Turning it on and off

`pages.stories` is `true`, `false`, or an object (`file`, `title`, `description`, `heading`, `lead`, `stylesheets`). When the key is not there the page appears as soon as the site has a story. `false` hides the page, the dropdown and every Markdown story; pages of the site's own marked as stories go back to being plain links. See [the pages settings](site-config.md#pages).

## Style

The page uses the site's own colours and fonts (`--ink`, `--cream`, `--gold`, `--gold-dark`, `--font-display` and `--font-body`, from `tokens.css`, the theme and the heritage style), in `engine/content-pages.css`. The overview's classes start with `fs-`. Put your own stylesheet in `head.stylesheets` or the page's `stylesheets` to change it.
