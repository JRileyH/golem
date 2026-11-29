# golem's UX book

This book covers what golem's web app has, where each thing is, and what it's called. Its purpose
is to let the Architect and agents talk about the app by name ("move the Staged card to a project
tab") and to make every place in the app a decision someone made, not wherever a job left it.

The app is drawn as text wireframes, not as a style design. Boxes show where things sit, not
how they look. For how golem looks (colours, type, the mark), see `golem/golem/pages.py`'s STYLE
and `brand.py`.

| File | What's in it |
| --- | --- |
| [README.md](README.md) | This page: the vocabulary, and where new things go |
| [map.md](map.md) | Every page and route, how you reach each one, and the links between them |
| [components.md](components.md) | The pieces pages are made of, each drawn and named |
| [features.md](features.md) | Every feature, with every place it shows up |
| [findings.md](findings.md) | The audit: what's buried, duplicated, dead or broken |
| [decisions.md](decisions.md) | Where each thing goes: numbered proposals (U1…) and the Architect's call on each |
| [pages/](pages/) | One file per page: its wireframe, each element in order, and how you get there |

**Status (2026-11-29):** each page file has a **Today** wireframe (the app as it is) and a
**Target** one (the app once the decisions are built), and so do [map.md](map.md#target) and
[components.md](components.md#target). Every item in [decisions.md](decisions.md) is marked
(U1–U43), and the rebuild works through the Targets area by area. Once an area is rebuilt, its
Target becomes its Today.

## Vocabulary

### The frame

The frame is what's around every page of golem (not the widget, and not the public gallery).

Phone (under 64rem wide):

```
┌───────────────────────────────────────────────┐
│ ‹ Back            Page title             [+]  │  Top bar: Back link, Page title, + New project
├───────────────────────────────────────────────┤
│    Jobs      All jobs      Settings           │  Project tabs (a project's pages only)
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
│ ∿ Now      ② │     Jobs    All jobs    Settings             │  Project tabs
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
| **Project tabs** | The row of tabs under the Top bar on a project's pages: Jobs · All jobs · Settings | `pages.project_tabs` |
| **Banner** | A strip across the top of Main that stays put. Today the only one is "Work is paused… in Settings", which links to golem Settings → All work | `pages.page` |
| **Toast** | A message after an action that fades after 5 s (`?msg=`) | `pages.page` (`.flash`) |
| **Main** | The page's own content, which the page's script refreshes | `<main id=lanes>` |
| **Sheet** | A step's details, opened over the page from a Chip (a dialog; a bottom sheet on a phone) | `pages.sheet`, `dialog#sheet` |

### Pages and their parts

| Name | What it is |
| --- | --- |
| **Page** | Anything with its own address. Each one has a file in [pages/](pages/) |
| **Project page** | `/p/<slug>`: the Jobs tab, with the **Jobs pane** (left) and the **Job pane** (right). A phone shows one pane at a time |
| **golem Settings** | `/settings`: settings for golem as a whole. Not to be confused with… |
| **Project settings** | `/p/<slug>/settings`: settings for one project |
| **Card** | A block in Main with a heading (`section.card`). Most pages are a stack of these |
| **Setting row** | One control in a card: a label, then an on/off button, a select or a checkbox |
| **Region** | A part of a page that refreshes on its own (`pages.region`). A page without regions refreshes all of Main |
| **Fold** | A `<details>` that opens on a tap, e.g. "golem's news", "The request and its runs" |

### Things golem shows about work

| Name | What it is |
| --- | --- |
| **Job** | One request worked through one workflow: a change, a question, a new project… |
| **Step** / **block** | One piece of a job's workflow (spec, build, review, Ship…) |
| **Route strip** | A job drawn as a row of Chips, one per block |
| **Chip** | One block in a Route strip (✓ done, ▶ now, ? waiting on you, ✗ failed). Tapping it opens the Sheet |
| **Steps list** | The Job pane's list of every block, with times, summaries and Skip |
| **Job row** | A job in the Jobs pane's list: title, Badge, a line of words, Route strip |
| **Job card** | A job on Now: project, title, Badge, Route strip, and its Ask card if it has one |
| **Badge** | A job's state in a word: Working, Needs you, Queued, Live, Done, Failed… |
| **Ask card** | golem waiting on the Architect: a check-in, a pick, a staged change, a trial arm, or a question |
| **Request box** | "Ask for…" on the Jobs pane: the text box, Workflow, Mode, Compare with, Ship, and Ask |
| **Proposal card** | One of golem's proposals, with 👍 / 👎 / Dismiss |
| **Activity** | A job's messages, oldest first (golem's on the left, the Architect's on the right) |
| **Widget** | The panel on the Architect's project sites, with its **widget tabs**: Ask · Staged · Trials |
| **Public gallery** | `/projects` (and `projects.<domain>`): live projects, for anyone. Not part of the frame |

### New names in the Target

| Name | What it is | Decision |
| --- | --- | --- |
| **Staged tab** | A project tab: its staged changes, and Ships: Staged / YOLO | U8 |
| **Trials tab** | A project tab: its trials. The **Trial page** moves under it | U9 |
| **Proposals tab** | A project tab: its open proposals, what was decided, and how golem proposes | U10 |
| **Options** | The Request box's fold of Workflow, Mode, Compare with and Ship, laid out as a grid | U11 |
| **Settings tabs** | golem Settings' tabs: **General** · **Modes** · **Tags** | U40 |
| **Page tabs** | The component the Project tabs and the Settings tabs share | U40 |
| **Mode page** | One mode's page: harness, models, prompts, workflows, what uses it | U41 |
| **Approve** | The check-in Ask card's button. Approving isn't skipping | U43 |

### Words for where something lives

- **"in the Main nav"**: one of the sections. Every page can reach it in one tap.
- **"a project tab"**: one of the Project tabs.
- **"on Now"**, **"on the Jobs pane"**, **"on the Job pane"**, **"in the Sheet"**, **"in golem Settings"**, **"in Project settings"**.
- **"a card on X"**: a card of its own on page X.
- **"a row in card Y"**: a setting row inside an existing card.
- **"linked from X"**: there's a link on X but no nav entry.

## Where things go

*Not written yet: these rules come out of the decision pass (Phase 4 of the plan). Until then,
before adding UI, find the nearest existing place in [map.md](map.md) and the matching page file,
and add the new element there. Name it in this book in the same commit.*
