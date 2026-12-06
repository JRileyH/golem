# Staged (a project tab)

`/p/<slug>/staged` · section **Projects** · project tab **Staged**, with a count of changes ready
to look at · page above ‹ <Project> · `web.project_staged` → `stagedpage.page` (stagedpage.py).
Built 2026-11-29 (U8).

What it's for: the project's staged changes, found from the project and not only from its live
site, with the setting that decides whether changes are staged at all.

## Today

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: staged ──────┐
├─ Jobs  [Staged ①]  Trials  Proposals  Memory  Settings ──┤
│ ┌ Staged changes ──────────────────────────────────────┐ │ 1
│ │ Quiz mode                        [Ready to look at]  │ │
│ │ job #14 · new since you looked                       │ │
│ │ [See it ↗]  [Promote to live]  [Drop it]             │ │
│ │ Or say what to change: it's built again on its branch│ │
│ │ [What to change…]                            [Send]  │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Map view                         [Changing]          │ │
│ │ job #15                                              │ │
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

1. **Staged changes**: one row per staged change under way (`store.staged_jobs` + `staged.item`, the list the Widget's Staged tab shows). Each row has its title, a Badge (Building, Changing (a change you asked for at its preview, being built), Ready to look at, Rebuilding, Going live), its job (→ the Job pane), and "new since you looked" or "rebuilt since you looked". Signed in, a ready one has **See it ↗** (`/staged/<id>/view`, a new tab) and **Promote to live** (`staged-promote`), and under them a reply box to say what to change (`staged-change`: its build gets what you said, on its branch, and its preview comes back to look at again; the old preview stays up meanwhile); any not going live yet has **Drop it** (`staged-drop`, asks first). Empty: "Nothing staged." and why: YOLO is on, it can't be staged yet, or "A staged change waits here…".
2. **How changes ship** (signed in): the setting row **Ships: Staged / YOLO: straight to live** (`setting yolo`), with "How it works" folded. A project that can't be staged says why (`staged.why_not`) instead.

## How you get here

The Staged project tab, whose count says how many are ready to look at. A staged change waiting
on the Architect also shows as an Ask card on its job (on Now and the Job pane).
