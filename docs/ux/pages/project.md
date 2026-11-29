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
