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
│ ┌ Fixes you took ──────────────────────────────────────┐ │ 1b only when some are
│ │ F12 Put chromium in the image                        │ │    taken, not running
│ │ waiting for a commit with Golem-Fix: F12             │ │
│ │ [The prompt] [Mark fixed] Not doing it               │ │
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
│ │ Lately: job #N …  ▸ How it works                     │ │
│ └──────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings            │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **golem proposes fixes to itself** (only while some wait): the top 5 of the **backlog** (R5), the worst first (`triage.ranked`: Critical, Major, Minor, then the most reported, then the oldest; R3), then a fold **The backlog: N more fixes, the worst first** with the rest as the same cards. Each is the one Proposal card (`proposalspage.proposals_card`, golem's words), laid out like a project's (R1): the title; the **priority** as a Badge (Critical red, Major amber, Minor plain), the area and size, its name (F12, for its commit's trailer) and, for trouble a fix was meant to end, **Came back after F9** (R7); what it fixes; up to 4 lines of what changes; **Seen** (the evidence); **Re-rated** (when triage changed its priority as more reports came: from what, and why; R4); the folds **How it'd be fixed** (the plan, for the session that makes it) and **The N reports it answers** (a report line each, with how often: `proposalspage.fix_reports`); **Why?** (optional); **👍 Take it** / **👎 Not this** / **Dismiss** (`proposal`; R2). Taking one opens the Fix page. Not this closes its reports. Dismiss tells triage nothing and puts its reports back as New, for a later triage. A fix from before cards shows its body instead.
1b. **Fixes you took** (only while some are taken and golem isn't running them yet; R6): each fix's name and title; where it is, "waiting for a commit with `Golem-Fix: F12`" or "on main as abc1234: fixed once golem is running it"; **The prompt** (the Fix page), **Mark fixed** (`fix-fixed`, for one made without the trailer), and **Not doing it** (`proposal` reject, until a commit names it). golem's version check reads main's `Golem-Fix:` trailers every 15 minutes (the deployer's `fixes`): a fix is **merged** once main names it and **fixed** once golem runs it, when golem says so on Now and it moves to What you decided.
2. **Reports**: the heading and hint; the **state filter** (New, default / Triaged / Taken / Dismissed / All) and **source filter** (All / Workers' / Golem's / Yours: those you asked for from a step's Sheet, or from Insights' Fix next, "Your report: Insights: …"); then the reports (up to 200) in a card, leaving out those on a fix waiting above ("N more are folded on the fixes waiting above."), **a line each** (R9): the impact (blocked/costly/minor), the report's line (`proposalspage.report_line`: who, on which job, and what happened, "Worker on job 87: couldn't test in a browser", the job a link; R1), and how often and when ("3× · 2h ago"). Opening one shows #id · kind · project · step · model · golem sha · when it first happened, triage's word on it, and its detail. A report of golem's own incident happening again within 30 days of golem running the fix for it says **came back after F12** (a red Badge; R7): until golem runs the fix, a repeat counts up on the old report instead, and after 30 days a fix is settled and a repeat is a report like any other. An incident triage passed on, or whose fix the Architect turned down, comes back as **New** once it has happened 5 more times or got worse than ever (R8); its triage note then says so ("Back: 5 more times since triage passed on it (“GitHub was down”)"), and triage is told to look at it afresh and lead with the new evidence.
3. **What you decided** (when any): 👍/👎, the fix's name and title (taken ones → Fix page, "· fixed" once golem runs it), and the reason. Fixes still being made are under Fixes you took instead.
4. **Triage**, setting rows: **Triage** On/Off, **Mode**; then "Lately:" (recent triage jobs, job #N → its Step page, with state, age and cost); the fold **What golem has learned from your decisions** on its fixes, once there's a brief (as on the Proposals tab; R2); "How it works" folded, which ends by pointing at `just reset-reports`. Starting reports and triage over is on the box only, over ssh (`resetreports.py`): no page offers it.

## On a box that isn't a golem dev's

`GOLEM_DEV=false` (anyone running golem who doesn't maintain its repo): golem's maintainers
fix golem, so this page has no fixes, no Fixes you took, no What you decided and no Triage
card, and Now and the Count never show golem's fixes (the Fix page is a 404).
`reportspage.maintainers_page`:

```
┌─ Top bar:                         Reports ───────────────┐
│ Reports                                                  │
│ hint: what reports are; Send to maintainers opens a new  │
│ issue on <owner>/golem, to read over and submit          │
│ [New] All                                                │
│ [All] Workers'  Golem's  Yours                           │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ ▾ [blocked] Worker on job 90: couldn't test in a… 1d │ │
│ │   #12 · environment · trees · build · golem abc1234  │ │
│ │   detail…                                            │ │
│ │   [Send to maintainers ↗]                            │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

- The **state filter** is New / All (with no triage, reports stay New).
- **Send to maintainers ↗**, in an opened report, after its detail: a new tab with a new
  GitHub issue on golem's repo (`GOLEM_SOURCE`, from the checkout's origin) filled in by
  `reportspage.send_url`: the title "[kind] Worker: what happened", and a body with the impact,
  the golem commit and channel it ran, the step and model, how often, and the detail (its start
  and end, if it's too long for a link). It leaves out the project and the job's number. The
  Architect reads it over and submits it from their own GitHub account, or doesn't: golem never
  sends anything itself.
- Without `GOLEM_SOURCE`, the hint says to run `bin/bootstrap.sh` and there's no button.

## Fix page

`/reports/proposals/<id>` · Back link ‹ Reports · `reportspage.fix_page`. One card: the fix's
name and title ("F12: Put chromium in the image"); where it is (taken: "golem marks it merged once
a commit on main ends with Golem-Fix: F12"; merged; "Fixed: golem is running it."; turned down;
not decided yet); "Paste this into a Claude Code session in golem's repo…"; **Copy the prompt**
and, until it's fixed, **Mark fixed**; and the prompt in a read-only box. The prompt ends by
asking for the `Golem-Fix: F12` trailer.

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
