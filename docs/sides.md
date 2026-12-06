# Show side

Optional. A site can let each visitor pick one side of the family, and the family tree, the family map and the Discovery Timeline then show only that side. It is off unless the site turns it on, and a site that leaves it off builds and behaves exactly as before.

It is a way of looking, not a privacy setting. It hides nothing from anyone: "All" is one click away, and search still finds everybody the site shows. Who may be shown at all stays with the site's own rules (`isLiving`, `tree.hiddenRegions`).

```json
"sides": { "enabled": true }
```

## What a visitor sees

One choice, "Show side", with "All" first and then the sides:

| Page | Where the choice is | What it does |
| --- | --- | --- |
| Family tree | In the header, beside the search | The cards of people who are not on the side are taken away (not dimmed), and the tree is drawn again for the people who are left, so there are no gaps. "All" draws the whole tree again. |
| Family map | In the key, above the Family box | Only the events of people on the side are drawn. The pins, the counts in the key, "Beyond", "Not yet on the map", "View as list" and the map's timeline all follow. It works together with the Family filter, the key, the years and "Follow a person". |
| Discovery Timeline | In "Filter findings", after the "Family line" chips | A finding is shown when at least one of its people is on the side, or when it is about no one. Each day's sentence and "new since your last visit" count what is showing. The "Family line" and type chips still work on top. |

![The family tree with Arthur's family showing: the choice in the header, the chip under it, and only that side's cards](images/sides/tree-desktop.jpg)

The pictures on this page are the made-up sample family, with a few more made-up people added by the tests.

While a side is on, every one of these pages shows a chip: "Showing: Arthur's family (15 of 22)" with a cross. One click on it goes back to All. The numbers are people: the people on the side, of the people the site shows. A change of side is also said to screen readers.

The choice is remembered. It is written to the address (`?side=arthur`) and to the browser's `localStorage`, so it carries from the tree to the map to the timeline and survives a reload. The address wins over what the browser remembers, so a link can be shared. An id that is not offered (a typing mistake, or a side the site no longer has) means All, without a message.

| | |
| --- | --- |
| ![The family map with Margot's family showing](images/sides/map-desktop.jpg) | ![The Discovery Timeline with Margot's family showing and the filters open](images/sides/timeline-desktop.jpg) |

On a phone the choice sits in the same places: under the search on the tree, in "Key and filters" on the map, and in "Filter findings" on the timeline.

| Tree | Map | Timeline |
| --- | --- | --- |
| ![The tree on a phone](images/sides/tree-phone.jpg) | ![The map on a phone](images/sides/map-phone.jpg) | ![The timeline on a phone](images/sides/timeline-phone.jpg) |

### Someone the side is hiding

Search still finds everyone, on the tree and in the map's "Follow a person":

- A person who is not on the side that is showing has a line under their name saying where they are: "On Margot's family, which is not showing", or "Not on the side showing" for someone who is on no side.
- Picking that person does not change the side. It shows "Show all sides to see this person". One click or Enter on that shows everyone and opens the person.

![Search on the tree finds Claire Moreau while Arthur's family is showing, and offers to show all sides](images/sides/tree-search-desktop.jpg)

A link straight to a person (`family-tree.html#/person/pierre-moreau`, or `map.html?person=...`), a name in a profile, or a step in "how are we related" can also lead to someone the side is hiding. Then everyone is shown, the person opens, and the chip says so: "Showing everyone, so Pierre Moreau can be seen."

## Who is on a side

A side is worked out from parents, children and partners. Never from a surname, a region or a family line (`map.branches`).

1. **Blood.** The side's root, every ancestor of the root, and every descendant of any of those people.
2. **Married in.** A husband, wife or partner of someone from step 1. Turn this off with `"marriedIn": false`.
3. **The site's own corrections.** `include` adds people to a side, `exclude` takes people off it.

So in the sample family, Arthur's side is his parents and grandparents and everyone descended from them (his children and grandchildren too), plus the people who married in: 15 of the 22. Margot's side is 12. Arthur, Margot, their children and grandchildren, and their son's wife are on both sides, and are shown under either. Two people are on neither (a woman in an old photograph whom nobody has named, and a possible cousin nobody has placed): they are shown only under All, which is why the chip gives a count.

Things that follow from the rule:

- Cousins who married, a step parent, a half brother, a second husband: each person is on every side they are reached from. Nobody is forced onto one side.
- Living people follow the same rule as everyone else. The choice shows nothing a page did not already show, and adds no detail about anyone.
- A person in a hidden region (`tree.hiddenRegions`) is on no side and in no count. A business associate on the map (`map.associates`) goes with the family member they are filed under.
- The count is of the people the site shows, after hidden regions are taken out.

## Which sides are offered

**The site's sides.** `sides.list` if it has entries. Otherwise the entries of `map.families` that have exactly one root, so a site that already has the map's Family filter needs no new settings. The entry with the id `both`, and any entry with more than one root, is left out.

**The visitor's own sides.** When the visitor has said who they are ([visitor identity](visitor.md)), or has chosen a person under "Relationships to", that person's father's side and mother's side are offered first: "My father's side" and "My mother's side" for a visitor, "Daniel's father's side" for a chosen person. How they combine with the site's sides:

- The person is the root of one of the site's sides (Arthur himself): only the site's sides are offered, under the site's labels.
- A parent's side holds exactly the same people as one of the site's sides: the two are one choice. It reads "My father's side" and keeps the site's id in the address.
- A parent is missing from the data: no side is offered for that parent.
- Both parents have nobody further back, so the two sides hold the same people: neither is offered.
- Nobody has said who they are and nothing is saved: the site's sides are offered, with their labels.

A side with nobody on it, a side with everybody on it, and a side that holds the same people as one already listed are not offered. A site can have one side, two, or more.

When the person changes (the visitor says who they are, forgets it, or picks someone else under "Relationships to"), the sides are worked out again. If the side that was showing is no longer offered, everyone is shown and the chip says so.

The person is read through `FamilyKinship.viewpoint`, the same as the tree and the map. Their id is never written to the address. The ids the visitor's own sides get (`my-father`, `my-mother`) say nothing about who the visitor is.

## Settings

| Setting | Default | |
| --- | --- | --- |
| `enabled` | `false` | Turn "Show side" on |
| `pages` | `["tree", "map", "timeline"]` | The pages that get the choice. A page the site does not have is skipped |
| `list` | none | The site's own sides. Empty or left out: the one-root entries of `map.families` |
| `list[].id` | | Short name used in the address. Letters, digits, `-` and `_`. Not `all`, and not starting with `my-` |
| `list[].label` | | What the visitor reads. `label_de` and so on for a site with more than one [language](languages.md) |
| `list[].roots` | | Person ids the side starts from |
| `list[].include`, `list[].exclude` | none | Person ids always on the side, and never on it |
| `marriedIn` | `true` | Husbands, wives and partners of people on a side are on it too |

```json
"sides": {
  "enabled": true,
  "pages": ["tree", "map", "timeline"],
  "list": [
    { "id": "arthur", "label": "Arthur's family", "roots": ["arthur-hartley"], "include": [], "exclude": [] },
    { "id": "margot", "label": "Margot's family", "roots": ["marguerite-moreau"], "include": ["pierre-moreau"] }
  ],
  "marriedIn": true
}
```

`python3 build/validate.py --site .` (and the build) stops on a person id that is not in `people.json`, an id used by two sides, an id the engine keeps for itself, a side with no root, and a page name other than `tree`, `map` and `timeline`.

## What is stored, and where

- The address: `?side=<id>`, on the three pages.
- `localStorage`, under `fse-side.v1:<path of the site>`: the id of the side, nothing else. The path is part of the key because several sites can share one address. If the browser blocks storage, the choice still works for the page and travels in the address.

Nothing is sent anywhere.

## What it does not change

- `tree.sides` (which family is drawn on the left of the tree and which on the right). That is a layout and stays as it is. With a side showing, the tree is still laid out by the same rules, for fewer people.
- The map's Family filter, the timeline's "Family line" chips, "Relationships to" and "Who are you?". They all still work, alone and together with a side.
- How relationships are worked out and worded (`engine/kinship.js`). A profile, "how are we related" and Stuart know everyone, whatever side is showing.
- Which people a site shows, and what it shows about them.

## For engine work

- `engine/sides.js` is the one place that decides who is on a side, which sides are offered and what is chosen. The tree, the map and the timeline ask it (`window.FamilySides.start(...)`) and draw their own way. `engine/sides.css` holds the look. Both are copied only when `sides.enabled` is on, and a page gets the two tags only if it is one of `sides.pages`.
- The choice and its chip are put into the page by the script, so the page templates are the same with it on or off.
- Off means unchanged: no `sides` key in `site-config.js`, no file, no tag. `tests/test_sides.py` compares builds.
- Checks: `python3 tests/test_sides.py` and `node tests/check-sides.js` (`SHOTS=dir` saves screenshots), on the made-up family in `tests/sides_fixtures.py`.
