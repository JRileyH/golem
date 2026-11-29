# Site map

As of 2026-11-28 (Today); the [Target](#target) is at the bottom. Every route in `golem/golem/web.py`'s `create_app` is listed here.
Names in **bold** are page names used throughout the book. Each page has its own file in
[pages/](pages/).

## The tree

Indentation means "the page above": where the Back link (`‹`) goes when there's nowhere to go
back to. Otherwise it goes back to where the Architect came from. `[Section]` is the Main nav
section a page lights up.

```
golem.<domain>
│
├── Now  /                                        [Now]       pages/now.md
│     └── (Ask cards, job cards → Project page; golem's fixes → Reports)
│
├── Projects  /p                                  [Projects]  pages/projects.md
│     ├── Project page  /p/<slug>                 [Projects]  pages/project.md
│     │     │   Project tabs: Jobs · Staged · Trials · Proposals · Settings
│     │     ├── (Jobs tab)  /p/<slug>  and  /p/<slug>/jobs/<id> (a job open in the Job pane)
│     │     ├── Staged  /p/<slug>/staged          [Projects]  pages/staged.md
│     │     ├── Trials  /p/<slug>/trials          [Projects]  pages/trials.md
│     │     │     └── Trial page  /p/<slug>/trials/<id>       pages/trials.md
│     │     ├── Proposals  /p/<slug>/proposals    [Projects]  pages/proposals.md
│     │     └── Project settings  /p/<slug>/settings  [Projects]  pages/project-settings.md
│     ├── Step page  /steps/<id>, /jobs/<id>/planned/<n>   (the Sheet as a page) pages/step-sheet.md
│     └── Public gallery  /projects   (footer link, opens in a new tab)      pages/public-gallery.md
│
├── + New project  /new                           [Projects]  pages/new-project.md
│
├── Reports  /reports                             [Reports]   pages/reports.md
│     └── Fix page  /reports/proposals/<id>       [Reports]   pages/reports.md
│
├── Insights  /insights                           [Insights]  pages/insights.md  (with every trial)
│
└── Settings  /settings                           [Settings]  pages/golem-settings.md
      │   Settings tabs: General · Modes · Tags
      ├── Modes  /settings/modes                  [Settings]  pages/golem-settings.md
      │     └── Mode page  /settings/modes/<key>  [Settings]  pages/mode.md
      └── Tags  /settings/tags                    [Settings]  pages/golem-settings.md

On each project's live site (<slug>.<domain>):
└── Widget  /widget/<site>, framed by /widget.js                           pages/widget.md
       widget tabs: Ask · Staged · Trials

projects.<domain>/  = the Public gallery again, on its own host
```

## Every route

S = needs signing in (signed out: a sign-in card, or a redirect with a Toast). P = POST. "Page above" is
where the Back link goes when there's nowhere to go back to.

### Pages

| Route | Page | Section | Page above | S | Reached from |
| --- | --- | --- | --- | --- | --- |
| `/` | **Now** | Now | none | no (sign-in card on top) | Main nav, Brand, the app's start URL, notifications about golem itself |
| `/p` | **Projects** | Projects | none | no | Main nav; ‹ from Project page and New project; after deleting a project |
| `/p/{slug}` | **Project page** (Jobs tab); `?q=…&state=…&workflow=…&page=…` searches its jobs | Projects | ‹ Projects | no | Project list, Projects cards, Now's project names, Project tabs, notifications |
| `/p/{slug}/jobs/{job_id:int}` | **Project page** with that job in the Job pane | Projects | ‹ Project | no | Job rows (keeping a search), Now's job cards, "+N more" chip, Trial page arms, Reports, notifications (with `#/steps/N` to open the Sheet) |
| `/p/{slug}/staged` | **Staged** (a project tab) | Projects | ‹ Project | no (controls signed in) | the Staged project tab, with a count of changes ready to look at |
| `/p/{slug}/trials` | **Trials** (a project tab) | Projects | ‹ Project | no | the Trials project tab, counted while a trial waits on a pick; the Widget's empty Trials tab |
| `/p/{slug}/trials/{trial_id:int}` | **Trial page** | Projects | ‹ Trials | no (Pick needs it) | the Trials tab; Insights → Trials; the Compare them Ask card; "trial N, arm A" on Job rows; the Widget; after starting a trial; notifications |
| `/p/{slug}/proposals` | **Proposals** (a project tab) | Projects | ‹ Project | yes (sign-in card) | the Proposals project tab; "golem proposes N ›" on the Jobs pane; the project's name on its proposals on Now; notifications about proposals |
| `/p/{slug}/settings` | **Project settings** | Projects | ‹ Project | yes (redirect) | the Settings project tab; the Project gear |
| `/new` | **New project** | Projects | ‹ Projects | yes (redirect to Settings) | + New project; empty states on Now and Projects |
| `/settings` | **golem Settings** → General | Settings | none | no (sign-in card) | Main nav; the Settings tabs; the Banner |
| `/settings/modes` | **golem Settings** → Modes | Settings | none | no (read-only) | the Settings tabs |
| `/settings/modes/{key}` | **Mode page** | Settings | ‹ Modes | no (read-only) | the Modes tab |
| `/settings/tags` | **golem Settings** → Tags | Settings | none | no (read-only) | the Settings tabs; "The tags ›" in Project settings |
| `/insights` | **Insights** | Insights | none | no | Main nav |
| `/reports` | **Reports** | Reports | none | yes (sign-in card) | Main nav (with a Count while golem's fixes to itself wait); Now (while they wait); a Sheet's "report #N"; golem's own jobs |
| `/reports/proposals/{proposal_id:int}` | **Fix page** | Reports | ‹ Reports | yes | after 👍 Take it; "What you decided" on Reports |
| `/steps/{step_id:int}` | **Step page** (the Sheet as a page) | the job's project | ‹ Job #N | no | every Chip (opens as the Sheet; the page itself only on cmd-click or a direct visit); Insights' lists; Reports' Triage |
| `/jobs/{job_id:int}/planned/{position:int}` | **Step page** for a step not started yet | the job's project | ‹ Job #N | no | Chips of a job that hasn't started |
| `/projects` | **Public gallery** | none (no frame) | none | no | the Projects page's footer (a new tab) |
| `/widget/{site}` | **Widget** panel (in an iframe on a project site) | none | none | yes (hides itself) | `/widget.js` on every page of every project |

### Redirects (no page of their own)

| Route | Goes to | Linked from |
| --- | --- | --- |
| `/jobs/{job_id:int}` | `/p/<slug>/jobs/<id>`, or `/reports` for golem's own jobs | old links (nothing in golem links here) |
| `/trials` | Insights → Trials: which mode won | old links |
| `/p/{slug}/jobs` | the Jobs tab, with the same search (`?q=` for every job) | old links to All jobs |
| `/trials/{trial_id:int}` | the Trial page under its project | old links |
| `/trials/{trial_id:int}/view/{which}` | the project's live site, with a cookie set to show arm A, arm B or live | Trial page: "View A ↗", "The live site ↗" |
| `/staged/{job_id:int}/view` | the project's live site, with a cookie set to show the staged change | the Staged Ask card's "See it ↗"; the Staged tab |

### Form posts (P)

| Route | What posts it |
| --- | --- |
| `/act` | Nearly every button and select in the app. Each sends an `action` (see [components.md](components.md#actions)) |
| `/p/{slug}/ask` | The Request box |
| `/new`, `/new/adopt` | The New project page's two forms |
| `/login`, `/logout` | The sign-in card; golem Settings → Signed in → Sign out |
| `/widget/{site}/ask` | The Widget's Ask tab |
| `/push/{what}` | golem Settings → Notifications buttons (from the page's script) |

### Files and plumbing

| Route | What |
| --- | --- |
| `/trials/{trial_id:int}/csv` | A trial's CSV download (Trial page, signed in) |
| `/jobs/{job_id:int}/options/{name}` | Pictures and docs of a job's options (Ask card and Sheet) |
| `/cards/{name}` | Project screenshots (Projects, Public gallery) |
| `/widget.js` | The Widget's loader, on every page of every project |
| `/events` | The page's stream of "something changed" (live refresh) |
| `/manifest.webmanifest`, `/icon-{size:int}.png`, `/icon-{size:int}-light.png`, `/sw.js`, `/push/key` | The installable app and notifications |
| `/fonts/{name}`, `/favicon.svg` | Fonts and the favicon |
| `/healthz` | Health check |

## What the map shows

- **Five sections.** Reports and Insights have their own Main nav items (2026-11-29).
- **A project's own things are its tabs:** its staged changes, trials and proposals (2026-11-29).
- **One way in:** the Fix page (after a 👍, or deep in Reports).

## Target

What the decisions (U1–U43) add up to. Once an area is rebuilt, its part of this section becomes
the map above. **Built so far:** the frame, with the five-section Main nav and the Back link
(2026-11-29); the Proposals, Staged and Trials tabs, and Insights' trials; All jobs folded into the Jobs tab; the job pane and the Sheet; Project settings; golem Settings' tabs and the Mode page; Now; Reports.

### The frame

Phone:

```
┌────────────────────────────────────────────────────────┐
│ ‹ Now                 Tree Cards                   [+] │  Back: where you came from (U39)
├────────────────────────────────────────────────────────┤
│  Jobs   Staged ①   Trials   Proposals ②   Settings     │  Project tabs (U6); scrolls sideways if it must
├────────────────────────────────────────────────────────┤
│ Work is paused until it's resumed (Settings ›)         │  Banner, linked to Settings → Work (U35)
│                                                        │
│                         Main                           │
│                                                        │
├────────────────────────────────────────────────────────┤
│  ∿ Now②  ▣ Projects  ⚑ Reports①  ◔ Insights  ⚙ Settings│  Tab bar: five sections (U3)
└────────────────────────────────────────────────────────┘
```

Desktop:

```
┌──────────────┬─────────────────────────────────────────────────────┐
│ ☻ Golem      │ ‹ Now                 Tree Cards                    │
│              ├─────────────────────────────────────────────────────┤
│ ∿ Now      ② │  Jobs   Staged ①   Trials   Proposals ②   Settings  │
│ ▣ Projects   ├─────────────────────────────────────────────────────┤
│ ⚑ Reports  ① │                                                     │
│ ◔ Insights   │                        Main                         │
│ ⚙ Settings • │                                                     │
│              │                                                     │
│ + New project│                                                     │
│ PROJECTS     │                                                     │
│ ▬ Birdsong  ⚙│                                                     │
└──────────────┴─────────────────────────────────────────────────────┘
```

Reports' Count is the number of golem's fixes to itself waiting on the Architect. The Reports
and Insights icons are placeholders until they're drawn.

### The tree

Indentation means "the page above": where Back goes when there's nowhere to go back to.

```
golem.<domain>
│
├── Now  /                                   [Now]        pages/now.md
│
├── Projects  /p                             [Projects]   pages/projects.md
│     ├── Project  /p/<slug>        Project tabs: Jobs · Staged · Trials · Proposals · Settings
│     │     ├── Jobs        /p/<slug>, /p/<slug>/jobs/<id>     pages/project.md
│     │     ├── Staged      /p/<slug>/staged                   pages/staged.md
│     │     ├── Trials      /p/<slug>/trials                   pages/trials.md
│     │     │     └── Trial page  /p/<slug>/trials/<id>        pages/trials.md
│     │     ├── Proposals   /p/<slug>/proposals                pages/proposals.md
│     │     └── Settings    /p/<slug>/settings                 pages/project-settings.md
│     ├── Step page  /steps/<id>, /jobs/<id>/planned/<n>       pages/step-sheet.md
│     └── Public gallery  /projects  (footer link, new tab)    pages/public-gallery.md
│
├── + New project  /new                      [Projects]   pages/new-project.md
│
├── Reports  /reports                        [Reports]    pages/reports.md
│     └── Fix page  /reports/proposals/<id>
│
├── Insights  /insights                      [Insights]   pages/insights.md  (with Trials: which mode won)
│
└── Settings  /settings                      [Settings]   Settings tabs: General · Modes · Tags (U40)
      ├── General   /settings                             pages/golem-settings.md
      ├── Modes     /settings/modes                       pages/golem-settings.md
      │     └── Mode page  /settings/modes/<key>          pages/mode.md (U41)
      └── Tags      /settings/tags                        pages/golem-settings.md

On each project's live site:
└── Widget: Ask · Staged · Trials, linking to the Job pane and to the project's Staged and Trials tabs
```

### Route changes

| Route | Change | Decision |
| --- | --- | --- |
| `/p/{slug}/staged` | **new**: the Staged tab | U8 |
| `/p/{slug}/trials` | **new**: the Trials tab | U9 |
| `/p/{slug}/trials/{trial_id:int}` | **new**: the Trial page, moved under its project | U9 |
| `/p/{slug}/proposals` | **new**: the Proposals tab | U10 |
| `/settings/modes` | **new**: the Modes tab | U40 |
| `/settings/modes/{key}` | **new**: the Mode page | U41 |
| `/settings/tags` | **new**: the Tags tab | U40 |
| `/p/{slug}/jobs` | becomes a redirect to the Jobs tab, keeping its search | U7 |
| `/trials` | becomes a redirect to Insights → Trials | U9 |
| `/trials/{trial_id:int}` | becomes a redirect to `/p/<slug>/trials/<id>` | U9 |
| `/jobs/{job_id:int}` | stays a redirect for old links; nothing in golem links to it any more | U16 |
| `/insights` | section **Insights**, no Back link | U2 |
| `/reports`, `/reports/proposals/{id}` | section **Reports**; Reports has no Back link | U1 |

Every other route stays as it is.

### What the target fixes

| Finding | Where it goes |
| --- | --- |
| Insights and Reports buried in Settings | the Main nav: one tap from anywhere |
| No list of a project's trials, staged changes or proposals | a project tab each: one tap from the project |
| Trials across projects behind a Modes footnote | Insights → Trials: which mode won |
| Three lists of a project's jobs | one: the Jobs pane, with search |
| Job controls in three places | the Job pane head |
| The Public gallery's dead end | opens in a new tab |
| Links to the `/jobs/<id>` redirect | straight to the Job pane |
| Sheet controls landing on Now | back to the page under the Sheet |
| Back going up, not back | where you came from (U39) |
| Modes cramped in one card | a Settings tab, and a page per mode (U40, U41) |
