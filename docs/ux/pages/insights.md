# Insights

`/insights` · section **Insights** (in the Main nav) · no Back link · no sign-in needed (signed in, Report to
triage) · `web.insights_page` → `insightspage.page` (insightspage.py), from `insights.report` (insights.py),
`timeline.of` (timeline.py) and `fixnext.checks` (fixnext.py). Rebuilt 2026-11-29 (I1).

What it's for: the next thing to make golem better at. It leads with **time to live**, how long golem
takes over a change, and **Fix next**, the time golem could have saved, most first, each with the
lever that would win it back. It doesn't lead with where the time went, because the build step is
always the biggest and saying so changes nothing.

## Today

```
┌─ Top bar:                       Insights ──────────────────┐
│ [7 days] [30 days] [All time]                              │ 1
│ ┌ Time to live ────────────────────────────────────────┐   │ 2
│ │ 30m typical change · 1h08m slowest 10% · 34 changes  │   │
│ │ ╱╲__╱‾‾╲_  typical time to live over the window      │   │
│ │ ▼ 6m quicker than the 30 days before                 │   │
│ │ Small (up to 60 lines) 27m · Medium 1h02m · Large …  │   │
│ │ Not counted: 3h waiting on you…; 1 more stopped…     │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ Fix next ────────────────────────────────────────────┐   │ 3
│ │ ① 24 of 34 reviews changed nothing  up to ~6m a change│  │
│ │   Those took 9m each…  Try: review at quick care…    │   │
│ │   [Workflow] #29 #19 #5   [Report to triage]         │   │
│ │ ② …  ⑤ …   ▸ 4 more                                  │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ Where a change's time goes ──────────────────────────┐   │ 4
│ │ Average · 39m      ▓▓█████████▒▒▒▒▒▒▒░░░░            │   │
│ │ Slowest 10% · 1h20m ███████████████▒▒▒▒▒▒▒░░░░▓▓     │   │
│ │ part · average · slowest 3   (a row a part)          │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ How much each part varies ───────────────────────────┐   │ 5
│ │          1m      5m     20m    1h                    │   │
│ │ change   ·  ··::|::·  ◉    7m                        │   │
│ │ review    ··:|:· ·· ◉      7m                        │   │
│ │ ● small ● medium ● large                             │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ Tests in agent steps ────────────────────────────────┐   │ 6
│ │ step · steps · on tests · all of CI's · targeted ·   │   │
│ │   memory kills · timeouts   (each "was" the window   │   │
│ │   before's, where it differs)                        │   │
│ │ CI failed, then a fix: 2 of 34 changes (…before: 0)  │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ Usage ───────────────────────────────────────────────┐   │ 7
│ │ $124 on these changes · $2.32 a typical change       │   │
│ │ By step… By model… Besides changes: questions $3…    │   │
│ └──────────────────────────────────────────────────────┘   │
│ ┌ Trials: which mode won ──────────────────────────────┐   │ 8
└────────────────────────────────────────────────────────────┘
```

## Elements

1. **Window**: 7 days / 30 days (default) / All time, by when golem finished its part of each job.
   Once Insights has started over (`just reset-insights` on the box, `resetinsights.py`; no page
   offers it), All time reads **Since 29 Nov 2026** and the page counts nothing golem finished before
   then; a window reaching back past it says "Counting only what golem finished since 29 Nov 2026,
   when Insights started over." The jobs keep their runs and steps. With nothing finished in the
   window: "golem hasn't finished a change in this window yet." and the page stops there (Trials still follow).
2. **Time to live** (`insightspage.headline`):
   - **What it is:** for each change (a request on a project, a new project or an adoption), from the
     Architect's request until it's live, its preview is up (a staged change, at its promote) or it's
     ready for their pick (a trial's arm). The time it waited on them along the way is taken out.
   - **Numbers:** the median ("typical change"), the slowest 10%, and how many changes there were.
   - **Trend:** a line of the typical time to live over the window, a day each over 7 days, else a
     week each. For 7 or 30 days, it also says how much quicker or slower this is than the window as
     long just before.
   - **By size:** small (up to 60 lines), medium (up to 400) or large, from the lines the change's
     building steps changed (`steps.lines`, lockfiles aside). "Size not known" covers jobs from before
     golem counted lines.
   - **Not counted:** the time waiting on the Architect (check-ins, picks, questions), and jobs that
     were stopped or failed before golem was done, with golem's time on them.
3. **Fix next** (`id=fix-next`, `fixnext.py`): what cost golem time it needn't have, most first, five
   shown and the rest under "N more".
   - **Each suggestion:** a title, how much time to live fixing it would save a change ("up to ~6m a
     change": the time found, spread over the window's changes), the numbers behind it, **Try:** what
     to do, its **lever**, and up to five example jobs, each → its Job pane.
   - **Levers**, each with where it lives on hover: Workers, Model and effort, Stage prompt, Workflow,
     Worker environment.
   - **Checks:**
     - waiting to go on (for a worker or a project's turn)
     - reviews that changed nothing
     - small changes taking longer to review and document than to make
     - lint, CI, tests or a deploy failing and then needing a fix
     - runs that died: out of turns, an error, or a usage limit
     - stages running everything CI runs (U48: it's CI's to run), else re-running the whole suite
       (rerunning the tests they pick is fine), or a whole suite slow to run at all; only steps whose
       runs were told apart count (glance.py, since 2026-12-02)
     - runs sleeping or polling, or going on after their verdict
     - commands hitting their time limit, missing tools, compacted contexts
     - CI or deploys slow even when they pass
     - steps three times their usual for a change that size
     - a stage quicker on another model, at the same size
   - A check finding under half a minute a change, or only once where it needs a pattern, says nothing.
   - **Report to triage** (signed in): files the suggestion as a report about golem
     (`control.report_insight`, source architect, fingerprint `insights:<key>`), worked out again
     from the window so what's filed is what golem found. Triage reads it first, like any report
     the Architect asked for, and can turn it into a fix to golem. While the report is new or being
     triaged, the button reads **Reported for triage (#12)** → Reports. On a box that isn't a
     golem dev's, there's no triage: the button is **Report it**, then **Reported (#12)**, and the
     report waits on Reports for the Architect to Send to maintainers.
   - **Empty:** "Nothing stands out…", or with fewer than three changes, "the checks need a few more".
4. **Where a change's time goes**:
   - **Two bars on one scale:** the average change, split into its parts in the order a change meets
     them, and the slowest 10%'s average.
   - **Colors by sort of time:** waiting to go on (grey), planning, building, review and docs, a fix
     (red), golem's shipping steps, retries and limits (amber).
   - **A table under the bars:** each part's average, and the slowest 10%'s.
   - **Parts** (`timeline.py`): each agent step's runs by its name, each of golem's own steps by its
     label, **waiting to go on** (nothing running on it: queued for a worker or its turn, or between
     steps) and **retries and limits** (between an agent step's runs, or parked after a failure or a
     usage limit).
5. **How much each part varies** (with three changes or more):
   - **The chart:** a row a part, each change's time in it as a dot on a log scale (10s to an hour or
     more), colored by the change's size, with the median as a line and the median's value at the end.
   - **Outliers:** a dot far out of line for a change that size (three times the usual and five
     minutes over it) is ringed and links to its Job pane. Bands with fewer than four changes aren't
     judged.
6. **Tests in agent steps** (`insightspage.tests`, `insights.tests`; U48): whether workers leave the
   whole suite to CI, as they're told, and what that costs.
   - **A row a stage** (build, review, fix…), the one with most steps first: its agent steps; the
     part of their time running tests; **all of CI's**, runs a step of everything CI runs (the
     whole `bin/test`) or of every browser test, which should be 0; **targeted** runs a step;
     **memory kills** (runs killed for memory); **timeouts** (commands that hit their time limit).
   - **Was:** with a window of 7 or 30 days, a number different in the window as long before shows
     it under it ("was 3").
   - **CI failed, then a fix:** how many changes CI failed on at least once, and the window before's:
     the cost of leaving the whole suite to CI.
   - **—:** a step whose glance is from before golem counted all of CI's (`just reglance` on the box
     reads their logs again). Memory kills count from when runs began keeping why they failed
     (`runs.error`, kv `run_errors_since`), and a window reaching back past that says so.
7. **Usage**: what the changes' runs would have cost at API prices (the fair weight for the
   allowance), and a typical change's. Then by step and by model, and what other jobs used in the
   window: questions, proposals, triage, step reports, digests.
8. **Trials: which mode won** (`id=trials`, `trialspage.across`): every trial started in the window, across
   projects, each → its Trial page under its project, and a line counting which mode was picked
   ("Picked: Claude power: 3 · neither: 1"). Once trials have started over (`just reset-trials`), only
   trials started since then are listed and counted. `/trials` redirects here.

## How you get here

The Main nav.

## Notes

- Each job's own cost is on its Job pane head ("Cost so far"). The trial CSV has per-step detail.
- Golem keeps each job's states over time (`job_states`: queued, running, waiting, parked…) and each
  step's lines changed (`steps.lines`), so the time to live can be split this way.
  - **Jobs from before 2026-11-29** have neither. Their gaps count as waiting to go on, and their size
    isn't known.
