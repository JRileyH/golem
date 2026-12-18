# Features

Every feature the web app has, as a flat list, with **every** place it shows up today. This is the
app with pages and nav taken away: the list the decision pass sorts back into places. A feature
spread over many places, or hidden in one odd place, is a candidate for a move.

Place names are from the [vocabulary](README.md#vocabulary).

## Asking and starting work

| # | Feature | Where it shows up |
| --- | --- | --- |
| F1 | **Ask for a change or a question** | Request box (Jobs pane); Widget → Ask tab (with pointing at the page) |
| F2 | **Start a project** | New project page; + New project (Top bar / Sidebar); empty states on Now and Projects |
| F3 | **Adopt a repo** | New project page → fold "Adopt a repo golem didn't make" |
| F4 | **Pick a workflow** | Request box → Workflow; New project → Workflow; the Jobs pane's search → Filters → Workflow |
| F47 | **Attach files to a request** (pictures, PDFs, Word/Excel/PowerPoint, anything: golem reads each and tells the job's agents what it is and how to open it) | Request box → Attach files; New project → What it's for → Attach files; Job pane → The request and its runs (the pictures small, the rest by name: signed in only) |
| F46 | **Agent access** (the Architect's own agent sessions read golem and ask for work through its MCP server, as each key allows) | golem Settings → Agents (keys); an agent's held ask: Ask card under Needs you on Now and in its job's pane (Start it, Turn it down) |

## Following work

| # | Feature | Where it shows up |
| --- | --- | --- |
| F5 | **Jobs across projects** | Now (Needs you, Running, Up next, Recently done); each Project card's latest job |
| F6 | **A project's jobs** | Jobs pane (12 + unfinished, or what its search found) |
| F7 | **One job** | Job pane: head (Badge, costs, Answer, Working box, Ask card), Steps, Activity, The request and its runs |
| F8 | **One step** | Sheet (from any Chip); Step page; Steps list row |
| F9 | **Live tail** | Job pane → Working box → Live; Sheet → Live; Now → Running "▸ note" |
| F10 | **Run glance** (where a run's time went, warnings) | Steps list; Sheet |
| F11 | **Cost of a job** | Job pane head "Cost so far"; Trial page arm Facts; Sheet → Usage; Insights (in total) |
| F12 | **Live refresh** | every page (`/events`) |
| F41 | **What a job did with memories** (listed, opened, written, flagged as wrong…) | Job pane → Memory (fold); Sheet → Memory |
| F42 | **A project's memories and their upkeep** (what golem has seen of each, flags, what upkeep did and why, Put back) | the Memory project tab (counted while flags wait); golem's news after an upkeep run |

## Answering golem

| # | Feature | Where it shows up |
| --- | --- | --- |
| F13 | **Check-ins** (try the site, say how it is) | Check-in Ask card on Now and the Job pane |
| F14 | **Options and design picks** | Choose Ask card on Now and the Job pane; Sheet → options with Pick X |
| F15 | **Questions and hints** | Question Ask card on Now and the Job pane |
| F16 | **Notes for a job** | Job pane → Add a note; Ask card reply; Sheet → Context for this step only |

## Steering work

| # | Feature | Where it shows up |
| --- | --- | --- |
| F17 | **Move to the front or back of the queue, stop, retry now, resume** | Job pane head, only (Retry now while a failed step waits to be tried again; Resume on a stopped job, U47) |
| F18 | **Approve, skip / undo skip** | Approve (or Go with your pick, Let it pick) on the Ask card; Skip on optional steps still to come in the Steps list and the Sheet |
| F19 | **A step's model and effort** | Sheet → This step only |
| F20 | **Pause** | one project: Project settings → How golem works on it; all work: golem Settings → All work; the Banner says so on every page |
| F21 | **How much at once** | golem Settings → Parallel workers (across projects); Project settings → Changes at once (one project) |
| F22 | **Modes** | golem Settings → Modes (Requests run in, the list) and each Mode page; New project → Mode; Request box → Mode; Project settings → Default mode and Proposals → Mode; Reports → Triage → Mode; Request box → Compare with (trials) |

## Shipping

| # | Feature | Where it shows up |
| --- | --- | --- |
| F23 | **Staged changes** (preview, promote, change, drop) | the Staged tab (the list, and Ships: Staged / YOLO); Request box → Ship; Staged Ask card on Now and the Job pane; Widget → Staged tab, and Ask → Change this one on a preview; `/staged/<id>/view` |
| F24 | **Trials** (one change two ways, pick an arm) | the Trials tab and the Trial page under it; Request box → Compare with; Job rows "trial N, arm A"; Trial arm Ask card on Now and the Job pane; Insights → Trials: which mode won; Widget → Trials tab; a passed-over arm's Job row "Not picked" |
| F25 | **golem's widget** | every project site, where the Architect is signed in; Project settings → Widget |
| F26 | **Lint** (golem's rules checked before every push) | Project settings → golem's widget; the `lint` step in Steps and its Sheet; a report when it can't see pages |

## Ideas golem brings

| # | Feature | Where it shows up |
| --- | --- | --- |
| F27 | **Project proposals** | the Proposals tab (open ones, What you decided, Settings); Jobs pane → "golem proposes N ›" (a link to it); Now → Needs you, folded per project |
| F28 | **Reports about golem** | Reports; Sheet → Create a report; Insights → Fix next → Report to triage (Report it, off a golem dev's box); Reports → Send to maintainers (off a golem dev's box) |
| F29 | **golem's fixes to itself** (a golem dev's box only) | Reports → golem proposes fixes to itself; Now → Needs you (folded, while some wait); Fix page; Reports → What you decided |
| F30 | **Triage** (reports → fixes; a golem dev's box only) | Reports → Triage |

## Understanding golem

| # | Feature | Where it shows up |
| --- | --- | --- |
| F31 | **Insights** (time to live, what to fix next) | Insights: Time to live, Fix next (each → Report to triage), Where a change's time goes, How much each part varies, Tests in agent steps, Usage |
| F32 | **golem's news** | Now (conditions + latest 5) |
| F33 | **Version and upgrades** | golem Settings → golem; the Dot on Settings; Now's news "Upgrading golem…" |
| F43 | **GitHub connection** (the box's own GitHub App) | golem Settings → GitHub (connect, install, what it lacks, disconnect); Now's news while nothing is connected or the App needs something |
| F44 | **Images kept per project** (how many of each project's releases keep their image on the box, and the disk they use) | golem Settings → Images |
| F45 | **Kits** (the framework a project is built on: which, its version, how far off it, upgrading it) | golem Settings → Kits (the list, Install a kit) and each Kit page; New project → Kit; Project settings → Kit (kit and version, Off the kit, Upgrade and Switch kits, which start kit_upgrade and kit_switch jobs); Insights → Usage → by kit |

## Projects themselves

| # | Feature | Where it shows up |
| --- | --- | --- |
| F34 | **Project list** | Projects (cards); Sidebar → Project list (desktop) |
| F35 | **Tags** | golem Settings → Tags (manage); Project settings → Tag; New project → Tag; Project cards; Public gallery filters |
| F36 | **Rename, move, delete** | Project settings → Name and address, Delete |
| F37 | **Public gallery** | `/projects`, `projects.<domain>`; linked from golem Settings and the Projects page footer |

## This device

| # | Feature | Where it shows up |
| --- | --- | --- |
| F38 | **Sign in / out** | sign-in card (Now, golem Settings, Reports, Fix page); golem Settings → Signed in |
| F39 | **Notifications** | golem Settings → Notifications; each notification opens its job (and step) |
| F40 | **Installable app** | manifest, icons, service worker (no UI of its own) |

## Gone (2026-11-28, Phase 0)

| Feature | Why |
| --- | --- |
| History (a project's old conversation) | every job's Activity again, plus notes tied to no job |
| Set up previews | a one-time fix for apps made before staged changes |
| `/inbox`, `/say`, the composer | from when golem was a chat app |
