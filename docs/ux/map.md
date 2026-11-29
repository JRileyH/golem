# Site map

As of 2026-11-28 (Today). Every route in `golem/golem/web.py`'s `create_app` is listed here.
Names in **bold** are page names used throughout the book. Each page has its own file in
[pages/](pages/).

## The tree

Indentation means "reached from". The Back link (`‹`) goes one level up.
`[Section]` is the Main nav section a page lights up.

```
golem.<domain>
│
├── Now  /                                        [Now]       pages/now.md
│     └── (Ask cards, job cards → Project page; golem's fixes → Reports)
│
├── Projects  /p                                  [Projects]  pages/projects.md
│     ├── Project page  /p/<slug>                 [Projects]  pages/project.md
│     │     │   Project tabs: Jobs · All jobs · Settings
│     │     ├── (Jobs tab)  /p/<slug>  and  /p/<slug>/jobs/<id> (a job open in the Job pane)
│     │     ├── All jobs  /p/<slug>/jobs          [Projects]  pages/all-jobs.md
│     │     └── Project settings  /p/<slug>/settings  [Projects]  pages/project-settings.md
│     ├── Step page  /steps/<id>, /jobs/<id>/planned/<n>   (the Sheet as a page) pages/step-sheet.md
│     └── Public gallery  /projects   (leaves the frame; no way back)        pages/public-gallery.md
│
├── + New project  /new                           [Projects]  pages/new-project.md
│
└── Settings  /settings                           [Settings]  pages/golem-settings.md
      ├── Insights  /insights                     [Settings]  pages/insights.md
      ├── Reports  /reports                       [Settings]  pages/reports.md
      │     └── Fix page  /reports/proposals/<id> [Settings]  pages/reports.md
      ├── Trials  /trials   (linked only from a footnote in the Modes card)  pages/trials.md
      │     └── Trial page  /trials/<id>          [Settings]  pages/trials.md
      └── Public gallery  /projects

On each project's live site (<slug>.<domain>):
└── Widget  /widget/<site>, framed by /widget.js                           pages/widget.md
       widget tabs: Ask · Staged · Trials

projects.<domain>/  = the Public gallery again, on its own host
```

## Every route

S = needs signing in (signed out: a sign-in card, or a redirect with a Toast). P = POST.

### Pages

| Route | Page | Section | Back link | S | Reached from |
| --- | --- | --- | --- | --- | --- |
| `/` | **Now** | Now | none | no (sign-in card on top) | Main nav, Brand, the app's start URL, notifications about golem itself, every Sheet control (see findings) |
| `/p` | **Projects** | Projects | none | no | Main nav; ‹ from Project page and New project; after deleting a project |
| `/p/{slug}` | **Project page** (Jobs tab) | Projects | ‹ Projects | no | Project list, Projects cards, Now's project names, Project tabs, notifications |
| `/p/{slug}/jobs/{job_id:int}` | **Project page** with that job in the Job pane | Projects | ‹ Project | no | Job rows, Now's job cards, "+N more" chip, All jobs, Trial page arms, Reports, notifications (with `#/steps/N` to open the Sheet) |
| `/p/{slug}/jobs` | **All jobs** | Projects | ‹ Project | no | the All jobs tab; "Search all N jobs ›" |
| `/p/{slug}/settings` | **Project settings** | Projects | ‹ Project | yes (redirect) | the Settings project tab; the Project gear |
| `/new` | **New project** | Projects | ‹ Projects | yes (redirect to Settings) | + New project; empty states on Now and Projects |
| `/settings` | **golem Settings** | Settings | none | no (cards hidden) | Main nav; ‹ from Insights, Reports, Trials |
| `/insights` | **Insights** | Settings | ‹ Settings | no | **only** golem Settings' links card |
| `/reports` | **Reports** | Settings | ‹ Settings | yes (sign-in card) | golem Settings' links card; Now (only while golem proposes fixes to itself); a Sheet's "report #N"; golem's own jobs |
| `/reports/proposals/{proposal_id:int}` | **Fix page** | Settings | ‹ Reports | yes | after 👍 Take it; "What you decided" on Reports |
| `/trials` | **Trials** | Settings | ‹ Settings | no | **only** "Trials ›" in golem Settings → Modes, and the Widget's empty Trials tab |
| `/trials/{trial_id:int}` | **Trial page** | Settings | ‹ Trials | no (Pick needs it) | Trials; the Compare them Ask card; "trial N, arm A" on Job rows; the Widget; after starting a trial; notifications |
| `/steps/{step_id:int}` | **Step page** (the Sheet as a page) | the job's project | ‹ Job #N | no | every Chip (opens as the Sheet; the page itself only on cmd-click or a direct visit); Insights' lists; Reports' Triage |
| `/jobs/{job_id:int}/planned/{position:int}` | **Step page** for a step not started yet | the job's project | ‹ Job #N | no | Chips of a job that hasn't started |
| `/projects` | **Public gallery** | none (no frame) | none | no | golem Settings' links card; the Projects page's footer |
| `/widget/{site}` | **Widget** panel (in an iframe on a project site) | none | none | yes (hides itself) | `/widget.js` on every page of every project |

### Redirects (no page of their own)

| Route | Goes to | Linked from |
| --- | --- | --- |
| `/jobs/{job_id:int}` | `/p/<slug>/jobs/<id>`, or `/reports` for golem's own jobs | the Widget's "Open ↗" and "#N ↗"; Project settings → Proposals → "What you said lately" |
| `/trials/{trial_id:int}/view/{which}` | the project's live site, with a cookie set to show arm A, arm B or live | Trial page: "View A ↗", "The live site ↗" |
| `/staged/{job_id:int}/view` | the project's live site, with a cookie set to show the staged change | the Staged Ask card's "See it ↗" |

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

- **Three sections hold everything.** Insights, Reports, Trials and the Public gallery all hang off golem Settings, which makes them a section's sub-pages even though none of them is a setting.
- **One way in:** Insights (one link), Trials (one footnote), All jobs (one tab plus one link), Fix page (after a 👍, or deep in Reports).
- **Nothing per project for trials or staged changes.** A project's trials are only rows in its job list. Its staged changes are listed only in the Widget, on its live site.
- **Dead end:** the Public gallery has no way back into golem.
- **Links that hit a redirect:** `/jobs/<id>` (from the Widget and Project settings).
- **Section lighting:** New project lights up both "Projects" and "+ New project" in the Sidebar.
