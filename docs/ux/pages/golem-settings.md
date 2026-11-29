# golem Settings

`/settings` · section **Settings** · no Back link · `web.settings_page` → `home.settings`
(home.py). Signed out: the sign-in card replaces cards 1–6.

What it's for: golem as a whole (this device, all work, version, modes, tags), and today also
the way into Insights, Reports, Trials and the Public gallery.

## Today

```
┌─ Top bar:                     Settings ──────────────┐
│ ┌ Signed in ─────────────────────────────────────┐   │ 1
│ │ On this device…                 [Sign out]     │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ Notifications ─────────────────────────────────┐   │ 2
│ │ Off for this device.  [Turn on for this device]│   │
│ └────────────────────────────────────────────────┘   │
│ ┌ All work ──────────────────────────────────────┐   │ 3
│ │ Paused: nothing new starts…     [Resume all]   │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ Parallel workers ──────────────────────────────┐   │ 4
│ │ At once [1 ▾]  (memory note)                   │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ golem on your apps ────────────────────────────┐   │ 5
│ │ A small golem panel…            [Widget: on]   │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ golem ─────────────────────────────────────────┐   │ 6
│ │ Running abc1234, up to date…  [Check now]      │   │
│ │ [Upgrade now] [Upgrade automatically: off]     │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ (links, no heading) ───────────────────────────┐   │ 7
│ │ Insights     Where the time and Claude usage go│   │
│ │ Reports      What got in the way of golem's…   │   │
│ │ Public projects page ↗  A card for each live…  │   │
│ └────────────────────────────────────────────────┘   │
│ ┌ Modes ─────────────────────────────────────────┐   │ 8
│ │ Requests run in [Claude power (golem's own) ▾] │   │
│ │ Claude power [default]  Claude Code · models…  │   │
│ │   ▸ Models                                     │   │
│ │ OpenCode free  …   ▸ Models                    │   │
│ │ Trials › run one request in two modes…         │   │  ← the only way to Trials
│ └────────────────────────────────────────────────┘   │
│ ┌ Tags ──────────────────────────────────────────┐   │ 9
│ │ ▬ Game  2 projects [amethyst▾] [Game] [Rename] [Delete]
│ │ [A new tag, like Dev Tool]           [Add tag] │   │
│ └────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────┘
```

## Target

golem Settings gets **Settings tabs**: General · Modes · Tags (U40, pending). The links card
(U4), "golem on your apps" (U21) and the Trials footnote (U22) go.

**General** `/settings`: the groups from U20 that are about golem as a whole, as setting rows.

```
┌─ Top bar:                         Settings ──────────────┐
├─ Settings tabs:  [General]   Modes   Tags ───────────────┤
│ ┌ This device ─────────────────────────────────────────┐ │ 1
│ │ Signed in                            [Sign out]      │ │
│ │ Notifications       Off              [Turn on]       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Work ────────────────────────────────────────────────┐ │ 2  the Banner's "Settings ›" lands here
│ │ All work            Running          [Pause all]     │ │
│ │ Parallel workers                     [1 ▾]           │ │
│ │ ▸ How it works                                       │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ golem ───────────────────────────────────────────────┐ │ 3
│ │ Version             abc1234, up to date [Check now]  │ │
│ │ Upgrade automatically                [off]           │ │
│ │ ▸ What's new (3 commits)    [Upgrade now]            │ │  only when behind
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

**Modes** `/settings/modes`: golem's default mode, then every mode, each going to its Mode page
([mode.md](mode.md)).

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
│ (later: [New mode])                                      │
```

**Tags** `/settings/tags`: today's Tags card, on a tab of its own.

```
├─ Settings tabs:   General   Modes  [Tags] ───────────────┤
│ ┌ Tags ────────────────────────────────────────────────┐ │
│ │ ▬ Game   2 projects  [amethyst ▾] [Rename…] [Delete] │ │
│ │ ▬ Other  1 project   [slate ▾]    [Rename…] [Delete] │ │
│ │ [A new tag, like Dev Tool]                [Add tag]  │ │
│ └──────────────────────────────────────────────────────┘ │
```

What changes:
- **Settings tabs** like the Project tabs; the Main nav's Settings stays lit on all three (U40, pending).
- **General**: three grouped cards of setting rows (U20, U42 pending). Signed out, the sign-in card replaces This device and the controls.
- **Modes**: "Requests run in" and the list of modes, each row → its Mode page (U40, U41, pending). Signed out, it's read-only.
- **Tags**: unchanged, on its own tab. Project settings → "The tags ›" links here.
- Gone: the links card (U4), "golem on your apps" (U21), and the "Trials ›" footnote (U22).

## Elements

| # | Card | Controls | Action |
| --- | --- | --- | --- |
| 1 | **Signed in** | Sign out | `POST /logout` |
| 2 | **Notifications** | Turn on for this device, Send a test, Turn off. The status line says whether it's on, plus an iPhone tip | `/push/…` from the page's script |
| 3 | **All work** | Pause all / Resume all | `pause-all`/`resume-all` |
| 4 | **Parallel workers** | At once 1…MAX, a memory note | `workers` |
| 5 | **golem on your apps** | Widget: on/off (a cookie on this device; signing in already sets it) | `widget` |
| 6 | **golem** (version) | Check now, Upgrade now (asks to confirm; only when behind), Upgrade automatically: on/off; the list of new commits | `check-version`, `upgrade`, `auto-upgrade` |
| 7 | **Links** (no heading) | Insights, Reports, Public projects page ↗ (opens in the same tab) | links |
| 8 | **Modes** | Requests run in (signed in); one row per mode with a fold "Models"; the footnote **Trials ›** | `default-mode` |
| 9 | **Tags** | Per tag: colour, rename, Delete; Add tag | `tag-add`/`-rename`/`-color`/`-delete` |

## How you get here

The Main nav, ‹ Settings from Insights, Reports and Trials, the New project redirect when signed
out, and "The tags" in Project settings. The Banner says "(Settings)" but doesn't link here.

## Notes

- Cards 7 and 8's footnote make Settings the way into four places that aren't settings.
- Cards 1, 2 and 5 are about this device; 3, 4 and 6 about golem's running; 8 and 9 about defaults. They're mixed together.
- Card 5's text mentions only trials, not the Widget's Ask and Staged tabs.
