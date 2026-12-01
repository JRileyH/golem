# Memory (a project tab)

`/p/<slug>/memory` · section **Projects** · project tab **Memory**, with a count of flags
waiting · page above ‹ <Project> · signed in (otherwise the sign-in card) ·
`web.project_memory` → `memorypage.page` (memorypage.py). Built 2026-12-01 (U44).

What it's for: a project's memories in one place (Emet: memory.py), with what golem has seen
workers do with each; the flags waiting; and golem's upkeep of them (upkeep.py): what each run
did and why, the ones it retired with a way back, and when it runs.

## Today

```
┌─ Top bar: ‹ Mimic                     Mimic: memory ─────┐
├─ Jobs  Staged  Trials  Proposals  [Memory ①]  Settings ──┤
│ ┌ Memories  25 · 1 in every prompt, 24 reached at… ────┐ │ 1
│ │ ▸ [always] card-wording-is-the-architects preference │ │
│ │   · your call                                         │ │
│ │   Card wording is the Architect's to approve…        │ │
│ │ ▸ ios-zooms-small-inputs rule                         │ │
│ │   (open: its text; Seen: listed in N prompts ·       │ │
│ │    opened N× · code it's about changed N× · flagged  │ │
│ │    N×; About; Checked by; Since; Used lately #94…;   │ │
│ │    its file ↗)                                        │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Flagged as wrong  1 ─────────────────────────────────┐ │ 2
│ │ render-memory-headroom: “the cap is 1 GB now” (job…) │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ What upkeep did ─────────────────────────────────────┐ │ 3
│ │ ▸ 9 hours ago · nightly · 1 rewritten, 1 retired ↗   │ │
│ │ ▸ yesterday · nightly · Nothing to weigh             │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Retired  1 ──────────────────────────────────────────┐ │ 4
│ │ old-port 2026-12-02: The app listens on 8080.        │ │
│ │   Retired: it reads GOLEM_PORT now.   [Put back]      │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Upkeep ──────────────────────────────────────────────┐ │ 5
│ │ When                        [Nightly at 08:00 UTC ▾] │ │
│ │ Time, UTC                   [08:00 ▾]                │ │
│ │ Next                        in 23 hours              │ │
│ │ Run now                     [Run now]                │ │
│ │ ▸ How it works                                        │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **Memories**: the project's memories as on main, those in every prompt (`always`) first. Each
   is a fold: its name, kind, "your call" for the Architect's own, any problem golem's parser has
   with it, and its summary. Open, it shows its text and what golem has seen of it (`Seen`: listed
   in prompts, opened, code it's about changed, flagged), what it's about, the tests that check
   it, since when, the jobs that used it lately (each a link to the job), and its file on GitHub.
   Empty: "None yet…".
2. **Flagged as wrong** (while any wait): each flag's memory, the worker's words and its job.
   Upkeep's next run weighs each; once it has, it's gone from here.
3. **What upkeep did** (once it has run): its last runs, each a fold: when, why (nightly or
   asked), and what it did ("1 rewritten, 1 retired", "Nothing to weigh", "Didn't finish") with
   its commit on GitHub. Open, what its check found, each action with why (the Architect's own
   calls marked), and anything it left (files not memories, what went wrong).
4. **Retired** (while any are): each retired memory, when, what it said and why it went, and
   **Put back** (`memory-restore`): upkeep's next run takes it from git and pushes it to main.
   Asked for, it says "Goes back at upkeep's next run."
5. **Upkeep** (a settings card): **When** (`setting upkeep`: Off, Only when you press Run now,
   Nightly at HH:MM UTC); **Time, UTC** (`upkeep-at`, golem-wide: every project set to Nightly);
   **Next** (nightly only); **Run now** (`upkeep-now`), which says "Under way" or "As soon as
   nothing is under way on it" once asked, with how the last run went under it; and How it works.

## How you get here

The Memory project tab; golem's news on Now after an upkeep run changed something.
