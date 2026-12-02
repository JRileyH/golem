# golem Settings (General, Modes, Tags)

golem as a whole, in three **Settings tabs** (U40), each lighting the Main nav's **Settings**:

| Tab | Route | Code |
| --- | --- | --- |
| **General** | `/settings` · no Back link · regions: work, golem | `web.settings_page` → `home.general` |
| **Modes** | `/settings/modes` · no Back link | `web.modes_page` → `home.modes_tab` |
| **Tags** | `/settings/tags` · no Back link | `web.tags_page` → `home.tags_card` |

A mode's own page is [mode.md](mode.md). Built 2026-11-29 (U20, U21, U40, U42).

## Today: General

```
┌─ Top bar:                         Settings ──────────────┐
├─ Settings tabs:  [General]   Modes   Tags ───────────────┤
│ ┌ This device ─────────────────────────────────────────┐ │ 1
│ │ Signed in                            [Sign out]      │ │
│ │ Notifications       Off              [Turn on]       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Work ────────────────────────────────────────────────┐ │ 2  the Banner's "Settings" link lands here
│ │ All work            Running          [Pause all]     │ │
│ │ Parallel workers                     [1 ▾]           │ │
│ │ ▸ How it works                                       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ golem ───────────────────────────────────────────────┐ │ 3
│ │ Version   abc1234 on stable, up to date [Check now]  │ │
│ │ Upgrade                              [Upgrade now]   │ │  only when behind
│ │ Upgrade automatically                [Off]           │ │
│ │ ▾ What's new: the new commits                        │ │  only when behind
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

Signed out, the sign-in card replaces all three groups.

## Today: Modes

```
├─ Settings tabs:   General  [Modes]   Tags ───────────────┤
│ ┌ Modes ───────────────────────────────────────────────┐ │
│ │ Requests run in              [Claude power ▾]        │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Claude power  [default]                            › │ │
│ │ Claude Code · How golem has always worked…           │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ OpenCode free                                      › │ │
│ │ OpenCode · OpenCode Zen's free models…               │ │
│ └──────────────────────────────────────────────────────┘ │
```

## Today: Tags

```
├─ Settings tabs:   General   Modes  [Tags] ───────────────┤
│ ┌ Tags ────────────────────────────────────────────────┐ │
│ │ ▬ Game   2 projects  [amethyst ▾] [Rename…] [Delete] │ │
│ │ ▬ Other  1 project   [slate ▾]    [Rename…] [Delete] │ │
│ │ [A new tag, like Dev Tool]                [Add tag]  │ │
│ └──────────────────────────────────────────────────────┘ │
```

## Elements

| Tab | Group / row | Controls | Action |
| --- | --- | --- | --- |
| General | **This device** → Signed in | Sign out | `POST /logout` |
| General | **This device** → Notifications | Turn on, Send a test, Turn off; the row's hint says whether it's on (plus an iPhone tip). Not a region, so a refresh never swaps its buttons | `/push/…` from the page's script (pwa.CLIENT) |
| General | **Work** → All work | Pause all / Resume all | `pause-all`/`resume-all` |
| General | **Work** → Parallel workers | 1…MAX; the hint warns when memory is tight; "How it works" has the memory note | `workers` |
| General | **golem** → Version | Check now; the hint says what's running, on which channel (stable, edge, or a golem dev's main: the checkout's branch), and how far behind | `check-version` |
| General | **golem** → Upgrade | Upgrade now (asks first; only when behind and allowed), or why not / what's happening | `upgrade` |
| General | **golem** → Upgrade automatically | On/Off; "What's new" folds the new commits | `auto-upgrade` |
| Modes | **Modes** → Requests run in | golem's default mode (signed in) | `default-mode` |
| Modes | **Modes** → the list | one row per mode: its name (→ its Mode page), Default, its harness and what it's for. "How it works" folded | links |
| Tags | **Tags** | per tag: colour, rename, Delete; Add tag (signed in) | `tag-add`/`-rename`/`-color`/`-delete` |

## How you get here

The Main nav (General), the Settings tabs, the Banner (to General → Work), the New project
redirect when signed out, and "The tags ›" in Project settings (to Tags).
