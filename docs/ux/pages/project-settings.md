# Project settings

`/p/<slug>/settings` · section **Projects** · Back link ‹ <Project> · project tab **Settings** ·
signed in (otherwise it redirects to the Project page with a Toast) · `web.project_settings` →
`conversation.settings_page` (conversation.py). Every control posts `/act` and comes back here.

What it's for: how golem works on one project, and renaming, moving or deleting it.

## Today

```
┌─ Top bar: ‹ Tree Cards       Tree Cards: settings ─┐
├─ Project tabs:  Jobs  All jobs  [Settings] ────────┤
│ ┌ How golem works on it ─────────────────────────┐ │ 1
│ │ Default mode [golem's default ▾]               │ │
│ │ [Pause project]                                │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Changes at once ───────────────────────────────┐ │ 2
│ │ (long explanation)        At once [1 ▾]        │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Staged changes ────────────────────────────────┐ │ 3
│ │ (explanation)             [YOLO: off]          │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ golem's widget ────────────────────────────────┐ │ 4
│ │ (explanation)             [Widget: on]         │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Tag ───────────────────────────────────────────┐ │ 5
│ │ What sort of project… The tags   [Game ▾]      │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Proposals ─────────────────────────────────────┐ │ 6
│ │ How often [off▾] At most waiting on you [5▾]   │ │
│ │ Mode [Its default mode ▾]                      │ │
│ │ ☑ Features …  ☑ Code health …  (10 kinds)      │ │
│ │ What you said lately: 👍 title #N “reason”     │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ This job ──────────────────────────────────────┐ │ 7  one per active change
│ │ #1: Tree Flashcard Game                        │ │
│ │ [Run next] [Run last] [Stop job]               │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Jobs (1) ──────────────────────────────────────┐ │ 8
│ │ 1. #1 new project, waiting: Tree Flashcard Game│ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Name and address ──────────────────────────────┐ │ 9
│ │ [Tree Cards        ] [Rename]                  │ │
│ │ [tree-cards        ] [Move]                    │ │
│ └────────────────────────────────────────────────┘ │
│ ┌ Delete ────────────────────────────────────────┐ │ 10
│ │ [Type tree-cards to confirm] [Delete for good] │ │
│ └────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────┘
```

## Target

What's left once the job controls, the job list, YOLO and Proposals have moved: what's about the
whole project, in grouped cards of setting rows (U23, U42 pending).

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
│ │ Lint: widget on every page          [on]             │ │
│ │ Turn off for a project with no pages, like an API.   │ │
│ │ ▸ What the widget does: Ask · Staged · Trials        │ │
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

What changes:
1. **How it runs**: Default mode, Changes at once (its long paragraph goes into "How it works") and Pause, as rows.
2. **golem's widget and lint**: the switch says what it does (U24). Its explanation covers the widget's three tabs (U34).
3. **Tag**: "The tags ›" goes to golem Settings → Tags (U40, pending).
4. **Name and address**, 5. **Delete**: unchanged.

Gone from here: **Staged changes** (YOLO) → the Staged tab (U8); **Proposals** → the Proposals tab
(U10); **This job** → the Job pane head only (U12); **Jobs (n)** (U13).

## Elements

| # | Card | Controls | Action |
| --- | --- | --- | --- |
| 1 | **How golem works on it** | Default mode (golem's default + modes); Pause project / Resume project | `setting mode`; `pause`/`resume` |
| 2 | **Changes at once** | At once 1–4 | `setting parallel_jobs` |
| 3 | **Staged changes** | YOLO: on/off | `setting yolo` |
| 4 | **golem's widget** | Widget: on/off. Says whether its pages must load the Widget, which lint checks before every push | `setting widget` |
| 5 | **Tag** | Tag (none + tags); "The tags" → golem Settings#tags | `setting tag` |
| 6 | **Proposals** | How often (off/hourly/daily/weekly), At most waiting on you (1–20), Mode, one checkbox per kind (10). "What you said lately" lists decisions, with #N → `/jobs/<id>` (a redirect) | `setting proposals…`; `proposal-kind` |
| 7 | **This job** | One card per active change: Run next, Run last, Stop job | `move`, `kill` |
| 8 | **Jobs (n)** | Up to 20 links "#id what, state: title" | none |
| 9 | **Name and address** | Rename; Move ("A new address and repo; golem moves the code.") | `rename`, `project-slug` |
| 10 | **Delete** | Type the slug, then Delete for good | `project-delete` |

## How you get here

The Settings project tab, the Project gear in the Sidebar, and after a Move.

## Notes

- It's a stack of ten cards. Pause sits under "How golem works on it", and card 2's long explanation is a paragraph about shipping.
- Cards 7 and 8 repeat the Job pane's controls and the Jobs pane's list. The Jobs (n) count is taken from the latest 500 jobs across all projects, so it can be wrong.
- The Widget's explanation mentions only trials, not the Ask and Staged tabs.
- The Proposals card is half settings (how often, kinds) and half a record of decisions.
