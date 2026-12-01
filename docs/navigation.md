# The navigation bar

The bar at the top of every page is made by the engine, the same on every page and every site. Its markup comes from `build/pages.py` (`nav_html`), its look from `engine/nav.css` and its behaviour from `engine/nav.js`. A site has no setting for how it fits: it lists its pages in `nav` ([site settings](site-config.md#nav)) and the bar does the rest.

## How it fits

The bar does not switch layout at a fixed window width. After every change of its own width (resizing the window, browser zoom, larger text, Stuart's drawer opening beside the page, a longer label in another language) `nav.js` measures the logo, the links and the controls on the right, and chooses the largest layout that fits. It sets `data-nav-mode` on the bar:

| Mode | What the bar shows |
| --- | --- |
| `full` | Every link in the bar, the controls on the right. |
| `more` | The first links in the bar, in the order of `nav`, and the rest under a **More** button. At least two links stay in the bar. |
| `menu` | A menu button. It opens a panel with every link, one under the other. The controls stay in the bar. |
| `tight` | As `menu`, with the controls moved to the foot of the panel too, when the bar cannot hold the logo, the controls and the button. A long family name takes up to three lines, set a little smaller. |

The order of `nav` is the order of importance: the links that move under More are always the last ones. Nothing is clipped, wrapped onto a second row or made smaller to fit, the bar is always 56 pixels tall (the map lays itself out from that), and the page never scrolls sideways because of the bar.

The links are the real links of the page in every layout. They are moved between the bar, the More menu and the panel, never copied, so the words, the languages and the lit page stay as the page wrote them.

## The controls on the right

The language switcher and "Who are you?" (when the site has them) sit in one slot, `.nav-tools`, at the right end of the bar. A script that adds a control to the bar mounts it there: `window.FamilyNav.tools()` returns the slot, and `window.FamilyNav.refresh()` asks for the layout to be worked out again (the slot is also watched, so this is rarely needed).

## The page you are on

The lit link is marked as before (`class="active"`, `aria-current="page"`). When it is inside More, the **More** button is lit as well and says so to screen readers ("contains the current page"), and the link is marked in the menu.

## The keyboard and screen readers

- Menu button: `aria-expanded` and `aria-controls`, a label that changes between "Open menu" and "Close menu". The closed panel is not reachable by Tab or by a screen reader.
- More: a button with `aria-expanded` and `aria-controls`. Enter, Space and the arrow keys open it. In the menu, Up and Down move (and wrap), Home and End jump, Escape closes and puts focus back on the button, and Tab out of the menu closes it.
- Clicking or tapping anywhere else closes whatever is open. Choosing a link closes it.
- Touch targets are at least 44 pixels. Opening and closing fade and slide a little; with "reduce motion" set they do not move.
- On a short screen the panel and the More menu scroll inside themselves, so the last link can always be reached.

## Before the layout is chosen

The links stay hidden until the page is loaded and the fonts are in, so they never jump from one layout to another. If the script does not run, they appear after about a second, clipped to the bar and never past it.

## Pages with a bar of their own

A page the build leaves alone (`process.exclude`) keeps its own bar markup. If it has a `.nav-links` list the script still lays it out the same way and adds the menu button when the page has none. A bar the page leaves in the normal flow (not sticky, not fixed) is positioned in place so its menus open above the page's layers; it does not move.

## Checks

`python3 tests/test_build.py` and `tests/test_pages.py` cover the markup. `node tests/check-nav.js` covers the behaviour in a browser, on made-up sites from `tests/nav_fixtures.py`: every width from 320 to 1920 pixels (the named ones and every 40), zoom of 125, 150, 200 and 300 percent, larger text, Stuart's drawer, three to twelve links, a very long family name, long German labels, every heritage style, the tree, the map and Stuart's page, the keyboard and a phone. `DIST=path node tests/check-nav.js` runs the width checks on a real site's build as well; `SHOTS=dir` saves screenshots.
