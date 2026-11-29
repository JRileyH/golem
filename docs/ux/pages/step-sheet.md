# Sheet (and the Step page)

The **Sheet** is a dialog over whatever page the Architect is on; on a phone it's a bottom sheet
(≤640px). It opens from any Chip or Steps list row and puts `#/steps/<id>` in the address, which
reopens it after a reload.

The **Step page** is the same content at `/steps/<id>` (or `/jobs/<id>/planned/<n>` for a step not
started yet), inside a card with "The whole job" under it. Back link ‹ Job #N, the project's
Project tabs with none lit. golem's own steps get ‹ Reports.

Code: `web.show_step` → `sheet_html` → `pages.sheet`, `pages.sheet_controls`,
`pages.report_part`.

## Today

```
┌─ Sheet ──────────────────────────────────────────── ✕ ┐
│ ▬ Tree Cards · job #1 · step 4 of 18                  │ 1
│ spec                                   [✓ done]       │
│ Agent step · optional                                 │
│ Writes the MVP's spec… (what it does)                 │ 2
│ ▸ The problem it was given          (fix steps)       │ 3
│ Starts …  Usually takes 4m  Started …  Took 4m        │ 4  Facts
│ Runs on Claude Code (model from …, effort from …)     │
│ Usage $0.40                                           │
│ MVP: pick the tree from four photos.                  │ 5  summary, glance, ⚠, links
│ (The options / The directions, with [Pick X])         │ 6
│ Your context for it: …                                │ 7
│ ▸ Live                              (while running)   │ 8
│ ▸ build on opus: finished, 4m       (one per run)     │ 9
│ ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐ │ 10 controls (signed in)
│   This step only: [model ▾] [effort ▾]                │
│   [Context for this step only…]  [Add]                │
│   [Skip] [Undo skip] [Run Tree Cards next]            │
│   (stopped/failed:) [What did you see?] [Create a report]
│ └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘ │
└───────────────────────────────────────────────────────┘
```

## Target

```
┌─ Sheet ──────────────────────────────────────────── ✕ ┐
│ ▬ Tree Cards · job #1 · step 9 of 18                  │
│ review                                 [· to come]    │
│ … (1–9 unchanged) …                                   │
│ ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐ │
│   This step only: [model ▾] [effort ▾]                │
│   [Context for this step only…]  [Add]                │
│   [Skip]            (optional, still to come only)    │
│   [What did you see?] [Create a report] (failed)      │
│ └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘ │
└───────────────────────────────────────────────────────┘
  every control comes back to the page under the Sheet, with the Sheet open again
```

What changes:
- **Every control comes back to the page the Sheet was opened on**, with `#/steps/N` so the Sheet opens again (U14), not to Now.
- **A Pick** comes back to the job's address, so on a phone the job is still there (U15).
- **Run <project> next** goes: the job's place in the queue is changed from its Job pane (U12, U38).
- **Skip** shows only on an optional step still to come. A step waiting on the Architect is answered from its Ask card, not skipped (U43, pending).
- The **Step page**'s Back link goes where you came from, else ‹ Job #N (U39, pending).

## Elements

1. **Header**: project · job # · "step X of Y"; the label with a state Badge; "Agent step" or "Golem's own step", and "optional".
2. **What it does**: golem's sentence for its own steps (`pages.DOES`), or the block's instructions.
3. **The problem it was given** (fold; fix and resolve steps, signed in).
4. **Facts**: Starts, Usually takes, Started, Took or So far, Runs on, Usage.
5. **Summary**, "Last try: …", Glance lines and ⚠ warnings, ↗ links.
6. **Options**, with Pick X while a pick is awaited.
7. **Your context for it**: notes the Architect added.
8. **Live** (fold) while it runs.
9. **One fold per finished run**, with its transcript.
10. **Controls** (signed in):
    - This step only: model and effort (`step-setting`);
    - Context for this step only… → Add (`note`);
    - Skip / Undo skip (`skip`/`restore`);
    - Run <project> next (`move`);
    - on a stopped or failed step, **Create a report** (`report-step`). After that it shows "An agent's writing a report…" or "You reported this step: report #N" → Reports.

## How you get here

Every Chip and Steps list row (as the Sheet), Insights' lists and Reports' Triage (as the Step
page), notifications (`#/steps/N` on a job's address), and golem's messages that link a step.

## Notes

- **Every control returns to Now** (`back=/#/steps/N`), even when the Sheet was opened on a Project page (findings).
- A Pick in the Sheet returns to the Project page's Jobs pane, not the job.
