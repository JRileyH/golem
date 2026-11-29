# Project settings

`/p/<slug>/settings` · section **Projects** · page above ‹ <Project> · project tab **Settings** ·
signed in (otherwise it redirects to the Project page with a Toast) · `web.project_settings` →
`projectsettings.page` (projectsettings.py). Every control posts `/act` and comes back here.

What it's for: what's about the whole project, in groups of setting rows (U23, U42): how golem
works on it, golem's widget and lint, its tag, its name and address, and deleting it. A feature
with a tab of its own keeps its settings there (U26): Ships (YOLO) is on the Staged tab, how golem
proposes on the Proposals tab, and a job's place in the queue on its Job pane.

## Today

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: settings ────┐
├─ Jobs  Staged  Trials  Proposals  [Settings] ────────────┤
│ ┌ How it runs ─────────────────────────────────────────┐ │ 1
│ │ Default mode                [golem's default ▾]      │ │
│ │ Changes at once             [1 ▾]                    │ │
│ │ Work on it                  [Pause project]          │ │
│ │ ▸ How it works                                       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ golem's widget and lint ─────────────────────────────┐ │ 2
│ │ Lint: widget on every page          [On]             │ │
│ │ Turn off for a project with no pages, like an API.   │ │
│ │ ▸ How it works (the widget's tabs, and lint)         │ │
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
| 1 | **How it runs** | Default mode (golem's default + modes; hidden with no modes); Changes at once (1–4); Work on it: Pause project / Resume project. "How it works" folds the long explanations | `setting mode`, `setting parallel_jobs`; `pause`/`resume` |
| 2 | **golem's widget and lint** | Lint: widget on every page: On/Off ("Turn off for a project with no pages, like an API."). "How it works" says what the widget's Ask, Staged and Trials tabs do, and that lint checks it's on every page before every push | `setting widget` |
| 3 | **Tag** | Tag (none + tags); "The tags ›" → golem Settings#tags | `setting tag` |
| 4 | **Name and address** | Name → Rename; Address → Move ("A new address and repo; golem moves the code.") | `rename`, `project-slug` |
| 5 | **Delete** | Type the slug, then Delete for good | `project-delete` |

## How you get here

The Settings project tab, the Project gear in the Sidebar, and after a Move.
