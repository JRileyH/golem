# Server runbook: bring golem up on a box

Any box with Docker and a public IP will do: a VPS, a Raspberry Pi 5, x86 or
ARM. golem takes ports 80 and 443 and gets its own certificates; it touches
nothing else on the box. Already run a reverse proxy on 80 and 443? golem can sit
behind it instead: see [below](#already-running-a-reverse-proxy). The commands
below run on the box, in the directory you clone golem into (`~/golem` here).

Moving golem from another box, or using an org it has used before? Read
[Moving to a new box](#moving-to-a-new-box) first: golem brings that org's
projects back on its first start.

## Already running a reverse proxy?

If a proxy of yours (Caddy, nginx, Traefik...) already holds 80 and 443, on this
box or in front of it, golem sits behind it. Set it up as
[behind-a-proxy.md](behind-a-proxy.md) says, then follow the steps below with
these differences:

- **Step 0:** "nothing else listening on 80 or 443" doesn't apply. The wildcard
  record points at whatever reaches your proxy, and a home router forwards 80 and
  443 to the proxy, not to golem. Let's Encrypt never needs to reach golem: your
  proxy holds a wildcard certificate (DNS challenge), so a CDN proxy in front is
  fine too.
- **Step 2:** set `EDGE_PORT` before the second `bin/bootstrap.sh server`, which
  should then say "front door: plain HTTP on ...".
- **Step 3:** golem's Traefik gets no certificates: skip the `acme` grep and the
  wait. Start or reload your proxy after golem, since a proxy in Docker joins
  `golem-edge`, which golem creates.
- **Step 4:** first check golem answers on `EDGE_PORT` itself ("Checking it" in
  behind-a-proxy.md), then through the proxy. `nothing-here` needs no `-k`: the
  wildcard certificate covers it.
- **Moving to a new box:** projects need no certificates of their own, so DNS
  needn't move before golem starts; the new box's proxy needs the same forwarding.

## 0. Before you start

**The box:** Docker Engine with the compose plugin, on a 64-bit OS (on a Pi,
64-bit Raspberry Pi OS). Nothing else listening on 80 or 443 (or see
[behind-a-proxy.md](behind-a-proxy.md)). golem itself
takes up to about 2.5 GB of memory (`GOLEM_MEM_LIMIT`, 2 GB to start, plus ~400 MB), and each
project up to `DEPLOYER_PROJECT_MEM_CAP_MB` more. golem's own images need ~3 GB
of disk, and each project's images come on top (see [Disk space](#disk-space)).

```sh
docker compose version
free -m
df -h /
```

**DNS:** a wildcard `A` record (and `AAAA`, if the box has IPv6) for
`*.<your domain>` pointing at the box's public IP. If it sits behind a CDN
proxy, make the record DNS-only: Let's Encrypt must reach the box on port 80.
Behind a home router, forward 80 and 443 to it. Check from anywhere:
`python3 -c "import socket; print(socket.gethostbyname('x.<your domain>'))"`.

**A GitHub org** for the project repos (`GITHUB_ORG`): an org, not a personal
account, and one you own (you'll create a GitHub App on it in step 6, from
golem's Settings, in two taps). No token is made by hand: the App is all golem
uses on GitHub, and each project's image comes to the box from its build there,
with no registry to log in to.

golem's own repo is public: installing and upgrading it takes no token.

A box set up before that has up to four old values in `.env`. Two are tokens,
`GOLEM_GITHUB_TOKEN` and `DEPLOYER_GITHUB_TOKEN`: they keep working until you
connect GitHub in Settings; after that nothing reads them. The other two,
`DEPLOYER_REGISTRY_USER` and `DEPLOYER_REGISTRY_TOKEN`, let a project whose
compose file still names `ghcr.io/<org>/<slug>` go on deploying. Move each such
project with one request to it ("build and deploy the way skills/new-repo.md
and skills/deploy.md now say"); once it's live, empty all four in `.env`, run
`docker compose up -d`, and delete the tokens on GitHub. The project's old
package stays on ghcr.io until you delete it on the org's Packages page.

**hello on GitHub (optional, to prove hosting before any job):** `<org>/hello`
has the contents of `examples/hello` on `main`, with `platforms:` in its
workflow set to the box's architecture (`linux/arm64` on a Pi), and its `build`
workflow is green. Note the commit sha. Deploying it (step 5) comes after
connecting GitHub (step 6): the deployer reads the repo, and downloads the
image the build uploaded, with the App. GitHub keeps that image for a day: for
a later deploy, run the build again first (the run's page → Re-run all jobs).

**A Claude Code token:** `claude setup-token` on any machine where you're signed in to
Claude Code (a one-year token for your subscription). Goes in `CLAUDE_CODE_OAUTH_TOKEN`.

## The quick way: install.sh

With step 0 done, on a fresh Linux box:

```sh
curl -fsSL https://raw.githubusercontent.com/JRileyH/golem/stable/install.sh | sudo bash
```

It does steps 1 to 4 below: installs git and Docker if they're missing (on Ubuntu or Debian;
anywhere else, install git, curl, openssl and Docker with its compose plugin first, and start
Docker: it checks, and names what's missing), clones golem's stable
channel into `~/golem` (yours, not root's), asks for the domain, the org and the Claude Code
token (or takes them from the environment: the top of `install.sh` says how), checks the org
with GitHub, runs bootstrap, starts golem, waits for it to be healthy, and checks Claude Code runs
on your token. It makes a web password if you don't give one, and shows it once. Then go on
to step 6. Run it again any time: it keeps what's in `.env` and asks only for what's missing.
`GOLEM_CHANNEL=edge` before `bash` follows edge instead.

The steps it takes, by hand:

## 1. Get the code

```sh
git clone --branch stable https://github.com/JRileyH/golem.git ~/golem
cd ~/golem
```

The branch is the channel the box follows: `stable`, or `edge` for every change to golem as
soon as its images are built (see [Channels](#channels)). A golem dev clones `main` instead
(see [For golem devs](#for-golem-devs)).

## 2. Configure

```sh
bin/bootstrap.sh server     # creates .env, generates the secrets it can
nano .env                   # fill in what it lists: BASE_DOMAIN, GITHUB_ORG,
                            # CLAUDE_CODE_OAUTH_TOKEN, GOLEM_WEB_PASSWORD
bin/bootstrap.sh server     # should end with "ok" and nothing left to fill in
```

Leave `EDGE_PORT` empty unless golem sits behind your own proxy: bootstrap says
which it's set up for ("front door: ...").

`GOLEM_WEB_PASSWORD` has no default and golem won't start without it. Make it
long: signed in, the web app can do everything, deleting projects included.
It can be changed later from Settings → Password; setting a new one here (then `just up`)
replaces that, which is how to reset a forgotten one.

## 3. Build and start

```sh
docker compose up -d --build           # pulls golem's images for this commit (a dev's box builds them)
docker compose ps                      # golem, deployer and traefik up within a minute
docker compose logs traefik | grep -iE 'error|acme'
```

Traefik gets a Let's Encrypt certificate for each host the deployer routes:
`golem.` and `projects.` when the deployer starts, each project on its first
deploy. Allow a minute.

A new install starts with no projects, even on an org golem has used before: it
takes nothing from the org on its own. Adopting brings back the ones you want
(see [Moving to a new box](#moving-to-a-new-box)).

## 4. Verify the stack

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://golem.<your domain>/         # 200
curl -sSk -o /dev/null -w '%{http_code}\n' https://nothing-here.<your domain>/  # 404 (-k: no route, so no certificate)
just claude-check                                                               # "golem ok"
```

(`just` is optional: every recipe in `justfile` is plain `docker compose`.)

## 5. Deploy hello (optional)

After step 6's Connect GitHub: until then the deployer has nothing to read the repo with.

```sh
just deploy hello <sha>       # the sha from step 0
curl -sS https://hello.<your domain>/ | grep '<h1>'
```

A deploy with failing or pending checks is refused with the workflow names; a
compose file that breaks a rule is refused with the rule; a commit whose build
left no image, or whose image GitHub no longer has, is refused saying so.

## 6. The web app, GitHub and push notifications

Open `https://golem.<your domain>` and, under Settings, sign in with
`GOLEM_WEB_PASSWORD` (tick "Keep me signed in").

**Connect GitHub** (Settings → GitHub), signed in to GitHub as an owner of the org:

1. **Connect GitHub** opens GitHub with an App filled in: its name (after your
   domain; change it if GitHub says it's taken) and what it may do. Tap
   **Create GitHub App**.
2. GitHub comes back to golem, which goes straight on to the App's install
   page: pick the org, **All repositories**, **Install**.
3. GitHub comes back to Settings, which says "connected, and installed". If it
   says what the App lacks instead, fix that on GitHub and tap **Check again**.

The App belongs to your org and only it can install it. Its key is kept by the
deployer, in its own volume, and never by golem or its workers: each step of a
job gets a token for its one project's repo that lasts an hour, and agent runs
get one that can only read. Until GitHub is connected, Now says so and nothing
can be built. **Disconnect** has the deployer forget the key; delete the App
itself on GitHub (the org's Settings → Developer settings → GitHub Apps).

On the phone, add golem to the Home Screen (Share, then Add to Home Screen) and
open it from there. Under Settings, "Turn on for this device" and "Send a
test": the phone should show a notification from golem.

If golem rebuilt projects from the org, its news (on top of Now) says which, and
which came back up. Then start a small project with + New project: name it and
say what it's for. Each project gets its own page of jobs. To stop all work
without stopping golem, use "Pause all work" in Settings.

## Channels

A box follows the branch its checkout is on:

| Channel | What it gets |
| --- | --- |
| `stable` | What golem's maintainers have promoted after trying it on edge. The usual. |
| `edge` | Every change to golem's `main`, as soon as it has passed golem's tests and its images are built (a few minutes after the push). |
| `main` | A golem dev's box only (`GOLEM_DEV=true`), building golem itself. |

Each commit on `stable` and `edge` has images on GitHub built for it (amd64 and arm64), and
`bin/bootstrap.sh` names them in `.env`, so the box runs exactly what its checkout says. To
switch channel:

```sh
cd ~/golem
git switch edge             # or stable
bin/bootstrap.sh
docker compose up -d
```

Going from edge back to stable can mean going back to an older golem: wait for stable to
catch up first if edge's changes made anything new (a project's settings, say).

## Updating

**From the web app:** Settings → golem says what's running, on which channel, and what's
new on GitHub's (it checks every 15 minutes; "Check now" checks straight away), and the
Settings tab gets a dot when golem is behind. "Upgrade now" waits for a running step to
finish, then does what's below on the box: a fast-forward of the channel,
`bin/bootstrap.sh`, and `docker compose up -d --build`, which pulls the new images (a dev's
box builds them). If they won't pull or build, nothing changes; if golem or the deployer
doesn't come up healthy within 5 minutes, the previous commit is put back and restarted.
golem says how it went in its own conversation. "Upgrade automatically" does the same
whenever golem is behind and has no work queued or running, and never retries a commit that
failed. After a good upgrade, golem's images from before are deleted.

It needs the checkout on its channel with no local changes or commits of its own, and
`GOLEM_HOST_DIR` (bootstrap sets it: run bootstrap again after moving the checkout).
Whoever maintains golem's repo decides what runs on your box, and with automatic upgrades
on, nobody presses a button first. The repo is public: to read each change before it
runs, leave automatic upgrades off and look at "What's new" (or the commits on GitHub)
before pressing "Upgrade now". To see an upgrade's progress, `docker logs -f golem-upgrade`
while it runs.

**By hand:**

```sh
cd ~/golem
just update                 # or: git pull --ff-only; bin/bootstrap.sh; docker compose up -d --build
docker compose logs --since 2m golem | grep -E 'started|ERROR'   # "started: the web app is at ..."
```

The deployer writes the routes for golem's own hosts (golem. and projects.) when it starts,
so a change to them needs the deployer restarted on its new image too, which
`docker compose up -d --build` does.

## Disk space

What fills a box's disk is images. golem's own two come to ~3 GB, and an upgrade
deletes the ones from before. Each project's image is built by its CI on GitHub
and downloaded when it deploys; the box keeps the images of each project's
latest releases, three to start with, and removes older ones after each deploy.
Settings → Images sets how many (1 to 20) and says about how much disk they
use. A release whose image is gone can still be deployed: golem runs its build
again first.

A download needs room for the image file until Docker has loaded it (the file
is deleted straight after), and a build over `DEPLOYER_IMAGE_MAX_MB` (2048) is
refused. To see where the disk went:

```sh
df -h /
docker system df            # images, containers, volumes
docker image ls | grep golem.local   # every project's kept images
```

`docker image prune` is safe at any time: it removes only images with no name.
With `-a` it also removes the kept images of stopped projects, which then need
their builds run again at their next deploy.

## For golem devs

A golem dev is whoever maintains the golem repo a box was cloned from: golem's own, or a
fork of it, which is its own golem with its own maintainer, channels and images. Everyone
else contributes to golem the usual way, with issues and pull requests.

A dev's box clones `main` (`git clone https://github.com/<owner>/golem.git ~/golem`), and
bootstrap sets `GOLEM_DEV=true` the first time it sees a checkout of `main`. Such a box
builds golem from its checkout (`compose.dev.yml`) rather than pulling images, may follow
`main`, and has golem's dev features: triage of the reports about golem into fixes for its
repo, and `Golem-Fix` trailers marking them made. Upgrading from the web app works the same,
building instead of pulling.

**Images and promotion.** Every push to `main` runs `.github/workflows/images.yml`: the
tests, then golem's two images built for amd64 and arm64 on GitHub's runners, pushed to
`ghcr.io/<owner>/golem` and `golem-deployer` tagged with the commit and `edge`, then the
`edge` branch moved to the commit. A push made while an earlier one is still building
cancels it, so only the latest reaches edge. Once a commit has been on edge long enough,
`just promote` (edge's latest) or `just promote <sha>` (an older commit edge had) runs
`promote.yml`, which tags its images `stable` and fast-forwards the `stable` branch to it:
boxes on stable see it at their next check.

The first time the workflow pushes, GitHub makes the two packages private: in each
package's settings (your profile → Packages), set its visibility to public once, so boxes
can pull without logging in.

A job carries on from its current step when golem comes back: an agent step
that was running starts again; golem's own steps pick up where they were.

## Using golem from an agent session

golem's MCP server lets a Claude Code session (in any repo, on any machine) read golem and ask it for
work. Make a key on golem Settings → Agents: name it for where it's used, and pick what it may do. The
page shows the key once, with the command to run where you use Claude Code:

```sh
claude mcp add --transport http golem https://golem.<domain>/mcp --header "Authorization: Bearer golem_…"
```

Add `--scope user` to have it in every project on that machine. In a session, `/mcp` should list golem as
connected; ask it "what's golem doing?" to check. A key that can only read shows only the tools that read.

- **401**: the key is wrong or was deleted. Make another.
- **A tool says the key can't ask or steer**: change its level on Settings → Agents. Claude Code reads the
  list of tools when it connects, so restart the session (or `/mcp` → reconnect) to see the new ones.
- **An ask is held**: it's under Needs you on Now, and pushed to your devices. Start it, or turn it down.

Delete a key on Settings → Agents and nothing can use it from then on.

## Checking on a job

The web app has three tabs. Home says what needs you, what's being worked on and
when it's next live, and what's up next. Projects lists the conversations; a
project's page (`/p/<slug>`) has its job as a card, with its pieces of work as a
checklist, each opening a sheet that holds what it did with links to the PRs,
commits, CI runs and site, its runs and transcript, or its live tail while it
runs. `/jobs/<n>` shows one job with every step; `/insights` shows how long golem
takes over a change (its time to live, without waiting on you) and what to fix next, each
suggestion with the lever that would fix it and a button to report it to triage; `/reports` (signed in) lists what got in the workers' way
about golem itself, with golem's triage of it and the fixes it proposes; Settings
sets the default model and effort for each kind of step.

When a step of golem's own fails (a merge, a push, a deploy call), all the
failing command printed is in `/var/lib/golem/jobs/<job>/NNN-<step>-errors.log`,
a section per try; the step's page and the chat show the end of it. Signed in, it can skip optional steps, give a step its own model, effort
or context, reorder the queue, pause, stop, and write to golem. Anyone can see
what's under way.

If notifications stop arriving on a device, turn them off and on again in
Settings ("Send a test" checks). Golem's push keys are in its database
(`vapid_private_key` in the `kv` table); if they're ever lost, every device has
to turn notifications on again.

The times shown ahead ("starting ~10:45", "Live ~11:27") are estimates: the
median of how long the last steps of each kind took, run one after another in
queue order. Usage is what Claude Code reports a run would cost at API prices,
the fair weight for how much of the Claude allowance it used.

In a step's transcript or live tail, each line is one thing the worker did,
timed from the start of the run: `→` a tool call (the command or file), `←` its
output (first and last line), `✗` a failed call, `says:` what the worker wrote,
`┆` a subagent's work, and `■` how the run ended. If a step looks stuck, on the
box:

```sh
docker compose top golem                                         # what's running in the container now
docker compose logs --since 1h golem | grep -E 'WARNING|ERROR'    # failed attempts and why
```

A step that failed (killed for memory, say) is tried again by itself, up to 4 tries; its job's
headline says when, and Retry now, on the job's pane, tries it at once. Stop job, on the job's
pane, stops the job. Resume, on a stopped job's pane, puts it back in the queue on the step it was
stopped at: it carries on from what that step committed. What it hadn't committed is gone once
golem tidies the job's tree, moments after the stop.

Workers run the tests for what they changed, and leave the whole suite to CI: a failure only it
finds comes back as a fix step (U48). Insights → Tests in agent steps shows whether they do, and
the memory kills and timeouts. After upgrading to the golem that counts them, read the old runs'
logs again once, so the steps from before count too:

```sh
cd ~/golem
just reglance
```

## Adopting a repo golem didn't make

Golem can take on a repo you made yourself: "Adopt a repo golem didn't make" on
the New project page (the repo, what it is, and its name and tag). From
then on it's a project like any other, and workers own its code.

- **Where it lives:** in `GITHUB_ORG`, named as its slug (lowercase letters,
  digits and hyphens), with a `main` branch, not archived. golem's GitHub App
  is installed for all of the org's repositories, so it reaches this one.
- **What golem checks first** (`golem/golem/adopt.py`): CI on main; a
  Dockerfile; a workflow that tests, then builds the image and uploads it the
  way `skills/new-repo.md` says; `deploy/compose.yml`, by the deployer's own rules;
  the repo's shape (AGENTS.md, CLAUDE.md, a README with the live URL first,
  `docs/`); and a worker run that installs and tests it in golem's container and
  reads it for anything golem can't give: secrets, files on the host, other
  ports, more memory than the caps, a step someone does by hand.
- **What happens:** anything only you can change (those needs, a package golem's
  image lacks, a GitHub setting) and golem leaves it alone and says what to
  change. Gaps a worker can fix, it fixes in a PR, then deploys main, as with any
  change. Its job's activity says which.
- **A repo golem worked on before** (adopted again after it was deleted, or on a
  new box) gets its past jobs back too: golem reads its issues and PRs and lists
  each job it ran there, with its request and what its steps did, under a new
  number. Only golem's own issues count. PRs that an earlier golem left open on
  its `golem/job-*` branches are closed (their commits stay on GitHub), since
  new jobs reuse those branch names.

## Moving to a new box

Nothing needs copying but `.env`. A new install starts empty and takes nothing
from the org on its own: you bring back the projects you want by adopting them.
The rest stay in the org as they are until you do.

1. **Stop the old box** if it still runs (`docker compose down` there). Two
   golems on one org would both work on the same repos.
2. **Point the DNS** (step 0) at the new box.
3. **Set up the new box** from step 0. Copy the old `.env` over before
   `bin/bootstrap.sh server`, or fill in the same values: above all the same
   `GITHUB_ORG`. `BASE_DOMAIN` may change; projects then live under the new
   domain.
4. **Start it** (step 3), **connect GitHub** (step 6) and turn notifications on
   again on each device: neither comes along. The new box makes a GitHub App of
   its own, since the old one's key stayed in the old box's deployer; delete the
   old App on GitHub (the org's Settings → Developer settings → GitHub Apps).
5. **Adopt** each project you want back, on the New project page ("Adopting a
   repo golem didn't make", above). It checks each one over before
   deploying it. If the new box has another architecture (an x86 VPS to a
   Raspberry Pi), the check finds each workflow still building for the old one,
   and a worker fixes it before the deploy. Images don't move either: golem
   runs each project's build again on GitHub and downloads what it made.

What comes back with an adopted project: its code, and its past jobs from its
issues and PRs. What doesn't: activity, notes, run history and cost, proposals,
its settings (a new project's: you pick its tag when you adopt it),
lessons, and any data it kept in its volumes.

## Starting over

Delete, on a project's Settings tab, deletes one project. To delete all of them:

```sh
cd ~/golem
bin/nuke.sh
```

It lists what will go and asks you to type `nuke`. Then it stops golem, deletes
every project the way deleting one does (site, data, checkout, job history, run
logs, activity), every other site the deployer has (`hello` too; redeploy it
with `just deploy hello <sha>` if you want it back), and golem's lessons, and
starts golem again. The stack, golem's news, the reports about golem and its
proposals for itself, and `.env` stay. GitHub repos stay too, until you delete them in your org's
repositories on GitHub (nothing golem holds can). Nothing brings them back on its
own; adopting one brings it back, with its past jobs. If something can't be
deleted it says so; running it again retries.

### Starting reports and triage over

After a big change to golem, most reports about it are out of date and its fixes to itself may
be about things that are gone. To start them over:

```sh
cd ~/golem
just reset-reports
```

It lists what will go and asks you to type `reset`. Then it deletes every report about golem,
golem's fixes to itself (waiting, taken or decided) and what golem learned from your decisions
on them, and golem's own jobs about them (triages, reports you asked for, digests) with their
logs. Triage stays on or off as it was, with its mode; projects, their jobs and proposals aren't
touched. It runs inside the running golem, so golem must be up and upgraded to a version that
has it: pulling the checkout isn't enough, since golem's code is built into its image (upgrade
from Settings, or `just up`). If one of those jobs is under way it says so and deletes nothing:
wait for it, or stop it, and run it again. No page offers this: it's on the box only.

### Starting Insights over

After a change to golem's models, prompts or workflows, what Insights counted before it no
longer says much about how golem works now. To have it count only from now:

```sh
cd ~/golem
just reset-insights
```

It says what Insights would stop counting and asks you to type `reset`. It deletes nothing: every
job keeps its steps, runs, costs and transcripts, and Now's time estimates still learn from them.
Insights just counts from that moment on: its All time window reads "Since" that day, and a window
reaching back past it says so. Its Trials section isn't touched (`just reset-trials`). Like
`just reset-reports`, it runs inside the running golem, which must be upgraded to a version that
has it.

### Starting trials over

After a change to golem's modes (a model, a harness, a prompt set), the trials so far, and which
mode you picked in them, no longer say much about the modes as they are. To list only trials
from now on:

```sh
cd ~/golem
just reset-trials
```

It says how many trials it would put away, with their picks, and asks you to type `reset`. It
deletes nothing: each arm is a job of its project (the one you picked shipped), so the arms keep
their jobs, and each old trial keeps its page, which those jobs link to. From then on a project's
Trials tab and Insights' "Trials: which mode won" list and count only trials started after it.
Modes aren't touched. If a trial still has an arm going (working, waiting on your pick, or
picked and shipping) it says so and changes nothing: pick, stop it or let it ship, and run it
again. It runs inside the running golem, like the other resets.

## Removing golem

```sh
cd ~/golem
docker compose -p golem-<slug> down    # each deployed project (keeps its volumes)
docker compose down                     # the golem stack (keeps volumes: state)
docker network rm golem-apps golem-internal golem-edge 2>/dev/null
```

To remove it entirely, also `docker compose down --volumes` (**deletes golem's
state**; installed again on the same org, it starts empty, and adopting brings
projects back)
and `rm -rf ~/golem`. To roll back just one upgrade, turn automatic upgrades off, then
`git reset --keep <previous commit>`, `bin/bootstrap.sh` and `docker compose up -d --build`;
the next upgrade brings it forward again.
