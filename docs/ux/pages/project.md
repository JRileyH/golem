# Project page (the Jobs tab)

`/p/<slug>` and `/p/<slug>/jobs/<id>` · section **Projects** · Back link ‹ Projects (or
‹ <Project> with a job open) · `web.project_view` → `projectpage.layout` (projectpage.py). Main
is widened to 96rem. Regions: proposals, jobs, head, steps, activity.

What it's for: one project's jobs, and the one being looked at.

## Today

Desktop (56rem and wider): two panes.

```
┌─ Top bar: ‹ Projects            Tree Cards ───────────────────────────────────────────┐
├─ [Jobs]  Staged ①  Trials  Proposals ②  Settings ─────────────────────────────────────┤
│ ┌ Jobs pane ─────────────────────────┐ ┌ Job pane ─────────────────────────────────┐ │
│ │ A flashcard game for northeastern…│ │ ┌ Head card ────────────────────────────┐ │ │
│ │ Site ↗  Repo ↗                    │1│ │ Tree Flashcard Game        [Needs you]│ │ │ 7
│ │ ┌ Request box: Ask for… ────────┐ │ │ │ Web app · job #1 · Waiting for you…   │ │ │
│ │ │ [A change, or a question…    ]│ │2│ │ Cost so far: $1.20 at API prices · …  │ │ │
│ │ │ Workflow[Auto▾] Mode[Auto▾]   │ │ │ │ (Answer · Working box)                │ │ │
│ │ │ Compare with[Nothing▾]        │ │ │ │ ┌ Ask card ─────────────────────────┐ │ │ │
│ │ │ Ship[Staged▾]           [Ask] │ │ │ │ └───────────────────────────────────┘ │ │ │
│ │ └───────────────────────────────┘ │ │ │ ▸ Add a note                          │ │ │
│ │ golem proposes 2 › Units, Dark… │3│ │ [Run next] [Run last] [Stop job]      │ │ │
│ │ [Search its jobs…]       [Search] │4│ ┌ Steps ────────────────────────────────┐ │ │ 8
│ │ ▸ Filters                         │ │ │ ✓ set up 4m …                         │ │ │
│ │ ┌ Job row (selected) ───────────┐ │5│ │ ? your check-in  your turn     [Skip] │ │ │
│ │ ├ Job row ──────────────────────┤ │ │ └───────────────────────────────────────┘ │ │
│ │ └ … latest 12 + any unfinished ─┘ │ │ ■ Activity                                │ │ 9
│ │ All 40 jobs ›                     │6│  ✓ spec: MVP: pick the tree…   (bubbles)  │ │
│ └───────────────────────────────────┘ │                                           │ │
│                                       │ ▸ The request and its runs                │ │ 10
│                                       └───────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

Phone (under 56rem): one pane at a time. `/p/<slug>` shows the Jobs pane; tapping a Job row
goes to `/p/<slug>/jobs/<id>`, which shows the Job pane with ‹ <Project> back.

## Target

The Jobs tab stays the project's home and its overview (U36). It gains the search from
All jobs, and loses the proposals fold and the job controls that were elsewhere.

Desktop:

```
┌─ Top bar: ‹ Now                 Tree Cards ────────────────────────────────────────────┐
├─ [Jobs]   Staged ①   Trials   Proposals ②   Settings ──────────────────────────────────┤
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
from, else ‹ Tree Cards (U39).

What changes:
1. Project head: unchanged.
2. **Request box**: the text and Ask always shown; Workflow, Mode, Compare with and Ship in an **Options** fold, laid out as a grid. Its summary names any that aren't the default. Ship is hidden where it can't apply (U11).
3. Proposals: built (2026-11-29).
4–6. Search, the list and the pager: built (2026-11-29).
7. **Head card**: the job controls are only here (U12), worded **Move to front of queue** / **Move to back of queue** (U38). A check-in's Ask card has **Approve** (U43).
8. **Steps**: Skip only on optional steps still to come, not on a step waiting on the Architect (U43).
9–10. Unchanged.

## Elements

**Jobs pane**

1. **Project head**: the project's summary, then Site ↗ and Repo ↗ (new tab).
2. **Request box** "Ask for…" (signed in): text, **Workflow** (Auto, Change, Design pass, Options, Question), **Mode** (Auto + modes; hidden with no modes), **Compare with** (Nothing + modes → starts a trial), **Ship** (Staged / YOLO: straight to live), **Ask**. A normal job opens its Job pane; a trial opens the Trial page. (`projectpage.ask_form`)
3. **Proposals** (signed in, while any are open): a line, "golem proposes N ›" and their titles, to the Proposals tab. (`projectpage.proposals_part`)
4. **Search** (`jobhistory.form`, a GET to the Jobs tab): the words box ("words from its title or request, or its #") and Search; a fold **Filters** with **State** (Any, Under way, Done, Failed, Stopped) and **Workflow** (Any + the workflows this project's jobs ran), each searching as it's picked; the fold's summary names those set. **Clear** once there's a search. Not a region, so what's being typed is never swapped out.
5. **Jobs** (`projectpage.jobs_part`): Job rows, the open one highlighted. Without a search, the 12 newest plus any older one still under way; with one (or "All N jobs ›", `?q=`), what it found, 25 to a page, with a count ("16 jobs", "1 job of 16", "6–10 of 14 found") and, where the words are in a request and not its title, an excerpt. Each row's link keeps the search, so it's still there with the job open. Empty: "No jobs yet." / "No jobs match."
6. **"All N jobs ›"** (without a search, when there are more), or the pager **‹ Newer / Older ›** (with one).

**Job pane**

7. If there's no job: "No jobs yet. Ask for something and it starts one."
8. **Head card** (`projectpage.head_part`):
   - title, Badge, and a sub line "workflow · job #N · headline";
   - **Costs** ("Cost so far: $ at API prices · tokens · agents · fixes");
   - a question's **Answer**;
   - the **Working box** while running;
   - the **Ask card** when waiting;
   - "▸ Add a note" (active, not waiting), which posts `note`;
   - **Run next / Run last / Stop job** (signed in, active), which post `move` and `kill`.
9. **Steps**: the Steps list, with Skip / Undo skip per step. A job from before workflows shows "The way it went" instead. (`projectpage.steps_part`)
10. **Activity**: the job's messages. Signed out: "Sign in (Settings) to see what golem and you said about this job." (`projectpage.activity_part`)
11. **"The request and its runs"** (fold): the full request (plus where in the Widget it was asked from, and what was pointed at), and an Agent runs table (Run · Model · Outcome · Turns · Tokens · Usage · Started).

## How you get here

The Project list (Sidebar), Project cards, project and job names on Now, notifications (a job,
with `#/steps/N` to open the Sheet), and a Trial page's "job #N".

## Notes

- Which job opens at `/p/<slug>`: one waiting on you, else one running, else the next queued, else the latest change, else the latest (`projectpage.chosen`).
- Trials and staged changes are ordinary Job rows here. There's nothing listing a project's trials or its staged changes.
- The Ship select shows even where it's ignored: questions, trials, and projects that can't stage.
- On a phone, picking an option from a Sheet lands on the Jobs pane, not the job (findings).
