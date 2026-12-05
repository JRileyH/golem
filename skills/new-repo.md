# Setting up a project repo

Every project repo has the same shape, so any worker can pick it up later.

| File | What |
| --- | --- |
| `AGENTS.md` | Stack, how to run, test and deploy, gotchas. Kept accurate. |
| `CLAUDE.md` | One line: `See AGENTS.md.` |
| `README.md` | Live URL first, then what the project does, in a few lines. |
| `bin/test` | Runs the tests, from a fresh checkout. CI runs it, and so do golem's Test steps. |
| `Dockerfile` | Builds the image, in CI. |
| `deploy/compose.yml` | What the deployer runs (rules in skills/deploy.md). |
| `.github/workflows/build.yml` | Tests, then builds the image and leaves it for the deployer to fetch (a PR's too, with the `preview` label). |
| `docs/brief.md` | The Architect's original request and the brief. |
| `docs/specs/` | Specs: `mvp.md`, then one per bigger change. |
| `docs/memory/` | What workers learn about working on it, and the decisions a later worker would otherwise undo: a file each (skills/memory.md). Starts empty. |
| `docs/design.md` | The design guide, once a design pass has made one (skills/design.md); its rounds in `docs/design/rounds/`. |

golem makes several changes to a project at once and merges each with main as it
goes, so a line every change edits is a conflict every time, and a conflict costs
a worker's step:

- **`AGENTS.md` and `README.md` say how, never how many:** no count of tests,
  files or routes, and no timing a change would update ("1418 tests, about a
  minute"). Take out any you find.
- **A memory is a file of its own** (skills/memory.md), so two changes adding
  memories never touch the same file.

## Stack

Pick the smallest stack that does the job well:

- **Static site** (plain HTML/CSS/JS, or a Vite build) served by `nginx:1.29-alpine`.
  Best for games, tools and anything that can keep state in the browser
  (`localStorage`).
- **Small server** (Node or Python) when it needs shared data or server work.
  SQLite in a named volume before reaching for Postgres.

Whatever you pick, the app listens on `0.0.0.0` on one port, given in
`golem.port`.

Other projects' workers serve on the same machine as you (skills/browser.md), so
dev and test tooling never assumes a port is free: configs take it from `PORT`
when that's set (`Number(process.env.PORT ?? 5173)`), and a Playwright
`webServer` has `reuseExistingServer: !process.env.CI`.

## golem's widget: on every page, always

Every page the app serves to a browser loads golem's widget, last in `<body>`,
with no exceptions:

```html
<script src="<$GOLEM_WIDGET>" defer></script>
```

- **Every page:** `index.html`, every other HTML file, every server-rendered
  layout and template, and error and 404 pages. Put it in the shared layout
  where there is one, so new pages get it without thinking.
- **As it is:** don't wrap it, load it from the bundle, copy the script or change
  its address. It changes with golem, and the apps pick that up by loading it.
- **A Content-Security-Policy,** if the app sets one, allows golem's origin (the
  script's) in `script-src` and `frame-src`.
- **Checked:** golem's lint checks it in code before every push. Each file that
  starts an HTML page (`<!doctype html>` or `<html>`; `doctype html` or `html` in
  Pug, Haml or Slim, with the tag in that syntax) outside tests and `docs/` must
  have that exact tag in the file itself, not in a comment or an include. A file
  without it fails the push until it's fixed. With a framework that writes the
  page itself, give it the document file it allows, so the tag has a place the
  lint sees: `pages/_document.tsx` for Next's pages router, `src/html.js` for
  Gatsby.

It shows the Architect a small golem panel where they're signed in to golem, and
does nothing for anyone else. It's how they view and promote staged changes, and
pick a trial's arm, on the site itself, so a page without it is a page they can't
review.

## bin/test

One executable script that runs all the project's tests, so CI, golem's Test
steps and any worker run them the same way. It installs what the tests need,
runs them, and exits 0 only if they all pass:

```sh
#!/bin/sh
set -e
cd "$(dirname "$0")/.."
npm ci
npm test
```

Make it executable (`chmod +x bin/test`) and keep it working as the tests
change. For a Python project it's `uv run pytest`. A site with nothing to test
still has one: it builds the site (`npm run build`), so a broken build fails.

## Dockerfile

Multi-stage when there's a build step; small runtime image. For a Vite site
(`--platform=$BUILDPLATFORM` runs the build natively in CI; only the final
stage is for the server):

```dockerfile
FROM --platform=$BUILDPLATFORM node:24-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.29-alpine
COPY --from=build /app/dist /usr/share/nginx/html
```

Commit lockfiles (`package-lock.json`, `uv.lock`) so CI builds are reproducible.

## The build workflow

Images are built only in GitHub Actions, for the server's architecture: write
the value of `$GOLEM_PLATFORM` (e.g. `linux/arm64`) in `platforms:`. Run the
tests first, as their own job, so a failing test blocks the image. Free private
repos get 2,000 Actions minutes a month across all projects: keep CI quick and
cache dependencies.

The image is pushed nowhere. The build writes it to a file, named
`golem.local/<repo>:<commit sha>`, and uploads the file as an artifact called
`golem-image`, kept for a day. Before a deploy the deployer downloads that
commit's artifact, checks it, and loads it; golem deletes the artifact once it's
there. The deployer refuses a file that names any other image, so the tag is
exactly that: the repo's name after `golem.local/`, and the commit, with no
second tag such as `latest`. There is no registry to log in to and no
`packages` permission.

Main's commits upload their image; a PR's only when it has the `preview` label
(golem puts it on staged changes and a trial's arms), tagged with the PR's own
commit, so the deployer can run it as a preview at the project's address. Keep
those lines as they are: golem looks for them before it stages a change or asks
for a preview, and without them every change goes straight to live.

```yaml
name: build

on:
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize, reopened, labeled]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-node@v5
        with:
          node-version: 24
          cache: npm
      - run: bin/test

  image:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
        with:
          ref: ${{ github.event.pull_request.head.sha || github.sha }}  # a PR's own commit, as its tag says
      - uses: docker/setup-qemu-action@v3  # the runner is x86; the server may not be
      - uses: docker/setup-buildx-action@v3
      - uses: docker/build-push-action@v6
        env:
          DOCKER_BUILD_RECORD_UPLOAD: false  # no build record kept as an artifact of its own
        with:
          context: .
          platforms: <$GOLEM_PLATFORM>
          tags: golem.local/${{ github.event.repository.name }}:${{ github.event.pull_request.head.sha || github.sha }}
          outputs: type=docker,dest=${{ runner.temp }}/image.tar
          cache-from: type=gha
          cache-to: type=gha,mode=max
      - uses: actions/upload-artifact@v4
        if: github.event_name == 'push' || contains(github.event.pull_request.labels.*.name, 'preview')
        with:
          name: golem-image
          path: ${{ runner.temp }}/image.tar
          retention-days: 1
          compression-level: 0  # an image's layers are compressed already
          if-no-files-found: error
```

For a Python project, swap the setup for `astral-sh/setup-uv@v6`.
If a project needs a second image, add another build step tagged
`golem.local/${{ github.event.repository.name }}/<name>:${{ github.event.pull_request.head.sha || github.sha }}`,
written to a file of its own (`dest=${{ runner.temp }}/<name>.tar`), and list
both files under the one upload's `path:`. The artifact holds only `.tar` files,
each naming only this repo's images at this commit, and may come to 2 GB at most.

## AGENTS.md template

```markdown
# <name>

<one line: what it is>. Live at <$GOLEM_URL>

- **Stack:** ...
- **Run locally:** ...
- **Test:** `bin/test` (how to run one test, and anything the tests need)
- **Deploy:** golem merges to main and deploys the merge commit once the
  `build` workflow passes on it (see golem's deploy skill).
- **Gotchas:** ...
- **Design:** anything visible follows `docs/design.md` (once there is one).
- **golem's widget:** every page served to a browser loads
  `<script src="<$GOLEM_WIDGET>" defer></script>` last in `<body>` (in <where:
  the shared layout, or each HTML file>). Every new page gets it too.
```
