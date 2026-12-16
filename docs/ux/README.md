# golem's UX book

This book covers what golem's web app has, where each thing is, and what it's called. Its purpose
is to let the Architect and agents talk about the app by name ("move the Staged card to a project
tab") and to make every place in the app a decision someone made, not wherever a job left it.

The app is drawn as text wireframes, not as a style design. Boxes show where things sit, not
how they look. For how golem looks (colours, type, the mark), see `golem/golem/static/tokens.css`,
`style.css` and `brand.py`. The markup is in `golem/golem/templates/`.

| File | What's in it |
| --- | --- |
| [README.md](README.md) | This page: the vocabulary, and where new things go |
| [map.md](map.md) | Every page and route, how you reach each one, and the links between them |
| [components.md](components.md) | The pieces pages are made of, each drawn and named |
| [features.md](features.md) | Every feature, with every place it shows up |
| [findings.md](findings.md) | The audit: what's buried, duplicated, dead or broken |
| [decisions.md](decisions.md) | Why each thing is where it is: numbered proposals (U1…), the Architect's call on each, and when it was built |
| [pages/](pages/) | One file per page: its wireframe, each element in order, and how you get there |

**Status (2026-11-29):** this is the app as it is, after the rebuild the decisions in
[decisions.md](decisions.md) (U1–U44, all built) called for. [findings.md](findings.md) keeps what
was wrong before, and what fixed each. Keep the book true as the app changes: see
[Where things go](#where-things-go).

## Vocabulary

### The frame

The frame is what's around every page of golem (not the widget, and not the public gallery).

Phone (under 64rem wide):

```
┌───────────────────────────────────────────────┐
│ ‹ Back            Page title             [+]  │  Top bar: Back link, Page title, + New project
├───────────────────────────────────────────────┤
│ Jobs Staged Trials Proposals ② Memory Settings │  Project tabs (a project's pages only)
├───────────────────────────────────────────────┤
│ Work is paused… in Settings.                  │  Banner
│                 ┌───────────┐                 │
│                 │   Toast   │                 │  Toast (fades after 5 s)
│                 └───────────┘                 │
│                                               │
│                      Main                     │  the page's own content
│                                               │
├───────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings │  Tab bar = the Main nav, in the Dock
└───────────────────────────────────────────────┘
```

Desktop (64rem and wider): the Tab bar and the Top bar's + New project go, and the Sidebar appears.

```
┌──────────────┬──────────────────────────────────────────────┐
│ ☻ Golem      │ ‹ Back            Page title                 │  Top bar
│              ├──────────────────────────────────────────────┤
│ ∿ Now      ② │  Jobs Staged Trials Proposals ② Memory Settings │  Project tabs
│ ▣ Projects   ├──────────────────────────────────────────────┤
│ ⚑ Reports  ① │  Work is paused…                             │  Banner
│ ◔ Insights   │                                              │
│ ⚙ Settings • │                                              │
│ + New project│                                              │
│              │                    Main                      │
│ PROJECTS     │                                              │
│ ▬ Birdsong  ⚙│                                              │
│ ▬ Tree Cards■⚙                                              │
│ …            │                                              │
└──────────────┴──────────────────────────────────────────────┘
  Sidebar: Brand, Main nav (with the Counts ② ① and the Dot •), + New project,
  Project list (colour ▬, state ■ = needs you or working, Project gear ⚙)
```

| Name | What it is | Code |
| --- | --- | --- |
| **Frame** | Everything around Main on every golem page | `pages.page` |
| **Top bar** | The sticky bar at the top: Back link, Page title, + New project | `pages.page` (`header.top`) |
| **Back link** | `‹ Name` at the top left: back to the page the Architect came from, named after it. With nowhere to go back to (opened from a notification or a typed address), the page above. The Main nav's own pages have none | `respond(up=…)` (the page above), `pages.BACK` (the trail) |
| **Page title** | The h1. On Now it's the Golem wordmark | `pages.page` |
| **+ New project** | A button in the Top bar (phone) or a Sidebar item (desktop) that goes to `/new`. Signed in only | `pages.page`, `pages.sidebar` |
| **Main nav** | The five sections, Now · Projects · Reports · Insights · Settings, in the Tab bar or the Sidebar | `pages.TABS` |
| **Section** | One Main nav item. Every page lights up one section (`pages.TAB_OF`) | `pages.TAB_OF` |
| **Tab bar** | The Main nav at the bottom of a phone screen, in the Dock | `nav.tabs` |
| **Dock** | The sticky strip at the bottom of a phone screen; holds the Tab bar | `div.dock` |
| **Sidebar** | The desktop's left column: Brand, Main nav, + New project, Project list | `pages.sidebar` |
| **Project list** | Every project in the Sidebar, each with its colour, a state square and a Project gear | `pages.sidebar` |
| **Project gear** | ⚙ beside a project in the Project list; goes to its Project settings | `pages.sidebar` |
| **Count** | A number on a section: on Now, how many projects need the Architect; on Reports, how many of golem's fixes to itself wait on them | `pages._count_mark` |
| **Dot** | The dot on Settings: a newer golem is on GitHub | `pages.page` |
| **Settings tabs** | The row of tabs on golem Settings' pages: General · Modes · Kits · Tags · Agents | `pages.SETTINGS_TABS` |
| **Page tabs** | What the Project tabs and the Settings tabs are: a row of tabs under the Top bar, one lit, with counts | `pages.page_tabs` |
| **Project tabs** | The row of tabs under the Top bar on a project's pages: Jobs · Staged · Trials · Proposals · Memory · Settings, each with a count when something in it waits on the Architect | `pages.project_tabs` |
| **Banner** | A strip across the top of Main that stays put. Today the only one is "Work is paused… in Settings", which links to golem Settings → All work | `pages.page` |
| **Toast** | A message after an action that fades after 5 s (`?msg=`) | `pages.page` (`.flash`) |
| **Main** | The page's own content, which the page's script refreshes | `<main id=lanes>` |
| **Sheet** | A step's details, opened over the page from a Chip (a dialog; a bottom sheet on a phone) | `pages.sheet`, `dialog#sheet` |

### Pages and their parts

| Name | What it is |
| --- | --- |
| **Page** | Anything with its own address. Each one has a file in [pages/](pages/) |
| **Project page** | `/p/<slug>`: the Jobs tab, with the **Jobs pane** (left) and the **Job pane** (right). A phone shows one pane at a time |
| **golem Settings** | `/settings`, `/settings/modes`, `/settings/kits`, `/settings/tags`: settings for golem as a whole, in Settings tabs. Not to be confused with… |
| **Mode page** | `/settings/modes/<key>`: one mode, what it's made of (harness, models, prompts, workflows) and what uses it |
| **Kit page** | `/settings/kits/<key>`: one kit, what it's for, where it came from, the versions it pins, its generators, its changelog and the projects on it |
| **Project settings** | `/p/<slug>/settings`: settings for one project |
| **Card** | A block in Main with a heading (`section.card`). Most pages are a stack of these |
| **Setting row** | One control in a card: a label, then an on/off button, a select or a checkbox |
| **Region** | A part of a page that refreshes on its own (`pages.region`). A page without regions refreshes all of Main. Nothing is swapped while a field in it has focus or holds unsent text |
| **Fold** | A `<details>` that opens on a tap, e.g. "golem's news", "The request and its runs" |

### Things golem shows about work

| Name | What it is |
| --- | --- |
| **Job** | One request worked through one workflow: a change, a question, a new project… |
| **Step** / **block** | One piece of a job's workflow (spec, build, review, Ship…) |
| **Route strip** | A job drawn as a row of Chips, one per block |
| **Chip** | One block in a Route strip (✓ done, ▶ now, ? waiting on you, ✗ failed). Tapping it opens the Sheet |
| **Steps list** | The Job pane's list of every block, with times, summaries, and Skip on optional steps still to come |
| **Job row** | A job in the Jobs pane's list: title, Badge, a line of words, Route strip |
| **Job card** | A job on Now: project, title, Badge, Route strip, and its Ask card if it has one |
| **Badge** | A job's state in a word: Working, Needs you, Queued, Live, Done, Failed… |
| **Ask card** | golem waiting on the Architect: a check-in, a pick, a staged change, a trial arm, or a question |
| **Request box** | "Ask for…" on the Jobs pane: the text box and Ask, then **Options** (a fold: Workflow, Mode, Compare with, Ship, as a grid) |
| **Proposal card** | One of golem's proposals, with 👍 / 👎 / Dismiss |
| **Fix** | One of golem's proposals for itself, from its triage, named F12; with a priority (Critical, Major, Minor). Taken → Merged → Fixed |
| **Backlog** | golem's fixes to itself waiting on the Architect, the worst first; Reports shows the top 5 |
| **Report line** | A report in a line: "Worker on job 87: couldn't test in a browser" |
| **Activity** | A job's messages, oldest first (golem's on the left, the Architect's on the right) |
| **Widget** | The panel on the Architect's project sites, with its **widget tabs**: Ask · Staged · Trials |
| **Public gallery** | `/projects` (and `projects.<domain>`): live projects, for anyone. Not part of the frame |

### Words for where something lives

- **"in the Main nav"**: one of the sections. Every page can reach it in one tap.
- **"a project tab"**: one of the Project tabs. **"a Settings tab"**: one of golem Settings' tabs.
- **"on Now"**, **"on the Jobs pane"**, **"on the Job pane"**, **"in the Sheet"**, **"in golem Settings"**, **"in Project settings"**.
- **"a card on X"**: a card of its own on page X.
- **"a row in card Y"**: a setting row inside an existing card.
- **"linked from X"**: there's a link on X but no nav entry.

## Where things go

Every place in the app is a decision ([decisions.md](decisions.md)), and these rules are what
those decisions add up to. Before adding anything to the web app, place it by them, in this
order, and write it into this book in the same commit.

1. **About the whole of golem, and visited on its own**: a Main nav section. There are five (Now ·
   Projects · Reports · Insights · Settings), as many as the phone's Tab bar holds; a sixth is the
   Architect's call. Almost everything fits in one of the five.
2. **About one project, and something the Architect comes back to**: a project tab (Jobs · Staged ·
   Trials · Proposals · Memory · Settings). A thing a project has many of gets a tab with their list; one of
   them with more than a row's worth gets a page under its tab, lighting it (a Trial page).
3. **About one job**: the Job pane. A job's controls live there and nowhere else (U12).
4. **About one step**: the Sheet. Its controls come back to the page under it (U14).
5. **Waiting on the Architect**: an Ask card on its job, which Now shows under Needs you, and a count
   on its tab. The buttons on an Ask card are answers, never skips (U43).
6. **Now** is what's happening across every project, right now: golem's news, Needs you, Running,
   Up next, Recently done (U37). Nothing set up or browsed goes there.
7. **A feature's settings live with the feature** (U26): on its tab or page (Staged → Ships;
   Proposals → Settings; Memory → Upkeep; Reports → Triage). Project settings and golem Settings hold only
   what's about the whole project or the whole of golem.
8. **A setting is a setting row** in a grouped card (`pages.setting_row`, `pages.settings_card`):
   a label, a short hint if it needs one, and the control on the right (U42). A list of things the Architect manages gets a tab of its own (Modes, Tags); one of
   them with more than a row's worth gets a page (a Mode page).
9. **One thing, one place.** Before adding a second way to do something, move the first. A link to
   a thing's one place is fine; a second copy of its controls isn't. Build from the shared
   components ([components.md](components.md): Page tabs, Ask card, Job row, Proposal card, Badge,
   setting rows) rather than drawing another.
10. **Back goes back.** Give a page its page above (`respond(up=…)`) and the Back link does the rest
    (U39); don't add back links of your own. A control posts the page it's on as `back`.
11. **No dead ends, no redirects linked.** Every page is a link away from the Main nav, and links go
    to a thing's own address, never one kept only as a redirect for old links.
12. **A one-time migration is a script or a job, never UI** (Set up previews was).
13. **Everything has a name here.** A new page gets a file in [pages/](pages/); a new part or
    component a name in the vocabulary or [components.md](components.md); a new route a row in
    [map.md](map.md); a feature that moved its row in [features.md](features.md).

A placement these rules don't settle is the Architect's: propose it in
[decisions.md](decisions.md) as the next U number, and ask.

`golem/tests/test_web.py` checks part of this: every route is in [map.md](map.md) and every route
there is served; the Main nav, Project tabs and Settings tabs are the vocabulary's; and a crawl from
Now reaches every page in map.md's Pages table without linking to a redirect.
