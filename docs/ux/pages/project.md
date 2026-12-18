# Project page (the Jobs tab)

`/p/<slug>` and `/p/<slug>/jobs/<id>` · section **Projects** · Back link ‹ Projects (or
‹ <Project> with a job open) · `web.project_view` → `projectpage.layout` (projectpage.py). Main
is widened to 96rem. Regions: proposals, jobs, head, steps, activity.

What it's for: one project's jobs, and the one being looked at.

## Today

Desktop (56rem and wider): two panes.

```
┌─ Top bar: ‹ Projects            Tree Cards ───────────────────────────────────────────┐
├─ [Jobs]  Staged ①  Trials  Proposals ②  Memory  Settings ─────────────────────────────┤
│ ┌ Jobs pane ─────────────────────────┐ ┌ Job pane ─────────────────────────────────┐ │
│ │ A flashcard game for northeastern…│ │ ┌ Head card ────────────────────────────┐ │ │
│ │ Site ↗  Repo ↗                    │1│ │ Tree Flashcard Game        [Needs you]│ │ │ 8
│ │ ┌ Request box: Ask for… ────────┐ │ │ │ Web app · job #1 · Waiting for you…   │ │ │
│ │ │ [A change, or a question…    ]│ │2│ │ Cost so far: $1.20 at API prices · …  │ │ │
│ │ │ [Attach files] sketch.jpg     │ │ │ │                                       │ │ │
│ │ │ ▸ Options: Question     [Ask] │ │ │ │ (Answer · Working box)                │ │ │
│ │ └───────────────────────────────┘ │ │ │ ┌ Ask card ─────────────────────────┐ │ │ │
│ │                                   │ │ │ │ [Try it ↗] [Approve] [What to…]   │ │ │ │
│ │                                   │ │ │ └───────────────────────────────────┘ │ │ │
│ │ golem proposes 2 › Units, Dark… │3│ │ [Add a note for the agent…]    [Send] │ │ │
│ │                                   │ │ │ [Move to front of queue]              │ │ │
│ │                                   │ │ │ [Move to back of queue] [Stop job]    │ │ │
│ │ [Search its jobs…]       [Search] │4│ ┌ Steps ────────────────────────────────┐ │ │ 9
│ │ ▸ Filters                         │ │ │ ✓ set up 4m …                         │ │ │
│ │ ┌ Job row (selected) ───────────┐ │5│ │ ? your check-in  your turn            │ │ │
│ │ ├ Job row ──────────────────────┤ │ │ └───────────────────────────────────────┘ │ │
│ │ └ … latest 12 + any unfinished ─┘ │ │ ■ Activity                                │ │ 10
│ │ All 40 jobs ›                     │6│  ✓ spec: MVP: pick the tree…   (bubbles)  │ │
│ └───────────────────────────────────┘ │                                           │ │
│                                       │ ▸ Memory: 12 listed · 2 opened · 1 written│ │ 11
│                                       │ ▸ The request and its runs                │ │ 12
│                                       └───────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

Phone (under 56rem): one pane at a time. `/p/<slug>` shows the Jobs pane; tapping a Job row
goes to `/p/<slug>/jobs/<id>`, which shows the Job pane with ‹ <Project> back.

## Elements

**Jobs pane**

1. **Project head**: the project's summary, then Site ↗ and Repo ↗ (new tab).
2. **Request box** "Ask for…" (signed in, `projectpage.ask_form`): the text, **Attach files** (`attachments.field`: up to 10, 25 MB each and 60 MB in all, held to that as they're picked; on a phone, its camera and photos too) with the names picked beside it, and **Ask**, then a fold **Options** whose summary names any not left as they are ("Options: Question, OpenCode free"). In it, a grid: **Workflow** (Auto, Change, Design pass, Options, Question), **Mode** (Auto + modes; hidden with no modes), **Compare with** (Nothing + modes → starts a trial), and **Ship** (Staged / YOLO: straight to live; only where the project's changes can be staged, and set aside while Compare with is set). A normal job opens its Job pane; a trial opens the Trial page. Left on Auto, a message with asks of different kinds ("what model did the MVP use? also add dark mode") starts a job for each kind, never two of one kind, each with its own part of the words and a notice in its activity naming the others; they're started question first, then options or a design pass, then the change, so a change on a project that takes one at a time waits for the pick. The toast names every job, and the first one's pane opens.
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
   - the note box, "Add a note for this job’s agent…" with Send (active, not waiting), open rather than folded: the Architect often knows something that saves a worker effort or a mistake. It posts `note`, which the agent working now hears after its next tool call (`inbox.py`); when none is working, or its worker can't hear mid-run (OpenCode), the next agent step gets it;
   - **Move to front of queue** (unless it's next already) / **Move to back of queue** / **Stop job** (signed in, active), which post `move` and `kill`. The front and back of golem's one queue, across every project; it takes effect at the next step boundary. These are the only job controls (U12, U38), with two that come and go (U47): **Retry now** (`retry-now`) while a step that failed waits to be tried again, its headline saying why, when and which try ("Killed for memory. Trying build again in 1 min (try 2 of 4)."); and on a stopped job, **Resume** (`job-resume`) in their place, which puts it back in the queue on the step it was stopped at (not a trial's arm or a staged change).
9. **Steps**: the Steps list, with Skip / Undo skip on optional steps still to come (a step waiting on the Architect is answered from the Ask card, U43). A job from before workflows shows "The way it went" instead. (`projectpage.steps_part`)
10. **Activity**: the job's messages. Signed out: "Sign in (Settings) to see what golem and you said about this job." (`projectpage.activity_part`)
11. **Memory** (fold, signed in, once the job's runs have done anything with golem's memory): its summary the tally ("Memory: 12 listed · 2 opened · 1 written · 1 flagged as wrong · 1 about code it merged"). In it, a line for each memory a run did more with than list: what happened to it and in which step, each step linked to its Sheet ("opened in review (golem memory for src/quiz.js), edited in docs"), with how many steps' prompts listed it; then, in one muted line, those only listed. Observed from the runs, never what they said. (`projectpage.memory_part`, `memory.stories`)
12. **"The request and its runs"** (fold): the full request (plus where in the Widget it was asked from, and what was pointed at; and its attached files, `attachments.card`: pictures small, the rest by name with what each is, "a PDF, 12 pages, 1.2 MB", opening from `/jobs/<id>/files/<name>`; signed out, only "2 files attached."), and an Agent runs table (Run · Model · Outcome · Turns · Tokens · Usage · Started). A run that ended without saying its cost (killed for memory, stopped, gone quiet) has one worked out from its log at API prices, shown with a `~` ("~$0.42", `pricing.py`); the costs line and Insights count it.

## How you get here

The Project list (Sidebar), Project cards, project and job names on Now, notifications (a job,
with `#/steps/N` to open the Sheet), and a Trial page's "job #N".

## Notes

- Which job opens at `/p/<slug>`: one waiting on you, else one running, else the next queued, else the latest change, else the latest (`projectpage.chosen`).
- Trials and staged changes are ordinary Job rows here. There's nothing listing a project's trials or its staged changes.
