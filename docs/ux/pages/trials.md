# Trials (a project tab, and the Trial page)

`/p/<slug>/trials` · section **Projects** · project tab **Trials**, with a count while a trial
waits on the Architect's pick · page above ‹ <Project> · `web.project_trials` →
`trialspage.index` (trialspage.py).
`/p/<slug>/trials/<id>` · the Trials tab lit · page above ‹ Trials · region: trial ·
`web.project_trial` → `trialspage.page`. Built 2026-11-29 (U9).

What it's for: a trial runs one change two ways, in two modes side by side (arm A and arm B),
and the Architect picks the arm that ships. The Trials tab lists a project's trials; a Trial
page compares one. Trials across projects are a section of Insights
([insights.md](insights.md)).

## Today: the Trials tab

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: trials ──────┐
├─ Jobs  Staged  [Trials ①]  Proposals  Settings ──────────┤
│ ┌ Trials ──────────────────────────────────────────────┐ │
│ │ Trial 3: Quiz mode                       [ready]     │ │ ← one row per trial, newest first
│ │ A: Claude power vs B: OpenCode free · 2026-11-03     │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Trial 1: Bigger cards                  [picked A]    │ │
│ │ A: Claude power vs B: OpenCode free · 2026-10-28     │ │
│ │ A trial runs one request two ways… Start one from    │ │
│ │ the request box: Options → Compare with.             │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

Status words: under way / ready (highlighted) / picked A / picked neither / stopped. Empty: "No
trials of <project> yet."

Once trials have started over (`just reset-trials` on the box, `resettrials.py`; no page offers
it), the tab lists only trials started since then, and empty says "No trials of <project> since 29
Nov 2026, when trials started over." The older ones keep their arms' jobs and their Trial pages,
which those jobs' "trial N, arm A" still links to. It won't while a trial has an arm going.

## Today: the Trial page

```
┌─ Top bar: ‹ Trials               Trial 3 ───────────────────────────────┐
├─ Jobs  Staged  [Trials ①]  Proposals  Settings ─────────────────────────┤
│ ┌ Trial 3: Quiz mode ─────────────────────────────────────────────────┐ │ 1
│ │ Started 3 Nov · ready · The live site ↗ · CSV of every step and run │ │
│ │ (the request)                                                       │ │
│ └─────────────────────────────────────────────────────────────────────┘ │
│ ┌ A · Claude power  [picked] ───┐  ┌ B · OpenCode free ───────────────┐ │ 2
│ │ Claude Code · opus · job #14  │  │ OpenCode · … · job #15           │ │
│ │ Where   Ready in   Agents ran │  │ Where   Ready in   Agents ran    │ │
│ │ Cost    Tokens     Runs       │  │ Cost    Tokens     Runs          │ │
│ │ PR #8 ↗  CI ↗  View A ↗       │  │ PR #9 ↗  CI ↗  View B ↗          │ │
│ │ (last summary)                │  │ (last summary)                   │ │
│ └───────────────────────────────┘  └──────────────────────────────────┘ │
│ ┌ Pick one ───────────────────────────────────────────────────────────┐ │ 3
│ │ [What made the difference (kept with the trial)…                  ] │ │
│ │ [Pick A] [Pick B] [Neither]                                         │ │
│ └─────────────────────────────────────────────────────────────────────┘ │
│   (once decided: "Your pick: You picked arm A on … + the note")         │
└─────────────────────────────────────────────────────────────────────────┘
```

## Elements (Trial page)

1. **Header**: started, status, **The live site ↗** (while a preview is up), **CSV of every step and run** (signed in), the request.
2. **Arm cards**: mode, engine, model, job #N → its Job pane; Facts (Where, Ready in, Agents ran, Cost, Tokens, Runs, PR, CI, Preview "View A ↗"), with the lower number of each pair in bold; the last summary.
3. **Pick one** (signed in, undecided): a note, **Pick A** / **Pick B** (each enabled once its arm is ready), **Neither** → `trial-pick`. Once decided: **Your pick**.

## Where a trial shows up (all of it)

| Place | What |
| --- | --- |
| Request box | **Compare with** starts one (the Ship select is ignored for trials) |
| Jobs pane | each arm is a Job row, "· trial N, arm A" → the Trial page |
| Job pane | the **Trial arm Ask card**: "Compare them" → the Trial page |
| Now | the same Ask card under Needs you |
| Trials tab | the project's trials, counted while one waits on a pick |
| Trial page | the comparison and the pick |
| Insights | **Trials: which mode won**: every trial in the window, across projects, and how often each mode was picked |
| Widget | the Trials tab: the one open trial on this site, with Live / A / B view buttons and the pick; empty, a link to the project's Trials tab |
| Job rows | a passed-over arm's Badge says Not picked |

## How you get here

The Trials tab: the project tabs, and the Widget's empty Trials tab ("Trials ↗"). The Trial
page: the Trials tab, Insights, the Compare them Ask card, "trial N, arm A" on Job rows, the
Widget, after starting a trial, and notifications. The old addresses redirect: `/trials` to
Insights → Trials, `/trials/<id>` to the Trial page.

## Notes

- One trial at a time per project.
- `/trials/<id>/view/<which>` and `/trials/<id>/csv` stay at their old addresses: they're a redirect and a file, not pages.
