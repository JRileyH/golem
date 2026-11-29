# Staged (a project tab)

**New** (U8). `/p/<slug>/staged` · section **Projects** · project tab **Staged**, with a count of
changes ready to look at · Back link: where you came from, else ‹ <Project> (U39, pending).

What it's for: the project's staged changes, found from the project and not only from its live
site, with the setting that decides whether changes are staged at all.

## Target

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: staged ──────┐
├─ Jobs  [Staged ①]  Trials  Proposals  Settings ──────────┤
│ ┌ Staged changes ──────────────────────────────────────┐ │ 1
│ │ Quiz mode                        [Ready to look at]  │ │
│ │ job #14 · new since you looked                       │ │
│ │ [See it ↗]  [Promote to live]  [Drop it]             │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Dark theme                       [Building]          │ │
│ │ job #16                                              │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Bigger cards                     [Rebuilding]        │ │
│ │ job #12 · rebuilt on top of the live site            │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ How changes ship ────────────────────────────────────┐ │ 2
│ │ Ships                              [Staged ▾]        │ │   Staged / YOLO: straight to live
│ │ ▸ How it works                                       │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **Staged changes**: one row per staged change still to decide (`staged.waiting` + `staged.item`, the list the Widget's Staged tab shows). Each row has its title, a Badge (Building, Ready to look at, Rebuilding, Promoting), its job (→ the Job pane) and "new since you looked". A ready one has **See it ↗** (`/staged/<id>/view`), **Promote to live** and **Drop it** (`staged-promote`, `staged-drop`). Empty: "Nothing staged. A staged change waits here, built but not live, until you promote it."
2. **How changes ship**: the setting row **Ships: Staged / YOLO** (today's YOLO switch in Project settings; `setting yolo`), with "How it works" folded. A project that can't stage says why (`staged.why_not`) instead of showing the setting.

## How you get here

The Staged project tab; a staged change's Ask card (on Now and the Job pane) gets a "Staged ›"
link; the Widget's Staged tab links here ("On golem ↗").
