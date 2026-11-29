# Proposals (a project tab)

`/p/<slug>/proposals` · section **Projects** · project tab **Proposals**, with a count of
proposals waiting · page above ‹ <Project> · signed in (otherwise the sign-in card) ·
`web.project_proposals` → `proposalspage.page` (proposalspage.py). Built 2026-11-29 (U10).

What it's for: everything about the project's proposals in one place: those waiting on the
Architect, what they decided, and how golem proposes.

## Today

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

1. **golem proposes**: the open proposals, oldest first, each a Proposal card: **Why?**, **👍 Build it** (it becomes a change job), **👎 Not this**, **Dismiss** (`proposal`). Empty: "Nothing waiting on you." and how often golem looks, or that proposals are off.
2. **What you decided** (the latest 20, when there are any): 👍/👎, its title, the job it became (→ the Job pane), and the reason.
3. **How golem proposes**: setting rows: How often, At most waiting on you, Mode (when there are modes), and What it looks for, one checkbox per kind (`setting proposals…`, `proposal-kind`). Then, once there's one, the fold **What golem has learned from your decisions** (`proposalspage.learned`; R2): the brief a digest job condenses the Architect's decisions into every 10 decisions (`digest.py`), which proposing gets in place of the older decisions, and how long ago it was written. "How it works" is folded.

## How you get here

The Proposals project tab; "golem proposes N ›" on the Jobs pane; the project's name on its
proposals fold on Now (Needs you); a notification about a proposal.
