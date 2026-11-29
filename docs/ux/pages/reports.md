# Reports (and the Fix page)

`/reports` · section **Reports** (in the Main nav, with a Count while golem's fixes to itself wait) · no Back link · signed in (otherwise the sign-in card) ·
`web.reports_page` → `reportspage.page` (reportspage.py).

What it's for: trouble golem's workers, golem or the Architect reported **about golem
itself**; golem's triage of those reports into fixes it proposes for itself; and what the
Architect decided on them.

## Today

```
┌─ Top bar:                         Reports ───────────────┐
│ ┌ golem proposes fixes to itself ──────────────────────┐ │ 1  only when some wait
│ │ Proposal card (the one component, U28):              │ │
│ │ Put chromium in the image                            │ │
│ │ [Critical] environment small                         │ │
│ │ Workers can test in a browser again.                 │ │
│ │ ▸ chromium in the image                              │ │
│ │ Seen 2 reports, 2 jobs stopped                       │ │
│ │ ▸ How it'd be fixed                                  │ │
│ │ ▸ The 2 reports it answers                           │ │
│ │ … up to 5 cards, the top of the backlog              │ │
│ │ ▸ The backlog: 7 more fixes, the worst first         │ │
│ │ [Why? (optional)]                                    │ │
│ │ [👍 Take it]  [👎 Not this]                 Dismiss  │ │
│ └──────────────────────────────────────────────────────┘ │
│ Reports                                                  │ 2
│ [New] Triaged  Taken  Dismissed  All                     │
│ [All] Workers'  Golem's  Yours                           │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ ▸ [blocked] Incident on job 87: merge failed…  3× · 2h│ │
│ │ ▸ [costly]  Worker on job 90: couldn't test in a…  1d │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ What you decided ────────────────────────────────────┐ │ 3
│ │ 👍 Fix the port… → Fix page   “reason”               │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Triage ──────────────────────────────────────────────┐ │ 4
│ │ Triage                              [Off]            │ │
│ │ Mode                                [golem's default ▾]│
│ │ Clear               [Clear all reports and triage]   │ │
│ │ Lately: job #N …  ▸ How it works                     │ │
│ └──────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings            │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **golem proposes fixes to itself** (only while some wait): the top 5 of the **backlog** (R5), the worst first (`triage.ranked`: Critical, Major, Minor, then the most reported, then the oldest; R3), then a fold **The backlog: N more fixes, the worst first** with the rest as the same cards. Each is the one Proposal card (`proposalspage.proposals_card`, golem's words), laid out like a project's (R1): the title; the **priority** as a Badge (Critical red, Major amber, Minor plain), the area and size, and its name (F12, for its commit's trailer); what it fixes; up to 4 lines of what changes; **Seen** (the evidence); **Re-rated** (when triage changed its priority as more reports came: from what, and why; R4); the folds **How it'd be fixed** (the plan, for the session that makes it) and **The N reports it answers** (a report line each, with how often: `proposalspage.fix_reports`); **Why?** (optional); **👍 Take it** / **👎 Not this** / **Dismiss** (`proposal`; R2). Taking one opens the Fix page. Not this closes its reports. Dismiss tells triage nothing and puts its reports back as New, for a later triage. A fix from before cards shows its body instead.
2. **Reports**: the heading and hint; the **state filter** (New, default / Triaged / Taken / Dismissed / All) and **source filter** (All / Workers' / Golem's / Yours); then the reports (up to 200) in a card, **a line each** (R9): the impact (blocked/costly/minor), the report's line (`proposalspage.report_line`: who, on which job, and what happened, "Worker on job 87: couldn't test in a browser", the job a link; R1), and how often and when ("3× · 2h ago"). Opening one shows #id · kind · project · step · model · golem sha · when it first happened, triage's word on it, and its detail.
3. **What you decided** (when any): 👍/👎, the title (taken ones → Fix page), and the reason.
4. **Triage**, setting rows: **Triage** On/Off, **Mode**, **Clear** (Clear all reports and triage: danger, long confirm); then "Lately:" (recent triage jobs, job #N → its Step page, with state, age and cost); "How it works" folded.

## Fix page

`/reports/proposals/<id>` · Back link ‹ Reports · `reportspage.fix_page`. One card: the title;
"You took it." / "You turned it down." / "Not decided yet."; "Paste this into a Claude Code
session in golem's repo…"; **Copy the prompt**; and the prompt in a read-only box.

## How you get here

- The Main nav.
- Now, under Needs you, while golem proposes fixes to itself (the "golem" link).
- A Sheet, after **Create a report** ("report #N").
- golem's own jobs: their links go here, since they have no Project page.
- Triage's announcement message, which isn't clickable on Now.

## Notes

- The Main nav's Count shows how many of golem's fixes to itself are shown waiting: at most 5, however long the backlog.
- Triage never stops for the Architect: every fix joins the backlog, new reports about a fix already waiting are added to it (R4), and past 30 waiting the lowest are set aside, their reports coming back only if the trouble repeats.
- golem's fixes use the same Proposal card as a project's proposals, with their own words: Take it / Not this / Dismiss, Why? optional (U28, R2).
