# Widget

A panel golem puts on every page of every project's live site, only for the Architect.
`/widget.js` (`widget.py` SCRIPT) draws a draggable shell in a closed shadow root and frames
`/widget/<site>` (`widget.page`) in an iframe. It isn't part of golem's frame.

What it's for: things the Architect does while looking at the live site: ask for a change by
pointing at things on the page, flip between, change and promote staged changes, and compare and pick
a trial's arms.

## When it shows

| Switch | What it does |
| --- | --- |
| The script tag on every page | Every project page loads `golem.<domain>/widget.js`. Lint checks this before every push, while the project's **Lint: widget on every page** is on (Project settings → golem's widget and lint) |
| The `golem-widget` cookie on this device | Without it, widget.js does nothing. Signing in sets it and signing out clears it |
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
│ │   on a staged preview, ready: [Change this one] [New change]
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

## Elements

1. **Shell**: grip ⋮⋮, "golem", tuck "–"; when tucked, a side tab. Where it sits and whether it's tucked are kept per browser.
2. **Widget tabs**: Ask · Staged (count) · Trials (count). It opens on the first tab with something waiting, else the last one used.
3. **Ask** → `POST /widget/<site>/ask`: the text box, **Point at something** (up to 5 picks), **Ask golem**, the list of what was picked, "On this page.", and how it ships (staged or YOLO). Success: a Toast with **Open ↗** → the job's Job pane. While the site shows a staged change's preview that's ready to look at, **Ask golem** becomes **Change this one** (`change=<job>`: what you said and pointed at go to that change's build, `Scheduler.change`, and its preview comes back to look at) and **New change** (a job of its own, built without it).
4. **Staged**: view buttons (Live + each change) set the preview cookie and reload. One row per change with **#id ↗** → its Job pane, its status ("being changed as you asked" while a change you asked for is built), **Promote** and **Drop**, a line saying to change one by showing it and using Ask, then **On golem ↗** → the project's Staged tab. Empty: "Nothing staged on <name>."
5. **Trials**: the open trial (↗ its Trial page, under the project), view buttons Live / A / B, arm rows, and the pick form. Empty: "No trial waiting on <name>. Trials ↗" (→ the project's Trials tab).

## How you get here

Any page of a live project, signed in to golem on that device.

## Notes

- The project's Staged tab in golem has the same list.
