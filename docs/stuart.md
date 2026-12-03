# Stuart, the family archivist

Stuart answers questions about a family from the records on its site, and shows where each fact comes from. He lives in two places:

- **His own page** (`pages.ask`, usually `ask.html`), a full-height chat.
- **The Ask Stuart button** in the bottom right-hand corner of every other page. It opens Stuart as a small window, which can be switched to a drawer down the side and back. On the family tree and the map it shrinks to Stuart's round portrait and keeps clear of those pages' own controls.

Before anyone can ask a question, Stuart introduces himself and asks who they are. The visitor types part of their name and picks themselves from the tree (or says they are not on it). From then on, "my grandfather", "my cousins" and "How am I related to ...?" are answered from where that person sits in the tree.

Everything runs in the visitor's browser. There is no server, no AI service, no account and no download beyond the site's own files, and nothing a visitor types leaves the page.

A site turns Stuart on with `pages.ask` and sets him up in `stuart` in [the settings](site-config.md).

## How a question is answered

```mermaid
flowchart TD
    I[Visitor chooses who they are] --> Q
    Q[Visitor's question] --> Y[Read from the visitor's place in the tree<br/>my, me, I, am I, my grandpa's grandpa]
    Y --> R[Read the question<br/>names, nicknames, misspellings,<br/>places, dates, relation words,<br/>he / she / that branch]
    R --> X{What kind of question?}
    X -->|relationship, ancestry,<br/>age, count, list| G[Genealogy engine<br/>archive-kin.js + archive-dates.js]
    X -->|fact, homes, work, places,<br/>periods, records, voyages| T[Tools over the structured records<br/>archive-core.js]
    X -->|anything else| S[Keyword search over passages<br/>archive-search.js]
    X -->|outside the archive,<br/>or instructions to Stuart| N[Polite refusal]
    G --> A[Answer: text + numbered sources]
    T --> A
    S --> A
    A --> U[Written back to the visitor<br/>your great-grandfather]
    U --> P[Shown in the chat, stuart.js]
    KB[(archive/kb-hash.json<br/>built from data/*.json<br/>and the story pages)] --> R
```

1. **Reading from the visitor's place** (`personalise()` in `archive-core.js`). "My", "me", "I" and "am I" become the chosen person's name; a relation word with no name in front of it ("grandpa's grandpa") is read as the visitor's. A visitor not on the tree is asked to name someone instead.
2. **Reading the question** (`analyse()`). People are found by every name the site uses for them: display name, full name, given names, variants, nicknames, maiden names, a couple sharing a surname, sound-alikes ("Fitzmorris" finds FitzMaurice) and possessives typed without an apostrophe. A spelling is only corrected where a name is plausible. Relation chains ("Margot's father's mother"), dates and periods ("the 1880s", "the Blitz"), places, and follow-ups ("he", "her father", "tell me more") are read too. A name the archive does not hold is reported as not found rather than matched to the nearest one.
3. **Choosing a tool** (`route()`). The question goes to the most specific tool that fits; anything else goes to passage search, and anything the records cannot cover is declined.
4. **Building the answer.** Each tool writes text with two tokens: `{{p:person-id}}` for a person and `[n]` for source n. Every source is numbered per answer and kept with its title, kind, link and text.
5. **Writing it back to the visitor** (`youify()`). The visitor's own name becomes "you" or "your".
6. **Showing it** (`stuart.js`). Tokens become links; nothing is ever inserted as HTML.

## What Stuart can answer

| Question | Example |
| --- | --- |
| How two people are related, what they have in common, how many generations apart | How was Thomas Hartley related to Grandpa Arthur? |
| Someone's relatives, one side only, or counted | Who were Margot's great-grandparents on her father's side? |
| Ancestry, a paternal or maternal line, descendants | Trace Arthur's paternal line |
| Birth, death, burial, marriage, with a check of the question's own assumptions | When did Henri die in the war? (No: the records do not place it then) |
| Ages, at death, today for someone living, or at another person's birth, death or marriage | How old was Arthur when Peter was born? |
| Who was older, who outlived whom, how long a marriage lasted | How long were Arthur and Margot married? |
| Maiden, middle and full names; cause of death, only where a record says | What was Margot's maiden name? |
| Homes, work, places, voyages, countries | Who came from France? Where did Jean-Baptiste live? |
| The same, asked of one person's ancestors, family or a generation of them | Which of my ancestors came from France? Who in my family served in the war? Where were my grandparents born? |
| Periods, people alive in a year, deaths in childhood, the youngest and oldest at death | Who was alive in 1900? |
| Records, photographs, evidence for a fact, disagreements between records | What evidence is there for Arthur's birth? |
| Gaps, open questions, least documented branches | What don't we know about the Moreaus? |
| A family by surname, or one side of the tree | Tell me about the Moreau family |
| How two people met, what a name means: only where a record says | How did Arthur and Margot meet? |
| Where to read more | Where can I read about the Moreaus? |
| Anything else about the family | passage search, with a check that the passages really cover the question |
| General history, creative writing, attempts to change the rules | declined |

### Questions about a group of relatives

"Which of my ancestors went to South Africa?" is the general question ("Who went to South Africa?") asked only of the visitor's ancestors. `groupOf()` in `archive-core.js` reads the group from the question: "ancestors" and "forebears" are everyone up the tree, "family", "relatives" and "relations" are blood relatives (the ancestors and everyone descended from them), and a plural relation ("my great-grandparents", "Pat's grandparents") is that generation. It works the same for a named person ("Which of Arthur's ancestors came from France?"). `groupQuestion()` then sends it to the general tool with the group and a label, so the answer says "3 of your ancestors were born in Italy" or "None of your family". Questions about the group itself ("Who were my ancestors?") still go to the ancestry and relation answers.

What a group can be asked: where they went or came from (a country, abroad, arriving in the home country), war service (occupations, timeline and facts that name a service, then what the pages say about them), the longest life, deaths in childhood, the earliest-born and how far back the lines go, who was alive in a year, who was born, lived or died in a place, occupations, and where or when each was born or died.

Countries are read from the site's own places (`places.json` gives a name or a two-letter code such as `IT`), so "Italy", "Canada" and "America" work on every site, not only the ones in a fixed list. The home country is `stuart.homeCountry`, or else the country most of the home region's places are in. Going to the home country means arriving by ship, not every life lived there.

### The questions Stuart offers first

After a visitor says who they are, Stuart offers up to four questions to start with (`startersFor()` in `archive-core.js`, used by `stuart.js`). They are built from that visitor's own relatives and are meant to be worth asking, not the ones the tree already answers at a glance ("Who were my grandparents?"):

- a country their ancestors went to or came from, whichever more of them did ("Which of my ancestors went to South Africa?", "Which of my ancestors came from Italy?"), or the voyages that brought them to the home country;
- war service among their ancestors, or else in their wider family;
- "How am I related to ...?" for the relative with the most written about them, who is no longer living and is not a parent or grandparent;
- their earliest known ancestor, where their great-grandparents were born, what their ancestors did for a living, the longest life.

Each one is asked before it is offered, and kept only if the records answer it and the answer is about someone no longer living, so a question never leads to "the records do not say" or to a living person's details. Nothing is written into the site for this: the questions are worked out in the visitor's browser, from the same index as the answers. A visitor with no ancestors on the tree, or one who is not on it, gets the site's own examples (`stuart.examples`).

Living people (`isLiving`) are answered like anyone else, from whatever their record holds, in the present tense: "is living", their age today when the record has a birth date, "Who are her children?".

## The files

| File | What it does |
| --- | --- |
| `engine/stuart.js` | Stuart himself: one chat component used on his page and in the window and drawer; the name finder; storage; links that scroll and highlight; the button, explanation, window and drawer |
| `engine/stuart.css` | Stuart's look, for the page and the button, including phones and reduced motion |
| `engine/img/stuart-portrait.webp` | Stuart's photograph on the button (the engine's own file, used by every site) |
| `engine/archive-core.js` | Reads questions, reads them from the visitor's place, routes them, runs the tools and numbers the sources. Also keeps the prompt builder and the checks for written answers, unused for now |
| `engine/archive-kin.js` | The genealogy engine: parents, children, partners, siblings and half-siblings, ancestors and descendants, any named relation, the exact relationship between two people with the same labels as the tree, the shortest path, common ancestors |
| `engine/archive-dates.js` | Date ranges and ages. "about 1866" is kept as a range, and every age is worked out from both ends of both ranges, so Stuart says "between 59 and 63" rather than a number the records cannot support |
| `engine/archive-search.js` | Names, places and a BM25 keyword index over the passages, with everyday words for archive terms ("job" also finds occupation) |
| `templates/ask.html` | Stuart's page |
| `build/archive.py` | Builds Stuart's index, `archive/kb-<hash>.json`, and `archive/manifest.json`, from the data and the story pages in `stuart.pages` |

## The index

The build reads `people.json`, `places.json` and `sources.json`, and the text of the story pages listed in `stuart.pages`, split under their headings into passages of about 900 characters, with photograph captions and record images. It leaves out navigation, buttons, forms, scripts, styles, classes listed in `stuart.skipClasses`, and people in the tree's hidden regions (except suspected relatives, as on the tree).

The index's file name carries a hash of its content, and the site settings name the current one, so a new build reaches visitors at once and an old index is never mixed with new code. Each build makes a fresh one; there is nothing to commit.

Semantic embeddings were considered and left out: the questions are mostly about names, places and dates, which keyword search, names and the genealogy engine handle exactly, and an embedding model would add tens of megabytes to every visit. If an archive grows by an order of magnitude, `index.search()` is the one function to replace.

## Written answers

Stuart's answers are built from templates and the records, so they read plainly and are exact on relationships, ages and dates. Two pieces are kept so that written answers from a language model could come back without starting again: `buildPrompt()`, which gives a model the grounding rules and the same numbered sources as the quick answer, and `checkModelAnswer()`, which treats a model's reply as untrusted text (it strips markup, drops sentences with a year or family name the sources do not hold, and drops citations to sources it was not given).

Turning them on would mean a server-side function calling a model, with a spending cap and a rate limit: a paid service added to a static site. That is a decision for the site's owner, and nothing of it is built.

## Privacy and security

- **Nothing leaves the browser.** Questions and answers are worked out in the page. The chosen person is kept in `localStorage` (`stuart.me`), the conversation in `sessionStorage` (`stuart.chat`, gone when the tab closes), the window or drawer choice in `stuart.mode`. There is no logging, analytics, cookie or server.
- **Content Security Policy** on Stuart's page: only the site's own scripts run (no inline script, no `eval`), the page may connect only to the site itself, and only the font host in `head.fonts` is allowed for styles and fonts.
- **Typed text is never markup.** Questions and answers are rendered with `textContent`; links come only from the index, and `safeUrl()` refuses anything that is not a page or image on the site or an `http` or `https` link.
- **Instructions are declined.** "Ignore your instructions" and "Pretend you are a historian" are declined before any tool runs. Questions are limited to 500 characters.
- **Who you are is taken on trust.** Choosing a name changes the wording of answers ("your grandfather"), never what they show.

## The button on a page

The build adds the button to every site page except Stuart's own (`widget` in the settings). On pages that fill the screen with their own controls, `compact` shows only Stuart's portrait (a round button) and `avoid` lists the controls to keep clear of: Stuart moves the button just above whichever of those is showing, or to the left of a narrow panel down the right-hand side. Links that point to the page being read scroll to that section and highlight it; links to another page go there, and Stuart opens again on arrival with the conversation where it was.

### Stuart's portrait

Stuart looks the same everywhere: his original photograph (`engine/img/stuart-portrait.webp`, a square crop of the family photograph, never retouched) in a circle on a midnight disc with a metallic gold rim. It is one component, `.st-av` in `engine/stuart.css`, made by `avatar()` in `engine/stuart.js`; nothing else draws Stuart. Each use only sets its size:

| Variant | Where | Sparkle | Moves |
| --- | --- | --- | --- |
| `st-av--launch` | the floating button | yes | turns into a gold question mark on hover and focus |
| `st-av--entry` | a link or button that opens a conversation (the tree's "Ask Stuart about" link) | yes | no |
| `st-av--hero` | the Ask Stuart page header | no | no |
| `st-av--msg` | beside each of his messages, and in the chat window's header | no | no |

**The sparkle** (a small gold four-point star overlapping the bottom right, `st-av--spark`) means "this opens Stuart". It only goes on things that summon him, never on his messages, the page header or any other picture of him. Something new that opens Stuart (with `data-stuart-open`) can carry the portrait with the sparkle by including `<span class="st-av st-av--entry st-av--spark" aria-hidden="true"></span>`.

The rim is the element's own border and the sparkle sits inside whatever holds it, so nothing is clipped. The portrait is decorative (`aria-hidden`); the button or link it sits in names it.

### How the button looks

A midnight pill with Stuart's portrait (with the sparkle) on the left, "Ask Stuart" in ivory, and a metallic gold edge. The edge is the button's own 2px border, so it is round in every browser and nothing is drawn outside the button. The question mark is drawn (not typed), so it sits in the middle of the portrait whatever heading font a site uses. The compact button is round: the button's edge is the gold ring, and the portrait fills it. It is all CSS in `engine/stuart.css`, so there is nothing to set and no site needs a change.

- **The light.** A narrow, soft highlight travels once round the gold edge about every 13 seconds (the first after 2.5 seconds). It stays on the edge.
- **Hover or keyboard focus.** The photograph fades and scales into a gold question mark on the midnight disc (about 350 ms), the light quickens and brightens, and the button lifts a little. Nothing changes size. Leaving, even half-way through, reverses smoothly.
- **Touch screens** (no hover) keep the photograph and the slow light. **Reduced motion** turns off the travelling light, the lift and the scaling; the question mark still replaces the photograph at once on hover or focus.
- **A browser without registered custom properties** (older than Chrome 85, Safari 16.4 and Firefox 128) keeps the still gold edge and the rest.
- Colours can be changed with `--st-launch-bg` (the midnight background, default `#121a2f`) on any ancestor of the button.

`tests/check-stuart-button.js` checks all of this in a browser.

Buttons elsewhere can open Stuart with `data-stuart-open`, and ask a question at the same time with `data-stuart-ask="..."`.

## Changing how questions are answered

Add the question to a site's question set first (the FitzMaurice and Andrews site keeps 177 in `tests/archive-eval.json`), with what the answer must contain, and watch it fail. Then change `archive-core.js`: `RX` holds the patterns that recognise each kind of question, `route()` decides which tool answers, and each `tool...()` function builds one kind of answer. Keep answer text in British English, without dashes, and with every fact cited. Run the sample's checks and a real site's question set before releasing.

## Known limitations

- **Rule-based reading has gaps.** On new wording, about one question in four is read as the wrong kind. The answer is then usually relevant but not to the point. Adding the question to a question set and a pattern to `RX` fixes each one.
- **Search is keyword search.** A question whose words appear nowhere in the records gets no passages, even if a record describes it in other words.
- **Coverage follows the site.** Anything not on the site is reported as not in the records, which is correct but may disappoint.
- **Relationships follow the tree's recorded links**, including those graded probable; answers say when a link in the chain is probable or unverified.
