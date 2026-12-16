# golem

A self-hosted system that turns ideas dictated from a phone into deployed web
projects at `<slug>.<your domain>`, built by background Claude Code workers. It
runs on any box with Docker and a public IP (a VPS, a Raspberry Pi 5), x86 or ARM.

See `BRIEF.md` for the design and `AGENTS.md` for how to work on the repo.

## Using it

Everything happens in the web app at `https://golem.<your domain>`, made for a
phone.

- **The web app** has three tabs: Now, Projects and Settings, with
  **+ New project** in the header (the sidebar, on a wide screen). Sign in under
  Settings with `GOLEM_WEB_PASSWORD` (tick "Keep me signed in" for 90 days on
  that device). Everywhere, a job is drawn by its **route**: a strip of the
  blocks of its workflow, lit as each went (✓ done, ▶ running, ? waiting on
  you, ✗ failed), a loop once with ×N, a sub-workflow like Ship as one chip that
  fills as it goes, and the next few blocks faded. Tap a block for its details.
  - **Now:** every job, across projects. What needs you first, answered right
    there (try the site and say it looks good or what to change, pick option A,
    B or C, answer a question), and golem's proposals to thumb up or down; then
    what's running, what's up next, and what finished lately (with a question's
    answer). golem's news (usage limits, upgrades, finished jobs) is on top.
  - **Projects:** a card for each project: its screenshot once it's live, what
    it is, its tag and site, and its latest job's route. A project's page has its
    jobs on the left: **Ask for…** (a change, or a question), golem's proposals
    for it, and its latest 12 jobs (and any still under way), newest first; its
    **All jobs** tab has the rest, to search by words or number and filter by
    how they went and their workflow. On the right, the job you picked (the
    one waiting on you, else the one running, else the latest): where it is and
    what it needs from you, a note for the agent working on it, run it next or last or
    stop it; its steps, with how long each took and what it said; its activity
    (what each block did, notes, questions and your replies); and the request
    and its runs. On a phone it's one side at a time. Its **Settings** tab has
    its default mode,
    pause, how many changes at once, proposals, tag, its jobs, rename,
    move and delete.
  - **Settings:** signing in and out, notifications, pausing all work, workers,
    golem's version, links to Insights, Reports and the public projects page,
    **Modes** (what each is made of, and golem's default) and the tags.
  - **Notifications:** in Settings, "Turn on for this device". You get what
    wants you: questions, check-ins, options to pick from, answers, "Done" and
    usage limits, each opening its job (and its block). On an iPhone, first add
    the site to the Home Screen (Share, then Add to Home Screen) and open it
    from there: iOS only lets sites notify that way. It's still the same site,
    not an app from the App Store. Golem makes its own push keys; there's
    nothing to configure.
- **From your own agent sessions:** golem has an MCP server at
  `https://golem.<your domain>/mcp`, so a Claude Code session about something
  else can read golem and ask it for work as you would, with no prompt for you
  to copy across. Make a key under Settings → Agents and run the command it
  shows where you use Claude Code:

  ```sh
  claude mcp add --transport http golem https://golem.<your domain>/mcp \
    --header "Authorization: Bearer golem_…"
  ```

  Each key reads everything (projects, jobs, steps and their logs, the
  conversation, proposals, reports). What else it may do is up to you, and
  changes any time: nothing; ask, with each job held under Needs you until you
  start it or turn it down (the default); or ask and steer, where its jobs start
  at once and it can reply to a job, approve a check-in or a pick, move or stop
  a job, and pause a project. Deleting, upgrading and settings stay in the web
  app. A job an agent asked for says which key asked.
- **A new project:** + New project. Name it (its address, and its repo
  `<GITHUB_ORG>/<slug>`, follow the name until you change them), say what it's
  for ("a flashcard game for northeastern US trees"), and pick its workflow (the
  fallback for new projects is picked), its first job's mode and its tag.
  golem writes its summary and its first job's title, and the job starts
  straight away.
- **How a job runs:** it walks a workflow: blocks wired output to input, from
  Start to End, golem's own files (`workflows/`: to change one, change it there
  and upgrade). Agent blocks are Claude Code runs that each do one piece of work
  and commit it, and choose the way on where a block has several outputs. Golem's own
  blocks are its code, the same every time: setting up, pushing, opening a PR,
  waiting for CI, merging, deploying, asking you, and telling you it's done. In
  golem's built-ins, when CI fails or the deployer refuses a commit a fix runs and
  it ships again; after four fixes it asks you for a hint.
- **Asking for something:** on a project's page, Ask for… always starts a job
  of its own. Leave Workflow on Auto and a quick haiku call picks it from what
  you wrote, by what each is for (when it's not sure, it takes a question, the
  cheap mistake), and titles the job; or pick it. A change waits for one under
  way, unless the project allows more at once.
  - **Questions** ("why does the score reset?", "what's left on the spec?"):
    golem looks into it (the code, the docs, the live site, its logs) and
    answers in a few minutes, building nothing: no branch, commit, PR or
    deploy. A question goes ahead of other work, and can come in while a job is
    under way (it then looks at that job's work so far).
  - **Changes** ("I don't like how the score works, count streaks instead"):
    the job says when it starts, and again when it's live or if it needs an
    answer.
  - **Options first** ("I want a new art style, show me three that are more
    chibi", or the Options workflow): the job makes them before building
    anything. The worker mocks each option up for real, with screenshots and
    the files behind them in `docs/options/` on the job's branch; golem shows
    them as pictures (A, B, C…) and waits. Reply with a letter and anything
    you'd change ("B, but bigger eyes"), or ask for other options for another
    round. The next step builds your pick from its files.
  - **Design pass** ("make it feel like an old field guide", or the Design
    workflow): a worker makes a design doc (`skills/design.md`): principles, a
    few directions with named palettes, type and the project's real screens in
    light and dark, logo and icon choices, and its pick. Golem shows each
    direction's pages, the doc's link and its questions, and waits. Reply with a
    letter and your answers, or ask for another round ("A, but show me more
    icons"). Then a worker writes the design guide, `docs/design.md`, with the
    real assets, restyles the app from it, and every later change follows it.
- **A job's activity:** progress shows up as quiet notices; questions, check-ins
  and "Done" notify your phone.
  - Each agent step posts "✓ step: what was done" and what's next; so do PRs
    and deploys. Failures post "✗ …. Fixing it."
  - During an agent step, the worker posts a "▸" note at each milestone. After
    20 minutes without news, golem says what the worker is on ("Still on mvp
    (step 9/24), 45m in…"). A run that logs nothing for 30 minutes is stopped
    and retried.
  - When golem is waiting on you, your reply is the answer ("looks good",
    "make the photos bigger"), from the job's pane or from Now.
  - While it's working, a note (Add a note, on the job's pane) reaches the agent
    working now after its next action, ahead of what it was doing; if no agent is
    working just then, the job's next step gets it.
- **What a job cost:** each job's page says (usage at API prices, tokens, how
  long its agents ran, cost by model, fixes). For a model to compare two
  projects, `just compare <a> <b>` writes one CSV to `compare/` in the
  checkout: a row per project, job, step, run and message, with everything
  golem has on each (cost, tokens cached and not, tool calls and errors, where
  each run's time went, the size of each project's main), and `columns.txt`
  saying what each column means. Golem records no judgement of quality; you
  look at the sites. A project can run in a vacuum, as on a fresh golem
  (memories of its own starting empty, and each job a Claude Code of its own
  with nothing in it); nothing on the forms sets it yet.
- **Modes:** how golem works, by name: who does the agent steps (Claude Code or
  OpenCode), on which models (and effort, where the harness has one), with which
  texts, and any workflow run in place of golem's. Each is files in `modes/`
  (its README has the format): golem ships **Claude power** (how golem has always
  worked: Opus wherever judgment counts, Sonnet for the scaffold and docs) and
  **OpenCode free** (whichever of OpenCode Zen's free models is offered, for
  trying other agents). A request runs in the mode it picks, else its project's
  default (its Settings tab), else golem's (Settings → Modes). A project's
  proposals can run in a mode of their own (its Proposals card), and so can
  golem's triage (the Triage card on Reports); building a proposal you accepted
  is a change in the project's default mode. A job keeps the mode it started
  in, resolved, as its record. One step's own model and effort
  (set in its sheet before it starts) win over its mode's. A prompt set holds
  only the parts of golem's texts it changes (`prompts/` and
  `workflows/stages/` are the master set), plus instructions for every step.
  What you'd set in Settings before modes, `python -m golem.modes export
  <golem.db>` writes out as a mode's files.
- **Staged changes (golem's feature flags):** by default a change doesn't go
  straight to the live site. Golem builds it, opens its PR (labelled `preview`)
  and runs CI as usual, then deploys a **preview**: its build at the live site's
  own address, for your browser only (by a cookie), on a copy of the live data.
  golem's widget, on the site itself, switches between the live site and each
  staged change; **Promote** ships it (merged and deployed like any change, its
  preview and data copy gone), **Drop** closes its PR. The job's page and the Now
  page ask too. Flags are whole builds, not if-statements in the app, so there's
  no flag code to clean up afterwards. Several can be staged at once, but you
  see one at a time, each as the live site with that one change on top. When
  anything else goes live, each staged change catches up with it and its
  preview is built again, through golem's lint and CI, on a fresh copy of the
  data, and the widget marks it rebuilt since you looked. So what you promote is
  exactly what you saw: should something go live between your click and its
  merge, it goes back to its preview for another look instead of shipping. A
  staged change counts against the project's changes at once only until its
  preview is up, and never ships together with others. Each holds a copy of the
  live data until you decide, so decide soon. **YOLO**, in a project's settings,
  sends its changes straight to live; the request box's **Ship** says either way
  for one request. Only changes are staged (new projects, adoptions and trial
  arms aren't), and only on a project that's live and whose CI keeps a labelled
  PR's image (the build workflow in `skills/new-repo.md`); otherwise golem says
  why as the job starts and ships it live.
- **Trials:** a change run two ways, to compare modes. On a project's request
  box, set **Compare with** to another mode: arm A runs in the Mode picked (or
  the project's default), arm B in the other. Both start from the same commit
  of main, on branches of their own, each in a worker slot of its own beside
  the workers setting's, and take no turns on the project, so neither slows the
  other or anything else. Each opens its PR (labelled `preview`) and runs CI,
  merges nothing, and deploys a **preview**: its PR's build at the project's own
  address, for a browser with its cookie, running on a copy of the live site's
  data (copied the first time, with the site paused for the moment it takes), so
  whatever it migrates or writes never touches the real data. Then it waits for
  your pick. Its trial's page (Settings → Modes → Trials) shows the arms side by
  side: View A and View B (each sets the cookie and opens the site; "The live
  site" clears it), time to ready, agent time, cost at API prices, tokens, runs
  and fixes, the PR and CI. Pick one, or neither, with a note: both previews and
  their copies come down, the arm you pick catches up with main and ships the
  usual way, and the other closes its PR. Picking while the other arm is still
  working stops it. A preview lives only while its arm waits on you, and golem
  stops any other it finds, but each copy is more of the server's disk until you
  pick. A project gets previews once its CI keeps a labelled PR's image (the
  build workflow in `skills/new-repo.md`; new projects have it, older ones need
  a change to theirs). Each trial's CSV has every step, run and message of both
  arms, as `just compare` writes. One trial at a time on a project, and only
  for changes. Once changes to the modes have made old picks out of date,
  `just reset-trials` on the box lists only newer trials from then on.
- **golem on your apps:** every golem app loads golem's widget (a script tag,
  `skills/new-repo.md`; an older app gets it with its next change, when golem's
  lint finds it missing). Where you're signed
  in to golem it shows a small panel on the site, which you can drag anywhere or
  tuck into a tab on the side; for everyone else it does nothing. Its Ask tab
  asks for a change right there: point at things on the page ("this button
  should be blue"), say what you want, and it's a job like one asked on the
  project's page, its agents told the page and each element you picked (its
  selector, text, attributes, look and HTML) to find it in the code. Its Staged
  tab switches what the site shows you between the live site and each staged
  change, and promotes or drops each; its Trials tab does the same for a
  trial's arms, and picks one, without leaving the site. Settings turns it off or on for a
  device. The panel is golem's own page, framed: your sign-in stays with golem,
  the app's code can't read it or press its buttons, and only golem's apps may
  frame it (no other golem page can be framed at all).
- **Memory:** what workers learn about working on a project, a file each in
  its `docs/memory/` (Emet: `golem/golem/memory.py`, `skills/memory.md`). Every
  step's prompt lists the few every step should know; the rest are reached at
  the code they're about. Each night (08:00 UTC by default), once nothing is
  under way on a project, golem's upkeep checks its memories with code and, only
  if something's off (a worker flagged one as wrong, it names files that are
  gone, nobody has used it in a month), has a small agent weigh it: keep,
  rewrite, merge, retire… Its changes go straight to main, memories alone, with
  CI and no deploy. The project's **Memory** tab shows every memory and what
  workers did with it, the flags, what upkeep did and why, and puts a retired
  one back; Off, Manual or Nightly is set there too.
- **golem's lint:** some decisions hold for every golem app, so golem checks
  them itself, in code, instead of trusting every worker and review to
  remember. Right before every push, the lint step checks the job's files
  against golem's rules; a rule broken gets a fix step and a re-check, like
  failed CI. The first rule: every page loads golem's widget (each file that
  starts an HTML page, in HTML or a Pug, Haml or Slim template, outside tests
  and `docs/`). Where a project's pages are made some way the lint can't see (a
  framework that writes the page itself), it passes and files a report on the
  Reports page, so you can teach it that stack or turn the widget off. A
  project's settings turn its widget, and so that rule, off, for an API with no
  pages. The second, for every project: its memories (`docs/memory/`) are
  written so golem can read them, the files they're about are still there,
  and every `memory:` comment in the code names one, so a change that renames
  or deletes code puts its memories right before it ships. The rules live in
  golem (`golem/golem/lint.py`), not in the app's repo, so no worker can change
  them.
- **Adopting a repo golem didn't make:** on the New project page, "Adopt a repo
  golem didn't make": the repo, what it is (or its README says), and its name
  and tag. Golem checks it over first: its CI, build workflow,
  `deploy/compose.yml` by the deployer's own rules, the shape every project has,
  and a worker run that builds and tests it in golem's container and says what
  it needs that golem can't give. Anything only you can change and it leaves the
  repo alone and says what; otherwise it fixes the gaps in a PR and deploys it,
  and from then on it's a project like any other ("Adopting a repo" in
  `docs/runbook.md`). It's also the only way a project comes back, after it's
  deleted or on a new box (which starts empty), with its past jobs read from its
  issues and PRs.
- **Moving and deleting a project:** its Settings tab. Moving gives it a new
  address and repo (golem moves the code; the old repo stays for you to delete).
  Deleting (type its slug to confirm) takes it all: the site and its data, the
  checkout, the job history and logs. The repo stays on GitHub for you to delete
  (nothing golem holds can). To delete every project at once, run `bin/nuke.sh`
  on the box ("Starting over" in `docs/runbook.md`).
- **Projects page:** `https://projects.<your domain>`, public: a card for each
  live project with a screenshot, its tag, a tagline, a description and a
  button that says what you'll do there (Play, Open, Use, Visit). Cards are
  written by a quick haiku call from the project's README and brief, with a
  screenshot of the live site, when a project first goes live and again at the
  end of every job. Projects live before this get theirs when golem starts.
- **Tags:** a few big-picture sorts of project, each in one color on the
  projects page, which filters by them. golem starts with "Game". You pick a
  project's tag when you make it, or on its Settings tab; Settings lists them
  to add, rename, recolor or delete.
- **Who sees what:** anyone can see what's under way, each job's route and
  steps, and each step's details; activity, asking and every control
  need signing in. Signed in, you can skip optional steps
  (reviews, docs, the MVP check-in, your pick) or undo that, pick an option,
  give one upcoming step its own model, effort or context, run a job next or
  last, pause a project or all work, stop a job, and pick a request's mode, a
  project's default or golem's. **Insights** (in the main nav) leads with time to live
  (how long golem takes over a change, without waiting on you) and **Fix next**: the
  time golem could have saved, most first, each with its lever (workers, models, a
  stage's prompt, the workflow, the worker environment), the jobs that show it and a
  button to report it to triage; then where a change's time goes, how much each part
  varies, and the Claude usage. After changing models or prompts, `just reset-insights`
  on the box has it count from then on. Each agent step's sheet has its transcript, or its live tail
  while it runs ("Checking on a job" in `docs/runbook.md`).
- **Reports about golem:** workers report what golem itself got in their way
  with (`golem report`: a wrong skill, a missing tool, a step that cost far too
  many turns), and golem files its own incidents (failed tries at a step, the
  loop guard, runs out of turns). On the sheet of a step that was stopped or
  failed (one that hung, say), **Create a report** has a small agent write one
  from the step's logs, with what you saw; triage reads yours first, and
  sooner. **Reports** (in the main nav, signed in) lists them. On a golem dev's
  box (`GOLEM_DEV`, whoever maintains golem's repo), turn **Triage** on there and golem, when it's idle, reads them with its
  own source and the jobs' logs and proposes fixes to itself, on Now and
  Reports: take one for a prompt to paste into a Claude Code session in golem's
  repo (its commit's `Golem-Fix: F12` trailer closes it), turn it down, or
  dismiss it. Golem never changes itself. After a big change to golem, start
  reports and triage over with `just reset-reports` on the box ("Starting
  over" in `docs/runbook.md`). On anyone else's box, each report has **Send to
  maintainers** instead: a new GitHub issue on golem's repo, filled in for you to
  read over and submit, or not.

## Local mode

Needs Docker and [just](https://github.com/casey/just).

```sh
just bootstrap local     # writes local settings into .env; add CLAUDE_CODE_OAUTH_TOKEN by hand
just up
just hello-local         # deploys examples/hello -> http://hello.localhost:8800
just claude-check        # Claude Code headless in the golem image
just test                # both test suites
```

Web app: http://golem.localhost:8800. Set `HARNESS=fake` in `.env` to exercise the
bot without spending Claude usage: every agent step then answers "done", and
GitHub and deploys are pretended.

## On a server

With a domain pointed at the box and a GitHub org ready (`docs/runbook.md`,
step 0), on a fresh Linux box (on anything but Ubuntu or Debian, with git, curl, openssl and
Docker's compose plugin installed first):

```sh
curl -fsSL https://raw.githubusercontent.com/JRileyH/golem/stable/install.sh | sudo bash
```

`docs/runbook.md` has the rest, and the same steps by hand. golem takes ports 80 and 443
by default; on a box that already runs a reverse proxy, see `docs/behind-a-proxy.md`.
