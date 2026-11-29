# Insights

`/insights` · section **Insights** (in the Main nav) · no Back link · no sign-in needed ·
`web.insights_page` → `pages.insights` + `insights.findings` (insights.py).

What it's for: where worker time and Claude usage go, by kind of step, project and model, so
prompts, models and effort can be tuned.

## Today

```
┌─ Top bar:                       Insights ──────────────────┐
│ [7 days] [30 days] [All time]                              │ 1
│ ┌Worker time┐ ┌Usage┐ ┌Tokens┐ ┌Agent runs┐                │ 2
│ └───────────┘ └─────┘ └──────┘ └──────────┘                │
│ • up to 5 findings, as sentences                           │ 3
│ ┌ Where the time goes ─────────── bars ┐                   │ 4
│ ┌ Where the usage goes ────────── bars ┐                   │ 5
│ Not counted above: waiting for you…                        │ 6
│ ┌ Slowest steps ───┐ ┌ By project ── bars ┐                │ 7
│ │ slug · step →    │ │                    │                │
│ ├ Most usage ──────┤ ├ By model and effort┤                │
│ └──────────────────┘ └────────────────────┘                │
│ ┌ Trials: which mode won ──────────────────────────────┐   │ 8
│ │ Picked: Claude power: 3 · OpenCode free: 1           │   │
│ │ Trial 3: Quiz mode [ready] Tree Cards · A: … vs B: … │   │
│ └──────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────┘
```

## Elements

1. **Window**: 7 days / 30 days (default) / All time. Once Insights has started over (`just reset-insights` on the box, `resetinsights.py`; no page offers it), All time reads **Since 29 Nov 2026** and the page counts nothing that ran before then; a window reaching back past it says "Counting only what ran since 29 Nov 2026, when Insights started over." The jobs keep their runs and steps. The Trials section (8) isn't affected: `just reset-trials` starts that over.
2. **Tiles**: Worker time, Usage, Tokens, Agent runs. With nothing in the window: "Nothing has run in this window yet." and the page stops here.
3. **Findings**: up to 5 sentences.
4. **Where the time goes**: bars.
5. **Where the usage goes**: bars.
6. **Not counted**: time spent waiting on the Architect isn't counted.
7. **Slowest steps** and **Most usage** (each row → its Step page, as a page, not the Sheet); **By project** and **By model and effort** (bars).
8. **Trials: which mode won** (`id=trials`): every trial started in the window, across projects, each → its Trial page under its project, and a line counting which mode was picked ("Picked: Claude power: 3 · neither: 1"). Once trials have started over (`just reset-trials`), only trials started since then are listed and counted. `/trials` redirects here.

## How you get here

The Main nav.

## Notes

- Each job's own cost is on its Job pane head ("Cost so far"). The trial CSV has per-step detail.
