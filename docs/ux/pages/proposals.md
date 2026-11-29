# Proposals (a project tab)

**New** (U10). `/p/<slug>/proposals` · section **Projects** · project tab **Proposals**, with a
count of proposals waiting · Back link: where you came from, else ‹ <Project> (U39, pending).

What it's for: everything about the project's proposals in one place: those waiting on the
Architect, what they decided, and how golem proposes.

## Target

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: proposals ───┐
├─ Jobs  Staged  Trials  [Proposals ②]  Settings ──────────┤
│ ┌ Proposal card ───────────────────────────────────────┐ │ 1
│ │ Remember each recipe's units                         │ │
│ │ [features] [small]                                   │ │
│ │ what it gets you · changes · Seen · Trade-off        │ │
│ │ ▸ How it'd be built                                  │ │
│ │ [Why? (optional)                                   ] │ │
│ │ [👍 Build it]  [👎 Not this]  [Dismiss]              │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Proposal card ───────────────────────────────────────┐ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ What you decided ────────────────────────────────────┐ │ 2
│ │ 👍 Remember units → job #18   “kids asked for it”    │ │
│ │ 👎 Dark mode                  “not yet”              │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ How golem proposes ──────────────────────────────────┐ │ 3
│ │ How often                          [Daily ▾]         │ │
│ │ At most waiting on you             [5 ▾]             │ │
│ │ Mode                               [Its default ▾]   │ │
│ │ What it looks for                                    │ │
│ │ ☑ Features   ☑ Code health   ☑ …  (10 kinds)         │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **Proposal cards**: the open proposals, in the one Proposal card (U28): **Why?**, **👍 Build it** (it becomes a change job), **👎 Not this**, **Dismiss** (`proposal`). Empty: "Nothing proposed right now." plus when golem looks next, or "Proposals are off" with the How often setting below.
2. **What you decided**: today's "What you said lately", moved from Project settings. Each one has 👍/👎, its title, the job it became (→ the Job pane, not the `/jobs/<id>` redirect, U16), and the reason.
3. **How golem proposes**: the setting rows from today's Proposals card in Project settings: How often, At most waiting on you, Mode, and one checkbox per kind (`setting proposals…`, `proposal-kind`).

## How you get here

The Proposals project tab; "golem proposes N ›" on the Jobs pane; the per-project fold on Now
(Needs you) links here too.
