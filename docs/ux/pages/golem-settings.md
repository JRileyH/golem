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
