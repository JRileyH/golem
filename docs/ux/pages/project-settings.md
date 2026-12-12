# Project settings

`/p/<slug>/settings` · section **Projects** · page above ‹ <Project> · project tab **Settings** ·
signed in (otherwise it redirects to the Project page with a Toast) · `web.project_settings` →
`projectsettings.page` (projectsettings.py). Every control posts `/act` and comes back here.

What it's for: what's about the whole project, in groups of setting rows (U23, U42): how golem
works on it, the kit it's built on, its widget, its tag, its name and address, and deleting it. A feature
with a tab of its own keeps its settings there (U26): Ships (YOLO) is on the Staged tab, how golem
proposes on the Proposals tab, and a job's place in the queue on its Job pane.

## Today

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: settings ────┐
├─ Jobs  Staged  Trials  Proposals  Memory  [Settings] ────┤
│ ┌ Work ────────────────────────────────────────────────┐ │ 1
│ │ Default mode                [golem's default ▾]      │ │
│ │ Changes at once             [1 ▾]                    │ │
│ │ Work on it                  [Pause project]          │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Kit ─────────────────────────────────────────────────┐ │ K
│ │ Kit            React Router app (rr-app 0.1.0)       │ │
│ │ A web app with pages, forms and a database: …        │ │
│ │ Off the kit                                          │ │
│ │ 3% of its app code is custom; packages the kit …     │ │
│ │ Upgrade                     [Upgrade to 0.2.0]       │ │
│ │ A job moves its code across, as the kit's changelog… │ │
│ │ Switch kits            [Other kit ▾] [Switch]        │ │
│ │ Rebuilds it on that kit: what it does now is record… │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Widget ──────────────────────────────────────────────┐ │ 2
│ │ Widget on every page                [On]             │ │
│ │ Turn off for a project with no pages, like an API.   │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Tag ─────────────────────────────────────────────────┐ │ 3
│ │ Tag                         [Game ▾]   The tags ›    │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Name and address ────────────────────────────────────┐ │ 4
│ │ Name      [Tree Cards        ]  [Rename]             │ │
│ │ Address   [tree-cards        ]  [Move]               │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Delete ──────────────────────────────────────────────┐ │ 5
│ │ [Type tree-cards to confirm]     [Delete for good]   │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

## Elements

| # | Group | Rows | Action |
| --- | --- | --- | --- |
| 1 | **Work** | Default mode (golem's default + modes; hidden with no modes); Changes at once (1–4); Work on it: Pause project / Resume project | `setting mode`, `setting parallel_jobs`; `pause`/`resume` |
| K | **Kit** | Kit: its name, key and version, and what it's for ("Not chosen yet" on Auto before its first plan step; "None" kit-less). Off the kit (a kit with a starter): the custom zone's share of its app code, and packages the kit doesn't pin or allow. Upgrade, only when golem has a newer minor or major version: a request on the project's page for the `kit_upgrade` workflow, always staged. A patch needs no button: it ships with the next change. Switch kits ("Put it on a kit" when kit-less), when golem has another kit with a starter: a request for the `kit_switch` workflow, always staged; the project's kit changes when it's promoted | Upgrade and Switch post `/p/<slug>/ask` (workflow `kit_upgrade`, `kit_switch`) |
| 2 | **Widget** | Widget on every page: On/Off ("Turn off for a project with no pages, like an API."); lint checks it's on every page before every push | `setting widget` |
| 3 | **Tag** | Tag (none + tags); "The tags ›" → golem Settings#tags | `setting tag` |
| 4 | **Name and address** | Name → Rename; Address → Move ("Renames the repo too.") | `rename`, `project-slug` |
| 5 | **Delete** | Type the slug, then Delete for good | `project-delete` |

## How you get here

The Settings project tab, the Project gear in the Sidebar, and after a Move.
