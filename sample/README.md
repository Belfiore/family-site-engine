# The sample site

A made-up family, the Hartleys of Leeds and the Moreaus of Lyon and Soho, built with the engine. Nothing here is a real person: the names, dates, records and pictures were all made up for testing.

It does two jobs:

- **The engine's tests run against it** (`tests/test_build.py` and `tests/check-sample.js`). It uses almost every setting, including the ones the real sites leave off (pictures on cards from a person's media, couples drawn together automatically, a hidden region with a suspected relative kept, living people with dates), so a change that breaks any of them shows up here first.
- **It shows a record with several entries.** `images/records/census-1881-park-row.png` is a made-up census page with five households. `data/assets.json` marks the three lines of one household with verified regions, and flags the other three record pictures as needing none, each with its reason. The page is drawn by `tools/make-sample-census.py`, which also prints the regions and checks them against the data (`--check`), so the boxes sit on their rows exactly. Every name on the page is invented.
- **It is a starting point for a new site**: copy `site.config.json`, the data files and a page, and change them for the family. See `docs/adding-a-site.md`.

Build it with:

```sh
python3 build/build_site.py --site sample --out _site
```

The same command publishes it. A push to `main` of the engine repository builds the sample and GitHub Pages serves that build at <https://belfiore.github.io/family-site-engine/>. The workflow is `.github/workflows/demo-site.yml`. It can also be run by hand from the Actions tab.

This file is not published (`publish.exclude` in `site.config.json`). The build tests check that the exclude is honoured, so the setting stays. The demo is the built site, not this file.
