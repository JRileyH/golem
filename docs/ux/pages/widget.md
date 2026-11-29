# Widget

A panel golem puts on every page of every project's live site, only for the Architect.
`/widget.js` (`widget.py` SCRIPT) draws a draggable shell in a closed shadow root and frames
`/widget/<site>` (`widget.page`) in an iframe. It isn't part of golem's frame.

What it's for: things the Architect does while looking at the live site: ask for a change by
pointing at things on the page, flip between and promote staged changes, and compare and pick
a trial's arms.

## When it shows

| Switch | What it does |
| --- | --- |
| The script tag on every page | Every project page loads `golem.<domain>/widget.js`. Lint checks this before every push, while the project's **golem's widget** setting is on (Project settings card 4) |
| The `golem-widget` cookie on this device | Without it, widget.js does nothing. Signing in sets it and signing out clears it. golem Settings → **golem on your apps** → Widget: on/off also sets or clears it |
| Signed out when the panel loads | The panel hides itself and clears the cookie |

## Today

```
┌─ Shell (drag to move) ───────────── ⋮⋮ golem  – ┐   tucked: a side tab "golem"
│ ┌ iframe: /widget/<site> ─────────────────────┐ │
│ │ [Ask]  Staged ①  Trials                     │ │  widget tabs, each with a count
│ │                                             │ │
│ │ Ask:                                        │ │
│ │ [What should change? Point at things…     ] │ │
│ │ [Point at something] [Ask golem]            │ │
│ │ • div “Quiz” ×  (what was pointed at)       │ │
│ │ On this page.                               │ │
│ │ It's staged: its preview shows up under     │ │
│ │ Staged, to promote.                         │ │
│ │                                             │ │
│ │ Staged:                                     │ │
│ │ What this site shows you: [Live] [Quiz mode]│ │
│ │ Quiz mode  #14 ↗   ready to look at · new   │ │
│ │ [Promote] [Drop]                            │ │
│ │                                             │ │
│ │ Trials:                                     │ │
│ │ Trial 3: Quiz mode ↗                        │ │
│ │ [Live] [A · Claude power] [B · OpenCode]    │ │
│ │ A · claude-power · ready · $1.20 · PR ↗     │ │
│ │ [What made the difference…] [Pick A][Pick B][Neither]
│ └─────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────┘
```

## Target

The panel stays as it is. What changes is where it sends the Architect, and when it shows:

```
│ │ [Ask]  Staged ①  Trials                     │ │
│ │ …                                           │ │
│ │ Ask → Toast: "Asked. Open ↗"                │ │  → /p/<slug>/jobs/<id>
│ │ Staged: Quiz mode  #14 ↗ …                  │ │  → /p/<slug>/jobs/<id>
│ │         On golem ↗                          │ │  → the project's Staged tab
│ │ Trials: Trial 3: Quiz mode ↗                │ │  → /p/<slug>/trials/<id>
│ │         (none: "No trial waiting. Trials ↗")│ │  → the project's Trials tab
```

What changes:
- **Open ↗** and **#N ↗** go straight to the Job pane's address, not the `/jobs/<id>` redirect (U16).
- The Staged tab links to the project's **Staged** tab ("On golem ↗") (U8). (The Trials tab's links went to the project's Trials tab and Trial page on 2026-11-29, U9.)
- **When it shows**: wherever the Architect is signed in. golem Settings' device switch goes (U21). The project's switch is relabelled "Lint: widget on every page" (U24).
- Project settings explains what each widget tab does (U34).

## Elements

1. **Shell**: grip ⋮⋮, "golem", tuck "–"; when tucked, a side tab. Where it sits and whether it's tucked are kept per browser.
2. **Widget tabs**: Ask · Staged (count) · Trials (count). It opens on the first tab with something waiting, else the last one used.
3. **Ask** → `POST /widget/<site>/ask`: the text box, **Point at something** (up to 5 picks), **Ask golem**, the list of what was picked, "On this page.", and how it ships (staged or YOLO). Success: a Toast with **Open ↗** → `/jobs/<id>` (a redirect).
4. **Staged**: view buttons (Live + each change) set the preview cookie and reload. One row per change with **#id ↗** → `/jobs/<id>` (a redirect), its status, **Promote** and **Drop**. Empty: "Nothing staged on <name>."
5. **Trials**: the open trial (↗ its Trial page, under the project), view buttons Live / A / B, arm rows, and the pick form. Empty: "No trial waiting on <name>. Trials ↗" (→ the project's Trials tab).

## How you get here

Any page of a live project, signed in to golem on that device.

## Notes

- **The Staged tab is the only list of a project's staged changes anywhere.**
- Its links go to `/jobs/<id>` (a redirect) instead of the Job pane's address.
- Two different "Widget: on/off" buttons control it: one per device (golem Settings) and one per project (Project settings, which is really about lint).
