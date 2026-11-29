# Now

`/` · section **Now** · no Back link · `web.index` → `now.page` (now.py). Refreshes all of
Main (no regions).

What it's for: work across every project, what needs the Architect first, and golem's news.

## Today

```
┌─ Top bar ────────────────────────────────────┐
│              ☻ Golem                  [+]    │
├──────────────────────────────────────────────┤
│ ┌ Sign in ────────────────────────────┐      │ 1  signed out only
│ └─────────────────────────────────────┘      │
│ ┌ golem's news ───────────────────────┐      │ 2  only when there's news
│ │ Out of Claude usage: jobs are parked…│     │
│ │ ▸ golem's news (latest 5)           │      │
│ └─────────────────────────────────────┘      │
│ ■ Needs you                                  │ 3
│ ┌ Job card + Ask card ────────────────┐      │
│ └─────────────────────────────────────┘      │
│ ┌ ▸ Recipe Scaler  golem proposes 2: …│      │    Proposal cards, folded per project
│ └─────────────────────────────────────┘      │
│ ┌ ▸ golem  golem proposes 1 fix to itself  │    → Reports
│ └─────────────────────────────────────┘      │
│ ■ Running                                    │ 4
│ ┌ Job card (▸ latest note) ───────────┐      │
│ └─────────────────────────────────────┘      │
│ ■ Up next                                    │ 5
│ ┌ Compact rows ───────────────────────┐      │
│ └─────────────────────────────────────┘      │
│ ■ Recently done                              │ 6
│ ┌ Compact rows (Done 24s ago…) ───────┐      │
│ └─────────────────────────────────────┘      │
│ Nothing under way. Start one with…           │ 7  empty state
├──────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings│
└──────────────────────────────────────────────┘
```

## Target

```
┌─ Top bar ───────────────────────────────────────┐
│                   ☻ Golem                   [+] │
├─────────────────────────────────────────────────┤
│ ┌ Sign in ──────────────────────────────────┐   │ 1  signed out only
│ └───────────────────────────────────────────┘   │
│ ┌ golem's news ─────────────────────────────┐   │ 2  only while there's some
│ │ Out of Claude usage: jobs are parked…     │   │
│ │ ▸ golem's news (latest 5)                 │   │
│ └───────────────────────────────────────────┘   │
│ ■ Needs you                                     │ 3
│ ┌ Job card ─────────────────────────────────┐   │
│ │ Tree Cards · Quiz mode        [Needs you] │   │
│ │ Change · Claude power                     │   │    the mode's name, hidden if default
│ │ ✓─✓─✓─?─·─·                               │   │
│ │ ┌ Ask card: check-in ───────────────────┐ │   │
│ │ │ The quiz works: ten trees…            │ │   │
│ │ │ [Try it ↗]  [Approve]                 │ │   │    Approve isn't a skip
│ │ │ [Or say what to change…       ] [Send]│ │   │
│ │ └───────────────────────────────────────┘ │   │
│ └───────────────────────────────────────────┘   │
│ ┌ ▸ Recipe Scaler · golem proposes 2: … ────┐   │    Proposal cards (one component)
│ └───────────────────────────────────────────┘   │
│ ┌ ▸ golem · proposes 1 fix to itself ───────┐   │    → Reports
│ └───────────────────────────────────────────┘   │
│ ■ Running                                       │ 4
│ ■ Up next  (golem's queue, in order)            │ 5
│ Nothing under way. Start one with + New project │ 6  empty state, before Recently done
│ ■ Recently done                                 │ 7
├─────────────────────────────────────────────────┤
│ ∿Now② ▣Projects ⚑Reports① ◔Insights ⚙Settings   │  Main nav: five sections
└─────────────────────────────────────────────────┘
```

What changes:
- The empty state comes before Recently done (U17).
- Job cards write the mode's name, hidden when it's the default, the same as Job rows (U18).
- The Architect's 👍/👎 on golem's fixes isn't written to golem's news (U19).
- A check-in's Ask card has **Approve** instead of "Looks good, carry on"; an options pick's buttons are answers, not skips (U43).
- A reply typed into an Ask card survives a refresh (U30).
- What Now holds, and in what order, is a rule (U37).

## Elements

1. **Sign-in card**: "Sign in", "To talk to golem, answer it and change things." Password, Sign in, "Keep me signed in on this device". Signed out only. (`pages.signin_card`)
2. **golem's news**: highlighted conditions ("Out of Claude usage…", "Upgrading golem…"), then a fold of up to 5 status messages. Messages about golem itself also land here, including the Architect's own 👍/👎 on golem's fixes. (`now._news`)
3. **Needs you**:
   - a **Job card** with its **Ask card** for each job waiting on the Architect;
   - **Proposal cards**, folded per project: "<project> golem proposes N: titles…" with a Thumbs badge; the project's name goes to its Proposals tab;
   - golem's fixes to itself, folded: "golem proposes N fix(es) to itself", linking to Reports.

   (`now._card`, `now._proposals`)
4. **Running**: Job cards with "▸ latest worker note", no Ask card.
5. **Up next**: Compact rows in queue order.
6. **Recently done**: Compact rows, up to 6 from the last 7 days. A question's answer is shown inline (240 chars).
7. **Empty state**: "Nothing under way. Start one with **+ New project**, or ask for something on a project's page." It sits after Recently done.

## How you get here

The Main nav, the Brand, the app's start URL, and notifications about golem itself. **Every
Sheet control also lands here** (findings).

## Notes

- The sub line on Job cards uses the mode's raw key ("claude-power"), where Job rows use its name and hide the default (findings).
- Typing a reply and then tapping away loses it if anything changes (findings).
