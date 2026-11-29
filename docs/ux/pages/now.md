# Now

`/` · section **Now** · no Back link · `web.index` → `now.page` (now.py). Refreshes all of
Main (no regions).

What it's for: work across every project, what needs the Architect first, and golem's news.

## Today

```
┌─ Top bar ─────────────────────────────────┐
│              ☻ Golem                  [+] │
├───────────────────────────────────────────┤
│ ┌ Sign in ────────────────────────────┐   │ 1  signed out only
│ └─────────────────────────────────────┘   │
│ ┌ golem's news ───────────────────────┐   │ 2  only when there's news
│ │ Out of Claude usage: jobs are parked…│  │
│ │ ▸ golem's news (latest 5)           │   │
│ └─────────────────────────────────────┘   │
│ ■ Needs you                               │ 3
│ ┌ Job card + Ask card ────────────────┐   │
│ └─────────────────────────────────────┘   │
│ ┌ ▸ Recipe Scaler  golem proposes 2: …│   │    Proposal cards, folded per project
│ └─────────────────────────────────────┘   │
│ ┌ ▸ golem  golem proposes 1 fix to itself  │    → Reports
│ └─────────────────────────────────────┘   │
│ ■ Running                                 │ 4
│ ┌ Job card (▸ latest note) ───────────┐   │
│ └─────────────────────────────────────┘   │
│ ■ Up next                                 │ 5
│ ┌ Compact rows ───────────────────────┐   │
│ └─────────────────────────────────────┘   │
│ ■ Recently done                           │ 6
│ ┌ Compact rows (Done 24s ago…) ───────┐   │
│ └─────────────────────────────────────┘   │
│ Nothing under way. Start one with…        │ 7  empty state
├───────────────────────────────────────────┤
│  ∿ Now ②     ▣ Projects     ⚙ Settings    │
└───────────────────────────────────────────┘
```

## Elements

1. **Sign-in card**: "Sign in", "To talk to golem, answer it and change things." Password, Sign in, "Keep me signed in on this device". Signed out only. (`pages.signin_card`)
2. **golem's news**: highlighted conditions ("Out of Claude usage…", "Upgrading golem…"), then a fold of up to 5 status messages. Messages about golem itself also land here, including the Architect's own 👍/👎 on golem's fixes. (`now._news`)
3. **Needs you**:
   - a **Job card** with its **Ask card** for each job waiting on the Architect;
   - **Proposal cards**, folded per project: "<project> golem proposes N: titles…" with a Thumbs badge;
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
