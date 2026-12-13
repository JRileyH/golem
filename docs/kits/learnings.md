# Kits: what we've learned

A dated entry for each thing a kit's making or a bench run taught us: what we saw, what
we changed, and which kit version it went into. Newest first. The plan is
`README.md`, next to this file; when an entry changes the plan, change the plan too.

```
## 2026-12-12: <what we learned, in a line>

Saw: …
Changed: … (kit@version, or the plan's section)
```

## 2026-12-12: K0, the rr-app starter by hand

Saw:
- TypeScript 7.0.2 and React Router 8.5's type generation work together; `href()` to a
  route that doesn't exist fails the compiler.
- Oxlint 1.97 with `--type-aware` catches every way round the compiler (`any`, `!`,
  `as` but not `as const`, `@ts-ignore`, unsafe use of untyped values, floating
  promises) and the folder boundaries (`no-restricted-imports` per folder). Its React
  plugin still has `react-in-jsx-scope` (pre-2020 JSX) on in `correctness`: off. An
  `oxlint-disable` comment does silence a rule, so the kit rule against off-switch
  comments is needed.
- Drizzle 1.0 rc.6 on `node:sqlite`: migrations are `<stamp>_<name>/migration.sql` +
  `snapshot.json`. Two branches adding a migration each merge with no git conflict
  (the schema file, if both edited one table, is a real conflict). `drizzle-kit check`
  catches two branches adding the same column on SQLite, and `db:remake` (drop the
  branch's own folders, generate once) fixes it, leaving main's alone.
- No native modules, so the image builds on CI's machine and copies onto arm64 or
  amd64 as is: an amd64 image built on an arm64 Mac loads. 37 MB of memory running.
- golem's `{{var}}` looks like GitHub Actions' `${{ … }}`: the filler must skip a `{{`
  after `$`, and allow only known names.
- A project name with quotes broke nothing because it lands in code only as a JSON
  string (`{{name.json}}`) in `app/lib/site.ts`.
- Playwright's image (1.66, noble) runs Node 26, fine for React Router (needs 22.22+).
Changed: rr-app 0.1.0; the plan's layout (no separate migrate file; `site.ts`,
`tests/support/args.ts`, `scripts/db-remake.ts`), vars, and the notes example's fate.

## 2026-12-12: TypeScript 7 rules out typescript-eslint, for now

Saw: TypeScript 7.0 (the native compiler) is `latest` on npm (7.0.2). typescript-eslint
8.75 allows TypeScript below 6.1 only and crashes parsing with 7: it needs the old
compiler's JavaScript API, which 7 doesn't have. Oxlint's type-aware rules
(oxlint-tsgolint 7.x) run on 7's own checker and are stable.
Changed: `rr-app` lints with Oxlint; comments switching rules off became a kit rule,
not linter config.

## 2026-12-12: Drizzle 1.0 fixes migration conflicts, but it's an RC

Saw: Drizzle 1.0 (rc.6) keeps each migration in its own timestamped folder with no
journal, applies any migration a database hasn't had whatever its order, and
`drizzle-kit check` finds migrations on two branches that clash. It also has the
`node:sqlite` driver. Stable 0.45 has a journal file every migration edits, and no
`node:sqlite`. The docs for conflicts are written for PostgreSQL.
Changed: `rr-app` pins Drizzle's RC; a branch's own migrations are remade on top of
main's (`db:remake`) rather than merged.

## 2026-12-12: React Router's release pace, and the Remix name

Saw: React Router 8 shipped in June 2026, the first on a planned yearly major release,
with future flags for the next major's behaviour; 7 still gets security fixes. Remix 3
is a separate framework built on web APIs, moving away from React, so "Remix" in a
model's memory can mean React Router 7's predecessor or something else entirely.
Changed: the plan's upgrade job leans on future flags (a kit minor per flag), and
`rr-app`'s stack card opens with the import and naming corrections.

## 2026-12-12: K1, kits in golem, built without a live run

Saw: a mode's texts are frozen when a job starts, but on Auto the kit is only chosen
inside that job's plan step, so kit texts must be read when each step runs. The plan
step's choice has to travel from a worker to golem the way reports do: `golem kit
choose` writes a file in the job's logs that the `starter` block reads. SQLite can't
drop a table's last column when a comment follows it, which only a test simulating an
old database showed.
Changed: kit texts come from the project's kit at run time, from the one copy golem
has; a step on Auto before the choice is told the kits to choose from; a plan step
that doesn't choose leaves the project kit-less and files a report. Still to prove in
the final test: a real worker runs `golem kit choose`, the starter's commit reaches
main and CI, the skeleton step remakes the notes migration, and the deploy shows the
widget (K0's live half).

## 2026-12-12: K2, generators that compile before they're filled in

Saw: generated code can type-check, lint clean and pass its tests with only
`KIT-TODO` comments left to fill in, if each placeholder is a real value (an empty
loader result, a `title` column) rather than a gap. Tests for routes with params broke
first: `Record<string, string>` isn't `{ id: string }`, so `tests/support/args.ts`
takes params with their exact type. Flat routes nest `scores.$id.edit` inside
`scores.$id`'s layout, where it never shows without an `<Outlet />`; `scores.$id_.edit`
doesn't nest. The starter's own nav used plain `to="/notes"` strings, against its
own rule.
Changed: rr-app's six generators; `args.ts` overloads; `$id_` for edit pages;
component tests are `.tsx`, rendered to markup (Vitest takes `.tsx`); the skeleton step
deletes the notes example and makes the project's first kind of thing with
`resource --pages` instead of reshaping notes by hand.

## 2026-12-12: K3, the kit rules

Saw: only two guard files use vars (the build's platform, `.golem/kit.json`'s
version), so a project's guard files stay comparable after it's renamed. A project on
an older minor than golem's kit can't be held to the newer kit's files, and golem only
has the newest copy, so guards and pins check only a project on golem's major.minor and
say so otherwise. `AGENTS.md` mentions `KIT-TODO` and `@ts-ignore`, so those rules read
code files only, never docs.
Changed: `kitrules.py`, run from golem's lint for a project on a kit with a starter;
`golem kit selftest`; golem's CI proves each kit before building images.

## 2026-12-12: K4, process and codebase parts

Saw: the kit's own lint refused two snippets in the first draft of the recipes (a `!`
on an array index, an `as` cast to a key type): recipe code a worker copies has to pass
the same checks as generated code, so each recipe's code was run in a sandbox before it
was written down. `react-router reveal entry.server` gives a file the starter's
`noUnusedParameters` refuses (`loadContext`), so the background-work recipe says to
drop it. Auth needs no session secret: the cookie holds a random id and the database
only its SHA-256, so a stolen database can't be used to sign in, and there's no secret
in the data volume to lose.
Changed: `codebase` marks three parts; modes can't change them; `review.md` reaches
review steps under "What the kit's checks can't see"; the `auth` generator; recipes;
`golem kit docs --kit`; a `surface` token so the starter's cards and fields follow a
dark theme.

## 2026-12-12: versions

Saw: the plan said a patch is text only, but the patch that's most likely is a fix to
a guard file (`bin/test` working around a read-only browser folder was exactly that, in
K0). A guard can change in a patch as long as what passes doesn't, and golem applies it
on the next job's branch. Reading the version from the checkout, not the project row,
means a patch can't be lost by a job that never ships.
Changed: `kits.patch`, `newer_patch`, `newer_minor`, `checkout_version`;
`Scheduler.kit_patch` in setup; jobs' `kit` and `kit_version`; Insights' Usage by kit.

## 2026-12-12: K5, the upgrade job

Saw: a project's `kit_version` in golem's database can't be the record of what its code is
on: an upgrade job sets it, and if the change is dropped, main is still on the old version
while every later job's lint would hold it to the new one. The checkout's
`.golem/kit.json` is the record; lint and setup read it, and setup puts the project's row
back in line with main. The review after an upgrade can't see the build step's changelog
text, so `golem kit changes --since` prints it for any step.
Changed: the `kit-upgrade` block, `kit_upgrade.yml`, `builds.upgrade`, `staged.ALWAYS`,
a changelog section required for a kit's own version, Project settings → Kit.

## 2026-12-12: K6, switching kits

Saw: the project's kit can't change when the switch job starts, or every other job and
main would be told the new kit while main still holds the old app; and it can't change
at a block after the ship, because a staged change's promote comes after everything in
its workflow. A merge is the moment main changes, so a merge sets the project to what its
`.golem/kit.json` says (upgrades too), and until then the switch job alone is on the new
kit (`job.kit`, `Scheduler.on_kit`). Behaviour checks need to run against the live site
to record and against the local build to rebuild, so rr-app's Playwright config takes
`BASE_URL` and runs `tests/behavior/` beside the journeys.
Changed: `kit-switch` block, `kit_switch.yml`, `writes.switch`, `builds.switch`,
`golem kit choose` in a switch, `kits.clear_for_switch`, the merge record, the Switch row.

## 2026-12-12: K7, installable kits

Saw: the kit's folder name is its key, so an install can't know where it goes until
it has read the clone's kit.yml; it clones into a temporary folder inside the install
folder, checks the kit there, and only then swaps it in, so a broken version never
replaces a working one. `git clone --branch` takes a tag or a branch; the tag is
checked against a plain pattern and the URL must be https (or a local folder) so
neither can be read as a git option.
Changed: `kits.install`, `kits.remove`, `kits.folders`, `Settings.installed_kits`,
golem Settings → Kits, the Kit page, `kit-install`/`kit-remove` actions.

## 2026-12-12: a review of K3–K7 before the final test

An independent review found eight problems; all fixed, each with a test:
- **An installed kit could reach outside itself:** a guard `../x` was written beside the
  checkout by the patch at setup, and a starter or doc that was a link to a host file
  was read into projects and prompts. Kits now refuse links and paths outside a project,
  and laying or patching checks every target stays inside the checkout.
- **Jobs set up before a switch merged** were told and linted as the old kit: only a
  switch job is ever on another kit than its project's.
- **"Always staged" wasn't:** on a project not live, or whose CI keeps no previews, an
  upgrade or switch went straight to live. Its setup now stops and says why.
- **Upgrade state:** the project's version moved before the upgrade merged, and a retry
  could find nothing to do; the version now moves only at merge, and the block starts
  from main's version as setup read it.
- **One unreadable installed kit broke every project:** it's now left out and shown on
  Settings → Kits.
- **A switch beside other changes** would have them made on the old kit and clash with
  the rebuild: a switch runs alone, as a new project does.
- **A job straddling a golem update to a newer patch** failed its lint on the kit's own
  files: lint brings them up to the patch first.
- `tests/behavior/**` is a zone, so a record step's helpers have a place.

## 2026-12-13: a second kit, in Python (K8)

The Architect switched mimic, a Python app, to rr-app on the box: the switch ran as
designed, but the rebuilt app had broken things. A language, a framework, storage and
every library at once is the hardest conversion there is. So: a Python kit, as complete
as rr-app, for the comparable test.

- **The first draft kept mimic's choices** (JSON files on a volume, plain scripts with no
  conventions), and the Architect stopped it: a kit's choices go into every app built on
  it, so they must stand on their own, never because one project has them. It's
  SQLAlchemy and Alembic on SQLite, htmx with UI macros, accounts and CSRF built in.
- **Rule texts were TypeScript's.** The kit rules' whys named `npm install` and
  `@ts-ignore`; they're now golem's in words for any kit, with rr-app's own in its
  `prompts/rules.md`, and the files, off switches and manifest they read are the kit's
  `language`.
- **What the sandbox caught, that reading wouldn't have:**
  - ty's `unsound-*` rules refuse SQLAlchemy's own `Mapped[int] = mapped_column()`; left at
    their default.
  - Alembic writes a TypeDecorator as `app.db.base.UTCDateTime()` with no import; env.py
    renders it as the `sa.DateTime()` SQLite keeps.
  - A copied SQLite file in WAL mode loses its last writes (`shutil.copy`); the tests'
    databases are copied with SQLite's backup.
  - The project's name in Python source gets re-quoted by ruff for a name with `"` in it,
    failing `ruff format --check` on a fresh starter; the name lives in
    `app/data/site.json`.
  - Starlette 1.10 deprecates `httpx` for its TestClient (`httpx2`); pytest 9 deprecates
    pytest-playwright's own `base_url` unless pytest-base-url is there; warnings are errors,
    so each failed the first run.
  - uv 0.13's images are trixie, not bookworm.
  - Running ruff inside the kit's starter leaves `.ruff_cache` folders, which the kit's
    own zone check then refuses: `--no-cache` in a kit.
- **Generators and formatting:** a template's lines can't be formatted by ruff (its vars
  aren't Python), so the selftest's names are where they're checked; every generator's
  `next` says `uv run ruff format .` for names that make a line longer.
- **An independent review found what the sandbox couldn't**, all fixed before handing over:
  - 20 sign-ups at once took the app past its 256 MB (scrypt is 16 MB a hash, 40 threads):
    hashing is now two at a time.
  - The data-import recipe imported nothing on a real first start: every migration runs
    at once, before anyone has signed up, so every thing's owner was missing. Its test
    hid it by making an account between migrations. Now the import brings the people
    first, and the test runs every migration at once on an empty database, as the first
    start does. **A recipe's test has to run the way production does, not the way that's
    easy to set up.**
  - `# NOQA`, `# flake8: noqa` and a nested `ruff.toml` all switched checks off unseen by
    golem's rule: Python's off switches are case-insensitive, and a check config outside
    the kit's guards is now an off switch, for every language.
  - `bin/db-remake` deleted this branch's migrations and made one again, losing a
    hand-written one (a data import). It now moves this branch's on top of main's as they
    are.
  - Generators wrote `def import(` and `def web(` for those names: generators can `refuse`
    names their code uses, and golem refuses the language's keywords.
  - Smaller: a session cookie any app on the domain could set (now `__Host-`), htmx
    swapping the whole sign-in page into a part (now `HX-Redirect`), a repeated form
    field keeping only its last value, history restores getting a part, no `Vary`, no
    framing protection, uploads written to disk whole before any check, WeasyPrint free
    to fetch any URL, jobs left `running` forever after a restart, raw JSON for a bad
    address on a page.

