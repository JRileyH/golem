!! IMPORTANT !!
ALways attempt to accomplish your task with approved commands from local settings rather than using things that would prompt user approval to ensure no request for approval is required.

# Working on Golem

Golem turns ideas dictated into its web app into deployed web projects, built by
headless Claude Code workers. `BRIEF.md` is the full design; read it before
changing anything structural.

## The Architect

Golem works for one person: **the Architect**, whoever runs this golem. They
ask for projects and changes from its web app (mostly on their phone), answer
its check-ins, pick between options and trial arms, decide on its proposals,
and own golem's own repo. They decide what gets built and whether it came out
right; workers decide how, and stop to ask only about what matters.

Everything in this repo calls them that: "the Architect" (they/them) in prompts,
skills, workflows, docs, code and comments, never a name. In the database and
the web app's CSS, what they said is `who = 'architect'`. Workers never read
this file, so each standalone prompt in `prompts/` says who the Architect is in
its first lines (`step.md` for every agent block); keep those in step with this.

## Layout

| Path | What |
| --- | --- |
| `compose.yml` | The whole stack for a server: golem, deployer, traefik (owns 80/443 and TLS) |
| `compose.http.yml` | Override when `EDGE_PORT` is set (behind the box's own proxy, or local mode): plain HTTP on `EDGE_PORT` |
| `compose.dev.yml` | Override on a golem dev's box (`GOLEM_DEV=true`) and in local mode: golem built from the checkout, not pulled |
| `.github/workflows/` | `images.yml`: every push to `main` tested, built for amd64 and arm64 and pushed to ghcr.io, then the `edge` branch moved to it. `promote.yml` (`just promote`): an edge commit tagged and branched `stable` |
| `golem/` | Python service, Dockerfile and tests: bot, SQLite queue, scheduler, web app. Also the worker image, with the `golem` command workers run (`cli.py`: `golem report`, `golem deploy`). |
| `deployer/` | Python service, Dockerfile and tests. The only container with the Docker socket. |
| `traefik/` | Traefik static config: `server.yml`, and `http.yml` for `compose.http.yml` |
| `workflows/`, `skills/`, `prompts/` | Process files baked read-only into the golem image: golem's workflows (read from these files: change one here, with its tests), the skills workers read, and the prompts golem fills in |
| `install.sh` | A fresh Linux box to a running golem in one command (`curl … \| sudo bash`): Docker (installed on Ubuntu or Debian, checked elsewhere), the clone, the org checked, bootstrap, up (GitHub itself is connected from Settings afterwards; no token is made by hand) |
| `bin/bootstrap.sh` | Fills in `.env` for the box: secrets, the channel's images, the compose files. Every install and upgrade runs it |
| `docs/` | Runbooks, and `docs/ux/`: the web app's UX book (every page, part and feature by name, and the site map) |

## Rules

- **The deployer's validation is the security boundary.** Allow-list, never
  deny-list. Every rule has a fixture in `deployer/tests/fixtures/` and a test
  asserting its exact rejection reason. A new rule without a test isn't done.
- Never print, log or commit secrets. Secrets live in `.env` (git-ignored);
  document new variables in `.env.example`. The box's GitHub App's key lives in the
  deployer alone, and the tokens made from it are never logged or stored: golem keeps
  them in memory, and the one a run reads is a read-only one in its job's scratch directory.
- golem runs on any box with a public IP. It takes ports 80 and 443 unless
  `EDGE_PORT` puts it behind a reverse proxy the box already has
  (`docs/behind-a-proxy.md`). It assumes nothing about the host beyond Docker, and
  touches only what it made: its own stack, the `golem-*` networks and the
  `golem-<slug>` projects.
- Workers run inside the golem container with no Docker access; the deployer
  is their only way to production. Process files (`workflows/`, `skills/`,
  `prompts/`) are what workers follow: change them as carefully as code.
- Only the Architect can push to the golem repo. Every push to `main` reaches the boxes
  following `edge` once CI has built its images (and golem devs' boxes following `main`
  straight away); `just promote` sends it on to `stable`. Upgrades deploy it to boxes with
  Docker access, so no token golem or a worker holds may ever write to it. The repo is
  public: installing and upgrading golem read it with no token at all.
- **Changing the web app**: read `docs/ux/README.md` first, and place anything new by its
  "Where things go" rules. Update the UX book in the same commit: the page's file in
  `docs/ux/pages/`, `map.md` for a route, the vocabulary or `components.md` for a new name.
  `golem/tests/test_web.py` checks the book's routes and nav against the app.
  Its HTML is in Jinja templates (`golem/golem/templates/`, one per page module): follow
  `templates/README.md` there. CSS and scripts are in `golem/golem/static/`.
- Small steps, one commit each.
- **Making a fix golem's triage proposed** (its prompt from the Reports page names it, F12):
  end the commit that makes it with a `Golem-Fix: F12` trailer. golem reads main's trailers
  to mark the fix merged, then fixed once it's running it.

## Commands

Run `just` to list recipes. The common ones:

```sh
just test        # deployer and golem test suites
just dev         # golem on this laptop at golem.localhost:8700 (password dev): demo data, faked workers, restarts on changes
just up          # build and start the stack
just logs <svc>  # follow a service's logs
just down        # stop the stack (keeps volumes)
just copy        # every word the web app shows, by page and element, in copy.md (demo data, nothing running)
```
