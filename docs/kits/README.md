# Kits

**Status:** plan, 2026-12-12. Nothing is built. This is the design the Architect and
golem's agents work from, and the guide for making a kit after the first. Change it as
we learn; what we learn goes in `learnings.md`, next to this file.

A **kit** is a framework choice for golem's projects, packaged so that building the
kit's way is the easy path, and building any other way shows. It carries a project's
first commit, the commands that write its routine parts, the map of where everything
goes, the checks that hold its shape, and the docs for the exact versions it pins.

golem decides *how a project is built* from its kit, not from a model's mood on the
day the project started. The agent's job becomes turning what the Architect asked
for into which parts the kit already knows how to make, and writing what's really
new.

## Contents

1. [Why](#why)
2. [Principles](#principles)
3. [Words](#words)
4. [What a kit is: the files](#what-a-kit-is-the-files)
5. [How a project gets a kit](#how-a-project-gets-a-kit)
6. [Generators](#generators)
7. [The map, the stack card and recipes](#the-map-the-stack-card-and-recipes)
8. [Checks](#checks)
9. [Custom code](#custom-code)
10. [Who owns which prompts](#who-owns-which-prompts)
11. [Versions and upgrades](#versions-and-upgrades)
12. [Kit-less projects, and switching kits](#kit-less-projects-and-switching-kits)
13. [The first kit: `rr-app`](#the-first-kit-rr-app)
14. [Making a kit](#making-a-kit)
15. [Comparing kits](#comparing-kits)
16. [Installable kits](#installable-kits)
17. [What changes in golem](#what-changes-in-golem)
18. [Build order](#build-order)
19. [Open questions](#open-questions)

## Why

Today the plan step "chooses the stack" from a paragraph in `skills/new-repo.md`
("the smallest stack that does the job well"), and records why as a memory. Two runs
of the same request can produce two different architectures. That costs more than it
looks:

- **Agents copy what's there.** The strongest guide for how a worker writes feature
  twenty is how features one to three look. A project's first few hundred lines are
  its real prompt, and today they're whatever came out first.
- **Every worker starts fresh.** No worker remembers the last change. Each one works
  out again where routes live, how data is reached and what a page looks like, and
  pays for it in tokens and mistakes. Conventions turn that search into knowing.
- **Parallel changes conflict on central files.** golem builds several changes to a
  project at once and merges each as it goes. In an app where every feature edits
  one `server.py` or one route table, every change is a conflict.
- **Prompts aren't always followed.** A rule in a prompt holds most of the time.
  A rule in code holds every time, and leaves review free for what only review can
  judge: the feature, its logic, its UX.
- **Models remember old APIs.** They write last year's version of a framework with
  confidence. A pinned version with its own docs beats memory and the open web.
- **Redesigns are costly once an app is full of features.** golem itself went from
  pages built in Python strings to Jinja templates (e04a1fd) only after it had grown.
  Changing course isn't the hard part for an agent; the hard part is the half-moved
  state in between, where two patterns live side by side and each worker copies the
  one it read last.

## Principles

1. **The starter is the strongest prompt.** A kit's first commit includes one feature
   built end to end, so the first thing every worker copies is right.
2. **Code owns the shape; the agent owns the meaning.** Generators write the routine
   parts, the same way every time. The agent picks which to run, fills them in, and
   writes what's new.
3. **Checks in code, not in review.** Whatever a kit's shape can say in a check, it
   says in a check. Review is for what code can't judge.
4. **Leaving the kit is allowed, and visible.** Custom code has one place, a reason
   on record, and a count golem watches.
5. **Boring, popular, typed, explicit.** For agents, the best framework has a large
   training corpus, a compiler that catches mistakes, little magic and a stable API.
   The newest one is rarely best.
6. **A kit is a versioned unit.** Kits are named, versioned and installed like any
   package, and tuning one (its prompts too) is kit development. golem is the
   runner; kits are how it decides.
7. **Small.** Four to six generators, a one-screen map. Give an agent twenty
   templates and it picks the wrong one with confidence.
8. **Checks enforce the kit's shape, not one mistake's wording.** A mistake seen once
   goes to the stack card or a recipe. A check is for a pattern that defines the kit
   (golem's own rule: don't overfit checks).

## Words

| Word | Means |
| --- | --- |
| **kit** | A framework choice, packaged: `kits/<key>/` |
| **kit version** | Semver of the kit (not of its framework): `rr-app@1.2.0` |
| **starter** | The files of a project's first commit on a kit |
| **generator** | A named, declarative template the worker runs to make a routine part: `golem kit add form todos.new` |
| **map** | Where each kind of thing goes in a kit's projects, and how to make it |
| **stack card** | The exact versions a kit pins, and their APIs as they are, not as a model remembers them |
| **recipe** | One right way to do something too varied for a generator (auth on a route, uploads, pagination) |
| **guard file** | A file the kit owns: it must match the kit's copy exactly (configs, the build) |
| **project checks** | The kit's checks that live in the project and run in `bin/test` and CI (compiler, linter, tests) |
| **kit rules** | The kit's checks golem runs itself, in its lint, before every push |
| **custom zone** | The one place code that fits nothing in the map goes (`app/custom/`) |
| **off-kit** | Code or dependencies outside the kit's shape: custom zone files, extra packages |
| **`none`** | The kit-less kit: today's way, for adopted repos and anything no kit fits |

## What a kit is: the files

v1 kits live in golem's repo, in `kits/`, baked into the image read-only like
`workflows/` and `skills/`. They hold data and text only: nothing in a kit runs
inside golem.

```
kits/<key>/
  kit.yml               what it is, what it's for, version, pins, generators, guards, rules
  CHANGELOG.md          a section per version; how to move a project from the one before
  starter/              the first commit's files ({{vars}} filled in by golem)
  generators/<name>/
    generator.yml       what it's for, its arguments, the files it writes
    *.tmpl              the files, with {{vars}}
  prompts/
    instructions.md     told to every agent step of a project on this kit: the map, the rules
    stages/<stage>.md   `## <part>` sections replacing golem's codebase parts (see "Who owns which prompts")
    review.md           the kit's review checklist: what its checks can't see
  docs/
    stack.md            the stack card
    recipes/<name>.md   recipes
    upstream/           optional: the framework's own docs, trimmed, at the pinned version
  selftest.yml          what `golem kit selftest` builds to prove the kit (see "Making a kit")
```

### `kit.yml`

Shortened here; `kits/rr-app/kit.yml` is the real one.

```yaml
key: rr-app
name: React Router app
version: 1.0.0
format: 1                     # the kit format golem reads; golem refuses one it doesn't know
language: typescript          # or python: which files, off switches and manifest the kit rules read
about: A web app with a server and a database, server-rendered React.
for: >-                       # read by the plan step when it picks a kit for a request left on Auto
  Web apps with pages and data: accounts, lists, forms, dashboards, anything that
  keeps shared data on a server.

pins:                         # the exact versions; the stack card explains each
  node: "24"
  react-router: 8.5.4
  react: 19.2.7
  # …every direct dependency of the starter

dependencies:                 # packages the kit allows; anything else in package.json is off-kit
  allowed: [date-fns, nanoid]

generators: [page, form, resource, api, component, e2e]

zones:                        # the map, as code: what lives where (kit rules read this)
  - {path: "app/routes/*.tsx", kind: route, test: "tests/routes/{stem}.test.ts"}
  - {path: "app/models/*.server.ts", kind: model, test: "tests/models/{stem}.test.ts"}
  - {path: "app/components/**/*.tsx", kind: component}
  - {path: "app/db/schema/*.ts", kind: table}
  - {path: "app/db/migrations/*/*", kind: migration}
  - {path: "app/lib/**/*.ts", kind: helper}
  - {path: "app/custom/**", kind: custom}
  - {path: "tests/**", kind: test}

guards:                       # files that must match the kit's copy exactly
  - tsconfig.json
  - .oxlintrc.json
  - drizzle.config.ts
  - vite.config.ts
  - react-router.config.ts
  - vitest.config.ts
  - playwright.config.ts
  - Dockerfile
  - bin/test
  - .github/workflows/build.yml
  - app/db/client.server.ts
  - .golem/kit.json

vars:                         # what golem fills into the starter
  slug: the project's slug
  name.json: the name as a JSON string, quotes included (safe in code)
  golem.widget: golem's widget script address
  # …

replaces: [README.md]         # the only files the starter may overwrite in a new repo
```

**Vars** are `{{name}}` with no spaces, and only names `vars` lists: golem refuses a
starter with one it doesn't know. `${{ … }}` is GitHub Actions' own and left alone.
Text that lands in code takes the `.json` form, a JSON string with its quotes, which
is always a valid TypeScript string however the Architect wrote the name. So the
starter keeps the name and summary in one place (`app/lib/site.ts`) and everything
else imports them.

## How a project gets a kit

**The setting.** A project has `kit` and `kit_version`, next to `mode` and the
rest. `kit` is set once, when its starter is laid down, and after that changes only
through a switch-kits job. `kit_version` changes only through an upgrade job (or a
text-only patch, see "Versions and upgrades"). The repo carries a copy in
`.golem/kit.json` (`{"kit": "rr-app", "version": "1.0.0"}`), a guard file, so CI,
workers and anyone reading the repo can see it.

**Picking.** The New project form gets a **Kit** field: **Auto** (the default) or an
installed kit by name. On Auto the plan step picks: it reads each kit's `for` and runs
`golem kit choose <key> --why "<one line>"`. golem accepts only an installed key or
`none`. Picking `none` for a new project tells the Architect why in the step's message,
and records it as a decision memory. Until the static and game kits exist, Auto picks
between `rr-app` and `none`. A plan step that doesn't choose leaves the project on
`none`: the starter block says so and files a report about golem, since that's golem's
text failing. Adopted repos are `none` from the start.

**The starter.** A new golem block, `starter` (golem's own, like `setup`), lays the
kit's starter down as the repo's first commit after the spec: it fills in the vars,
writes `.golem/kit.json`, and runs nothing else. It goes on the job's branch, not main,
so the starter's example migration is the branch's own until it ships, and the skeleton
step can remake it. On `none` it only pins the project. Then the
skeleton step, with the kit's own text for `builds.skeleton`, makes the starter this
project's: its name, its landing page, its first look. Much of `skills/new-repo.md`
(the Dockerfile, the build workflow, `bin/test`, where the widget goes) stops being
prose for a worker to follow and becomes files that are already right.

```yaml
# workflows/web_app.yml, the start
blocks:
  - setup
  - {stage: plan, name: spec, writes: spec, turns: 80, turn: none}   # picks the kit on Auto
  - starter                                                           # new: the kit's first commit
  - {stage: build, name: scaffold, builds: skeleton, turns: 200}      # the kit's skeleton text
  - {use: ship}
  # …as today
```

**Every step after that** gets the kit's `instructions.md` after its workflow's own
text, the kit's parts in place of golem's codebase parts, and, for Review, the kit's
`review.md`. Unlike a mode's texts, a kit's are read when each step runs, not frozen
when the job starts: on Auto the kit is chosen partway through the job's own plan step.
A step before the choice on Auto is told the kits to choose from instead. Each job
records the kit and version it ran on, for Insights.

## Generators

Workers run them with the `golem` command they already use (`golem report`,
`golem memory`):

```sh
golem kit                       # the map, the generators and what each is for
golem kit add form todos.new    # write a generator's files
golem kit docs recipes/accounts # a recipe, the stack card, or upstream docs
golem kit docs stack --kit none # another kit's docs, to read before choosing it
golem kit check                 # golem's kit rules on the checkout, now (the lint runs them anyway)
```

**Declarative.** A generator is a `generator.yml` and templates: arguments in, files
out. No scripts, so a kit from anyone is safe to run, and the same arguments always
give the same files.

```yaml
# kits/rr-app/generators/form/generator.yml
name: form
about: A page with a form that saves something: the route (loader, action, page), its zod schema, its test.
when: The Architect wants people to create or edit something on a page.
args:
  - {name: path, about: "The route, as React Router's flat-routes file name: todos.new, todos.$id.edit"}
  - {name: model, about: "The model it saves through", optional: true}
files:
  - {from: route.tsx.tmpl, to: "app/routes/{{path}}.tsx"}
  - {from: route.test.ts.tmpl, to: "tests/routes/{{path}}.test.ts"}
next: >-
  Fill in each KIT-TODO: the fields (schema, then form), what the action saves, where
  it goes after. Run `bin/test`.
```

- **Templates** are text with `{{vars}}` and case forms (`{{name.pascal}}`,
  `{{name.kebab}}`, `{{name.plural}}`). No loops or logic: a template that needs
  logic is two templates, or a recipe.
- **A file per thing.** Generators write new files and never edit existing ones, so
  two changes making two forms never touch the same file. A kit is built so nothing
  needs a central list (React Router's flat routes, a schema file per table).
- **They make code that compiles.** What the agent fills in is marked
  `KIT-TODO: <what goes here>`, in code that already type-checks and whose test
  already runs. golem's lint fails a push with any `KIT-TODO` left.
- **They never overwrite.** A file that's there already stops the command, which says
  so.
- **Every generator writes the part's test.** So "every route has a test" stays true
  without anyone remembering it, and the kit rule that checks it only catches parts
  made by hand.
- **The output says what's next**: the `next` text, and which recipe to read if
  there is one.

## The map, the stack card and recipes

**The map** is the kit's `zones` as a short table, in `instructions.md`, so it's in
every step's prompt: each kind of thing, where it goes, which generator makes it, which
test goes with it. One screen. It's the first thing to tune when workers put things in
the wrong place.

**The stack card** (`docs/stack.md`) is each pinned version and what's different
about it from what a model is likely to remember, written as plain corrections:

> Imports come from `react-router`, never `@remix-run/*` (Remix 2's packages; Remix 3
> is a different framework). Loader and action types come from `./+types/<route>`.
> Return plain objects from loaders; `data()` only to set a status or headers; there is
> no `json()`. Middleware is always on (v8)…

It's written when the kit is made, and every time a worker gets an API wrong, the
correction goes in it (a patch version).

**Recipes** are the one right way to do things too varied for a generator: protecting
a route, uploads, pagination, sending email, a background task. Each is short, with
code to copy. `instructions.md` lists them by name, and a worker reads the one it needs
with `golem kit docs`.

**Upstream docs**, optional: the framework's own docs at the pinned version, trimmed
to what the kit uses, so a worker that needs more searches them and not the web, where
half of what it finds is for another version.

**Where they live.** Served from golem, not copied into the project's repo: the docs
always match the project's pinned version, a text-only kit update reaches every
project without a commit, and no change ever conflicts on them. The project's
`AGENTS.md` says which kit it's on and that `golem kit` explains it.

## Checks

Two layers, each where it's strongest.

### Project checks: in the repo, run by `bin/test` and CI

They need the project's own tools (the compiler, the linter, the tests), so they live in
the starter and run wherever `bin/test` runs: golem's Test steps, CI, any worker. Their
config files are guard files, so a worker can't loosen them to get past a failure.

- **The compiler, at its strictest.** `strict`, `noUncheckedIndexedAccess`,
  `exactOptionalPropertyTypes`, `noImplicitOverride`, `noFallthroughCasesInSwitch`,
  `verbatimModuleSyntax`.
- **The ways round it, closed.** Under type pressure agents reach for `any`,
  `as unknown as X`, `!` and `@ts-ignore`. The linter bans `any`, non-null
  assertions, type assertions (`as const` allowed) and every `@ts-` comment, with its
  type-aware rules on (no unsafe use of an untyped value). Comments that switch a lint
  rule off are a kit rule's failure (below), so the linter can't be talked out of it.
- **Boundaries**: which kind of file may import which, from the zones, as the linter's
  restricted imports per folder. In `rr-app`: components never import models or the
  database; only models import the database; nothing outside the custom zone reaches
  past its layer.

`rr-app`'s linter is Oxlint, not ESLint: typescript-eslint doesn't run on TypeScript 7
yet (December 2026), and Oxlint's type-aware rules run on TypeScript 7's own checker.
- **Tests**: Vitest for routes, models and components; Playwright for a small set of
  journeys.

### Kit rules: in golem's lint, before every push

Read from `kit.yml` and run in `golem/golem/lint.py` with the rules it has now. They
read files and nothing else, as every lint rule does.

| Rule | Fails when |
| --- | --- |
| **guards** | A guard file differs from the kit's copy (vars filled in) at the project's version |
| **zones** | A file of the app's code is in no zone: "put it where the map says, or in the custom zone" |
| **pairs** | A zone with a `test` has a file without its test (a route by hand with no test) |
| **todos** | A `KIT-TODO` is left |
| **migrations** | A migration folder main already has is changed or deleted |
| **no off switches** | A comment turns a lint rule or the type checker off (TypeScript: `oxlint-disable`, `eslint-disable`, `@ts-`; Python: `# noqa`, `# type: ignore`, `# ty: ignore`) |
| **custom** | A file in the custom zone is in no decision memory's `paths` |
| **pins** | A pinned package's version in the manifest (`package.json`, or `pyproject.toml`'s `name==x`) differs from the kit's (versions move only by upgrading the kit) |

What differs by language (`kit.yml`'s `language`, `kitrules.PROFILES`) is only which
files count as code, which comments are off switches, and which manifest the pins are
read from. The why each rule gives the fix step is golem's, in words for any kit; a kit
says it in its own commands and files with `prompts/rules.md`, a `## <rule key>` section
each (`## kit-pins`: "then `uv lock`"), refused for a rule golem doesn't have.

Extra packages aren't a failure: they're off-kit, counted (see below), and each needs
a decision memory saying why.

The lint's failure goes to the fix step with the rule's why, as now. What the checks
cover, the Review step doesn't look for. The kit's `review.md` lists only what code
can't see ("an action checks who's asking before it changes anything"), so review
spends its turns on the feature.

## Custom code

Some things fit nothing in the map, and pretending they do is worse than saying so.

- **It goes in `app/custom/`**, any shape inside. Anything may import from it.
- **Each file there is covered by a decision memory** (`docs/memory/`, its `paths`
  naming the file or a glob): why it couldn't be done the kit's way. golem's existing
  memory machinery keeps those true.
- **golem counts it.** Each project shows its off-kit share (custom zone lines over
  app lines) and its extra packages on its page. A share that keeps rising, or the
  same kind of custom code in several projects, is a report to triage: the kit is
  missing a generator or a recipe. That's how projects teach a kit what to add next.

## Who owns which prompts

golem's texts today mix two things: how golem works (spec, plan, review, care levels,
messages) and how a project's code is built (`skills/new-repo.md`'s stack, the
skeleton step's first lines). Kits take the second.

| Owner | Owns | Changes by |
| --- | --- | --- |
| **golem** | Process: every stage's text, care levels, messages, contracts every project keeps (widget, `bin/test`, deploy rules) | golem's own changes |
| **Kit** | Codebase: the map, generators, the stack card, recipes, its review checklist, and the parts of stage texts that are about the code (`builds.skeleton`, `makes.restyle`) | Kit versions |
| **Mode** | How hard and on what: harness, models, effort, and process-only prompt changes | Modes |

- `stages/stages.yml` marks each part `process` or `codebase`. A kit may replace only
  codebase parts, a mode's prompt set only process parts; golem refuses either loading
  a part it doesn't own.
- The order: golem's text, then the kit's parts and `instructions.md`, then the mode's
  process parts.
- The codebase text golem has now becomes the `none` kit's: `new-repo.md`'s Stack
  section and the skeleton step's first step move into `kits/none/`.
- If a weaker model needs simpler kit text, that's tuning the kit, not a mode.

## Versions and upgrades

A kit's version is semver, of the kit:

- **Patch** (`1.0.0` → `1.0.1`): the kit's text (`prompts/`, `docs/`), its
  generators, and its own files (guards) where what passes doesn't change: a fix to
  `bin/test`, a config comment, `.golem/kit.json`. Nothing a project owns changes.
  At the start of a project's next job, golem rewrites the guards to the newest patch
  on the job's branch (`Scheduler.kit_patch`), so it ships with the job; the version is
  read from the checkout's `.golem/kit.json`, so a patch whose job never shipped is
  applied again by the next. Each job records the kit and version it ran on.
- **Minor and major**: anything that changes what's in a repo or what passes: the
  starter's other files, a guard that checks more, the kit rules, pins. Minor when on-kit code
  needs no change to pass; major when it does (a framework's own major, a new rule).
  These reach a project only through an **upgrade kit** job.

**The upgrade kit job** (a workflow, `kit_upgrade.yml`, started from the project's
page when its kit has a newer version, or proposed by golem):

1. golem rewrites the guard files and `.golem/kit.json` to the new version, in code.
2. An agent step follows the `CHANGELOG.md` sections between the two versions: each
   says what changed and how to move code across, with any codemod commands to run.
3. Test, lint (with the new version's rules), review against the changelog, ship,
   staged so the Architect can try it first.

React Router now has a major every year (v8 in June 2026), with future flags that
switch on the next major's behaviour early. That fits: a kit minor turns on a flag
and moves code across; the kit's next major is then small. The first real upgrade
(React Router 9, around mid-2027) is this job's real test.

## Kit-less projects, and switching kits

**`none`** is a kit with no starter, generators, zones or guards: its text is what
golem says today. Adopted repos are `none` by default, and any project can start on it.
Every golem contract (the widget, `bin/test`, the build workflow, deploy rules, golem's
own lint rules) holds for it as for any kit.

**Switching kits** is one job type for every pair, `none` → `rr-app` included (the
"convert to kit" the Architect asked for). It's a rebuild, and a rebuild's risk is
quietly losing what the app did, so it pins behaviour down first:

1. **Record.** An agent writes Playwright checks of what the app does now, run against
   the live site, into `tests/behavior/`, with the Architect's check-in on the list
   ("these are the things it does; anything missing?"). It also writes down the data
   the app keeps, and how it maps to the new schema.
2. **Rebuild** on a fresh branch from the new kit's starter, feature by feature, with
   the generators, each feature's behaviour checks passing before the next.
3. **Move the data**, by a one-off script the job writes and runs at deploy.
4. **Stage it**, always, never YOLO: the Architect tries the rebuilt app in the
   preview and promotes it.

The project's `kit` changes when it's promoted. It's the costliest job golem would run,
so it states its plan and size and waits for a go before step 2.

## The first kit: `rr-app`

A web app with a server, a database, and accounts when it needs them: what most of
golem's projects are. Static sites and games stay on `none` until their own kits
(after this one teaches us what a kit is).

### The stack, and why

| Part | Choice | Why, for agents |
| --- | --- | --- |
| Language | TypeScript 7, strictest settings | The compiler reviews every edit; types flow from database to page; the native compiler is fast enough to run on every edit |
| Framework | React Router 8, framework mode | The most training data of any web UI (React); loaders and actions are plain functions of a `Request`, easy to test; generated route types carry a loader's data into its page; `href()` checks links; future flags make upgrades steps, not rewrites |
| Routes | Flat routes (`@react-router/fs-routes`) | A file per URL, no central route table, so parallel changes don't conflict |
| Database | SQLite in the `data` volume, through Node's built-in `node:sqlite`; Drizzle ORM 1.0 | One file, one volume, no service to run, no native module to build for arm64; Drizzle's schema is TypeScript, a file per table; 1.0's migrations have no journal (see "Migrations") |
| Validation | zod 4 | One schema checks a form on the server and types it |
| Styles | Tailwind 4, the kit's own small set of UI parts | Styles where they're used, nothing to name; the design pass sets the theme in one file |
| Tests | Vitest, Testing Library, Playwright | Unit tests call loaders and actions directly; Playwright is already in every worker |
| Lint | Oxlint, type-aware | Closes the compiler's escape hatches; holds the layers; runs on TypeScript 7 (typescript-eslint doesn't yet) |
| Accounts | The kit's own code (sessions in SQLite, `node:crypto` scrypt), from the `auth` generator and its recipe | No auth library's churn; the code is in the repo where a worker can read it. The cookie holds a random id and the database only its hash, so there's no session secret to keep |

**Why not the others.** The comparison is for agents, not for people's taste:

- **Hono with htmx:** small and explicit, but htmx's attributes are strings the
  compiler never checks, so the link between page and server (the place most bugs
  are) has no types. That's the reason for TypeScript, given up.
- **Next.js:** lots of training data, but the most magic (server and client
  components, caching rules that changed across versions), and the most churn in what
  models remember.
- **SvelteKit:** good types, but less training data, and Svelte 5's runes changed
  how it's written, so models mix the two.
- **TanStack Start:** the best types of all, but young: little training data, and
  still moving.

The costs we take on: React Router's yearly majors (the upgrade job's work), the
server/client split (`.server.ts` files; the build refuses a server module in the
browser), hydration mistakes, and models confusing it with Remix (the stack card's
first lines).

### Layout

```
app/
  root.tsx                    the document: <html>, the nav, golem's widget last in <body>, the error page
  routes/                     a file per URL (flat routes): loader, action, page
    _index.tsx
    todos._index.tsx          /todos
    todos.$id.tsx             /todos/:id
    api.todos.ts              a resource route: JSON, no page
    healthz.ts                for the compose healthcheck
  components/
    ui/                       the kit's UI parts: Button, Field, Input, Card, Dialog, Table…
    <feature>/                a feature's own components
  models/<name>.server.ts     one table's reading and writing, and the zod schemas for what it accepts:
                              the only code that touches the database
  db/
    schema/<name>.ts          a Drizzle table per file
    migrations/<stamp>_<name>/  a migration each (drizzle-kit's)
    client.server.ts          the connection; brings the database up to date on start (guard)
  auth/                       accounts, when the project has them (from the recipe)
  lib/                        plain helpers, no I/O; site.ts holds the project's name and summary
  styles/theme.css            Tailwind's theme: the design pass's tokens
  custom/                     the custom zone
scripts/db-remake.ts          this branch's migrations made again on top of main's (guard)
tests/
  support/args.ts             what React Router passes a loader or action, for tests (guard)
  routes/<route>.test.ts      a route's loader and action, by calling them
  models/<name>.test.ts       against a fresh in-memory database
  components/…                where a component has behaviour of its own
  e2e/*.spec.ts               a few journeys, in a real browser
docs/                         golem's usual: brief, specs, memory, design
```

The starter has one feature done this way end to end (a small list of notes: table,
model, a list page, a form, their tests, one journey), so the first thing every worker
copies is right. The starter commit goes on the new project's first job branch, not
main, so its notes migration is that branch's own until it ships. The skeleton step
turns the notes into the project's first real kind of thing in the same shape (or
deletes them), and `db:remake` swaps the notes migration for the project's own. No
project ever ships a notes table it doesn't need.

### Generators

| Generator | Makes | For |
| --- | --- | --- |
| `page <route>` | A route with a loader and a page, its test | Showing something |
| `form <route>` | A route with an action, a zod schema and a form, its test | Making or changing something on a page |
| `resource <one> <many> [--pages]` | A table, its model (list, get, create, update, delete, and its zod schema), the model's test; `--pages` adds its list, new, detail and edit routes, their tests, and a list item component | A new kind of thing the app keeps |
| `api <route>` | A resource route (JSON in and out, a zod schema), its test | Webhooks, endpoints for scripts |
| `component <feature> <Name>` | A component and its test (rendered to markup) | A part of a page used in more than one place |
| `e2e <name>` | A Playwright journey | A path through the app that must keep working |
| `auth` | `users` and `sessions` tables and models, scrypt password hashing, the session cookie, `/signup`, `/login`, `/logout`, all with tests; `recipes/accounts` wires it into the nav and owned data | The app needs to know who's using it |

A generator can't run `drizzle-kit`, so `resource`'s `next` says to make the migration
(`npm run db:generate -- --name <many>`). The edit page is `<many>.$id_.edit`: the
trailing `_` stops it nesting inside the detail page's layout. Plural forms are
arguments, not English rules: `resource person people`.

### Migrations

Schema changes are the one place parallel changes really collide, so the kit leans on
three things:

1. **No central file.** Drizzle 1.0 keeps each migration in a folder of its own,
   named by a UTC timestamp and a name, with its SQL and a snapshot of the schema after
   it, each snapshot naming the one it follows. There's no journal. Two changes adding a
   migration each add a folder each, and git merges them without a conflict.
2. **Any order.** The migrator applies every migration a database hasn't had, by
   folder name, whatever its timestamp. A change made earlier but shipped later still
   runs.
3. **Your own, thrown away and made again.** A migration that's on main is never
   edited. One that's only on your branch is yours to delete and make again, and
   that's the fix for a clash: after catching up with main, `npm run db:remake` deletes
   the branch's own migrations (the folders main doesn't have) and runs
   `drizzle-kit generate` once on top of main's, so the branch ends with one
   migration, after main's last. `drizzle-kit check` in `bin/test` fails a branch
   whose migrations clash with main's (two changes altering one column), and its
   message says to run `db:remake`.

Only one job deploys at a time, so main's migrations are always one line. The kit rule
**migrations** fails a push that edits a migration folder main already has.

### Running it

- **`bin/test`** (guard): `npm ci`, generate route types, the compiler, Oxlint,
  `drizzle-kit check`, Vitest, the build, then the Playwright journeys against the
  built app. CI runs the same.
- **The image** (guard Dockerfile): built on the build platform, run on
  `node:24-slim`; migrations at start, then the server, on `PORT`. 256 MB.
- **`deploy/compose.yml`**: the one service, `data:/app/data` for the database,
  a healthcheck on `/healthz`.
- **Secrets**: compose files can't hold them (the deployer refuses `env_file` and
  `secrets`), so the server makes its session secret on first start and keeps it in
  `/app/data`.
- **golem's widget**: in `root.tsx`, the document every page shares, as
  `<script src="{{golem.widget}}" defer></script>` (valid JSX, and the exact tag
  golem's lint looks for).

## The second kit: `fastapi-app`

Built 2026-12-13. The Architect's live test switched mimic (a Python app) to `rr-app`:
a new language, framework, storage and set of libraries in one job, which is the
hardest conversion there is, and the rebuilt app came out with broken things. A Python
kit makes the fair test: same language, same libraries, the kit's shape. It's a kit in
its own right, not mimic's stack kept: every choice stands for any new app where
Python's libraries are the point (documents, images, data, ML, existing Python code).

- **The stack:** Python 3.13 with uv; FastAPI with sync routes; pydantic 2 and
  pydantic-settings; SQLite through SQLAlchemy 2.1 with Alembic, migrated at start;
  Jinja templates with htmx 2 (vendored, no JS build), UI macros over a tokens
  stylesheet; ruff and ty at their strict settings; pytest with xdist, pytest-playwright
  for journeys and behaviour checks.
- **Safe by default, for every app on it:** cross-site changes refused; scrypt bounded to
  two hashes at once; `__Host-` session cookies; an account waits after ten wrong
  passwords; no framing by other sites; request bodies capped (`max_body_mb`).
- **The layers are import rules:** a `ruff.toml` in `app/routes/`, `app/models/`,
  `app/domain/` and `app/workers/` (each a guard) bans what that folder mustn't import.
- **Built in:** `app/main.py` finds every router in `app/routes/` and every worker in
  `app/workers/` (a thread from start to stop), refuses cross-site changes by
  `Origin`/`Sec-Fetch-Site`, sets safe headers, renders error pages, and serves
  `/healthz`; `app/web.py` gives every route `render` (the part alone to htmx, with a 200),
  `redirect`, `check` (a form as a pydantic model, or each field's error) and
  `FormFields`.
- **Migrations:** `bin/db-migration <what>` autogenerates against a scratch database at
  the latest migration; `bin/test` fails on two heads (a clash with main) and on a table
  changed without its migration (`alembic check`); `bin/db-remake` moves this branch's on
  top of main's as they are, so hand-written ones (a data import) survive. Proven on two branches that each added a
  table.
- **System packages** go in `deploy/apt-packages`: the image installs them, and so does
  `bin/test` in CI, so WeasyPrint's Pango is there wherever the tests run.
- **The same generators as `rr-app`** (api, auth, component, e2e, form, page,
  resource) and six recipes: accounts, pagination, uploads, background work,
  documents (WeasyPrint, Pillow), and importing an old app's data once, as a migration.

## Making a kit

What a kit needs before projects use it, and how to make the next one. This section
is the checklist; `rr-app` is the worked example.

### Done means

1. **Starter** that passes its own `bin/test` and golem's lint, with one feature built
   end to end.
2. **Generators** for the routine parts (four to six), each writing its test.
3. **Zones** covering every file a project should have, a test for each kind that needs
   one.
4. **Project checks** at their strictest, their configs guard files.
5. **`instructions.md`**: the map, the generators, the recipes by name, the rules, on
   one screen.
6. **Stack card**, written by asking a model to build with the pinned versions and
   correcting every API it gets wrong.
7. **Recipes** for what projects of its kind usually need.
8. **Codebase parts** for the stages that need them (at least `builds.skeleton`), and
   `review.md`.
9. **`golem kit selftest` passes** (below).
10. **A bench run** against `none` (see "Comparing kits"), its results in
    `learnings.md`.

### `golem kit selftest <key> [--into <dir>]`

Proves a kit, in a scratch directory, with nothing from any project:

1. Reads `kit.yml` and every generator against the format, and refuses what golem
   doesn't know: a guard file the starter doesn't have, a starter file in no zone, a
   template var no argument gives, a `selftest.yml` run that doesn't parse.
2. Lays down the starter with sample vars (a name with quotes in it), committed as main.
3. Runs each generator `selftest.yml` lists, then golem's lint: every kit rule passes
   but `KIT-TODO`s, which the generators leave on purpose.
4. Runs `selftest.yml`'s `then` commands (installing, making the generated table's
   migration), then the starter's `bin/test`: what every generator wrote compiles,
   lints and passes its tests before anyone fills it in.

It runs in golem's CI (`images.yml`'s `kits` job) for every kit with a starter, and the
images aren't built until it passes, so a kit can't ship broken.

### Tuning a kit

Most kit work after the first version is tuning from what workers do. Where it goes
depends on how often a mistake recurs:

- **A worker got an API wrong:** the stack card (patch).
- **Workers keep building something by hand:** a recipe, then a generator if it's
  routine (minor).
- **Workers put things in the wrong place:** the map's wording first; a zone if the
  shape is right but unchecked (minor).
- **A mistake that breaks the shape and slips past review:** a check (minor or major).

Each change records what we saw and what we changed in `learnings.md`.

## Comparing kits

Not a golem feature yet: the Architect builds the same app on two kits and looks. To
make that a fair look, a fixed script:

- **A brief and six to eight changes** after it, chosen to grow the app the way real
  projects grow (a new kind of thing, a form, accounts, a page that joins two tables,
  a change to something early). Kept in `kits/bench/`, the same for every kit.
- **Run on each kit** (and `none`), each change as a request on its project, in the
  same mode.
- **Measured per change**: tokens, time, merge conflicts, fix loops (tests, lint, CI),
  off-kit share, and the Architect's read of the result. golem records most of this
  per job already; the kit and version on each job make them easy to group.
- **The read is the curve, not the MVP.** The claim is that a kit makes the tenth
  change cheaper. If the curves haven't split by change six, the kit isn't earning
  its keep yet.

## Installable kits

Built 2026-12-12 (K7), ahead of a second built-in kit, so the format had to hold up on
its own:

- **Installed from a git repo at a tag**, pinned by commit, into golem's state folder
  (`<state dir>/kits`, Settings → Kits), next to the built-in ones, with
  `.source.json` saying repo, tag and commit. Checked as strictly as golem's own before
  anything's replaced. An installed kit can't take a built-in's key. Installing the
  same key again is how it gets a new version; nothing updates by itself. A project on
  it then gets a patch by itself and a minor or major by an upgrade job, as with
  golem's own.
- **Data, not code, to golem.** No kit content runs inside golem. What a kit's code
  does, it does in a project's repo, built in CI and run by the deployer, under the
  same rules as any project. Migration commands run in a worker, as any worker
  command does. But a kit's texts go into every agent step on a project built on it:
  install a kit you'd trust to instruct the workers on your projects.
- **What installing shows**: its `about`, `for`, pins, dependencies, and its changelog,
  for the Architect to read before saying yes.
- Kit authors then publish versions ("the new Svelte kit fixed X"), and the
  bench script is how anyone compares one kit with another.

## What changes in golem

| Where | Change |
| --- | --- |
| `kits/` | New: the kit format, `none`, `rr-app`, `bench/` |
| `golem/golem/kits.py` | New: reads and validates kits (strict, as `modes.py` is), fills in starters, runs generators, serves docs |
| `golem/golem/cli.py` | `golem kit` (map), `choose`, `add`, `docs`, `check`, `selftest` |
| `golem/golem/store.py` | `Project.kit`, `Project.kit_version` |
| `golem/golem/lint.py`, `kitrules.py` | The kit rules: guards, zones, pairs, todos, custom, pins; by the kit's language, in the kit's words where it gives them |
| `golem/golem/stages.py`, `stages/stages.yml` | Parts marked process or codebase; kit parts layered in |
| `golem/golem/modes.py` | Prompt sets limited to process parts |
| `workflows/` | `starter` block in `web_app.yml`; new `kit_upgrade.yml`, `kit_switch.yml` |
| `workflows/stages/plan.md` | "Choose the stack" becomes "pick the kit" on Auto |
| `skills/new-repo.md` | Its stack-specific text moves to `kits/none/`; it keeps what every project must have |
| Web app | Kit field on the New project form; kit and version, off-kit share and upgrade on a project's page; Settings → Kits. Placed by `docs/ux/`'s rules, the book updated with it |
| Insights | Each job's kit and version; per-change cost by kit (built 2026-12-12: Usage shows a typical change's cost by kit once there's more than one) |

## Build order

Built straight through, K0 to K7, then one full test of the whole thing: a real app
built on a kit by golem's workers, then a read of every worker's log and of the code it
made (the Architect's call, 2026-12-12). Cost per change isn't the bar: a kit's case is
the code staying one shape, checked, as it grows. Only if a kit project turns out
extraordinarily more expensive than kit-less do we stop and work out why.

| Step | What | Done when |
| --- | --- | --- |
| **K0** | `rr-app` starter by hand, as a template repo: the stack, its project checks, the example feature, Dockerfile, build workflow; the stack card's first draft | It passes `bin/test`, CI builds the image, the deployer runs it, the widget shows. **Local half done 2026-12-12** (`kits/rr-app/`, 0.1.0): `bin/test` green from a clean filled-in copy, image runs at 37 MB and keeps its data, amd64 build from arm64 loads, golem's lint passes. CI, deployer and widget on a real box still to do |
| **K1** | Kits in golem, the least that works: `kits/`, `kit.yml`, `none`, `Project.kit`, the `starter` block, `golem kit choose`, `instructions.md` in prompts | A new project on Auto gets `rr-app`'s starter and the map in every step. **Built 2026-12-12**, tested with golem's fakes: `kits.py`, the `starter` block, `golem kit` (map, `list`, `choose`, `docs`), the Kit field, `stages.yml`'s `codebase` (only `builds.skeleton` so far: K4 marks the rest). The final test proves it on a real box |
| **K2** | Generators and `golem kit add`; `golem kit selftest` | Workers use them unprompted in the bench's changes. **Generators and `golem kit add` built 2026-12-12**: all six of `rr-app`'s, run together on a fresh starter, pass its whole `bin/test` (types, lint, 25 tests, build, journeys). `selftest` comes with K3, since it runs the kit rules |
| **K3** | Kit rules in the lint: guards, zones, pairs, todos, custom, pins | A worker loosening `tsconfig.json` is stopped before push. **Built 2026-12-12** (`kitrules.py`, all eight rules, with `golem kit selftest` and its CI job); on a fresh starter with every generator run, only the generators' `KIT-TODO`s fail, as they should |
| **K4** | Process and codebase parts: `stages.yml`, layering, `none` takes `new-repo.md`'s stack text, mode sets limited | golden composed prompts show the split. **Built 2026-12-12:** codebase parts are `builds.skeleton`, `builds.everything` and `makes.restyle`, with rr-app's text for each; a mode's prompt set that changes one is refused; the kit's `review.md` goes into review steps; the kit-less stack text is `golem kit docs stack --kit none`; the `auth` generator and four recipes (accounts, pagination, uploads, background work), their code proven in a sandbox: typecheck, lint, tests and journeys |
| **K5** | Upgrade kit job, tested with a kit minor that turns on a React Router future flag | A project moves versions with its tests passing, staged. **Built 2026-12-12** with golem's fakes: the `kit-upgrade` block, `kit_upgrade.yml` (always staged), `builds: upgrade`, `golem kit changes --since`, Project settings → Kit with Upgrade. The real test is the first real minor (React Router 9's flags): the final test can't prove it, as there's no newer rr-app to move to |
| **K6** | Switch kits job, tested on a `none` project | A `none` app rebuilt on `rr-app`, its behaviour checks passing. **Built 2026-12-12** with golem's fakes: `kit_switch.yml` (record, the Architect's go, `kit-switch`, rebuild, review, staged), `on_kit`, the project moving on merge, Project settings → Switch kits; rr-app's Playwright runs `tests/behavior/` and takes `BASE_URL`. A real switch is a candidate for the final test |
| **K7** | Installable kits | A kit installed from a repo, at a tag. **Built 2026-12-12**: `kits.install`/`remove`, the loader reading golem's and installed kits, `GOLEM_KITS` as a list for workers, golem Settings → Kits and a Kit page; tested with local repos |
| **K8** | A second kit, in Python: `fastapi-app` | Its starter, generators and recipes pass `bin/test`; kit rules read Python. **Built 2026-12-13:** `kit.yml`'s `language` and `prompts/rules.md` in golem; the kit's selftest (47 tests and 2 journeys on every generator's code), every recipe's code (64 tests, CI's path), a migration clash moved on top of main's with a hand-written migration in it, and the image (non-root, migrates at start, a PDF inside it); then an independent review's findings fixed (below, and in `learnings.md`) |
| **Final test** | The bench (`kits/bench/`) on a real box: its brief from the New project form on **Auto**, then its eight changes; every worker's log and the code read after | What it shows goes in `learnings.md`, and what to tune next |

The web app's parts (Kit field, project page, Settings → Kits) come with the step that
needs each.

### What only the final test can prove

golem's tests run every kit step with fakes, and each kit's code ran in a sandbox
(`golem kit selftest`, the recipes). These need real workers, GitHub, CI and the
deployer:

- **Choosing:** a real plan step on Auto runs `golem kit choose` and picks `rr-app`
  for the bench's brief, and the `starter` block lays it down.
- **The starter ships:** its first commit passes the project's CI (`bin/test`, the
  image build for the box's platform) and the deployer runs it: `/healthz`, the data
  volume, the widget on every page.
- **Workers keep to the kit unprompted:** `golem kit add` for new parts, KIT-TODOs
  filled, files where the map puts them, the lint's kit rules passing first time or
  fixed in one loop, recipes followed (accounts, uploads, pagination).
- **Migrations:** the skeleton step's first migration, a column added to a table
  with rows (change 2), and two at once (changes 5 and 6) remade with `db:remake`.
- **Staged changes** on a kit project: previews on a copy of the live data.
- **Cost and time:** per change, against what golem's changes cost before kits. If
  it's extraordinarily more expensive, stop and work out why.

Not provable on the bench: an upgrade (there's no newer `rr-app` yet) and a switch
(the bench starts on its kit). The switch's test is mimic, kit-less and in Python,
switched to `fastapi-app` from Project settings → Switch kits: its code should be moved
onto the map, not rewritten, its JSON library imported once into tables, and its
behaviour checks passing on the preview with a copy of the live data. Its cost beside
the `rr-app` switch is the comparison.

## Open questions

Settled on 2026-12-12, and shown working in K0: migrations (Drizzle 1.0's folders,
remade on top of main; see "Migrations"), the driver (`node:sqlite`), the compiler
(TypeScript 7, with React Router's type generation), lint (Oxlint: every rule the kit
needs, type-aware ones too). `learnings.md` has what K0 showed.

1. **Drizzle 1.0 is a release candidate** (rc.6 today); 0.45, the stable one, has
   neither `node:sqlite` nor journal-free migrations. Pin the RC exactly; move to 1.0
   when it's out (a kit patch or minor).
2. **Playwright in CI** costs Actions minutes (the browser install). Keep the journeys
   few; measure on the first real CI run.
3. **Is the whole `Dockerfile` a guard?** A project may need a system package. v1:
   yes, and needing one is a kit change, or the custom route. Revisit if it bites.
4. **The design pass on `rr-app`**: its guide becomes `docs/design.md` as now; its
   restyle edits `app/styles/theme.css` and the UI parts. The kit's `makes.restyle`
   part says so. Check it in the final test.
5. **Off-kit share's threshold** for a report to triage. Pick after the final test, from
   real numbers.
