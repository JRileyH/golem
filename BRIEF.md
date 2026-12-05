# Golem — build brief for Claude Code

You are Claude Code, working with the Architect (full-stack engineer) to build **golem**: a self-hosted system that turns ideas dictated from their phone into deployed web projects, built by background agents. This brief is the complete design, settled over several planning sessions. Read all of it before writing any code.

**How we work on this repo.** golem is built hands-on, the way the Architect normally works: they review changes and handle deploys.

- Start by restating the Phase 1 plan in your own words and listing anything you'd verify first. Wait for the Architect's go.
- Work in small, reviewable steps, each ending in a commit with a clear message.
- Never touch the server without an explicit OK for that specific action. When something must run there, give the Architect the exact commands, or run them over SSH only after they say yes.
- Never print, log or commit secrets. Use `.env` files that are git-ignored, with a `.env.example` beside them.
- The deployer's validation is the security boundary of the whole system. Treat it like production code: small, readable, thoroughly tested.
- If something in this brief turns out to be wrong once you see real files, say so and propose a fix rather than working around it silently.

## What we're building

The Architect acts as product manager. They dictate an idea into golem's web app on their phone ("a flashcard game for identifying northeastern US trees"). golem queues it, and Claude Code workers spec it, build it, review it, push it to GitHub and deploy it to `<slug>.<domain>`, working for hours without the Architect. They check in only at moments that matter (an MVP worth looking at, a genuine ambiguity, something irreversible) and otherwise decide, log the decision and move on. Later the Architect can say "trees needs a quiz mode" and the feature ships to production without further input.

This runs alongside the Architect's hands-on workflow, not instead of it. Projects built here are personal tools: public, disposable data, no customers.

**Golem's process is its code.** How a request is worked through is a **workflow**: blocks wired output to input, from Start to End, kept as files in golem's repo (`workflows/`: the way it builds web apps and games, changes them, asks, adopts and proposes). They're nearly straight lines of stage blocks (plan, build, review, docs…), with golem's own loops where something can fail or the Architect picks: shipping retries with a fix, a pick can ask for another round. Changing one is changing golem: edit the file, run the tests, upgrade. What the Architect can change from the web app is what each stage block tells its agent. Every request is read for which workflow it's for, by what each says it's for. (Golem had a visual workflow editor for a while; nearly every workflow stayed a straight line, so it went.)

## The environment

**The server.** Any box with Docker and a public IP, x86 or ARM: a VPS, a Raspberry Pi 5. RAM is usually the scarce resource. golem touches nothing on the box it didn't make. By default it owns ports 80 and 443. On a box that already has a reverse proxy, `EDGE_PORT` puts it behind that proxy instead: plain HTTP on that port, and the proxy does HTTPS (`docs/behind-a-proxy.md`). Nothing about the host is assumed either way.

**DNS.** A wildcard record for `*.<domain>` points at the box (or the proxy in front of it), so new subdomains need no DNS changes. Any DNS provider: golem's certificates use Let's Encrypt's HTTP challenge, one per host. Behind a proxy, the proxy holds a wildcard certificate instead.

**GitHub.** An org (`GITHUB_ORG`, free plan is fine) holds the agent-built project repos. The golem repo itself lives elsewhere (the Architect's personal account), so nothing scoped to the org can reach it. Free orgs get no branch protection on private repos and 2,000 Actions minutes a month.

**The box's GitHub App.** golem works on GitHub as an App of the box's own, private to the org, which the Architect makes from Settings (Connect GitHub: a manifest posted to GitHub, Create there, then Install for all repositories) rather than as tokens by hand. Its private key lives in the deployer alone (`deployer/github_app.py`, a file on its volume): workers run inside golem's container as golem's user, so a key golem held would be a key every run could read. The deployer makes 1-hour tokens from it, each for one project's repo: one that can write (contents, PRs, issues, workflows, Actions) for golem's own `gh` and `git` calls, given to each call alone and never kept in golem's environment (`tokens.py`, `workspace.py`); one that can only read for an agent run, in a file in the job's scratch directory that golem writes again every twenty minutes (a run outlasts a token); and its own read for deploys. Asking for a token takes the admin secret, which workers never get. Creating a repo is also the right to delete one, so the deployer creates repos itself, with a token it revokes straight after, and nothing golem holds can delete a repo. A box set up before the App keeps using `GOLEM_GITHUB_TOKEN` and `DEPLOYER_GITHUB_TOKEN` until one is connected.

**The Architect's laptop.** Used for local mode.

**Claude.** The Architect has a Claude subscription (moving to Max). Workers use the official Claude Code CLI headless, signed in with that subscription.

## Fixed decisions

These were argued through already. Don't reopen them without a concrete reason found in real files.

| Area | Decision |
| --- | --- |
| Harness | Official Claude Code CLI, headless, on the Architect's subscription. Third-party harnesses (OpenCode etc.) may not use Pro/Max subscriptions under Anthropic's terms. |
| Model-agnostic | Harnesses sit behind a small adapter interface so another CLI (e.g. Codex) can be added later. Not now. |
| Language | golem and the deployer are Python. |
| Chat | golem's own web app at `golem.<domain>`, installed to the phone's home screen, with Web Push notifications. |
| Packaging | One repo, one compose file: golem, deployer, Traefik. Runs on any box with Docker and a public IP. |
| Sandbox | The golem container is the sandbox. Workers run inside it. Only the deployer touches Docker. |
| Routing | One Traefik, golem's own, routing only from files the deployer writes: on 80/443 with a certificate per host, or on `EDGE_PORT` behind the box's own proxy. |
| Projects | Each project is its own private repo in the `GITHUB_ORG` org, its own compose stack, its own data. Agent picks the stack. Public at `<slug>.<domain>`, its image built for the server's architecture. Project data is disposable. |
| Process files | Golem's built-in workflows, skills and prompts live in the golem repo and are baked read-only into the golem image; agents can't edit them. Golem reads its workflows from those files, and its modes (`modes/`: a harness, a model config, a prompt set over golem's own texts, workflow swaps) the same way; a job runs in one mode and keeps it, resolved, as its record. |
| Learning | Emet, golem's memory (`memory.py`, `skills/memory.md`): a file per memory, a project's in its repo's `docs/memory/` and golem's own for every project in its state (a project in a vacuum has its own, starting empty); every prompt lists those every step should know, the rest are reached at the code they're about (a `memory: <name>` comment, `golem memory for <path>`); golem counts what it observes of each (shown, opened, touched, flagged), never what a worker says helped, and keeps what each job did with them step by step (opened and how, written, edited, deleted, flagged), on the job's page (the Job pane's Memory fold and each step's Sheet), to learn where workers lean on memory and where it fails them. Nightly upkeep (`upkeep.py`; a project's Off, Manual or Nightly, at 08:00 UTC by default) keeps a project's memories true once nothing is under way on it: golem's code checks them for free (flagged, misread, naming what's gone, cold, past the index's budget, naming golem's tools after golem changed), and only then a small agent weighs what it found, editing nothing but `docs/memory/`; golem lands it lint-checked, straight to main as a memory-only commit (never forced; CI runs, nothing deploys, and a staged change isn't rebuilt for it), leaving a tombstone for each retired memory. The project's Memory tab shows its memories, the flags, what each run did and why, Put back, and the schedule. Claude Code's own memory is off for every run golem starts, and what a run leaves in its shared configuration is moved aside, so what a worker knows is its repo and golem's memory. Workers also report what golem itself got wrong (`golem report`); golem triages the reports into fixes for the Architect to make in golem's repo. |
| Scheduling | Priority queue, one worker by default (more in Settings). No work windows; a per-project pause instead. |
| Status | Each project's conversation in the web app, GitHub issues/PRs on an org Projects board, a status page at `golem.<domain>` (public), and markdown docs in each repo. |
| Budget | Never buy extra usage. On a usage-limit error, park the job and retry after the window resets. |

## Golem stack architecture

```
Internet → traefik (owns 80/443; :80 redirects to HTTPS)
   ├─ golem.<domain>, projects.<domain> → golem
   └─ <slug>.<domain> → project stacks
```

With `EDGE_PORT` set, the box's own proxy owns 80/443 and HTTPS and forwards `*.<domain>` to traefik's plain-HTTP port (`compose.http.yml`, `traefik/http.yml`). Everything behind traefik is the same. A proxy in Docker reaches it through `golem-edge`, a network with only traefik on it.

| Service | Role | Networks |
| --- | --- | --- |
| `golem` | Bot, queue, scheduler, web app. Runs Claude Code workers as subprocesses, with git, gh and per-project toolchains. One memory cap for all agent work. | `golem-internal` |
| `deployer` | The only container with the Docker socket. Small HTTP API on the internal network. | `golem-internal` |
| `traefik` | Routes golem's hosts and agent projects, with a Let's Encrypt certificate per host (HTTP challenge). **File provider only; no Docker socket.** | `golem-internal`, `golem-apps` |

**Why Traefik reads files, not Docker labels.** A proxy that read labels would let an agent's compose file claim any hostname. Instead:

- Agent compose files contain **no `traefik.*` labels at all**; the deployer rejects any.
- The deployer adds `traefik.enable=false` to every project container, so any other Traefik on the box that reads labels ignores them too.
- For each deployed project, the deployer writes one dynamic config file (`<slug>.yml`) into a volume Traefik watches, routing `<slug>.<domain>` to the project's public service.

Routing is then derived from the slug alone, and agents have no way to claim a hostname. Routes name no entrypoint and get Traefik's defaults: HTTPS, and an internal entrypoint (`:8080`, not published) the deployer checks sites through.

**Repo layout:**

```text
golem/
  compose.yml          the stack for a server
  compose.http.yml     override when EDGE_PORT is set: plain HTTP (own proxy, local mode)
  .env.example         base domain, harness, the Claude Code token and golem's secrets
  AGENTS.md            how to work on this repo (CLAUDE.md points here)
  golem/              Python service + Dockerfile (also the worker image)
  deployer/            Python service + Dockerfile + tests
  traefik/             static config (server.yml, http.yml); dynamic/ is a volume
  workflows/           golem's built-in workflows: web_app, change, options, design, question, proposals, adopt, ship…
  skills/              deploy.md, new-repo.md, spec-writing.md, review.md
  prompts/             summaries, request and reply calls, phase wrappers
  bin/bootstrap.sh     first-time setup on a fresh box
```

**Volumes:** golem state (SQLite, logs, golem's memories), Claude Code credentials, agent workspace (a checkout per project, and a git worktree of it per job under way in `.jobs/`), toolchain cache (uv and npm), Traefik's routes and certificates. None of them need moving to another box: a fresh install with the same `.env` starts empty and takes nothing from the org on its own, and `!adopt` brings back each project the Architect wants, with its past jobs read from golem's issues and PRs on its repo (`history.py`).

## Deployer contract

The deployer is the only door from agents to Docker. Assume anything calling it may be a confused or overeager agent: workers run in the same container as golem and could reach its API directly. So the deployer trusts nothing in a request beyond the slug and commit, and enforces every rule itself.

**API** (internal network only, shared-secret header):

| Call | Does |
| --- | --- |
| `POST /deploy {slug, sha}` | Fetch `deploy/compose.yml` from `<org>/<slug>` at that commit, check it, validate it, deploy it, write the route, verify the URL responds |
| `POST /validate {slug, sha}` | The same fetch and validation, and nothing else: no checks, no Docker, no route. For golem to vet a repo before adopting it |
| `POST /stop {slug}` | `compose down` keeping volumes, remove the route |
| `POST /delete {slug}` | `compose down` with volumes, remove the route and deploy files |
| `GET /projects` | Every project with deploy files, running or stopped |
| `POST /variant {slug, variant, sha}` | A PR's commit (its checks passed, the same rules) as one of the project's variants: served at the project's own address to anyone with the cookie `golem-<slug>=<variant>`, on a copy of the project's data made the first time |
| `POST /variant/stop {slug, variant}` | The variant down, with its volumes (copies only) and route; one that isn't there is fine |
| `GET /variants` | Every variant running: its project, name, commit |
| `GET /status?slug=` | Running state, deployed commit, route |
| `GET /logs?slug=&service=&tail=` | Container logs, for agents debugging failed deploys |
| `GET /version` | golem's own version: the commit running, what GitHub has on the box's channel (`?fetch=1`), the last upgrade |
| `POST /upgrade` | Admin secret only. Fast-forward golem's checkout to its channel on GitHub, bootstrap, pull (or on a golem dev's box, build) and restart the stack from a helper container, roll back if it isn't healthy |
| `GET /github` | The box's GitHub App: connected or not, installed on the org or not, what it lacks (`?fresh=1` asks GitHub again) |
| `POST /github/connect`, `/github/disconnect` | Admin secret only. Trade GitHub's one-time code for the App and keep its key; forget it |
| `POST /github/token` | Admin secret only. A 1-hour token for one project's repo, `read` or `write` |
| `POST /github/repo` | Admin secret only. Create `<org>/<slug>`, private |
| `GET /images` | How many of each project's releases keep their images on the box, and about what each project's images weigh |
| `POST /images/keep {keep}` | Admin secret only. Set how many, 1 to 20 |

Data is deleted only when the Architect asks (deleting a project in the web app, `bin/nuke.sh`): `/delete` needs a second secret that golem holds and workers never get. `/upgrade` needs it too: the Architect presses "Upgrade now" in the web app, or turns on automatic upgrades. The deployer mounts golem's checkout at its host path for it, and reads golem's repo, which is public, with no token.

**Channels and golem devs.** A box follows the branch its checkout is on. `stable` and `edge` run images GitHub Actions built (`.github/workflows/images.yml`): every push to `main` is tested, built for amd64 and arm64, pushed to `ghcr.io/<owner>/golem` and `golem-deployer` tagged with its commit, and only then does the `edge` branch move to it; `promote.yml` (`just promote`) tags a commit edge has had `stable` and moves the `stable` branch, with no rebuild. `bin/bootstrap.sh` names the checkout's commit's images in `.env`, so a checkout and what it runs always match, and an upgrade is a fast-forward and a pull. A golem dev's box (`GOLEM_DEV=true`: whoever maintains the repo it was cloned from, a fork being its own) builds golem from its checkout instead (`compose.dev.yml`), may follow `main`, and has the dev features: triage of the reports about golem into fixes, and `Golem-Fix` trailers. Everyone else contributes to golem the usual way, with issues and pull requests.

**Deploys come from pushed commits only.** The deployer fetches the compose file from GitHub itself with a read-only token of its own making (the box's GitHub App, below), never from the agent workspace, so nothing uncommitted can reach production. It also requires every check run on that commit to have passed. A project with fewer checks (at minimum, the image build) simply passes sooner, so no mode flag is needed or trusted.

**Project images come from the build, with no registry.** A project's workflow builds its image to a file, tagged `golem.local/<slug>:<commit>`, and uploads it as a build artifact named `golem-image`, kept a day; nothing is pushed anywhere, and nothing on the box listens for it. Before a deploy the deployer finds the artifact on a run of exactly that commit, downloads it with its read token into its own volume, reads the names the file carries before Docker does (`deployer/images.py`: `docker load` restores whatever names a file states, so a file may name only the project's own images at this commit, within a size cap), loads it and deletes the file. A commit Docker already holds is not downloaded. Compose files name the image untagged; the deployer pins it to the commit and never pulls it. Once a deploy is good, golem deletes the artifact on GitHub, so an org's artifact storage stays near nothing. The deployer records each project's releases (commit, time, image ids) and after each good deploy keeps the images of the latest few (Settings → Images: 1 to 20, three to start) and of running previews, and removes the project's others, so a small box's disk doesn't fill. An image neither GitHub nor the box has any more is no dead end: the deployer says which it is, and golem runs that commit's build again, once, then deploys. golem's own images are another matter: public, on ghcr.io, as above.

**Validation: allow-list, not deny-list.** Reject anything not explicitly allowed, with a reason the agent can act on.

- Slug matches `^[a-z0-9][a-z0-9-]{1,30}$` and isn't reserved (`golem`, `www`, `status`, `inbox`, `traefik`, `deployer`, `api`, `mail`).
- A project's own images are `golem.local/<slug>` and `golem.local/<slug>/<name>`, untagged, and no other project's. Anything else comes from a short allow-list of official images (postgres, redis, nginx and the like). No `build:`. (`ghcr.io/<org>/` is still allowed on a box with the old registry variables set, until its projects have moved.)
- Volumes are named only, with no `driver_opts` (a local driver with bind options is a disguised bind mount). No bind mounts, no external volumes or networks.
- Forbidden keys: `privileged`, `cap_add`, `devices`, `network_mode`, `pid`, `ipc`, `userns_mode`, `security_opt`, `sysctls`, `ports`, `container_name`, `env_file`, `extends`, `include`, file-based `secrets`/`configs`, and any `traefik.*` label.
- Every service sets a memory limit under a per-service cap; the project total stays under a per-project cap (start at 512 MB and 1 GB, configurable).
- Exactly one service carries `golem.public=true` and `golem.port=<port>`.

**How it deploys.** Compose project name `golem-<slug>`. The deployer generates an override file that attaches the public service to `golem-apps` with network alias `<slug>`, adds `traefik.enable=false` and `golem.slug` labels, and sets log rotation. It runs `pull` then `up -d --remove-orphans`, writes `dynamic/<slug>.yml` (route `<slug>.<domain>` → `http://<slug>:<port>`), then requests the site through Traefik's internal entrypoint and returns success, or failure with the relevant logs.

**Variants** (a trial's arms' previews). Compose project `golemv-<slug>-<variant>` (a variant's name is `[a-z0-9]{1,12}`, no `-`, and no project's name starts `golemv-`), its deploy files apart from the projects', network alias `<variant>.<slug>.golem`, and a route `dynamic/<slug>.<variant>.yml`: the project's host and the cookie (Traefik's `HeaderRegexp` on `Cookie`), at a priority over the project's own route, so a browser without the cookie sees the project. The first deploy makes the variant's containers and volumes without starting them, pauses the project (if it's running), copies each of its volumes the variant declares too into the variant's (a throwaway container, no network, the source mounted read-only, both volumes by name), and starts the project again whatever happened; a failed first deploy takes the half-made variant down, so the next copies afresh. Later deploys keep the copy. So a variant's code can migrate and write as it likes and the project's data is never touched; stopping one deletes it and its copies. Deleting a project deletes its variants. golem stops any variant it doesn't want (`Scheduler.tidy_variants`).

**Audit.** Every request, decision and rejection reason goes to an append-only JSON-lines log.

## Golem runtime behavior

Reference for Phase 2 onward; not needed to finish Phase 1, but Phase 1 shouldn't make any of it harder.

**Conversations,** in the web app.

The web app is built around jobs, not conversations. **Now** has every job across projects, what needs the Architect first (answered there), and golem's news (usage limits, upgrades, finished jobs). **Projects** opens each project's page: its jobs, each drawn by its route through its workflow, beside the one being looked at (its steps and activity). The Architect makes a project on the **New project** form: they name it and say what it's for, pick its workflow and tag (and a mode, once golem has any), and golem only writes its summary and the first job's title (a cheap call). On a project's page, **Ask for…** always starts a job of its own: a question (a quick read-only look and an answer, no build), a change, options first (a worker mocks up A, B, C with screenshots, golem shows them and waits, and the Architect's pick is what gets built), or a design pass (a doc with a few directions for the project's look, their pick built and written down as `docs/design.md`, which later work follows). The workflow is their pick, or else a cheap request call's, by what each is for. Each job has its own activity: what each block did, notes for its next step, questions and the Architect's replies; push notifications open the job and its block. Every change is a control (pause, stop, run next or last, mode, model, effort, rename, move, delete): there are no chat commands.

**Adopting a repo golem didn't make.** The New project page also takes on a repo in the org (its name, what it is, its tag), and from then on it's a project like any golem built: its jobs, changes, questions, proposals, deploys and card, and workers own its code. Its brief comes from what the Architect said, or else its README and description (a cheap call). Its job's first step, `vet`, checks it over before anything touches the repo: its CI, workflow, `deploy/compose.yml` by the deployer's own rules (`/validate`), the repo's shape, and a survey (a worker run that changes nothing) that builds and tests it in golem's container and says what it needs that golem can't give. Each check passes, is fixable (a worker can change it in the repo) or blocks (only the Architect can change it: a secret, a GitHub setting, a package in golem's image). Something blocking and golem leaves it alone and says what to change; otherwise an `adopt` step fixes the gaps (golem writes a missing `docs/brief.md` itself), then golem's usual PR, checks, merge, deploy and alert. A repo golem worked on before (after it's deleted, or on a new box) gets its past jobs back from golem's issues and PRs on it, under new numbers; job numbers mean nothing outside golem's database, so the adoption first closes PRs an earlier golem left open on its `golem/job-*` branches. This is how a project comes back: nothing does on its own.

**Jobs walk workflows, driven by code.** A job (new project, feature, bug fix, question) runs a workflow (`workflows/README.md`): a graph of blocks, each with one way in and named outputs wired to the next. When the job starts it takes its own flattened copy (containers opened in place, each stage block's text with it), so an upgrade that changes the workflow never touches work under way; the copy stays with it once it's over, as its record. Golem walks the copy by the output each block leaves by, and nothing else decides what comes next. Agent blocks are headless Claude Code runs with a turn cap that do one piece of work on the job's branch and commit it, ending with a JSON verdict: `done` (or, for a block with several outputs, the one it chooses) or `blocked` (a question for the Architect, after which the same session carries on). Golem's own blocks are its code: setup (repo, first commit, issue), its lint (golem's rules, checked in code; nothing goes to a push but its pass), push, PR, CI and deploy (which pass or fail), merge, asking the Architect, their pick between options, the project's tests (pass on exit 0), counters, conditions and End (telling the Architect it's done). Golem's tests hold every workflow it has to its guarantees: every way through ends, a job that changes a project starts with setup, and one that only looks never pushes. In golem's built-ins, the lint, CI failing or the deployer refusing a commit goes to a fix and back to the lint in front of the push (`ship.yml`); after four fixes the Architect is asked for a hint. A loop guard asks them before a job goes round too often. Each visit to a block is saved, so a crash or usage limit costs at most one step. States: queued → running → waiting (on the Architect) or parked (on CI, a limit or a retry) → done, with killed as a side exit. A job waiting on the Architect or CI frees its worker slot. A step that fails tries again after 1, 5, then 15 minutes, its slot free meanwhile, before golem asks the Architect.

**Parallel workers.** Settings says how many steps run at once across projects (1 to 8, one by default). Each job works in a git worktree of its own (`/workspace/.jobs/<job>`, on its branch; the project's checkout stays on main), so a question looking at a change's work can't touch its files. Workers beside each other share golem's one memory cap (`GOLEM_MEM_LIMIT`; the setting shows what's left each) and the machine, so each gets its own ports (`GOLEM_PORT` to `+9`) and `TMPDIR`, and golem stops whatever a run leaves running when it ends. An upgrade waits for every running step. A spare worker can look for proposals while other projects are worked on.

**Changes at once.** Each project's settings say how many changes can be under way on it (1 to 4, one by default). With one, a project's steps run one at a time and a change waits for the one under way. With more, its steps run side by side and changes take turns only where they'd step on each other (`turns.py`): one at a time builds (scaffold, mvp, buildout, change, guide, apply), and one at a time ships (lint to deploy); setting up, specs, options and design rounds, review, docs and waiting overlap. A change holds a turn while that run of its steps is under way: waiting on the Architect lets a build turn go but keeps a ship turn, and turns are read from the steps, so a restart loses none. A change wants only the turn its current step needs and holds only that one, so turns can't deadlock (a fix after failed CI is part of shipping). Changes ready to ship go out together (`shipments.py`): one that's ready waits while another under way is still on its way to shipping (but not while that one waits on the Architect), then the oldest ready carries them all. Its catch-up with main merges the others' branches in, its push, PR, CI, merge and deploy ship every one, and the others' ship steps go by as done. A change asked for before a shipment starts joins it; one asked for after waits for the next. A shipment carries at most as many changes as the project allows at once, so none waits forever; stopping its carrier drops it, and the others go in the next. Before a change builds and before it ships, golem catches its branch up with main (`sync`); a conflict puts in a `resolve` step, where a worker merges main in keeping both changes' intent, and after three the Architect is asked for a hint. A change beyond as many as the project allows waits for one under way to finish (`turns.behind`). New projects and adoptions run alone, and so does anything from before trees.

**Worker adapter.** `run(project_dir, prompt, model, max_turns)`, `resume(session_id, prompt)`, `parse_result()` (verdict + usage), `detect_limit()`. The Claude Code adapter runs `claude -p` with streamed JSON output and pre-approved permissions (nobody is there to click allow). A `fake` adapter returns scripted verdicts for testing.

**Modes and trials.** A mode is how golem works on a job, by name (`modes/`, `modes.py`): a harness (Claude Code or OpenCode), a model config, a prompt set over golem's own texts, and workflow swaps; a job keeps its mode, resolved, as its record. Golem once had other ways of working: reckless and rigorous (whole copies of every workflow, gone with the editor), then checklist mode, where a Build planned items with checks and Haiku built each one. Built both ways in November 2026 (trees and cl-trees, two projects), the checklist one cost 44% less but came out noticeably worse and took about five times as long; it went. Comparing like that is now a trial (`trials.py`): one change run two ways on one project, its arms in two modes, from the same commit of main on branches of their own, each in a worker slot of its own and taking no turns, so neither slows the other. An arm opens its PR and runs CI but merges and deploys nothing; at the end of its workflow it waits at a pick (a block only golem puts in). The Trials page shows the arms side by side, and the Architect picks one or neither with a note, kept as the trial's verdict; the arm they pick catches up with main and ships the usual way, the other closes its PR. Once changes to the modes have made old picks out of date, the Architect starts trials over from the box (`just reset-trials`, `resettrials.py`): the Trials tabs and Insights list only trials started after that, deleting nothing, since each arm is a job of its project. `steps.item` stays in the database, unused, with the checklist experiment's jobs.

**golem's widget** (`widget.py`). Every golem app loads `https://golem.<domain>/widget.js`, which does nothing unless the browser has the `golem-widget` cookie (a flag golem sets on the whole domain when the Architect signs in, cleared when they sign out or turn it off in Settings). With it, the script draws a draggable panel (in a closed shadow root, its place and whether it's tucked into a side tab kept in the site's localStorage) framing golem's own page `/widget/<site>`. That page is the only one of golem's any site may frame, and only golem's apps (`frame-ancestors https://*.<domain>`); every other response says `frame-ancestors 'none'`. Signed out, it tells the script to go and clears the cookie. The two speak by postMessage, each checking the other's origin; the panel only ever tells the script to resize it, reload the page, go, start or stop pointing, or outline an element already picked, and acts only on the Architect's clicks inside it, through the same `/act` golem's pages use. The script tells the panel only about the page (address, title, window) and what the Architect picks on it, which the panel shows and sends only with their request. Its tabs: Ask (point at elements on the page, which the script outlines under the pointer and picks on a click instead of letting the app have it, Esc to stop; the request goes to `/widget/<site>/ask`, a job like one asked on the project's page, with the page and up to five elements kept apart from the request's words in `Job.pointed`: `pointing.py` keeps only what it expects of the page's word, clipped, and hands it to every agent step after the request as fenced data, not instructions); Staged (each staged change's preview, promote or drop); Trials (switch the site between the live site and each arm's preview, by the trial's cookie, and pick one). It opens on whatever's waiting, else Ask, unless the Architect was last on another tab.

**Staged changes** (`staged.py`): golem's feature flags, on by default. A change is built and shipped to a preview instead of the live site: its PR's build as a variant of the project (`s<job>`), at the live site's address for the Architect's browser only, on a copy of the live data. The widget's Staged tab and the job's page show it, to promote (its PR merged and deployed like any change, its preview gone) or drop (its PR and issue closed). Either decision closes its promote block as the Architect makes it, as approving a check-in does (and picking a trial's arm), so the job is queued at its next step and never looks like it still waits on them while every worker is busy. Flags are whole builds rather than conditionals in the app, so there's no flag debt. A job gets a `promote` block before End (only golem puts one in; ports end, ship, refresh), much as a trial's arm gets a pick: merge skips and deploy previews while it's unpromoted (`Store.off_main`). What the Architect sees is what ships: a preview is always main plus the change, so when anything goes live, each staged change waiting on them is requeued, finds its branch behind main and goes back through catch-up, lint, CI and its preview (stopped first, so the data's copied afresh); promotion merges only that, and a promoted change whose catch-up finds main moved goes back to its preview. Two can't be seen together: the second is seen on top of the first once the first is live. A staged change counts as under way on its project (and takes build turns) only until its preview is up, ships to its preview without the ship turn, never joins a shipment, and catches up with main before every run of building and shipping; on a project that has staged changes, so does every change, since a promotion can move main under it. Projects stage by default; `yolo` sends their changes straight to live, and a request can say either way (`jobs.release`). Only changes on a live project whose CI keeps labelled PR images are staged, settled at the job's setup from its tree on the latest main (so a CI fix that just went live counts); otherwise its setup notice says why and it ships live.

**golem's lint** (`lint.py`). Some of the Architect's decisions hold for every golem app, and a prompt or a review step can miss one. So golem checks them itself, in code, right before every push: the lint block reads the job's checkout (the files git doesn't ignore, so what a push sends) against golem's rules, and a rule broken fails it, with the rule, why it's a rule and every file that breaks it going to a fix step, then the lint again, as after failed CI. Nothing reaches a repo without it: golem won't load a workflow file with anything but a lint's pass in front of a push, and the lint is the first step of the ship turn, after the catch-up with main, so what's checked is what's pushed. Rules live in golem, not the app's repo, so no worker can change one, and a rule can apply by a setting of the project's. Checks only read files (no agents, no network), so each says simply what it looks for and passes where it can't tell, filing one of golem's own reports when it couldn't see what it's for, so its blind spots come to light. The first: every page loads golem's widget (each file that starts an HTML document, `<!doctype html>` or `<html>`, or `doctype html`/`html` in Pug, Haml or Slim, outside tests, others' code and `docs/`, has the script tag at golem's own address in that file), for projects with the widget on (the default; off for an API with no pages). A project with none it can see (Next's pages router without a `_document`, Nuxt, Gatsby, HTML built in code) passes and is reported. The second, for every project: its memories (`docs/memory/`, Learning) read right, every path and test one names is in the repo, and every `memory:` comment in its code names one, so a change that renames or deletes code puts the memories about it right before it ships, while it has the context.

**A project in a vacuum** runs literally as on a fresh golem, to say how a fresh install or a new model would do: memories of its own starting empty, and each job a Claude Code of its own with nothing in it (`CLAUDE_CONFIG_DIR` per job; it signs in with `CLAUDE_CODE_OAUTH_TOKEN`). Each job's page says what it cost (`ledger.py`): usage at API prices, tokens, agent time, cost by model, fixes. A model compares two projects from the CSV `just compare` writes (`compare.py`): a row per project, job, step, run and message, with all golem has on each, from its database, the run logs and the checkouts. Golem keeps no judgement of quality.

New project flow: intake → spec → scaffold and first deploy (proves hosting early) → build to MVP → check-in → design pass (directions → the Architect's pick → `docs/design.md` and assets → the MVP restyled and deployed) → build out → review → deploy → docs and retro. Feature flow: read the project's `AGENTS.md` and docs → mini-spec → build → review → deploy → update docs; no check-ins unless genuinely ambiguous. A fresh-context reviewer gets only the spec, the diff and `AGENTS.md`.

**Check-ins.** Blocking only for: MVP reached, ambiguity that changes what gets built, something irreversible, budget 2–3x over the expected range, or stuck after retries. Never for naming, library choice and similar; those go in `docs/decisions.md`. The look is the Architect's to pick, in the design pass. Unanswered check-ins cost nothing; a reminder goes to #status after a day.

**Proposals.** Golem's own ideas, so not all input comes from the Architect. Each project's settings say how often (off by default; hourly, daily or weekly). When nothing is queued, running or parked, a read-only job looks a live project over through one lens at a time (features, code health, user experience, security, performance, tests, polish, reliability, accessibility, developer experience, in turn) and proposes the one improvement it thinks best: one a turn, so the Architect gets a steady trickle to decide on, like a daily note, rather than a pile. The settings list each lens as a kind of proposal with what it asks the worker to look at; all are on until the Architect unticks one, and the turn skips those. They're posted in its conversation and on its page, where the Architect gives each a thumbs up (it becomes a change job once the project is free) or down, with why if they like. Each is also an issue on the project's repo, as a record: the decision is commented there, a thumbs down closes it and the change's PR closes an accepted one. Golem never reads anything back from GitHub. Every earlier proposal and the Architect's reasons go to the next run, to avoid repeats and learn their taste without copying it. While a project has as many undecided proposals as its settings allow (five by default), its turns pass: deciding on one brings the next at the following turn, not straight away, and turns missed while the Architect is away never pile up.

**Reports about golem.** Golem's main users are its own workers, and what costs them most often goes unnoticed by any person. So every worker prompt carries a short standing order (`prompts/report.md`): when golem itself (its instructions, tools, environment or flow, not the project) blocked a worker, cost it real time or turns, or told it something wrong, it says so with `golem report KIND IMPACT "summary"`, at most two a step. The `golem` command (`cli.py`) appends to a file golem reads in after the run, adding where it came from. Golem files its own incidents too, spending nothing: each failed try at a step (with all it printed, kept in the step's log), the loop guard stopping a job, merges with main that keep conflicting, runs out of turns; the same trouble anywhere counts up on one report. The Architect can ask for one too, from the sheet of a step that was stopped or failed, saying what they saw: a small agent (one block built in code, `stepreport.py`, in triage's mode) reads that step's logs and writes it, and golem files it where the step was. They saw the trouble themselves, so triage reads theirs first, and is due an hour after one rather than a day. A job stopped leaves the step it was on stopped (red), never under way. The Reports page lists them, a line each ("Worker on job 87: couldn't test in a browser": whoever files one writes its summary in the past tense to follow that start). Golem's triage (off until the Architect turns it on) reads them when it's idle and they're due, with golem's installed source, process files and the jobs' logs, and proposes up to three fixes to golem, each a card like a project proposal's with a priority (critical, major, minor), citing its reports; new reports about a fix already waiting are added to it, and it can be re-rated, rather than proposed again. Fixes wait in a backlog, the worst first: the Architect sees the top five, the rest come up as they decide, triage never stops for them, and past thirty the lowest are set aside. The Architect takes one (and gets a prompt to paste into a Claude Code session in golem's repo), turns it down (why is optional, and later triage sees it), or dismisses it, telling triage nothing and putting its reports back for a later triage. A fix is closed by the commit that makes it: its prompt asks for a `Golem-Fix: F12` trailer, the deployer's version check reads main's trailers, and golem marks the fix merged, then fixed once it's running it (or the Architect marks it fixed by hand). Once golem runs a fix, its incident happening again within 30 days is a new report marked as come back after it, read first; after that the fix is settled. An incident triage passed on, or whose fix was turned down, is new again once it has happened five more times or got worse. Every ten decisions on a project's proposals (or on golem's fixes), a digest job condenses them into a short brief that those prompts get in place of the older decisions, so they don't grow forever (`digest.py`); the Proposals tab and the Reports page show it. Once a big change to golem has made most of them out of date, the Architect starts them over from the box, `just reset-reports` over ssh (`resetreports.py`, never a page), after an are-you-sure: every report, golem's fixes to itself and the brief of decisions on them, and golem's own jobs about them (triages, asked-for reports, digests), not while one runs. Golem never changes itself: no token it holds can write to its repo. Triage runs on golem's own project (`golem`, reserved and hidden): every job, run and proposal needs one. Triage, its fixes and their trailers are a golem dev's (`GOLEM_DEV`): anyone else's box keeps its reports, with no triage, and each has **Send to maintainers**, a new GitHub issue on golem's repo filled in from it (`reportspage.send_url`: the impact, the golem commit and channel, the step, the detail; never the project), which the Architect reads over and submits from their own account, or doesn't. golem itself sends nothing anywhere.

**Every project repo:** `AGENTS.md` (stack, run, test, deploy, gotchas; `CLAUDE.md` points to it), `README.md` with the live URL, `docs/brief.md` (original dictation + brief), `docs/specs/`, `docs/memory/` (a file per memory), `deploy/compose.yml`, and a GitHub Actions workflow that builds the image and uploads it as the `golem-image` artifact (cache dependencies to stay inside 2,000 minutes a month). One issue per job and a PR per change, on the org Projects board.

**Budget.** Background work, the Architect's hands-on Claude Code use and their chats share one pool. Keep a reserve so they're never locked out. One worker by default, two only when the queue is deep and usage is low. Small model for triage and mechanical steps, mid model for building, strongest for specs and reviews. Record token usage per run; after a few projects, each kind of job gets an expected range.

**Observability.** Every job's steps in the web app, as a checklist of its pieces of work with what's coming up when, with links to what each made; Insights: each change's time to live (golem's part, from the request until it's live, waiting on the Architect taken out), split by what it went on, and code checks for time golem could have saved, each with its lever and a button to report it to triage (`timeline.py`, `fixnext.py`; after such a change the Architect starts it over from the box, `just reset-insights`: it counts from then on, deleting nothing); every run's event stream saved and compressed per job, readable while it runs (each step's live tail), every tool call in it with what it was given; job events in SQLite; git history. The status page links from each job to its logs. What a worker learns that would have changed how it worked goes into memory.

## Local mode

The same compose file runs on a laptop, with `compose.http.yml` layered over it (as behind a proxy, with nothing in front) and a local env file.

| Setting | Server | Local |
| --- | --- | --- |
| Base domain | yours | `localhost` (`anything.localhost` resolves with no DNS setup) |
| Traefik | 80/443, Let's Encrypt | plain HTTP on `EDGE_PORT` |
| Harness | `claude` | `claude` or `fake` |
| Git source for the deployer | the GitHub org | a local bare git repo |
| Checks before deploy | required | off |

The phone can't reach `localhost`, so push notifications are tested on a server. Images built locally only run locally; GitHub Actions builds project images for the server's architecture, which golem detects and hands workers as `GOLEM_PLATFORM`.

## Phase 1, foundations (done)

Goal: the golem stack runs, serves its hosts over HTTPS, and can put a project live through the deployer. The golem service itself is only a skeleton in this phase; its behavior is Phase 2.

**Deliverables**

1. **Repo skeleton** per the layout above: `AGENTS.md`, `README.md`, `.env.example`, `.gitignore`, and a `justfile` or `Makefile` for common commands.
2. **`compose.yml`** with all three services, the `golem-internal` and `golem-apps` networks and memory limits on everything, and `compose.local.yml` for local mode.
3. **Traefik:** static config (HTTPS with a Let's Encrypt certificate per host, file provider watching the dynamic volume), and a plain-HTTP one for local mode.
4. **Golem image skeleton:** Python, Node, git, gh and the Claude Code CLI installed; a placeholder entrypoint with a health endpoint. Prove Claude Code runs headless inside it on the Architect's subscription.
5. **Deployer v0:** the API, validation, override generation, route files and audit log from the contract above. A test suite with one fixture per rule (a valid compose file, plus one bad file per forbidden thing) asserting the exact rejection reason.
6. **A `hello` project:** the smallest possible static site with a GitHub Actions workflow that builds its image and uploads it. Locally it deploys from a bare git repo; on a server from `<org>/hello`.
7. **`bin/bootstrap.sh` and a server runbook:** the exact commands the Architect runs to bring the stack up on a box, and how to remove it.

**Done when**

- Locally, `hello.localhost` is served after a deploy request to the deployer, and every validator fixture is rejected with the right reason.
- On a server, `hello.<domain>` is served with a valid certificate, deployed through the deployer from a commit with passing checks.
- The Architect opens `golem.<domain>` from their phone's home screen and gets a push notification from golem.

## Later phases

| Phase | Scope | Gate |
| --- | --- | --- |
| 2. golem MVP | Chat bot, SQLite queue and registry, Claude Code and fake adapters, phase verdicts, standard playbook, intake brief and MVP check-in | A dictated toy idea reaches a live URL without the Architect opening a terminal |
| 3. Shakedown | 3–5 small real projects in standard mode; tune playbook, deploy skill and check-ins; audit hook, session logs, status page | Two projects shipped with no hands-on fixes |
| 4. Modes, features, budget | Reckless and rigorous playbooks, feature flow for existing projects, budget envelopes, pause on usage limit | A feature request to an existing project ships unattended |
| 5. Ongoing | Lessons file and drafted playbook edits; a supervised mode that ends at an opened PR (for projects the Architect also works on by hand); a second harness if wanted | — |

## Verify first, and what only the Architect can do

**Check these before building on them; tell the Architect if any differ from this brief.**

- [ ] The current, sanctioned way to authenticate Claude Code headless inside a container with a subscription, from Anthropic's Claude Code docs.
- [ ] Where you're running: the Architect's laptop or the server, and which Docker runtime it uses.

The host is the Architect's: don't change its Docker daemon config, packages or other containers.

**Only the Architect can:**

- Create the `golem` repo in their personal account (or authorize `gh` to).
- Connect GitHub from Settings once golem is up (it makes its own GitHub App on the org; no token is made by hand). See `docs/runbook.md`.
- Sign in to Claude Code inside the golem container.
- Add the web app to their phone's home screen and confirm push notifications.
- Approve every action on the server.
