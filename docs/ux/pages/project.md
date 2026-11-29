# Project page (the Jobs tab)

`/p/<slug>` and `/p/<slug>/jobs/<id>` · section **Projects** · Back link ‹ Projects (or
‹ <Project> with a job open) · `web.project_view` → `projectpage.layout` (projectpage.py). Main
is widened to 96rem. Regions: proposals, jobs, head, steps, activity.

What it's for: one project's jobs, and the one being looked at.

## Today

Desktop (56rem and wider): two panes.

```
┌─ Top bar: ‹ Projects            Tree Cards ───────────────────────────────────────────┐
├─ Project tabs:  [Jobs]  All jobs  Settings ───────────────────────────────────────────┤
│ ┌ Jobs pane ─────────────────────────┐ ┌ Job pane ─────────────────────────────────┐ │
│ │ A flashcard game for northeastern…│ │ ┌ Head card ────────────────────────────┐ │ │
│ │ Site ↗  Repo ↗                    │1│ │ Tree Flashcard Game        [Needs you]│ │ │ 7
│ │ ┌ Request box: Ask for… ────────┐ │ │ │ Web app · job #1 · Waiting for you…   │ │ │
│ │ │ [A change, or a question…    ]│ │2│ │ Cost so far: $1.20 at API prices · …  │ │ │
│ │ │ Workflow[Auto▾] Mode[Auto▾]   │ │ │ │ (Answer · Working box)                │ │ │
│ │ │ Compare with[Nothing▾]        │ │ │ │ ┌ Ask card ─────────────────────────┐ │ │ │
│ │ │ Ship[Staged▾]           [Ask] │ │ │ │ └───────────────────────────────────┘ │ │ │
│ │ └───────────────────────────────┘ │ │ │ ▸ Add a note                          │ │ │
│ │ ┌ ▸ golem proposes 2: …─────────┐ │3│ │ [Run next] [Run last] [Stop job]      │ │ │
│ │ └───────────────────────────────┘ │ │ └───────────────────────────────────────┘ │ │
│ │ ■ Jobs                            │4│ ┌ Steps ────────────────────────────────┐ │ │ 8
│ │ ┌ Job row (selected) ───────────┐ │ │ │ ✓ set up 4m …                         │ │ │
│ │ ├ Job row ──────────────────────┤ │ │ │ ? your check-in  your turn     [Skip] │ │ │
│ │ └ … latest 12 + any unfinished ─┘ │ │ └───────────────────────────────────────┘ │ │
│ │ Search all 40 jobs ›              │5│ ■ Activity                                │ │ 9
│ └───────────────────────────────────┘ │  ✓ spec: MVP: pick the tree…   (bubbles)  │ │
│                                       │ ▸ The request and its runs                │ │ 10
│                                       └───────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

Phone (under 56rem): one pane at a time. `/p/<slug>` shows the Jobs pane; tapping a Job row
goes to `/p/<slug>/jobs/<id>`, which shows the Job pane with ‹ <Project> back.

## Target

The Jobs tab stays the project's home and its overview (U36, pending). It gains the search from
All jobs, and loses the proposals fold and the job controls that were elsewhere.

Desktop:

```
┌─ Top bar: ‹ Now                 Tree Cards ────────────────────────────────────────────┐
├─ Project tabs:  [Jobs]   Staged ①   Trials   Proposals ②   Settings ───────────────────┤
│ ┌ Jobs pane ─────────────────────────┐ ┌ Job pane ───────────────────────────────────┐ │
│ │ A flashcard game for northeastern… │ │ ┌ Head card ──────────────────────────────┐ │ │ 7
│ │ Site ↗  Repo ↗                     │1│ │ Tree Flashcard Game          [Needs you]│ │ │
│ │ ┌ Request box ───────────────────┐ │ │ │ Web app · job #1 · Waiting for you…     │ │ │
│ │ │ [A change, or a question…     ]│ │2│ │ Cost so far: $1.20 at API prices · …    │ │ │
│ │ │ ▸ Options: Question, YOLO [Ask]│ │ │ │ ┌ Ask card ───────────────────────────┐ │ │ │
│ │ └────────────────────────────────┘ │ │ │ │ [Approve] [Or say what to change…]  │ │ │ │
│ │ golem proposes 2 ›                 │3│ │ └─────────────────────────────────────┘ │ │ │
│ │ [Search jobs: words or #     ] [⌕] │4│ │ ▸ Add a note                            │ │ │
│ │ ▸ Filters: State · Workflow        │ │ │ [Move to front of queue]                │ │ │
│ │ ┌ Job row (selected) ────────────┐ │5│ │ [Move to back of queue] [Stop job]      │ │ │
│ │ ├ Job row ───────────────────────┤ │ │ └─────────────────────────────────────────┘ │ │
│ │ └ 12 newest + any unfinished ────┘ │ │ ┌ Steps ──────────────────────────────────┐ │ │ 8
│ │ Older ›                            │6│ │ ? your check-in  your turn              │ │ │    no Skip on it
│ └────────────────────────────────────┘ │ │ · review         to come         [Skip] │ │ │
│                                        │ └─────────────────────────────────────────┘ │ │
│                                        │ ■ Activity                                  │ │ 9
│                                        │ ▸ The request and its runs                  │ │ 10
│                                        └─────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

The Request box with Options open: a grid, labels in one column and the selects the same width
(U11, the Architect's note).

```
┌ Request box ──────────────────────────────┐
│ [A change, or a question…                ]│
│ ▾ Options                                 │
│   Workflow       [Auto                 ▾] │
│   Mode           [Auto                 ▾] │
│   Compare with   [Nothing              ▾] │
│   Ship           [Staged               ▾] │  hidden where the project can't stage;
│                                     [Ask] │  set aside while Compare with is set
└───────────────────────────────────────────┘
```

Phone: the same panes one at a time, as today. The Job pane's Back link goes where you came
from, else ‹ Tree Cards (U39, pending).

What changes:
1. Project head: unchanged.
2. **Request box**: the text and Ask always shown; Workflow, Mode, Compare with and Ship in an **Options** fold, laid out as a grid. Its summary names any that aren't the default. Ship is hidden where it can't apply (U11).
3. **Proposals**: a one-line link, "golem proposes N ›", to the Proposals tab (U10).
4. **Search**: All jobs' words box and its State and Workflow filters (in a fold), at the top of the list. Searching swaps the list in place (U7).
5. **Jobs**: the list. With a search it shows the matches, 50 at a time; without, the 12 newest plus any older one still under way.
6. **Pager**: ‹ Newer / Older ›, replacing "Search all N jobs ›".
7. **Head card**: the job controls are only here (U12), worded **Move to front of queue** / **Move to back of queue** (U38, pending). A check-in's Ask card has **Approve** (U43, pending).
8. **Steps**: Skip only on optional steps still to come, not on a step waiting on the Architect (U43, pending).
9–10. Unchanged.

## Elements

**Jobs pane**

1. **Project head**: the project's summary, then Site ↗ and Repo ↗ (new tab).
2. **Request box** "Ask for…" (signed in): text, **Workflow** (Auto, Change, Design pass, Options, Question), **Mode** (Auto + modes; hidden with no modes), **Compare with** (Nothing + modes → starts a trial), **Ship** (Staged / YOLO: straight to live), **Ask**. A normal job opens its Job pane; a trial opens the Trial page. (`projectpage.ask_form`)
3. **Proposals** (signed in, while any are open): folded "golem proposes N" + titles, which opens to the Proposal card. (`projectpage.proposals_part`)
4. **Jobs**: Job rows, the 12 newest plus any older one still under way, the open one highlighted. (`projectpage.jobs_part`)
5. **"Search all N jobs ›"** → All jobs, only when there are more.

**Job pane**

6. If there's no job: "No jobs yet. Ask for something and it starts one."
7. **Head card** (`projectpage.head_part`):
   - title, Badge, and a sub line "workflow · job #N · headline";
   - **Costs** ("Cost so far: $ at API prices · tokens · agents · fixes");
   - a question's **Answer**;
   - the **Working box** while running;
   - the **Ask card** when waiting;
   - "▸ Add a note" (active, not waiting), which posts `note`;
   - **Run next / Run last / Stop job** (signed in, active), which post `move` and `kill`.
8. **Steps**: the Steps list, with Skip / Undo skip per step. A job from before workflows shows "The way it went" instead. (`projectpage.steps_part`)
9. **Activity**: the job's messages. Signed out: "Sign in (Settings) to see what golem and you said about this job." (`projectpage.activity_part`)
10. **"The request and its runs"** (fold): the full request (plus where in the Widget it was asked from, and what was pointed at), and an Agent runs table (Run · Model · Outcome · Turns · Tokens · Usage · Started).

## How you get here

The Project list (Sidebar), Project cards, project and job names on Now, notifications (a job,
with `#/steps/N` to open the Sheet), and a Trial page's "job #N".

## Notes

- Which job opens at `/p/<slug>`: one waiting on you, else one running, else the next queued, else the latest change, else the latest (`projectpage.chosen`).
- Trials and staged changes are ordinary Job rows here. There's nothing listing a project's trials or its staged changes.
- The Ship select shows even where it's ignored: questions, trials, and projects that can't stage.
- On a phone, picking an option from a Sheet lands on the Jobs pane, not the job (findings).
