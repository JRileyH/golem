# Components

These are the pieces pages are built from. Each one has a name, a wireframe, where it's used and
the code that draws it. Frame parts (Top bar, Tab bar, Sidebar, Banner, Toast) are in
[README.md](README.md#the-frame).

## Card and setting rows

A **Card** is a box with an h2, and a grey line (`p.sub`) only when its contents need one. Settings pages are
stacks of cards, with one control or a few per card. Copy speaks to the person using golem, as a tool's
labels do: what a thing is or what to do, never how it works inside (U45).

```
┌─ Card ─────────────────────────────────────┐
│ Heading                                    │
│ A short line, if it needs one.             │
│ [Widget: on]                               │  ← On/off button
│ At once [ 1 ▾]                             │  ← Select row (submits on change)
│ ☑ Features  what it looks for              │  ← Checkbox row (submits on change)
└────────────────────────────────────────────┘
```

| Control | Looks like | Where |
| --- | --- | --- |
| **On/off button** | A button whose label is its state: `Widget: on`, `YOLO: off`, `Triage: on`, `Upgrade automatically: off`. Pressing it flips the state | Project settings, golem Settings, Reports |
| **Action button** | A verb: `Pause project`, `Resume all`, `Check now`, `Sign out` | everywhere |
| **Select row** | `Label [value ▾]`; it submits when changed | Project settings, golem Settings, Reports, Request box |
| **Checkbox row** | ☑ name + focus line; it submits when changed | Project settings → Proposals |
| **Danger button** | Red text; most ask "are you sure?" | Stop job, Delete for good |

Code: `pages.action_form`, `pages.select_form`, `conversation._hidden`, `section.card`.

## Ask card

The Ask card means golem is waiting on the Architect. It shows inside a Job card on Now and in
the Job pane's head card. Today it has five variants, picked by the waiting step's kind.
Code: `pages.ask_card`.

```
Check-in (step "checkin")              Choose (step "choose": options or design)
┌────────────────────────────────┐     ┌──────────────────────────────────────┐
│ The quiz works: ten trees…     │     │ Three styles for the map pins.       │
│ [Try it ↗] [Approve]           │     │ ┌──────────┐ ┌──────────┐ ┌────────┐ │
│ Or say what to change.         │     │ │ picture  │ │ picture  │ │ …      │ │
│ [What to change…]       [Send] │     │ │ A  Title │ │ B  Title │ │        │ │
└────────────────────────────────┘     │ │ words    │ │ words    │ │        │ │
                                       │ │ [Pick A] │ │ [Pick B] │ │        │ │
Staged change (step "promote")         │ └──────────┘ └──────────┘ └────────┘ │
┌────────────────────────────────┐     │ [Let it pick]  (or [Go with your pick])
│ Staged: only you see it…       │     │ Or pick with what you'd change…      │
│ [See it ↗] [Promote to live]   │     │ [B, but bigger… or: other opt][Send] │
│ [Drop it]                      │     └──────────────────────────────────────┘
│ Or say what to change…         │      Design rounds add: Open the doc ↗,
│ [What to change…]       [Send] │
└────────────────────────────────┘      "My pick:", "Also to decide:"

Trial arm (step "pick")                Question / hint (anything else)
┌────────────────────────────────┐     ┌──────────────────────────────────────┐
│ Trial 3, arm A is done: compare│     │ Which photos: real or drawn?         │
│ it with the other arm…         │     │ (the error, muted, if any)           │
│ [Compare them]  → Trial page   │     │ [Your answer or a hint…]      [Send] │
│ (no reply box)                 │     └──────────────────────────────────────┘
└────────────────────────────────┘

An agent's ask (held: its key waits for your OK, agents.py)
┌──────────────────────────────────────┐
│ An agent session asked for this with │
│ the Laptop key. It starts once you   │
│ say so.                              │
│ │ what it asked for                  │
│ [Start it] [Turn it down]            │
│ Or start it with something to add.   │
│ [Also…]                       [Send] │
└──────────────────────────────────────┘
```

| Button | Action | Notes |
| --- | --- | --- |
| Approve / Let it pick / Go with your pick | `approve` | the Architect's answer, not a skip: the step is done, "Approved." or "You went with golem's pick: …" (`Control.approve`, only while it waits) |
| Send (reply box) | `note` | Toast "Sent. Picking the job back up." |
| Pick A | `note` value=A | same as replying "A" |
| Promote to live / Drop it | `staged-promote` / `staged-drop` | the Widget's Staged tab has the same two |
| Send (a staged change's reply box) | `staged-change` | back to its build with what you said; its preview comes back to look at (`Scheduler.change`). A plain `note` to a job waiting there does the same |
| Compare them | link to `/trials/<id>` | the pick happens on the Trial page or in the Widget |
| Start it / Turn it down | `held-start` / `held-turn-down` | an agent's ask with a held key: queued like any request, or stopped before it ran (`Control.start_held`, `Control.turn_down`). Send (`note`) starts it with what you add |

## Job card (Now)

```
┌──────────────────────────────────────────────┐
│ ▬ Tree Cards  Tree Flashcard Game [Needs you]│  project → Project page · title → the job
│ Web app, claude-power · job #1 · Waiting for │  workflow, mode · job # · where it is
│ you to try it.                               │
│ ✓set up ─ ✓spec ─ ✓Ship ─ ?your check-in ─ … │  Route strip (+N more → the job)
│ ┌ Ask card ────────────────────────────────┐ │  only under "Needs you"
│ └──────────────────────────────────────────┘ │
│ ▸ latest worker note                         │  only under "Running"
└──────────────────────────────────────────────┘
```

Code: `now._card`. **Compact row** (`now._row`) is the one-line version on Now's "Up next" and
"Recently done": project, title, workflow, where it is or when it ended, then small Chips.

## Job row (Jobs pane)

```
┌───────────────────────────────────────┐
│ Tree Flashcard Game        [Needs you]│  title → the job · Badge
│ Web app · #1 · Waiting for you to try │  workflow[, mode][ · trial N, arm A ↗] · #id · headline
│ ✓set up ─ ✓spec ─ ?check-in ─ … +6 more│ Route strip (small, 3 ahead)
└───────────────────────────────────────┘
```

Code: `projectpage.jobs_part`. A row the Jobs pane's search found adds an excerpt when the search
matched the request, not the title, and its link keeps the search.

## Project card (Projects)

```
┌────────────────────────────────────────┐
│ [screenshot, if it has one]            │
│ ▬ Tree Cards                [Needs you]│
│ A flashcard game for northeastern US…  │  summary
│ [Game] tree-cards.<domain> ↗           │  tag · site
│ Tree Flashcard Game Web app, claude-power · Waiting… │  latest job
│ ✓set up ─ ✓spec ─ … ?your check-in     │
└────────────────────────────────────────┘
```

Code: `now.projects`.

## Route strip and Chip

```
✓ set up ─ ✓ spec ─ ✓ Ship ─ ▶ mvp ─ Ship ─ your check-in ─ design ─ +7 more
```

Each Chip is a block: ✓ done, ▶ now, ? waiting on you, ✗ failed, ■ stopped, ↷/– skipped,
• next. A loop shows ×N. A container block (Ship) fills in as its inner steps go. Tapping a
Chip opens the **Sheet** (`data-sheet`); "+N more" goes to the job. Code: `pages.route_strip`,
`route.py`.

## Steps list (Job pane)

```
┌─ Steps ──────────────────────────────────────────┐
│ ✓ spec  4m                                       │  mark · label · ×N · optional · time
│   MVP: pick the tree from four photos.           │  summary (or the error's first line)
│   tests 3m (1 whole suite, 2 targeted) · work 2m │  Glance lines (agent steps)
│   ⚠ ran out of turns                             │
│ ✓ Ship  24m                                      │
│   [✓lint][✓push][✓PR][✓CI][✓merge][✓deploy]      │  a container's inner steps
│ ? your check-in  your turn                       │
│   design  optional                       [Skip]  │
└──────────────────────────────────────────────────┘
```

A test run is a command that starts a test runner, the whole suite or only tests it picks (a file,
`-k`, `::`); steps from before 2026-12-02 say only how many ("8 runs") until `just reglance`.

Code: `pages.route_list`, `pages.glance_html`, `glance.py`.

## Sheet

A dialog over the page (a bottom sheet on a phone) showing one step. It opens from any Chip or
Steps list row, and its address is `#/steps/N` on the current page. The same content is the
**Step page** at `/steps/<id>`. Drawn in full in [pages/step-sheet.md](pages/step-sheet.md).
Code: `pages.sheet`, `pages.sheet_controls`.

## Request box (Jobs pane)

```
┌─ Ask for… ─────────────────────────────────────┐
│ [A change, or a question about it…           ] │
│ [Attach files] logo.png, sketch.jpg            │  → attachments.field
│ Workflow [Auto ▾]   Mode [Auto ▾]              │
│ Compare with [Nothing ▾]                       │  → a trial when set
│ Ship [Staged ▾]                        [Ask]   │  → Staged / YOLO: straight to live
└────────────────────────────────────────────────┘
```

Posts to `/p/<slug>/ask` (multipart, for its files). Signed in only. Code: `projectpage.ask_form`.

## Proposal card

```
┌─ golem proposes ─────────────────────────────────┐
│ A thumbs up builds it. Saying why… steers…       │
│ ┌──────────────────────────────────────────────┐ │
│ │ Remember each recipe's units                 │ │  title
│ │ [features] [small]                           │ │  lens, size
│ │ what it gets you · changes · Seen · Trade-off│ │
│ │ ▸ How it'd be built                          │ │
│ │ [Why? (optional)                           ] │ │
│ │ [👍 Build it] [👎 Not this] [Dismiss]        │ │  → proposal accept|reject|dismiss
│ └──────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────┘
```

On the Jobs pane (folded: "golem proposes N") and on Now (folded per project). golem's
proposals for itself use a variant on Reports and Now: 👍 Take it / 👎 Not this / Dismiss
(Dismiss puts its reports back for a later triage: R2); a **priority** Badge first in the chips (Critical, Major, Minor: R3);
"How it'd be fixed" for the plan; and, on Reports, a fold **The N reports it answers**, a
**Report line** each (R1). They're listed the worst first, not the oldest. Code:
`proposalspage.proposals_card` (`golems=True` for golem's own, `cited=` for the reports).

## Report line

`Worker on job 87: couldn't test in a browser` · `Incident on job 4: build ran out of its 60
turns` · `Your report on job 89: hung on pkill -f vite`. Who filed it, the job it was on (a
link), and what happened, written in the past tense by whoever filed it (R1). On the Reports
list, with its impact Badge, how often and when, and the rest folded; in a fix's fold, with how
often. Code: `proposalspage.report_line`, from `reports.headline`.

## Badge

| Words | Meaning |
| --- | --- |
| Working, Retrying | under way (Retrying: a step that failed, tried again by itself; the running colour, not red, U47) |
| Needs you | waiting on the Architect |
| Queued, Paused | not running yet |
| Live, Done | finished well (Live = shipped) |
| Dropped, Not picked | a staged change dropped; a trial arm passed over |
| Stopped, Failed, Idle | finished otherwise |

Code: `pages.badge`, the only one (U29: All jobs had a plainer one of its own until 2026-11-29).

## Working box (Job pane)

While a job runs: the worker's latest sentence, up to 4 `▸` progress notes, and a fold
"Live" with the live tail. On a retry: "Trying again: …". Code: `pages.working`, `live.py`.

## Activity

A job's messages, oldest first, golem's on the left and the Architect's on the right, with day
separators. Messages that wanted attention have a coloured border. Code:
`conversation.thread`.

## Facts list

`Label value` pairs (Sheet: Starts, Usually takes, Took, Runs on, Usage; Trial page: Where,
Ready in, Cost, Tokens, PR, CI, Preview). Code: `pages.sheet`, `trialspage._arm`.

## Actions

Every `/act` post. Each control names its `action`, and each action is handled in `web.act` /
`control.py`.

| Action | Posted by |
| --- | --- |
| `skip`, `restore` | Steps list and Sheet: Skip, Undo skip (optional steps still to come) |
| `approve` | Ask card: Approve (a check-in), Go with your pick / Let it pick (a pick) |
| `held-start`, `held-turn-down` | Ask card: Start it, Turn it down (an agent's ask, held for your OK) |
| `note` | Ask card reply and Pick X; Job pane: Add a note; Sheet: Context for this step only |
| `move` | Job pane: Move to front of queue / Move to back of queue |
| `kill` | Job pane: Stop job |
| `retry-now` | Job pane: Retry now (a step that failed, waiting to be tried again, U47) |
| `job-resume` | Job pane: Resume (a stopped job, U47) |
| `pause`, `resume` | Project settings: Pause project / Resume project |
| `pause-all`, `resume-all` | golem Settings: All work |
| `workers` | golem Settings: Parallel workers |
| `setting` | Project settings: default mode, changes at once, widget, tag; Staged tab: Ships (YOLO); Proposals tab: how often, at most, mode; Memory tab: Upkeep → When |
| `upkeep-now`, `upkeep-at` | Memory tab: Upkeep → Run now, Time |
| `memory-restore` | Memory tab: Retired → Put back |
| `proposal-kind` | Proposals tab: What it looks for |
| `proposal` | Proposal cards (Proposals tab, Now, Reports) |
| `fix-fixed` | Reports → Fixes you took, and the Fix page: Mark fixed (R6) |
| `step-setting` | Sheet: This step only: model, effort |
| `report-step` | Sheet: Create a report |
| `default-mode` | golem Settings → Modes: Requests run in; a Mode page: Make default |
| `tag-add`, `tag-rename`, `tag-color`, `tag-delete` | golem Settings → Tags |
| `agent-key-level`, `agent-key-delete` | golem Settings → Agents |
| `trial-pick` | Trial page: Pick one; Widget: Trials tab |
| `staged-promote`, `staged-drop` | Staged Ask card; Staged tab; Widget: Staged tab |
| `staged-change` | Staged Ask card; Staged tab (a ready one's reply box). The Widget's Ask tab does it by its own form: Change this one |
| `rename`, `project-slug`, `project-delete` | Project settings: Name and address, Delete |
| `upgrade`, `check-version`, `auto-upgrade` | golem Settings: golem (version) |
| `github-check`, `github-disconnect` | golem Settings: GitHub |
| `images-keep` | golem Settings: Images |
| `triage`, `triage-mode` | Reports: Triage |

## Built in the rebuild (2026-11-29)

What the decisions changed in the components. Each is built; the sections above describe them as they are.

### Setting row (U42)

**Built** (2026-11-29): `pages.setting_row` and `pages.settings_card`, on the Proposals and Staged tabs and Project settings.

A simple setting is a row in a grouped card: the label on the left with a short hint under it if
needed, and the control on the right. A card has no fold of explanation (U45).

```
┌─ Group ─────────────────────────────────────────────┐
│ Changes at once                            [1 ▾]    │  select row
│ Widget on every page                       [on]     │  on/off button
│ Turn off for a project with no pages.               │  hint
│ Work on it                       [Pause project]    │  action button
│                                                     │  long explanation, folded
└─────────────────────────────────────────────────────┘
```

A list of things you manage gets a tab of its own (Modes, Tags), and a thing with more than a
row's worth gets a page (a mode).

### Page tabs

**Built** (2026-11-29): `pages.page_tabs`.

The **Project tabs** and the new **Settings tabs** (U40) are the same component: a row of
tabs under the Top bar, one lit, each with a Count when something in it waits.

```
  Jobs   Staged ①   Trials   Proposals ②   Memory   Settings        (Project tabs)
  General   Modes   Kits   Tags   Agents                   (Settings tabs)
```

### Ask card (U43)

**Built** (2026-11-29).

```
Check-in                                    Choose
┌────────────────────────────────────┐      ┌──────────────────────────────────────┐
│ The quiz works: ten trees…         │      │ … options with [Pick A] [Pick B] …   │
│ [Try it ↗]  [Approve]              │      │ [Go with your pick]  or [Let it pick]│
│ [Or say what to change…]   [Send]  │      │ [B, but bigger…]              [Send] │
└────────────────────────────────────┘      └──────────────────────────────────────┘
```

**Approve** answers the check-in: the step is done, and its record says "Approved.". **Go with your
pick** and **Let it pick** are answers too. None of them is a skip, and the card shows only on a
step waiting on the Architect, so there's nothing to check. The other variants stay as they are.

### Proposal card (U28)

**Built** (2026-11-29): `proposalspage.proposals_card(…, golems=True)` for golem's own.

One component, `proposals_card`, for a project's proposals and for golem's fixes to itself. The
variants differ only in their words (since R2, Why? is optional on both):

| Variant | Buttons | Why? |
| --- | --- | --- |
| A project's proposal (Proposals tab, Now) | 👍 Build it · 👎 Not this · Dismiss | optional |
| golem's fix to itself (Reports, Now) | 👍 Take it · 👎 Not this · Dismiss | optional |

### Badge (U29)

One function, so the Jobs pane's search results word a job the same as everywhere else.

### Job controls (U12, U38)

**Built** (2026-11-29).

Only on the Job pane's head card: **Move to front of queue** (hidden when it's already next),
**Move to back of queue**, **Stop job**; **Retry now** while a failed step waits to be tried
again, and **Resume** once it's stopped (U47).
