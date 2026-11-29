# Reports (and the Fix page)

`/reports` · section **Settings** · Back link ‹ Settings · signed in (otherwise the sign-in card) ·
`web.reports_page` → `reportspage.page` (reportspage.py).

What it's for: trouble golem's workers, golem or the Architect reported **about golem
itself**; golem's triage of those reports into fixes it proposes for itself; and what the
Architect decided on them.

## Today

```
┌─ Top bar: ‹ Settings             Reports ──────────────────┐
│ ┌ golem proposes fixes to itself ────────────────────────┐ │ 1  only when some wait
│ │ title · lens · body                                    │ │
│ │ [Why? (needed to turn it down)]  [👍 Take it][👎 Not this]
│ └────────────────────────────────────────────────────────┘ │
│ ┌ Triage ────────────────────────────────────────────────┐ │ 2
│ │ what triage does…                                      │ │
│ │ [Triage: off]  Mode [golem's default ▾]                │ │
│ │ [Clear all reports and triage]                         │ │
│ │ Lately: job #N  state · age · cost                     │ │
│ └────────────────────────────────────────────────────────┘ │
│ ┌ What you decided ──────────────────────────────────────┐ │ 3  only when any
│ │ 👍 Fix the port… “reason”                              │ │
│ └────────────────────────────────────────────────────────┘ │
│ Reports                                                    │ 4
│ [New] Triaged  Taken  Dismissed  All                       │ 5
│ [All] Workers'  Golem's  Yours                             │ 6
│ ┌ Report card ───────────────────────────────────────────┐ │ 7
│ │ [blocked] kind · a worker · 2h · 3 times since…        │ │
│ │ summary                                                │ │
│ │ slug · label · job #N · model · golem sha              │ │
│ │ ▸ Detail     Triage: …                                 │ │
│ └────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────┘
```

## Target

Reports is a Main nav section of its own, with a Count while golem's fixes to itself wait
(U1). No Back link. The order puts what needs the Architect first and the feature's settings
last (U25).

```
┌─ Top bar:                         Reports ───────────────┐
│ ┌ golem proposes fixes to itself ──────────────────────┐ │ 1  only when some wait
│ │ Proposal card (the one component, U28):              │ │
│ │ title · lens · body                                  │ │
│ │ [Why? (needed to turn it down)]                      │ │
│ │ [👍 Take it]  [👎 Not this]                          │ │
│ └──────────────────────────────────────────────────────┘ │
│ Reports                                                  │ 2
│ [New] Triaged  Taken  Dismissed  All                     │
│ [All] Workers'  Golem's  Yours                           │
│ ┌ Report card ─────────────────────────────────────────┐ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ What you decided ────────────────────────────────────┐ │ 3
│ │ 👍 Fix the port… → Fix page   “reason”               │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Triage ──────────────────────────────────────────────┐ │ 4
│ │ Triage                              [off]            │ │
│ │ Mode                                [golem's default ▾]│
│ │ ▸ How it works · Lately: job #N …                    │ │
│ │ [Clear all reports and triage]                       │ │
│ └──────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings            │
└──────────────────────────────────────────────────────────┘
```

What changes:
- In the Main nav, with a Count (U1, U3); no longer linked from golem Settings (U4).
- Order: fixes waiting · reports · What you decided · Triage (U25).
- golem's fixes use the one Proposal card, with their own button words and Why? needed to turn one down (U28).
- Triage's settings become setting rows (U42, pending).
- The Fix page is unchanged: ‹ Reports, section Reports.

## Elements

1. **golem proposes fixes to itself**: per fix, its title, lens and body; **Why?** (needed to turn one down); **👍 Take it** / **👎 Not this** (`proposal`). Taking one opens the Fix page.
2. **Triage**: **Triage: on/off**, **Mode**, **Clear all reports and triage** (danger, long confirm); "Lately:" lists recent triage jobs (job #N → its Step page) with state, age and cost.
3. **What you decided**: 👍/👎, the title (taken ones → Fix page), and your reason.
4. **Reports** heading and hint.
5. **State filter**: New (default) / Triaged / Taken / Dismissed / All.
6. **Source filter**: All / Workers' / Golem's / Yours.
7. **Report cards** (up to 200): impact (blocked/costly/minor), kind, who and when, how often since; summary; slug · label · job # · model · golem sha; a fold "Detail" and a triage note.

## Fix page

`/reports/proposals/<id>` · Back link ‹ Reports · `reportspage.fix_page`. One card: the title;
"You took it." / "You turned it down." / "Not decided yet."; "Paste this into a Claude Code
session in golem's repo…"; **Copy the prompt**; and the prompt in a read-only box.

## How you get here

- golem Settings' links card.
- Now, under Needs you, while golem proposes fixes to itself (the "golem" link).
- A Sheet, after **Create a report** ("report #N").
- golem's own jobs: their links go here, since they have no Project page.
- Triage's announcement message, which isn't clickable on Now.

## Notes

- It has things waiting on the Architect (fixes to take), but it lives under Settings with no nav entry. Now shows those fixes only while they wait.
- golem's own proposals use a different card from project proposals (Take it / Not this, with Why? required to turn one down).
