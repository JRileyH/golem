# Trials (and the Trial page)

`/trials` · section **Settings** · Back link ‹ Settings · `web.trials_page` → `trialspage.index`
(trialspage.py).
`/trials/<id>` · Back link ‹ Trials · region: trial · `web.trial_page` → `trialspage.page`.

What it's for: a trial runs one change two ways, in two modes side by side (arm A and arm
B), and the Architect picks the arm that ships. Trials is the list of every trial across
projects; a Trial page compares one.

## Today: Trials

```
┌─ Top bar: ‹ Settings              Trials ──────────────────┐
│ ┌ Trials ────────────────────────────────────────────────┐ │
│ │ A trial runs one request two ways… Start one from a    │ │
│ │ project's request box: Compare with.                   │ │
│ │ Trial 3: Quiz mode            [ready]                  │ │ ← one row per trial
│ │ Tree Cards · A: claude-power vs B: opencode-free · 3 Nov│ │
│ └────────────────────────────────────────────────────────┘ │
│ (empty: "No trials yet.")                                  │
└────────────────────────────────────────────────────────────┘
```

Status words: under way / ready (highlighted) / picked A / picked neither / stopped.

## Today: Trial page

```
┌─ Top bar: ‹ Trials            Trial 3 ─────────────────────────────────┐
│ ┌ Trial 3: Quiz mode ────────────────────────────────────────────────┐ │ 1
│ │ Tree Cards · started 3 Nov · ready · The live site ↗ · CSV of every step and run
│ │ (the request)                                                      │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│ ┌ A · Claude power  [picked] ─┐  ┌ B · OpenCode free ───────────────┐  │ 2
│ │ Claude Code · opus · job #14│  │ OpenCode · … · job #15           │  │
│ │ Where   Ready in   Agents ran│ │ Where   Ready in   Agents ran    │  │
│ │ Cost    Tokens     Runs     │  │ Cost    Tokens     Runs          │  │
│ │ PR #8 ↗  CI ↗  View A ↗     │  │ PR #9 ↗  CI ↗  View B ↗          │  │
│ │ (last summary)              │  │ (last summary)                   │  │
│ └─────────────────────────────┘  └──────────────────────────────────┘  │
│ ┌ Pick one ──────────────────────────────────────────────────────────┐ │ 3
│ │ [What made the difference (kept with the trial)…                 ] │ │
│ │ [Pick A] [Pick B] [Neither]                                        │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│   (once decided: "Your pick: You picked arm A on … + the note")        │
└────────────────────────────────────────────────────────────────────────┘
```

## Target

Trials move under the project (U9). The list across projects becomes a section of Insights.

The Trials tab, `/p/<slug>/trials`, project tab **Trials** (count: a trial waiting on a pick):

```
┌─ Top bar: ‹ Tree Cards          Tree Cards: trials ──────┐
├─ Jobs  Staged  [Trials ①]  Proposals  Settings ──────────┤
│ ┌ Trials ──────────────────────────────────────────────┐ │
│ │ Trial 3: Quiz mode                       [ready]     │ │ ← one row per trial, newest first
│ │ A: Claude power vs B: OpenCode free · 3 Nov          │ │
│ ├──────────────────────────────────────────────────────┤ │
│ │ Trial 1: Bigger cards                  [picked A]    │ │
│ │ A: Claude power vs B: OpenCode free · 28 Oct         │ │
│ └──────────────────────────────────────────────────────┘ │
│ A trial runs one request two ways, in two modes. Start   │
│ one from the Request box: Options → Compare with.        │
└──────────────────────────────────────────────────────────┘
```

The Trial page, `/p/<slug>/trials/<id>`: the same comparison and pick as today, under the
project's tabs with **Trials** lit. Back link: where you came from, else ‹ Trials (U39, pending).

```
┌─ Top bar: ‹ Trials               Trial 3 ───────────────────────────────┐
├─ Jobs  Staged  [Trials ①]  Proposals  Settings ─────────────────────────┤
│ ┌ Trial 3: Quiz mode ─────────────────────────────────────────────────┐ │
│ │ started 3 Nov · ready · The live site ↗ · CSV of every step and run │ │
│ └─────────────────────────────────────────────────────────────────────┘ │
│ ┌ A · Claude power ─────────────┐  ┌ B · OpenCode free ───────────────┐ │
│ │ … Facts, PR ↗, View A ↗ …     │  │ …                                │ │
│ └───────────────────────────────┘  └──────────────────────────────────┘ │
│ ┌ Pick one ───────────────────────────────────────────────────────────┐ │
│ │ [What made the difference…]  [Pick A] [Pick B] [Neither]            │ │
│ └─────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

What changes:
- **Trials tab**: today's list, narrowed to the project, without the project column.
- **Trial page**: moves to `/p/<slug>/trials/<id>`. `/trials/<id>` redirects there, and so do the Compare them Ask card, "trial N, arm A" on Job rows, the Widget and notifications.
- **Across projects**: `/trials` redirects to Insights → **Trials: which mode won** ([insights.md](insights.md#target)).
- The footnote in golem Settings → Modes goes (U22).
- `/trials/<id>/view/<which>` and `/trials/<id>/csv` stay where they are: they're files and redirects, not pages.

## Elements (Trial page)

1. **Header**: project, started, status, **The live site ↗** (while a preview is up), **CSV of every step and run** (signed in), the request.
2. **Arm cards**: mode, engine, model, job #N → its Job pane; Facts (Where, Ready in, Agents ran, Cost, Tokens, Runs, PR, CI, Preview "View A ↗"), with the lower number of each pair in bold; the last summary.
3. **Pick one** (signed in, undecided): a note, **Pick A** / **Pick B** (each enabled once its arm is ready), **Neither** → `trial-pick`. Once decided: **Your pick**.

## Where a trial shows up (all of it)

| Place | What |
| --- | --- |
| Request box | **Compare with** starts one (the Ship select is ignored for trials) |
| Jobs pane | each arm is a Job row, "· trial N, arm A ↗" |
| Job pane | the **Trial arm Ask card**: "Compare them" → Trial page |
| Now | the same Ask card under Needs you |
| Trials | the list across projects, under Settings → Modes → "Trials ›" |
| Trial page | the comparison and the pick |
| Widget | the Trials tab: the one open trial on this site, with Live / A / B view buttons and the pick |
| All jobs | a passed-over arm's Badge says Not picked |

## How you get here

Trials: **only** "Trials ›" in golem Settings → Modes, and the Widget's empty Trials tab
("Trials ↗"). Trial page: the list, the Compare them Ask card, "trial N, arm A" on Job rows, the
Widget, after starting a trial, and notifications.

## Notes

- There's no list of one project's trials, and the Architect couldn't find trials from a project (2026-11-28).
- One trial at a time per project.
