# Insights

`/insights` · section **Settings** · Back link ‹ Settings · no sign-in needed ·
`web.insights_page` → `pages.insights` + `insights.findings` (insights.py).

What it's for: where worker time and Claude usage go, by kind of step, project and model, so
prompts, models and effort can be tuned.

## Today

```
┌─ Top bar: ‹ Settings            Insights ──────────────────┐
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
└────────────────────────────────────────────────────────────┘
```

## Target

Insights is a Main nav section of its own (U2): no Back link, **Insights** lit. Its page stays
as it is, plus the list of trials across projects (U9).

```
┌─ Top bar:                         Insights ──────────────┐
│ [7 days] [30 days] [All time]                            │
│ … tiles, findings, bars, slowest steps … (unchanged)     │
│ ┌ Trials: which mode won ──────────────────────────────┐ │ 8
│ │ Claude power won 3 of 4 · OpenCode free won 1        │ │
│ │ Trial 3: Quiz mode · Tree Cards       [ready]        │ │
│ │ A: Claude power vs B: OpenCode free · 3 Nov          │ │
│ │ Trial 2: Units · Recipe Scaler        [picked B]     │ │
│ └──────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings            │
└──────────────────────────────────────────────────────────┘
```

What changes:
- In the Main nav (U2, U3); no longer linked from golem Settings (U4).
- 8. **Trials: which mode won**: every trial across projects, in the window, each → its Trial page under its project. A line counts which mode was picked. `/trials` redirects here.

## Elements

1. **Window**: 7 days / 30 days (default) / All time.
2. **Tiles**: Worker time, Usage, Tokens, Agent runs. With nothing in the window: "Nothing has run in this window yet." and the page stops here.
3. **Findings**: up to 5 sentences.
4. **Where the time goes**: bars.
5. **Where the usage goes**: bars.
6. **Not counted**: time spent waiting on the Architect isn't counted.
7. **Slowest steps** and **Most usage** (each row → its Step page, as a page, not the Sheet); **By project** and **By model and effort** (bars).

## How you get here

**Only** the links card on golem Settings.

## Notes

- One of golem's two big observability features, one link deep inside Settings with no nav entry.
- Each job's own cost is on its Job pane head ("Cost so far"). The trial CSV has per-step detail.
